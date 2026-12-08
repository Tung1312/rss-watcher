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
MESSAGE_FORMAT = os.environ.get('MESSAGE_FORMAT', '')
UA = {'user-agent': 'Mozilla/5.0 (rss-bot)'}

if not FEED_URL or not WEBHOOK_URL or not KEYWORDS:
    sys.exit('Missing config in .env: FEED_URL, DISCORD_WEBHOOK_URL and KEYWORDS are required')

SEEN_FILE = BASE_DIR / 'seen.json'
first_run = not SEEN_FILE.exists()
seen = set() if first_run else set(json.loads(SEEN_FILE.read_text(encoding='utf-8')))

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


def notify(item: dict) -> None:
    # Embed: clickable title, MESSAGE_FORMAT as description (masked links work there)
    description = (MESSAGE_FORMAT
                   .replace('{title}', item['title'])
                   .replace('{link}', item['link'])
                   .replace('\\n', '\n'))[:4096]
    embed = {'title': item['title'][:256], 'url': item['link']}
    if description:
        embed['description'] = description
    req = urllib.request.Request(
        WEBHOOK_URL,
        data=json.dumps({'embeds': [embed]}).encode(),
        headers={**UA, 'content-type': 'application/json'},
    )
    urllib.request.urlopen(req, timeout=30).close()  # raises HTTPError on non-2xx


def tick() -> None:
    global first_run
    fresh, batch = [], set()
    for item in parse_items(fetch(FEED_URL)):
        if item['id'] and item['id'] not in seen and item['id'] not in batch:
            fresh.append(item)
            batch.add(item['id'])
    for item in fresh:
        if not first_run and is_match(item):
            notify(item)
            print(f"[+] Notified: {item['title']}", flush=True)
        seen.add(item['id'])
        SEEN_FILE.write_text(json.dumps(sorted(seen)), encoding='utf-8')
    if first_run:
        print(f'[i] First run: saved {len(seen)} existing feed items, '
              'only new posts will be notified from the next check', flush=True)
        first_run = False


print(f'[i] Watching {FEED_URL} — keywords: {", ".join(KEYWORDS)} — every {INTERVAL}s', flush=True)
while True:
    try:
        tick()
    except Exception as e:
        print(f'[!] Error: {e}', flush=True)
    time.sleep(INTERVAL)