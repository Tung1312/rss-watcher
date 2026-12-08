#!/usr/bin/env python3
"""Watch a WordPress RSS feed and notify Discord webhook about new posts matching keywords.

Configuration lives in the .env file next to this script. Run: python3 bot.py
"""
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).parent

# Load .env without overriding existing environment variables
env_file = BASE_DIR / '.env'
if env_file.exists():
    for line in env_file.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, _, value = line.partition('=')
            os.environ.setdefault(key.strip(), value.strip())

FEED_URL = os.environ.get('FEED_URL', '')
WEBHOOK_URL = os.environ.get('DISCORD_WEBHOOK_URL', '')
KEYWORDS = [k.strip().lower() for k in os.environ.get('KEYWORDS', '').split(',') if k.strip()]
INTERVAL = max(10, int(os.environ.get('CHECK_INTERVAL_SECONDS') or 300))
UA = {'user-agent': 'Mozilla/5.0 (rss-bot)'}

if not FEED_URL or not WEBHOOK_URL or not KEYWORDS:
    sys.exit('Missing config in .env: FEED_URL, DISCORD_WEBHOOK_URL and KEYWORDS are required')

SEEN_FILE = BASE_DIR / 'seen.json'
seen = set(json.loads(SEEN_FILE.read_text(encoding='utf-8'))) if SEEN_FILE.exists() else set()

ITEM_RE = re.compile(r'<item>(.*?)</item>', re.S)
CATEGORY_RE = re.compile(r'<category(?:\s[^>]*)?>(.*?)</category>', re.S)


def decode(s: str) -> str:
    s = re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', s, flags=re.S)
    s = s.replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"')
    s = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), s)
    return s.replace('&amp;', '&').strip()


def parse_items(xml: str) -> list[dict]:
    items = []
    for block in ITEM_RE.findall(xml):
        def pick(tag: str) -> str:
            m = re.search(rf'<{tag}(?:\s[^>]*)?>(.*?)</{tag}>', block, re.S)
            return decode(m.group(1)) if m else ''
        items.append({
            'id': pick('guid') or pick('link'),
            'title': pick('title'),
            'link': pick('link'),
            'description': re.sub(r'<[^>]+>', '', pick('description')).strip(),
            'categories': [decode(c) for c in CATEGORY_RE.findall(block)],
        })
    return items


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read().decode('utf-8', 'replace')


# Match keyword in post title or tags (categories)
def is_match(item: dict) -> bool:
    texts = [item['title'].lower(), *(c.lower() for c in item['categories'])]
    return any(k in t for k in KEYWORDS for t in texts)


# Best-effort: read the article page's JSON-LD for cover image and metadata (the site has no OG tags)
def fetch_preview(link: str) -> dict:
    try:
        m = re.search(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', fetch(link), re.S)
        data = json.loads(m.group(1)) if m else {}
        image = data.get('image') or {}
        if isinstance(image, list):
            image = image[0] if image else {}
        author = data.get('author') or {}
        return {
            'image': image.get('url', '') if isinstance(image, dict) else str(image),
            'description': str(data.get('description') or '').strip(),
            'author': author.get('name', '') if isinstance(author, dict) else str(author),
            'date': str(data.get('datePublished') or '')[:10],
        }
    except Exception:
        return {}  # preview is optional; the embed still goes out with feed data only


def notify(item: dict) -> None:
    preview = fetch_preview(item['link'])
    description = preview.get('description') or item['description']
    if not description:
        byline = ' · '.join(p for p in (preview.get('author'), preview.get('date')) if p)
        description = f'By {byline}' if byline else ''
    embed = {'title': item['title'][:256], 'url': item['link']}
    if description:
        embed['description'] = description[:4096]
    if preview.get('image'):
        embed['image'] = {'url': preview['image']}
    req = urllib.request.Request(
        WEBHOOK_URL,
        data=json.dumps({'embeds': [embed]}).encode(),
        headers={**UA, 'content-type': 'application/json'},
    )
    urllib.request.urlopen(req, timeout=30).close()  # raises HTTPError on non-2xx


def tick() -> None:
    fresh, batch = [], set()
    for item in parse_items(fetch(FEED_URL)):
        if item['id'] and item['id'] not in seen and item['id'] not in batch:
            fresh.append(item)
            batch.add(item['id'])
    for item in fresh:
        if is_match(item):
            notify(item)
            print(f"[+] Notified: {item['title']}", flush=True)
        seen.add(item['id'])
        SEEN_FILE.write_text(json.dumps(sorted(seen)), encoding='utf-8')


print(f'[i] Watching {FEED_URL} — keywords: {", ".join(KEYWORDS)} — every {INTERVAL}s', flush=True)
while True:
    try:
        tick()
    except Exception as e:
        print(f'[!] Error: {e}', flush=True)
    time.sleep(INTERVAL)