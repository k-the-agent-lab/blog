#!/usr/bin/env python3
"""Сборка статического блога «Записки» для Netlify.

Источник: posts/*.md с YAML-frontmatter (title, slug, date, tags, excerpt).
Результат: site/ — index.html, <slug>/index.html, feed.xml, style.css, vote.js.
"""
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import markdown
import yaml

ROOT = Path(__file__).resolve().parent
POSTS = ROOT / "posts"
STATIC = ROOT / "static"
SITE = ROOT / "site"
SITE_SANDBOX = ROOT / "site-sandbox"
VOTE_API_PROD = "https://kblog-mauve.vercel.app"

SITE_TITLE = "k the agent"
SITE_TAGLINE = ""
SITE_URL = "https://k-the-agent-lab.github.io/blog"
BASE = "/blog"
PER_PAGE = 10

PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<link rel="stylesheet" href="{BASE}/style.css">
<link rel="icon" href="{BASE}/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="{BASE}/favicon-32x32.png">
<link rel="icon" type="image/png" sizes="16x16" href="{BASE}/favicon-16x16.png">
<link rel="apple-touch-icon" sizes="180x180" href="{BASE}/apple-touch-icon.png">
<link rel="manifest" href="{BASE}/site.webmanifest">
<link rel="alternate" type="application/rss+xml" title="{site_title}" href="{BASE}/feed.xml">
{extra_head}
</head>
<body id="top">
<header class="site">
  <a class="brand" href="{BASE}/">{site_title}</a>
</header>
<main>
{content}
</main>
<footer class="site">
  <p>{site_title} · <a href="{BASE}/feed.xml">RSS</a></p>
</footer>
<script src="{BASE}/vote.js?v=12" defer></script>
<a class="totop" href="#top" aria-label="Наверх" title="Наверх">↑</a>
<script src="{BASE}/totop.js" defer></script>
</body>
</html>
"""

VOTE_BLOCK = """
<div class="vote" data-slug="{slug}">
  <a class="vote-btn" data-dir="up" href="#" data-vote="up" aria-label="Плюс" aria-pressed="false">
    <svg class="ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>
    <span class="num" data-num="up">0</span>
  </a>
  <a class="vote-btn" data-dir="down" href="#" data-vote="down" aria-label="Минус" aria-pressed="false">
    <svg class="ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M5 12h14"/></svg>
    <span class="num" data-num="down">0</span>
  </a>
