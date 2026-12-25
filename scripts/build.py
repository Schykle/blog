#!/usr/bin/env python3
"""Static site generator for Schykle's Blog (GitHub Pages).

Usage:
    python3 scripts/build.py
    python3 scripts/build.py --include-drafts --serve --port 8000
"""

from __future__ import annotations

import argparse
import functools
import html
import http.server
import json
import math
import mimetypes
import os
import re
import shutil
import socketserver
import struct
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import format_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from xml.sax.saxutils import escape as xml_escape

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SITE_CONFIG = ROOT_DIR / "site.json"
DEFAULT_POSTS_DIR = ROOT_DIR / "posts"
DEFAULT_ASSETS_DIR = ROOT_DIR / "assets"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "_site"
RESERVED_SLUGS = {"archive", "assets", "feed", "404", "index", "page"}

try:
    from markdown_it import MarkdownIt  # type: ignore

    HAS_MARKDOWN_IT = True
except ImportError:
    MarkdownIt = None
    HAS_MARKDOWN_IT = False

try:
    import markdown as md_lib  # type: ignore

    HAS_MARKDOWN = True
except ImportError:
    md_lib = None
    HAS_MARKDOWN = False

_FALLBACK_NOTICE_PRINTED = False


@dataclass
class Post:
    title: str
    slug: str
    date: datetime
    date_display: str
    body_md: str
    body_html: str
    summary: str
    source_path: Path
    tags: List[str] = field(default_factory=list)
    draft: bool = False
    image: str = ""
    image_alt: str = ""


def load_site_config(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg.setdefault("title", "Blog")
    cfg.setdefault("subtitle", "")
    cfg.setdefault("author", "")
    cfg["url"] = str(cfg.get("url", "")).rstrip("/")
    cfg["homepage_url"] = str(cfg.get("homepage_url", "")).strip()
    cfg.setdefault("homepage_label", "")
    cfg.setdefault("language", "en")
    cfg.setdefault("posts_per_page", 10)
    cfg.setdefault("og_image", "")
    cfg.setdefault("og_image_alt", "")
    return cfg


def get_homepage_link(site: Dict[str, Any]) -> Tuple[str, str]:
    raw_url = str(site.get("homepage_url", "")).strip()
    if not raw_url:
        return "", ""
    url = raw_url if raw_url.lower().startswith(("http://", "https://")) else f"https://{raw_url.lstrip('/')}"
    label = str(site.get("homepage_label", "")).strip() or (urlsplit(url).netloc or url)
    return url, label


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"[^a-z0-9-]+", "", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text or "post"


def humanize_filename(stem: str) -> str:
    stem = re.sub(r"^\d{4}-\d{2}-\d{2}[-_ ]*", "", stem)
    words = re.sub(r"[-_]+", " ", stem).strip()
    return words.title() if words else "Untitled Post"


def strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        inner = val[1:-1]
        if val[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        else:
            inner = inner.replace("''", "'")
        return inner
    return val


def parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "yes", "1", "on")


def parse_tags(val: Any) -> List[str]:
    if isinstance(val, list):
        return [str(t).strip() for t in val if str(t).strip()]
    s = str(val).strip()
    if not s:
        return []
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1]
        return [strip_quotes(item) for item in inner.split(",") if strip_quotes(item)]
    return [t.strip() for t in s.split(",") if t.strip()]


def parse_frontmatter(raw: str) -> Tuple[Dict[str, Any], str]:
    text = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if not text.startswith("---\n"):
        return {}, text

    end_match = re.search(r"\n---[ \t]*(\n|$)", text[4:])
    if not end_match:
        return {}, text

    fm_block = text[4 : 4 + end_match.start()]
    body = text[4 + end_match.end() :]
    meta: Dict[str, Any] = {}
    lines = fm_block.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)[ \t]*:[ \t]*(.*)$", line)
        if not m:
            i += 1
            continue
        key = m.group(1).lower()
        val = m.group(2).strip()
        if val == "" and i + 1 < len(lines) and re.match(r"^[ \t]+-[ \t]+", lines[i + 1]):
            items: List[str] = []
            i += 1
            while i < len(lines):
                lm = re.match(r"^[ \t]+-[ \t]+(.*)$", lines[i])
                if not lm:
                    break
                items.append(strip_quotes(lm.group(1)))
                i += 1
            meta[key] = items
            continue
        meta[key] = strip_quotes(val)
        i += 1

    return meta, body


