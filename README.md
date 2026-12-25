# Schykle's Blog

A minimalist Markdown blog hosted on GitHub Pages at **https://blog.schykle.com**, set in [Inter](https://rsms.me/inter/) with automatic light/dark mode and an RSS feed at `/feed.xml`.

## Publishing a Post (Web Drag-and-Drop)

1. Open the uploader: [Upload files to `posts/`](https://github.com/Schykle/blog/upload/main/posts)
   (or [create a new file in `posts/`](https://github.com/Schykle/blog/new/main/posts)).
2. Drop in any `.md` file and click **Commit changes**.
3. GitHub Actions rebuilds and deploys the site automatically within ~30 seconds.

Frontmatter is optional! If a file doesn't have YAML frontmatter, the builder infers:
- **Title** from the first `# Heading` (or filename)
- **Date** from a `YYYY-MM-DD-` filename prefix, git commit date, or file modified time
- **URL slug** from the filename (`/<slug>/`)

## Importing Existing Posts in Bulk

Use `scripts/import_posts.py` (uses built-in Python 3, no extra packages needed) to import a folder of `.md` / `.markdown` / `.txt` files, a single file, or a Write.as `.zip` / `.json` export:

```bash
# Preview what will be imported (writes nothing)
python3 scripts/import_posts.py /path/to/your/posts --dry-run

# Import posts and copy any referenced local images into assets/images/
python3 scripts/import_posts.py /path/to/your/posts

# Import, commit, and push straight to GitHub
python3 scripts/import_posts.py /path/to/your/posts --push
```

Existing posts with the same slug are skipped unless you pass `--overwrite`.

## Creating a New Post Locally

```bash
python3 scripts/import_posts.py --new "My Post Title"
```

This creates `posts/YYYY-MM-DD-my-post-title.md` with pre-filled frontmatter.

## Local Preview

```bash
python3 scripts/build.py --serve
```

Open `http://127.0.0.1:8000/`. Pass `--include-drafts` to preview posts marked `draft: true`.

## Frontmatter Reference

```yaml
---
title: "Post Title"
date: "2026-12-24"
slug: custom-url-slug   # optional
summary: "Short teaser" # optional (used for meta description)
image: "/assets/images/cover.png" # optional (overrides first post image / site default thumbnail)
image_alt: "Cover description"    # optional (alt text for social preview image)
tags: [linux, notes]    # optional
draft: false            # optional
---
```

## DNS Setup for `blog.schykle.com`

At your DNS provider for `schykle.com`, add:

| Type | Name / Host | Target / Value |
| --- | --- | --- |
| `CNAME` | `blog` | `schykle.github.io` |

Once DNS propagates, open **Settings → Pages** in `Schykle/blog` and enable **Enforce HTTPS**.

## Customization

- **Site title, subtitle, URL, homepage link (`homepage_url` / `homepage_label`), posts per page, default social preview (`og_image` / `og_image_alt`):** edit `site.json`.
- **Default social preview image:** replace `assets/images/og-default.png` (recommended `1200×630`). Individual posts automatically use their first image, or the site default if they have none.
- **Colors, spacing, typography:** edit `assets/style.css`.