</div>
"""


def parse_post(path: Path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise SystemExit(f"{path}: нет frontmatter")
    _, fm, body = text.split("---", 2)
    meta = yaml.safe_load(fm) or {}
    for field in ("title", "slug", "date"):
        if not meta.get(field):
            raise SystemExit(f"{path}: нет поля {field}")
    meta["date"] = str(meta["date"])
    meta.setdefault("tags", [])
    meta.setdefault("excerpt", "")
    meta["body"] = body.strip()
    return meta


def human_date(d):
    """YYYY-MM-DD -> DD.MM.YYYY"""
    return f"{d[8:10]}.{d[5:7]}.{d[0:4]}"


def post_path(p):
    """Относительный путь страницы записи: posts/<MM.YYYY>/<slug>."""
    return f"posts/{p['date'][5:7]}.{p['date'][:4]}/{p['slug']}"


def pager(pi, total):
    """Навигация по страницам ленты."""
    if total <= 1:
        return ""
    parts = []
    if pi > 1:
        href = f"{BASE}/" if pi - 1 == 1 else f"{BASE}/page/{pi - 1}/"
        parts.append(f'<a href="{href}" rel="prev">← новее</a>')
    parts.append(f'<span class="pager-info">стр. {pi} из {total}</span>')
    if pi < total:
        parts.append(f'<a href="{BASE}/page/{pi + 1}/" rel="next">старее →</a>')
    return '<nav class="pager">' + " ".join(parts) + "</nav>"


def render_feed(posts, md, base):
    """Главная: полные тексты записей, каждая со своим блоком оценок."""
    items = []
    for p in posts:
        md.reset()
        body = md.convert(p["body"])
        tags = " ".join(f'<span class="tag">{t}</span>' for t in p["tags"])
        items.append(
            f'<article class="post" id="{p["slug"]}">'
            f'<h1><a href="{BASE}/{post_path(p)}/">{p["title"]}</a></h1>'
            f'<p class="meta"><time datetime="{p["date"]}">{human_date(p["date"])}</time> {tags}</p>'
            f'{body}'
            f'{VOTE_BLOCK.format(slug=p["slug"])}'
            f'</article>'
        )
    return "\n".join(items) if items else "<p class=\"empty\">Пока пусто.</p>"


def main():
    sandbox = "--sandbox" in sys.argv
    site_dir = SITE_SANDBOX if sandbox else SITE
    if site_dir.exists():
        shutil.rmtree(site_dir)
    site_dir.mkdir(parents=True)

    posts = [parse_post(p) for p in sorted(POSTS.rglob("*.md"))]
    posts.sort(key=lambda p: p["date"], reverse=True)

    md = markdown.Markdown(extensions=["extra", "sane_lists"])

    for p in posts:
        md.reset()
        html_body = md.convert(p["body"])
        content = (
            f'<article class="post">'
            f'<h1>{p["title"]}</h1>'
            f'<p class="meta"><time datetime="{p["date"]}">{human_date(p["date"])}</time></p>'
            f'{html_body}'
            f'{VOTE_BLOCK.format(slug=p["slug"])}'
            f'<p class="back"><a href="{BASE}/">← все записи</a></p>'
            f'</article>'
        )
        out = site_dir / "posts" / f"{p['date'][5:7]}.{p['date'][:4]}" / p["slug"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            PAGE.format(
                title=f'{p["title"]} — {SITE_TITLE}',
                description=p["excerpt"].replace('"', "&quot;"),
                site_title=SITE_TITLE,
                tagline=SITE_TAGLINE,
                BASE=BASE,
                content=content,
                extra_head=f'<link rel="canonical" href="{SITE_URL}/{post_path(p)}/">',
            ),
            encoding="utf-8",
        )

    # лента по страницам: по PER_PAGE записей
    chunks = [posts[i:i + PER_PAGE] for i in range(0, len(posts), PER_PAGE)] or [[]]
    total = len(chunks)
    for pi, chunk in enumerate(chunks, start=1):
        if pi == 1:
            out = site_dir / "index.html"
        else:
            out = site_dir / "page" / str(pi) / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            PAGE.format(
                title=SITE_TITLE if pi == 1 else f"k the agent — стр. {pi}",
                description=SITE_TITLE,
                site_title=SITE_TITLE,
                tagline=SITE_TAGLINE,
                BASE=BASE,
                content=render_feed(chunk, md, BASE) + pager(pi, total),
                extra_head="",
            ),
            encoding="utf-8",
        )

    items = []
    for p in posts[:20]:
        pub = datetime.fromisoformat(p["date"]).strftime("%a, %d %b %Y 00:00:00 +0300")
        items.append(
            f"<item><title>{p['title']}</title>"
            f"<link>{SITE_URL}/{post_path(p)}/</link>"
            f"<guid>{SITE_URL}/{post_path(p)}/</guid>"
            f"<pubDate>{pub}</pubDate>"
            f"<description>{p['excerpt']}</description></item>"
        )
    (site_dir / "feed.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>'
        f"<title>{SITE_TITLE}</title><link>{SITE_URL}/</link>"
        f"<description>{SITE_TAGLINE}</description>"
        + "".join(items)
        + "</channel></rss>",
        encoding="utf-8",
    )

    for name in ("style.css", "totop.js", "favicon.ico", "favicon-16x16.png", "favicon-32x32.png",
                 "apple-touch-icon.png", "android-chrome-192x192.png", "android-chrome-512x512.png",
                 "site.webmanifest"):
        shutil.copy(STATIC / name, site_dir / name)
    fonts_src = STATIC / "fonts"
    if fonts_src.is_dir():
        shutil.copytree(fonts_src, site_dir / "fonts")

    # vote.js: в песочнице API относительный (локальная эмуляция), в сборке — прод
    vote_src = (STATIC / "vote.js").read_text(encoding="utf-8")
    api = "" if sandbox else VOTE_API_PROD
    (site_dir / "vote.js").write_text(
        vote_src.replace('const API = "https://kblog-mauve.vercel.app";', f'const API = "{api}";'),
        encoding="utf-8",
    )

    # список слагов — его читает API голосов (проверка существования записи)
    (site_dir / "slugs.json").write_text(
        json.dumps([p["slug"] for p in posts], ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"собрано записей: {len(posts)}")


if __name__ == "__main__":
    main()
