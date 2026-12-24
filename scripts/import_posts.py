#!/usr/bin/env python3
"""Import Markdown posts (or Write.as exports) into posts/ and copy local images.

Examples:
    python3 scripts/import_posts.py /path/to/my-markdown-folder --dry-run
    python3 scripts/import_posts.py /path/to/writeas-export.zip
    python3 scripts/import_posts.py /path/to/writeas-export.json --push
    python3 scripts/import_posts.py --new "My Next Post"
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
DEFAULT_POSTS_DIR = ROOT_DIR / "posts"
DEFAULT_ASSETS_IMAGES_DIR = ROOT_DIR / "assets" / "images"
RESERVED_SLUGS = {"archive", "assets", "feed", "404", "index", "page"}
SKIP_FILENAMES = {"readme.md", "readme.markdown", "readme.txt", "contributing.md", "license.md"}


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


def yaml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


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
    s_iso = s[:-1] + "+00:00" if s.endswith("Z") else s
    try:
        dt = datetime.fromisoformat(s_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def unescape_markdown(text: str) -> str:
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!>~])", r"\1", text)


def extract_title_and_body(meta: Dict[str, Any], body: str, fallback_stem: str) -> Tuple[str, str]:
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
            return fm_title, "\n".join(lines[first_idx + 1 :]).lstrip("\n")
        return fm_title, body

    if heading_title and first_idx is not None:
        return heading_title, "\n".join(lines[first_idx + 1 :]).lstrip("\n")

    return humanize_filename(fallback_stem), body


def is_remote_or_root_url(url: str) -> bool:
    u = url.strip().lower()
    return u.startswith(("http://", "https://", "data:", "mailto:", "//", "/assets/", "#"))


def _matches_download_domain(url: str, domains: Set[str]) -> bool:
    if not domains:
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def copy_and_rewrite_images(
    body: str,
    source_dir: Path,
    slug: str,
    images_root: Path,
    dry_run: bool,
    download_domains: Optional[Set[str]] = None,
) -> Tuple[str, List[Tuple[str, Path]]]:
    copied: List[Tuple[str, Path]] = []
    seen_targets: Dict[str, str] = {}
    dl_domains = {d.lower().strip() for d in (download_domains or set()) if d.strip()}

    def unique_dest(filename: str, existing_source: Optional[Path] = None) -> Path:
        dest_dir = images_root / slug
        dest_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", filename)
        dest_path = dest_dir / dest_name
        counter = 2
        while dest_path.exists():
            if existing_source is not None and dest_path.resolve() == existing_source:
                break
            if existing_source is None:
                break
            stem = Path(dest_name).stem
            suffix = Path(dest_name).suffix
            dest_path = dest_dir / f"{stem}-{counter}{suffix}"
            counter += 1
        return dest_path

    def relocate(raw_url: str) -> str:
        clean_url = raw_url.strip()
        if not clean_url:
            return raw_url

        if _matches_download_domain(clean_url, dl_domains):
            if clean_url in seen_targets:
                return seen_targets[clean_url]
            parsed = urlparse(clean_url)
            filename = Path(unquote(parsed.path)).name or "image"
            dest_path = unique_dest(filename)
            new_url = f"/assets/images/{slug}/{dest_path.name}"
            seen_targets[clean_url] = new_url
            copied.append((clean_url, dest_path))
            if not dry_run:
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                req = Request(clean_url, headers={"User-Agent": "SchykleBlogImporter/1.0"})
                with urlopen(req, timeout=30) as resp:
                    data = resp.read()
                dest_path.write_bytes(data)
            return new_url

        if is_remote_or_root_url(clean_url):
            return raw_url
        path_part = unquote(clean_url.split("#", 1)[0].split("?", 1)[0])
        if path_part.startswith("/"):
            return raw_url
        src_img = (source_dir / path_part).resolve()
        if not src_img.is_file():
            return raw_url
        cache_key = str(src_img)
        if cache_key in seen_targets:
            return seen_targets[cache_key]

        dest_path = unique_dest(src_img.name, existing_source=src_img)
        new_url = f"/assets/images/{slug}/{dest_path.name}"
        seen_targets[cache_key] = new_url
        copied.append((str(src_img), dest_path))
        if not dry_run:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_img, dest_path)
        return new_url

    # Markdown images: ![alt](path) or ![alt](path "title")
    def md_img_sub(m: re.Match[str]) -> str:
        alt, target, tail = m.group(1), m.group(2), m.group(3) or ""
        return f"![{alt}]({relocate(target)}{tail})"

    body = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(\s+\"[^\"]*\")?\)", md_img_sub, body)

    # HTML images: <img ... src="path" ...>
    def html_img_sub(m: re.Match[str]) -> str:
        prefix, quote_ch, target, suffix = m.group(1), m.group(2), m.group(3), m.group(4)
        return f"{prefix}{quote_ch}{relocate(target)}{quote_ch}{suffix}"

    body = re.sub(
        r'(<img\b[^>]*?\bsrc=)(["\'])([^"\']+)\2([^>]*>)',
        html_img_sub,
        body,
        flags=re.IGNORECASE,
    )
    return body, copied


def format_post_markdown(
    title: str,
    date_dt: datetime,
    slug: str,
    body: str,
    extra_meta: Optional[Dict[str, Any]] = None,
) -> str:
    fm_lines = [
        "---",
        f"title: {yaml_quote(title)}",
        f'date: "{date_dt.strftime("%Y-%m-%d")}"',
        f"slug: {slug}",
    ]
    if extra_meta:
        for key in ("summary", "description", "tags", "draft"):
            if key not in extra_meta or extra_meta[key] in (None, "", []):
                continue
            val = extra_meta[key]
            if isinstance(val, list):
                joined = ", ".join(yaml_quote(str(x)) for x in val)
                fm_lines.append(f"{key}: [{joined}]")
            elif isinstance(val, bool) or str(val).lower() in ("true", "false"):
                fm_lines.append(f"{key}: {str(val).lower()}")
            else:
                fm_lines.append(f"{key}: {yaml_quote(str(val))}")
    fm_lines.append("---")
    clean_body = body.strip("\n")
    return "\n".join(fm_lines) + "\n\n" + (clean_body + "\n" if clean_body else "")


def existing_slugs_in_dir(dest_dir: Path) -> Dict[str, Path]:
    found: Dict[str, Path] = {}
    if not dest_dir.exists():
        return found
    for p in dest_dir.glob("*.md"):
        raw = p.read_text(encoding="utf-8", errors="replace")
        meta, _ = parse_frontmatter(raw)
        if meta.get("slug"):
            slug = slugify(str(meta["slug"]))
        else:
            stem = re.sub(r"^\d{4}-\d{2}-\d{2}[-_ ]*", "", p.stem)
            slug = slugify(stem or p.stem)
        found[slug] = p
    return found


def extract_writeas_records(data: Any) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    if isinstance(data, dict):
        collections = data.get("collections")
        if isinstance(collections, list):
            for col in collections:
                if isinstance(col, dict) and isinstance(col.get("posts"), list):
                    records.extend(p for p in col["posts"] if isinstance(p, dict))
        if isinstance(data.get("posts"), list):
            records.extend(p for p in data["posts"] if isinstance(p, dict))
        if not records and ("body" in data or "title" in data):
            records.append(data)
    elif isinstance(data, list):
        records.extend(p for p in data if isinstance(p, dict))
    return records


def import_one_record(
    *,
    title: str,
    date_dt: datetime,
    slug: str,
    body: str,
    source_dir: Path,
    extra_meta: Optional[Dict[str, Any]],
    dest_dir: Path,
    images_root: Path,
    existing: Dict[str, Path],
    overwrite: bool,
    dry_run: bool,
    label: str,
    download_domains: Optional[Set[str]] = None,
) -> Tuple[str, Optional[Path], int]:
    if slug in RESERVED_SLUGS:
        slug = f"{slug}-post"

    if slug in existing and not overwrite:
        print(f"SKIP (exists): {label} -> {existing[slug].name} (use --overwrite to replace)")
        return "skipped", None, 0

    out_path = existing[slug] if (slug in existing and overwrite) else dest_dir / f"{date_dt.strftime('%Y-%m-%d')}-{slug}.md"
    new_body, copied_imgs = copy_and_rewrite_images(
        body, source_dir, slug, images_root, dry_run=dry_run, download_domains=download_domains
    )
    content = format_post_markdown(title, date_dt, slug, new_body, extra_meta)

    prefix = "DRY-RUN" if dry_run else ("OVERWRITE" if slug in existing else "IMPORT")
    img_note = f" (+{len(copied_imgs)} image(s))" if copied_imgs else ""
    print(f"{prefix}: {label} -> {out_path.name} ({title}){img_note}")

    if not dry_run:
        dest_dir.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        existing[slug] = out_path

    return "imported", out_path, len(copied_imgs)


def process_markdown_file(
    path: Path,
    *,
    dest_dir: Path,
    images_root: Path,
    existing: Dict[str, Path],
    overwrite: bool,
    dry_run: bool,
    download_domains: Optional[Set[str]] = None,
) -> Tuple[str, Optional[Path], int]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    title, clean_body = extract_title_and_body(meta, body, path.stem)

    date_dt: Optional[datetime] = None
    if meta.get("date"):
        date_dt = parse_date_string(str(meta["date"]))
    if date_dt is None:
        m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[-_ ]|$)", path.stem)
        if m:
            date_dt = parse_date_string(m.group(1))
    if date_dt is None:
        date_dt = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)

    if meta.get("slug"):
        slug = slugify(str(meta["slug"]))
    else:
        stem = re.sub(r"^\d{4}-\d{2}-\d{2}[-_ ]*", "", path.stem)
        slug = slugify(stem or title)

    extra = {k: v for k, v in meta.items() if k not in ("title", "date", "slug")}
    return import_one_record(
        title=title,
        date_dt=date_dt,
        slug=slug,
        body=clean_body,
        source_dir=path.parent,
        extra_meta=extra,
        dest_dir=dest_dir,
        images_root=images_root,
        existing=existing,
        overwrite=overwrite,
        dry_run=dry_run,
        label=str(path.name),
        download_domains=download_domains,
    )


def process_json_file(
    path: Path,
    *,
    dest_dir: Path,
    images_root: Path,
    existing: Dict[str, Path],
    overwrite: bool,
    dry_run: bool,
    download_domains: Optional[Set[str]] = None,
) -> Tuple[int, int, int]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    records = extract_writeas_records(raw)
    imported = skipped = images = 0
    for idx, rec in enumerate(records, start=1):
        raw_body = str(rec.get("body") or rec.get("content") or "")
        meta, parsed_body = parse_frontmatter(raw_body)
        raw_title = str(rec.get("title") or meta.get("title") or "").strip()
        if raw_title:
            meta["title"] = raw_title
        title, clean_body = extract_title_and_body(meta, parsed_body, f"post-{idx}")
        date_val = str(rec.get("created") or rec.get("date") or meta.get("date") or "")
        date_dt = parse_date_string(date_val) or datetime.now(timezone.utc)
        slug = slugify(str(rec.get("slug") or meta.get("slug") or title))
        extra = {}
        if rec.get("tags"):
            extra["tags"] = rec["tags"]
        status, _, img_count = import_one_record(
            title=title,
            date_dt=date_dt,
            slug=slug,
            body=clean_body,
            source_dir=path.parent,
            extra_meta=extra,
            dest_dir=dest_dir,
            images_root=images_root,
            existing=existing,
            overwrite=overwrite,
            dry_run=dry_run,
            label=f"{path.name}#{slug}",
            download_domains=download_domains,
        )
        if status == "imported":
            imported += 1
            images += img_count
        else:
            skipped += 1
    return imported, skipped, images


def process_source_path(
    source: Path,
    *,
    dest_dir: Path,
    images_root: Path,
    overwrite: bool,
    dry_run: bool,
    download_domains: Optional[Set[str]] = None,
) -> Tuple[int, int, int]:
    existing = existing_slugs_in_dir(dest_dir)
    imported = skipped = images = 0

    def handle_dir(folder: Path) -> None:
        nonlocal imported, skipped, images
        files = sorted(
            p
            for p in folder.rglob("*")
            if p.is_file()
            and not any(part.startswith(".") or part == "__MACOSX" for part in p.relative_to(folder).parts)
        )
        md_files = [
            p
            for p in files
            if p.suffix.lower() in {".md", ".markdown", ".txt"} and p.name.lower() not in SKIP_FILENAMES
        ]
        json_files = [p for p in files if p.suffix.lower() == ".json"]

        for p in md_files:
            status, _, img_count = process_markdown_file(
                p,
                dest_dir=dest_dir,
                images_root=images_root,
                existing=existing,
                overwrite=overwrite,
                dry_run=dry_run,
                download_domains=download_domains,
            )
            if status == "imported":
                imported += 1
                images += img_count
            else:
                skipped += 1

        for p in json_files:
            imp, skp, img_count = process_json_file(
                p,
                dest_dir=dest_dir,
                images_root=images_root,
                existing=existing,
                overwrite=overwrite,
                dry_run=dry_run,
                download_domains=download_domains,
            )
            imported += imp
            skipped += skp
            images += img_count

    if source.is_dir():
        handle_dir(source)
    elif source.suffix.lower() == ".zip":
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with zipfile.ZipFile(source, "r") as zf:
                zf.extractall(tmp_path)
            handle_dir(tmp_path)
    elif source.suffix.lower() == ".json":
        imported, skipped, images = process_json_file(
            source,
            dest_dir=dest_dir,
            images_root=images_root,
            existing=existing,
            overwrite=overwrite,
            dry_run=dry_run,
            download_domains=download_domains,
        )
    elif source.suffix.lower() in {".md", ".markdown", ".txt"}:
        status, _, img_count = process_markdown_file(
            source,
            dest_dir=dest_dir,
            images_root=images_root,
            existing=existing,
            overwrite=overwrite,
            dry_run=dry_run,
            download_domains=download_domains,
        )
        imported = 1 if status == "imported" else 0
        skipped = 1 if status == "skipped" else 0
        images = img_count
    else:
        raise ValueError(f"Unsupported source type: {source}")

    return imported, skipped, images


def create_new_post(title: str, dest_dir: Path) -> Path:
    now = datetime.now(timezone.utc)
    slug = slugify(title)
    if slug in RESERVED_SLUGS:
        slug = f"{slug}-post"
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_path = dest_dir / f"{now.strftime('%Y-%m-%d')}-{slug}.md"
    if out_path.exists():
        raise FileExistsError(f"Post already exists: {out_path}")
    content = format_post_markdown(title, now, slug, "Write your post here.\n")
    out_path.write_text(content, encoding="utf-8")
    return out_path


def git_commit_and_push(message: str) -> int:
    for cmd in (["git", "add", "posts", "assets"], ["git", "commit", "-m", message], ["git", "push"]):
        res = subprocess.run(cmd, cwd=str(ROOT_DIR), check=False)
        if res.returncode != 0:
            print(f"Command failed: {' '.join(cmd)}", file=sys.stderr)
            return res.returncode
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Import Markdown posts or Write.as exports into posts/.")
    parser.add_argument("source", nargs="?", type=Path, help="Folder, .md/.txt file, .json export, or .zip archive")
    parser.add_argument("--new", dest="new_title", help="Create a new draft/starter post with the given title")
    parser.add_argument("--dest", type=Path, default=DEFAULT_POSTS_DIR, help="Destination posts directory (default: posts/)")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing files")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing posts with the same slug")
    parser.add_argument(
        "--download-media-domains",
        default="",
        help="Comma-separated remote image domains to download into assets/images/ (e.g. i.snap.as,snap.as)",
    )
    parser.add_argument("--push", action="store_true", help="Commit and push imported posts/assets to GitHub")
    args = parser.parse_args()

    if args.new_title:
        path = create_new_post(args.new_title, args.dest.resolve())
        print(f"Created {path}")
        return 0

    if not args.source:
        parser.print_help()
        return 1

    source = args.source.expanduser().resolve()
    if not source.exists():
        print(f"Error: source not found: {source}", file=sys.stderr)
        return 1

    dest_dir = args.dest.resolve()
    # Keep images alongside the repo's assets/ when writing to default posts/, or next to custom --dest
    if dest_dir == DEFAULT_POSTS_DIR.resolve():
        images_root = DEFAULT_ASSETS_IMAGES_DIR
    else:
        images_root = dest_dir.parent / "assets" / "images"

    download_domains = {d.strip().lower() for d in args.download_media_domains.split(",") if d.strip()}
    imported, skipped, images = process_source_path(
        source,
        dest_dir=dest_dir,
        images_root=images_root,
        overwrite=args.overwrite,
        dry_run=args.dry_run,
        download_domains=download_domains,
    )

    verb = "Would import" if args.dry_run else "Imported"
    print(f"\n{verb} {imported} post(s), skipped {skipped}, copied {images} image(s).")

    if args.push and not args.dry_run and imported > 0:
        return git_commit_and_push(f"Import {imported} blog post(s)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