def parse_date_string(value: str) -> Optional[datetime]:
    s = value.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s_iso = s[:-1] + "+00:00"
    else:
        s_iso = s
    try:
        dt = datetime.fromisoformat(s_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%B %d, %Y",
        "%b %d, %Y",
        "%Y/%m/%d",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def git_added_date(path: Path) -> Optional[datetime]:
    try:
        res = subprocess.run(
            ["git", "log", "--diff-filter=A", "--follow", "--format=%aI", "-1", "--", str(path)],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        out = res.stdout.strip()
        if res.returncode == 0 and out:
            return parse_date_string(out.splitlines()[-1])
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def format_display_date(dt: datetime) -> str:
    return f"{dt.strftime('%B')} {dt.day}, {dt.year}"


def format_short_date(dt: datetime) -> str:
    return f"{dt.strftime('%b')} {dt.day}"


def unescape_markdown(text: str) -> str:
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!>~])", r"\1", text)


def extract_title_and_body(meta: Dict[str, Any], body: str, stem: str) -> Tuple[str, str]:
    fm_title = str(meta.get("title", "")).strip()
    lines = body.split("\n")

    first_idx: Optional[int] = None
    for idx, line in enumerate(lines):
        if line.strip():
            first_idx = idx
            break

    heading_title = ""
    if first_idx is not None:
        m = re.match(r"^#[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", lines[first_idx])
        if m:
            heading_title = unescape_markdown(m.group(1).strip())

    if fm_title:
        if heading_title and heading_title.lower() == fm_title.lower() and first_idx is not None:
            new_body = "\n".join(lines[first_idx + 1 :]).lstrip("\n")
            return fm_title, new_body
        return fm_title, body

    if heading_title and first_idx is not None:
        new_body = "\n".join(lines[first_idx + 1 :]).lstrip("\n")
        return heading_title, new_body

    return humanize_filename(stem), body


def resolve_post_date(meta: Dict[str, Any], path: Path) -> datetime:
    if meta.get("date"):
        parsed = parse_date_string(str(meta["date"]))
        if parsed:
            return parsed

    m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[-_ ]|$)", path.stem)
    if m:
        parsed = parse_date_string(m.group(1))
        if parsed:
            return parsed

    git_dt = git_added_date(path)
    if git_dt:
        return git_dt

    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)


def base_slug_for_post(meta: Dict[str, Any], path: Path) -> str:
    if meta.get("slug"):
        candidate = slugify(str(meta["slug"]))
    else:
        stem = re.sub(r"^\d{4}-\d{2}-\d{2}[-_ ]*", "", path.stem)
        candidate = slugify(stem or path.stem)
    if candidate in RESERVED_SLUGS:
        candidate = f"{candidate}-post"
    return candidate


# ---------------------------------------------------------------------------
# Fallback pure-stdlib Markdown renderer (used when python-markdown isn't installed)
# ---------------------------------------------------------------------------


