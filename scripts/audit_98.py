#!/usr/bin/env python3
"""Read-only static acceptance audit for EST public sitemap routes."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HOST = "jpbuildest.com"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
errors = []
warnings = []

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.canonical = []
        self.alternates = {}
        self.description = ""
        self.title_count = 0
        self.h1_count = 0
        self.ids = set()
        self.duplicates = set()
        self.assets = []
        self.anchors = []
        self.missing_alt = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html": self.lang = a.get("lang", "")
        if tag == "title": self.title_count += 1
        if tag == "h1": self.h1_count += 1
        if tag == "meta" and a.get("name") == "description":
            self.description = a.get("content", "")
        if tag == "link":
            rel = a.get("rel", "").split()
            if "canonical" in rel: self.canonical.append(a.get("href", ""))
            if "alternate" in rel and a.get("hreflang"):
                self.alternates[a["hreflang"]] = a.get("href", "")
            if "stylesheet" in rel or "icon" in rel or "preload" in rel:
                self.assets.append(a.get("href", ""))
        if tag in {"img", "script", "source", "video", "audio"}:
            if a.get("src"): self.assets.append(a["src"])
            if a.get("poster"): self.assets.append(a["poster"])
        if tag == "img" and "alt" not in a: self.missing_alt += 1
        if tag == "a" and a.get("href"): self.anchors.append(a["href"])
        if a.get("id"):
            if a["id"] in self.ids: self.duplicates.add(a["id"])
            self.ids.add(a["id"])

def local_path(url):
    u = urlsplit(url)
    if u.netloc not in ("", HOST) or u.scheme not in ("", "http", "https"):
        return None
    if not u.path.startswith("/"): return None
    return ROOT / unquote(u.path).lstrip("/")

def exists(url):
    p = local_path(url)
    if p is None: return True
    return p.is_file() or (p / "index.html").is_file()

urls = [e.text for e in ET.parse(ROOT / "sitemap.xml").findall(".//s:loc", NS)]
if len(urls) != len(set(urls)): errors.append("Duplicate sitemap URLs")
if not urls: errors.append("Empty sitemap")
pages = {}
for url in urls:
    p = local_path(url)
    if p is None:
        errors.append(f"{url}: not a local canonical URL")
        continue
    if p.is_dir(): p = p / "index.html"
    if not p.is_file():
        errors.append(f"{url}: missing HTML")
        continue
    page = Page()
    page.feed(p.read_text(encoding="utf-8"))
    pages[url] = page
    if not page.lang: errors.append(f"{url}: missing document language")
    if page.canonical != [url]: errors.append(f"{url}: canonical mismatch {page.canonical}")
    if not page.description.strip(): errors.append(f"{url}: missing description")
    if page.title_count != 1: errors.append(f"{url}: expected one title")
    if page.h1_count != 1: warnings.append(f"{url}: {page.h1_count} H1 elements")
    if page.missing_alt: errors.append(f"{url}: {page.missing_alt} images missing alt attributes")
    if page.duplicates: errors.append(f"{url}: duplicate IDs {sorted(page.duplicates)}")
    for href in set(page.assets + page.anchors):
        if not exists(href): errors.append(f"{url}: missing local target {href}")
    if not page.alternates: errors.append(f"{url}: missing hreflang")
for url, page in pages.items():
    for lang, target in page.alternates.items():
        if target not in pages:
            errors.append(f"{url}: hreflang {lang} target not in sitemap: {target}")
        elif url not in pages[target].alternates.values():
            errors.append(f"{url}: hreflang {lang} is not reciprocal")
for msg in warnings: print("WARN", msg)
for msg in errors: print("FAIL", msg)
print(json.dumps({"sitemap_urls": len(urls), "pages_checked": len(pages),
                  "errors": len(errors), "warnings": len(warnings)}, ensure_ascii=False))
raise SystemExit(1 if errors else 0)