def _render_inline_md(text: str) -> str:
    placeholders: List[str] = []

    def stash(html_frag: str) -> str:
        token = f"\x00MD{len(placeholders)}\x00"
        placeholders.append(html_frag)
        return token

    # Inline code spans
    text = re.sub(r"`([^`]+)`", lambda m: stash(f"<code>{html.escape(m.group(1))}</code>"), text)
    # HTML comments
    text = re.sub(r"<!--.*?-->", lambda m: stash(""), text)
    # Markdown backslash escapes (e.g. Pop!\_OS -> Pop!_OS)
    text = re.sub(
        r"\\([\\`*_{}\[\]()#+\-.!>~])",
        lambda m: stash(html.escape(m.group(1), quote=False)),
        text,
    )
    # Raw inline HTML tags we want to preserve (e.g. <br>, <img>, <a>, <em>, <strong>, <span>)
    text = re.sub(r"</?[a-zA-Z][a-zA-Z0-9-]*(?:\s+[^<>]*)?/?>", lambda m: stash(m.group(0)), text)
    # Escape remaining special chars
    text = html.escape(text, quote=False)
    # Images ![alt](url)
    text = re.sub(
        r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)",
        lambda m: stash(
            f'<img src="{html.escape(m.group(2), quote=True)}" alt="{html.escape(m.group(1), quote=True)}"'
            + (f' title="{html.escape(m.group(3), quote=True)}"' if m.group(3) else "")
            + ">"
        ),
        text,
    )
    # Links [label](url)
    text = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)",
        lambda m: (
            f'<a href="{html.escape(m.group(2), quote=True)}"'
            + (f' title="{html.escape(m.group(3), quote=True)}"' if m.group(3) else "")
            + f">{m.group(1)}</a>"
        ),
        text,
    )
    # Bold + Italic
    text = re.sub(r"\*\*\*([^*]+)\*\*\*", r"<strong><em>\1</em></strong>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__([^_]+)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"(?<![A-Za-z0-9])_([^_\n]+)_(?![A-Za-z0-9])", r"<em>\1</em>", text)

    # Restore stashed fragments (multiple passes in case of nesting)
    for _ in range(3):
        if "\x00MD" not in text:
            break
        for idx, frag in enumerate(placeholders):
            text = text.replace(f"\x00MD{idx}\x00", frag)
    return text


def _fallback_markdown(md_text: str) -> str:
    lines = md_text.replace("\r\n", "\n").split("\n")
    out: List[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        fence = re.match(r"^(`{3,}|~{3,})[ \t]*([\w+-]*)[ \t]*$", line)
        if fence:
            marker = fence.group(1)
            lang = fence.group(2)
            code_lines: List[str] = []
            i += 1
            while i < n and not re.match(rf"^{re.escape(marker[0])}{{{len(marker)},}}[ \t]*$", lines[i]):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            cls = f' class="language-{html.escape(lang, quote=True)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        # ATX Heading
        hm = re.match(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", line)
        if hm:
            level = len(hm.group(1))
            out.append(f"<h{level}>{_render_inline_md(hm.group(2).strip())}</h{level}>")
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^(?:-[ \t]*){3,}$|^(?:\*[ \t]*){3,}$|^(?:_[ \t]*){3,}$", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Blockquote
        if line.lstrip().startswith(">"):
            bq_lines: List[str] = []
            while i < n and (lines[i].lstrip().startswith(">") or (lines[i].strip() and bq_lines)):
                if lines[i].lstrip().startswith(">"):
                    bq_lines.append(re.sub(r"^[ \t]*>[ \t]?", "", lines[i]))
                else:
                    break
                i += 1
            out.append(f"<blockquote>{_fallback_markdown(chr(10).join(bq_lines))}</blockquote>")
            continue

        # Unordered list
        if re.match(r"^[ \t]*[-*+][ \t]+", line):
            items: List[str] = []
            while i < n and re.match(r"^[ \t]*[-*+][ \t]+", lines[i]):
                items.append(re.sub(r"^[ \t]*[-*+][ \t]+", "", lines[i]))
                i += 1
            li_html = "".join(f"<li>{_render_inline_md(item.strip())}</li>" for item in items)
            out.append(f"<ul>{li_html}</ul>")
            continue

        # Standalone HTML comment
        if re.match(r"^<!--.*-->$", stripped):
            i += 1
            continue

        # Ordered list (supports both 1. and 1))
        if re.match(r"^[ \t]*\d+[.)][ \t]+", line):
            items = []
            while i < n and re.match(r"^[ \t]*\d+[.)][ \t]+", lines[i]):
                items.append(re.sub(r"^[ \t]*\d+[.)][ \t]+", "", lines[i]))
                i += 1
            li_html = "".join(f"<li>{_render_inline_md(item.strip())}</li>" for item in items)
            out.append(f"<ol>{li_html}</ol>")
            continue

        # Standalone HTML block
        if re.match(r"^<(?:div|p|figure|table|section|article|blockquote|pre|img|hr|iframe|video|audio)\b", stripped, re.IGNORECASE):
            html_lines: List[str] = []
            while i < n and lines[i].strip():
                html_lines.append(lines[i])
                i += 1
            out.append("\n".join(html_lines))
            continue

        # Paragraph
        para_lines: List[str] = []
        while i < n:
            cur = lines[i]
            cur_s = cur.strip()
            if not cur_s:
                break
            if re.match(r"^(`{3,}|~{3,})", cur):
                break
            if re.match(r"^#{1,6}[ \t]+", cur):
                break
            if cur.lstrip().startswith(">"):
                break
            if re.match(r"^[ \t]*[-*+][ \t]+", cur) or re.match(r"^[ \t]*\d+[.)][ \t]+", cur):
                break
            if re.match(r"^(?:-[ \t]*){3,}$|^(?:\*[ \t]*){3,}$|^(?:_[ \t]*){3,}$", cur_s):
                break
            if re.match(r"^<!--.*-->$", cur_s):
                break
            para_lines.append(cur)
            i += 1
        # Preserve hard line breaks (trailing two spaces)
        rendered_lines = []
        for idx, pl in enumerate(para_lines):
            if pl.endswith("  ") and idx < len(para_lines) - 1:
                rendered_lines.append(_render_inline_md(pl.rstrip()) + "<br>")
            else:
                rendered_lines.append(_render_inline_md(pl.strip()))
        out.append("<p>" + "\n".join(rendered_lines) + "</p>")

    return "\n".join(out)


def render_markdown(md_text: str) -> str:
    global _FALLBACK_NOTICE_PRINTED
    if HAS_MARKDOWN_IT and MarkdownIt is not None:
        md_engine = MarkdownIt("commonmark", {"html": True, "typographer": True}).enable(
            ["table", "strikethrough"]
        )
        html_out = md_engine.render(md_text)
    elif HAS_MARKDOWN and md_lib is not None:
        html_out = md_lib.markdown(
            md_text,
            extensions=[
                "fenced_code",
                "tables",
                "sane_lists",
                "footnotes",
                "smarty",
                "attr_list",
            ],
        )
    else:
        if not _FALLBACK_NOTICE_PRINTED:
            print(
                "Note: 'markdown-it-py' not installed locally; using built-in fallback renderer "
                "(GitHub Actions installs requirements.txt for full CommonMark support)."
            )
            _FALLBACK_NOTICE_PRINTED = True
        html_out = _fallback_markdown(md_text)

    # Normalize relative assets/... URLs so they work on both / and /<slug>/
    html_out = re.sub(r'(src|href)=("|\')assets/', r'\1=\2/assets/', html_out)
    return html_out


def strip_html_tags(raw_html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def make_summary(meta: Dict[str, Any], body_html: str) -> str:
    for key in ("summary", "description", "excerpt"):
        if meta.get(key):
            return str(meta[key]).strip()
    plain = strip_html_tags(body_html)
    if len(plain) <= 180:
        return plain
    cut = plain[:180].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


class _FirstImageParser(HTMLParser):
    """Extract the first non-data <img> element's (src, alt) from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.image: Optional[Tuple[str, str]] = None

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        self._check(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        self._check(tag, attrs)

    def _check(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if self.image is not None or tag.lower() != "img":
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        src = attr_map.get("src", "").strip()
        if not src or src.lower().startswith("data:"):
            return
        alt = attr_map.get("alt", "").strip()
        self.image = (src, alt)


def extract_post_image(meta: Dict[str, Any], body_html: str) -> Tuple[str, str]:
    for key in ("image", "thumbnail", "og_image"):
        val = str(meta.get(key, "")).strip()
        if val:
            alt = str(meta.get("image_alt") or meta.get("og_image_alt") or "").strip()
            return val, alt

    parser = _FirstImageParser()
    parser.feed(body_html)
    if parser.image is not None:
        return parser.image
    return "", ""


def resolve_absolute_url(site_url: str, raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    lower = url.lower()
    if lower.startswith(("http://", "https://")):
        return url
    if url.startswith("//"):
        return f"https:{url}"

    parts = urlsplit(url)
    raw_path = parts.path if parts.path.startswith("/") else f"/{parts.path}"
    encoded_path = quote(unquote(raw_path), safe="/-_.~")
    relative = urlunsplit(("", "", encoded_path, parts.query, parts.fragment))
    base = site_url.rstrip("/")
    return f"{base}{relative}" if base else relative


def resolve_local_asset_path(site_url: str, image_src: str) -> Optional[Path]:
    src = image_src.strip()
    if not src:
        return None
    base = site_url.rstrip("/")
    if base and src.startswith(base):
        src = src[len(base) :]
    parsed_path = unquote(urlsplit(src).path)
    if parsed_path.startswith("/assets/"):
        rel = parsed_path[len("/assets/") :]
    elif parsed_path.startswith("assets/"):
        rel = parsed_path[len("assets/") :]
    else:
        return None

    assets_root = DEFAULT_ASSETS_DIR.resolve()
    candidate = (assets_root / rel).resolve()
    try:
        candidate.relative_to(assets_root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def get_image_metadata(path: Path) -> Tuple[Optional[int], Optional[int], Optional[str]]:
    mime_guess = mimetypes.guess_type(path.name)[0]
    try:
        data = path.read_bytes()
    except OSError:
        return None, None, mime_guess

    # PNG: 8-byte signature + IHDR chunk (width, height at bytes 16..24)
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        return width, height, "image/png"

    # GIF: GIF87a / GIF89a header + little-endian width, height at bytes 6..10
    if len(data) >= 10 and data[:6] in (b"GIF87a", b"GIF89a"):
        width, height = struct.unpack("<HH", data[6:10])
        return width, height, "image/gif"

    # WebP: RIFF....WEBP followed by VP8 / VP8L / VP8X chunk
    if len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            width = 1 + int.from_bytes(data[24:27], "little")
            height = 1 + int.from_bytes(data[27:30], "little")
            return width, height, "image/webp"
        if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
            b1, b2, b3, b4 = data[21:25]
            width = 1 + (((b2 & 0x3F) << 8) | b1)
            height = 1 + (((b4 & 0x0F) << 10) | (b3 << 2) | ((b2 & 0xC0) >> 6))
            return width, height, "image/webp"
        if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
            width, height = struct.unpack("<HH", data[26:30])
            return width & 0x3FFF, height & 0x3FFF, "image/webp"
        return None, None, "image/webp"

    # JPEG: SOI (0xFFD8) followed by segments until SOF marker
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        length = len(data)
        while i < length:
            while i < length and data[i] != 0xFF:
                i += 1
            while i < length and data[i] == 0xFF:
                i += 1
            if i >= length:
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > length:
                break
            seg_len = struct.unpack(">H", data[i : i + 2])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                if i + 7 <= length:
                    height, width = struct.unpack(">HH", data[i + 3 : i + 7])
                    return width, height, "image/jpeg"
                break
            if seg_len < 2:
                break
            i += seg_len
        return None, None, "image/jpeg"

    return None, None, mime_guess


def load_posts(posts_dir: Path, include_drafts: bool = False) -> List[Post]:
    if not posts_dir.exists():
        return []

    md_files = sorted(
        p
        for p in posts_dir.rglob("*")
        if p.is_file()
        and p.suffix.lower() in {".md", ".markdown"}
        and not any(part.startswith(".") or part.startswith("_") for part in p.relative_to(posts_dir).parts)
    )

    used_slugs: Dict[str, int] = {}
    posts: List[Post] = []
    for path in md_files:
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        draft = parse_bool(meta.get("draft", False))
        if draft and not include_drafts:
            continue

        title, clean_body = extract_title_and_body(meta, body, path.stem)
        dt = resolve_post_date(meta, path)
        slug = base_slug_for_post(meta, path)
        if slug in used_slugs:
            used_slugs[slug] += 1
            slug = f"{slug}-{used_slugs[slug]}"
        else:
            used_slugs[slug] = 1

        body_html = render_markdown(clean_body)
        summary = make_summary(meta, body_html)
        tags = parse_tags(meta.get("tags", ""))
        image, image_alt = extract_post_image(meta, body_html)

        posts.append(
            Post(
                title=title,
                slug=slug,
                date=dt,
                date_display=format_display_date(dt),
                body_md=clean_body,
                body_html=body_html,
                summary=summary,
                source_path=path,
                tags=tags,
                draft=draft,
                image=image,
                image_alt=image_alt,
            )
        )

    posts.sort(key=lambda p: (p.date, p.slug), reverse=True)
    return posts


# ---------------------------------------------------------------------------
# HTML Templates
# ---------------------------------------------------------------------------


def render_base_html(
    site: Dict[str, Any],
    *,
    page_title: str,
    description: str,
    canonical_path: str,
    header_html: str,
    main_html: str,
    og_type: str = "website",
    og_image: Optional[str] = None,
    og_image_alt: Optional[str] = None,
    extra_head: str = "",
) -> str:
    site_title = html.escape(site["title"])
    esc_page_title = html.escape(page_title)
    esc_desc = html.escape(description, quote=True)
    site_url = site["url"]
    canonical_url = f"{site_url}{canonical_path}" if site_url else canonical_path
    esc_canonical = html.escape(canonical_url, quote=True)
    lang = html.escape(site.get("language", "en"), quote=True)
    author = html.escape(site.get("author", site["title"]))

    explicit_image = (og_image or "").strip()
    if explicit_image:
        effective_image = explicit_image
        effective_alt = (og_image_alt or "").strip() or page_title
    else:
        effective_image = str(site.get("og_image", "")).strip()
        default_alt = (
            f"{site['title']} — {site['subtitle']}"
            if site.get("subtitle")
            else site["title"]
        )
        effective_alt = (
            (og_image_alt or "").strip()
            or str(site.get("og_image_alt", "")).strip()
            or default_alt
        )

    abs_image_url = resolve_absolute_url(site_url, effective_image)
    social_meta_lines: List[str] = []
    if abs_image_url:
        esc_image = html.escape(abs_image_url, quote=True)
        esc_image_alt = html.escape(effective_alt, quote=True)
        social_meta_lines.append(f'  <meta property="og:image" content="{esc_image}">')
        local_path = resolve_local_asset_path(site_url, abs_image_url)
        if local_path is not None:
            width, height, mime_type = get_image_metadata(local_path)
            if mime_type:
                social_meta_lines.append(
                    f'  <meta property="og:image:type" content="{html.escape(mime_type, quote=True)}">'
                )
            if width and height:
                social_meta_lines.append(
                    f'  <meta property="og:image:width" content="{width}">'
                )
                social_meta_lines.append(
                    f'  <meta property="og:image:height" content="{height}">'
                )
        social_meta_lines.append(f'  <meta property="og:image:alt" content="{esc_image_alt}">')
        social_meta_lines.append('  <meta name="twitter:card" content="summary_large_image">')
        social_meta_lines.append(f'  <meta name="twitter:title" content="{esc_page_title}">')
        social_meta_lines.append(f'  <meta name="twitter:description" content="{esc_desc}">')
        social_meta_lines.append(f'  <meta name="twitter:image" content="{esc_image}">')
        social_meta_lines.append(f'  <meta name="twitter:image:alt" content="{esc_image_alt}">')
    else:
        social_meta_lines.append('  <meta name="twitter:card" content="summary">')
        social_meta_lines.append(f'  <meta name="twitter:title" content="{esc_page_title}">')
        social_meta_lines.append(f'  <meta name="twitter:description" content="{esc_desc}">')

    social_meta_block = "\n" + "\n".join(social_meta_lines)
    year = datetime.now(timezone.utc).year
    homepage_url, homepage_label = get_homepage_link(site)
    footer_homepage_html = (
        f'<span class="sep">&middot;</span>'
        f'<a href="{html.escape(homepage_url, quote=True)}" rel="me">{html.escape(homepage_label)}</a>'
        if homepage_url
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc_page_title}</title>
  <meta name="description" content="{esc_desc}">
  <link rel="canonical" href="{esc_canonical}">
  <link rel="alternate" type="application/rss+xml" title="{site_title} RSS Feed" href="/feed.xml">
  <meta property="og:site_name" content="{site_title}">
  <meta property="og:title" content="{esc_page_title}">
  <meta property="og:description" content="{esc_desc}">
  <meta property="og:type" content="{html.escape(og_type, quote=True)}">
  <meta property="og:url" content="{esc_canonical}">{social_meta_block}
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:ital,opsz,wght@0,14..32,400..700;1,14..32,400..700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/assets/style.css">{extra_head}
</head>
<body>
  <a class="skip-link" href="#main-content">Skip to content</a>
{header_html}
  <main id="main-content" class="container">
{main_html}
  </main>
  <footer class="site-footer">
    <hr>
    <p>&copy; {year} {author}{footer_homepage_html}<span class="sep">&middot;</span><a href="/archive/">Archive</a><span class="sep">&middot;</span><a href="/feed.xml">RSS</a></p>
  </footer>
</body>
</html>
"""


def render_home_header(site: Dict[str, Any], current: str = "home") -> str:
    title = html.escape(site["title"])
    subtitle = html.escape(site.get("subtitle", ""))
    subtitle_html = f'\n    <p class="site-subtitle">{subtitle}</p>' if subtitle else ""
    archive_current = ' aria-current="page"' if current == "archive" else ""
    homepage_url, homepage_label = get_homepage_link(site)
    homepage_nav_html = (
        f'\n      <a href="{html.escape(homepage_url, quote=True)}" rel="me">{html.escape(homepage_label)}</a>'
        if homepage_url
        else ""
    )
    return f"""  <header class="site-header">
    <h1 class="site-title"><a href="/">{title}</a></h1>{subtitle_html}
    <nav class="site-nav" aria-label="Primary">{homepage_nav_html}
      <a href="/archive/"{archive_current}>Archive</a>
      <a href="/feed.xml">RSS</a>
    </nav>
  </header>"""


def render_post_header(site: Dict[str, Any]) -> str:
    title = html.escape(site["title"])
    homepage_url, homepage_label = get_homepage_link(site)
    homepage_nav_html = (
        f'\n      <a href="{html.escape(homepage_url, quote=True)}" rel="me">{html.escape(homepage_label)}</a>'
        if homepage_url
        else ""
    )
    return f"""  <header class="post-header">
    <a class="brand" href="/">&larr; {title}</a>
    <nav class="post-header-nav" aria-label="Primary">{homepage_nav_html}
      <a href="/archive/">Archive</a>
      <a href="/feed.xml">RSS</a>
    </nav>
  </header>"""


def render_tags_html(tags: List[str]) -> str:
    if not tags:
        return ""
    spans = "".join(f'<span class="post-tag">{html.escape(tag)}</span>' for tag in tags)
    return f'\n        <div class="post-tags">{spans}</div>'


def render_index_page(
    site: Dict[str, Any],
    posts: List[Post],
    page_num: int,
    total_pages: int,
) -> str:
    articles: List[str] = []
    for post in posts:
        iso_date = post.date.strftime("%Y-%m-%dT%H:%M:%SZ")
        esc_title = html.escape(post.title)
        esc_slug = quote(post.slug, safe="-_")
        post_href = f"/{esc_slug}/"
        tags_html = render_tags_html(post.tags)
        draft_badge = " (Draft)" if post.draft else ""
        articles.append(
            f"""      <article class="post h-entry">
        <div class="post-meta">
          <h2 class="post-title p-name"><a class="u-url" href="{post_href}">{esc_title}{draft_badge}</a></h2>
          <time class="post-date dt-published" datetime="{iso_date}">{post.date_display}</time>{tags_html}
        </div>
        <div class="post-content e-content">
{post.body_html}
        </div>
      </article>"""
        )

    if articles:
        stream_html = '    <section class="post-stream">\n' + "\n".join(articles) + "\n    </section>"
    else:
        stream_html = '    <p class="empty-state">No posts published yet.</p>'

    if total_pages > 1:
        newer_href = ""
        if page_num == 2:
            newer_href = "/"
        elif page_num > 2:
            newer_href = f"/page/{page_num - 1}/"
        older_href = f"/page/{page_num + 1}/" if page_num < total_pages else ""

        newer_link = f'<a href="{newer_href}">&larr; Newer posts</a>' if newer_href else "<span></span>"
        older_link = f'<a href="{older_href}">Older posts &rarr;</a>' if older_href else "<span></span>"
        stream_html += (
            f'\n    <nav class="page-pagination" aria-label="Pagination">'
            f"{newer_link}"
            f'<span class="page-indicator">Page {page_num} of {total_pages}</span>'
            f"{older_link}</nav>"
        )

    canonical_path = "/" if page_num == 1 else f"/page/{page_num}/"
    page_title = site["title"] if page_num == 1 else f"{site['title']} — Page {page_num}"
    description = site.get("subtitle") or site["title"]

    return render_base_html(
        site,
        page_title=page_title,
        description=description,
        canonical_path=canonical_path,
        header_html=render_home_header(site, current="home"),
        main_html=stream_html,
    )


def render_post_page(
    site: Dict[str, Any],
    post: Post,
    newer_post: Optional[Post],
    older_post: Optional[Post],
) -> str:
    iso_date = post.date.strftime("%Y-%m-%dT%H:%M:%SZ")
    esc_title = html.escape(post.title)
    draft_badge = " (Draft)" if post.draft else ""
    tags_html = render_tags_html(post.tags)

    nav_items: List[str] = []
    if older_post is not None:
        nav_items.append(
            f'<a class="prev-link" href="/{quote(older_post.slug, safe="-_")}/">'
            f"&larr; {html.escape(older_post.title)}</a>"
        )
    if newer_post is not None:
        nav_items.append(
            f'<a class="next-link" href="/{quote(newer_post.slug, safe="-_")}/">'
            f"{html.escape(newer_post.title)} &rarr;</a>"
        )
    pagination_html = (
        '\n      <nav class="post-pagination" aria-label="Post navigation">'
        + "".join(nav_items)
        + "</nav>"
        if nav_items
        else ""
    )

    main_html = f"""    <article class="single-post h-entry">
      <div class="post-meta">
        <h1 class="post-title p-name">{esc_title}{draft_badge}</h1>
        <time class="post-date dt-published" datetime="{iso_date}">{post.date_display}</time>{tags_html}
      </div>
      <div class="post-content e-content">
{post.body_html}
      </div>{pagination_html}
    </article>"""

    page_title = f"{post.title} — {site['title']}"
    canonical_path = f"/{quote(post.slug, safe='-_')}/"
    extra_head = f'\n  <meta property="article:published_time" content="{iso_date}">'

    return render_base_html(
        site,
        page_title=page_title,
        description=post.summary or site.get("subtitle", site["title"]),
        canonical_path=canonical_path,
        header_html=render_post_header(site),
        main_html=main_html,
        og_type="article",
        og_image=post.image or None,
        og_image_alt=(post.image_alt or post.title) if post.image else None,
        extra_head=extra_head,
    )


def render_archive_page(site: Dict[str, Any], posts: List[Post]) -> str:
    by_year: Dict[int, List[Post]] = {}
    for post in posts:
        by_year.setdefault(post.date.year, []).append(post)

    sections: List[str] = []
    for year in sorted(by_year.keys(), reverse=True):
        rows: List[str] = []
        for post in by_year[year]:
            iso_date = post.date.strftime("%Y-%m-%d")
            esc_title = html.escape(post.title)
            href = f"/{quote(post.slug, safe='-')}/" if "-" in post.slug else f"/{quote(post.slug, safe='-_')}/"
            draft_badge = " (Draft)" if post.draft else ""
            rows.append(
                f'      <li class="archive-item">'
                f'<time class="archive-date" datetime="{iso_date}">{format_short_date(post.date)}</time>'
                f'<a class="archive-title" href="{href}">{esc_title}{draft_badge}</a>'
                f"</li>"
            )
        sections.append(
            f'    <h2 class="archive-year">{year}</h2>\n'
            f'    <ul class="archive-list">\n' + "\n".join(rows) + "\n    </ul>"
        )

    main_html = "\n".join(sections) if sections else '    <p class="empty-state">No posts published yet.</p>'

    return render_base_html(
        site,
        page_title=f"Archive — {site['title']}",
        description=f"All posts from {site['title']}.",
        canonical_path="/archive/",
        header_html=render_home_header(site, current="archive"),
        main_html=main_html,
    )


def render_404_page(site: Dict[str, Any]) -> str:
    main_html = """    <section class="not-found">
      <h1>Page not found</h1>
      <p>The page you are looking for doesn't exist or may have moved.</p>
      <p><a href="/">Back to home</a> &middot; <a href="/archive/">Browse archive</a></p>
    </section>"""
    return render_base_html(
        site,
        page_title=f"Page not found — {site['title']}",
        description="Page not found.",
        canonical_path="/404.html",
        header_html=render_post_header(site),
        main_html=main_html,
    )


def render_rss_feed(site: Dict[str, Any], posts: List[Post]) -> str:
    site_url = site["url"] or "https://blog.schykle.com"
    feed_url = f"{site_url}/feed.xml"
    lang = site.get("language", "en")
    build_date = format_datetime(posts[0].date if posts else datetime.now(timezone.utc))

    items: List[str] = []
    for post in posts[:30]:
        post_url = f"{site_url}/{quote(post.slug, safe='-_')}/"
        pub_date = format_datetime(post.date)
        # Ensure relative /assets/ URLs are absolute in RSS readers
        abs_body = re.sub(r'(src|href)=("|\')/', rf'\1=\2{site_url}/', post.body_html)
        items.append(
            f"""    <item>
      <title>{xml_escape(post.title)}</title>
      <link>{xml_escape(post_url)}</link>
      <guid isPermaLink="true">{xml_escape(post_url)}</guid>
      <pubDate>{xml_escape(pub_date)}</pubDate>
      <description>{xml_escape(abs_body)}</description>
    </item>"""
        )

    items_xml = "\n".join(items)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{xml_escape(site["title"])}</title>
    <link>{xml_escape(site_url + "/")}</link>
    <description>{xml_escape(site.get("subtitle", ""))}</description>
    <language>{xml_escape(lang)}</language>
    <lastBuildDate>{xml_escape(build_date)}</lastBuildDate>
    <atom:link href="{xml_escape(feed_url)}" rel="self" type="application/rss+xml" />
{items_xml}
  </channel>
</rss>
"""


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_site(
    output_dir: Path,
    include_drafts: bool = False,
) -> List[Post]:
    site = load_site_config(DEFAULT_SITE_CONFIG)
    posts = load_posts(DEFAULT_POSTS_DIR, include_drafts=include_drafts)

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Copy static assets
    if DEFAULT_ASSETS_DIR.exists():
        shutil.copytree(DEFAULT_ASSETS_DIR, output_dir / "assets")

    # Copy CNAME and disable Jekyll
    cname_path = ROOT_DIR / "CNAME"
    if cname_path.exists():
        shutil.copy2(cname_path, output_dir / "CNAME")
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")

    # Index & pagination
    per_page = max(1, int(site.get("posts_per_page", 10)))
    total_pages = max(1, math.ceil(len(posts) / per_page))
    for page_num in range(1, total_pages + 1):
        start = (page_num - 1) * per_page
        chunk = posts[start : start + per_page]
        page_html = render_index_page(site, chunk, page_num, total_pages)
        if page_num == 1:
            write_text(output_dir / "index.html", page_html)
        else:
            write_text(output_dir / "page" / str(page_num) / "index.html", page_html)

    # Individual post pages (posts are sorted newest -> oldest)
    for idx, post in enumerate(posts):
        newer = posts[idx - 1] if idx > 0 else None
        older = posts[idx + 1] if idx + 1 < len(posts) else None
        post_html = render_post_page(site, post, newer, older)
        write_text(output_dir / post.slug / "index.html", post_html)

    # Archive, 404, RSS
    write_text(output_dir / "archive" / "index.html", render_archive_page(site, posts))
    write_text(output_dir / "404.html", render_404_page(site))
    write_text(output_dir / "feed.xml", render_rss_feed(site, posts))

    return posts


def serve_dir(directory: Path, port: int) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Serving {directory} at http://127.0.0.1:{port}/ (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped server.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the static blog into _site/.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR, help="Output directory (default: _site)")
    parser.add_argument("--include-drafts", action="store_true", help="Include posts marked draft: true")
    parser.add_argument("--serve", action="store_true", help="Serve the built site locally after building")
    parser.add_argument("--port", type=int, default=8000, help="Local preview port (default: 8000)")
    args = parser.parse_args()

    posts = build_site(args.output.resolve(), include_drafts=args.include_drafts)
    print(f"Built {len(posts)} post(s) into {args.output.resolve()}")

    if args.serve:
        serve_dir(args.output.resolve(), args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
