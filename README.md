# RSS Watcher

A Python bot that watches a WordPress RSS feed and notifies Discord (via webhook) when new posts match your keywords. Uses only the Python standard library — no extra packages needed.

## How it works

- Every `CHECK_INTERVAL_SECONDS`, the bot fetches the feed and finds new posts (not already in `seen.json`).
- A new post whose title or tags (categories) contain a keyword is sent to Discord as an embed (with cover image/description if the article page has JSON-LD).
- Seen post IDs are stored in `seen.json` next to the script, so restarting never re-notifies old posts.

## Configuration

Copy `.env.example` to `.env` and fill in:

| Variable | Required | Meaning |
|----------|----------|---------|
| `FEED_URL` | Yes | WordPress feed URL, e.g. `https://example.com/feed` |
| `DISCORD_WEBHOOK_URL` | Yes | Webhook of the Discord channel to post into |
| `KEYWORDS` | Yes | Comma-separated keywords, case-insensitive |
| `CHECK_INTERVAL_SECONDS` | No | Seconds between checks, default 300 (minimum 10) |

## Run locally

```bash
python3 bot.py
```

## Deploy systemd service

The unit file is included in the repo: `rss-watcher.service`. By default the bot lives in `/opt/rss-watcher` and runs as the `rss-watcher` user.

```bash
# 1. Create a dedicated system user (no login shell)
sudo useradd --system --home /opt/rss-watcher --shell /usr/sbin/nologin rss-watcher

# 2. Copy code + config
sudo mkdir -p /opt/rss-watcher
sudo cp bot.py .env /opt/rss-watcher/
sudo chown -R rss-watcher:rss-watcher /opt/rss-watcher

# 3. Install the service
sudo cp rss-watcher.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now rss-watcher.service
```

Verify:

```bash
systemctl status rss-watcher          # service status
journalctl -u rss-watcher -f          # follow logs (the bot prints to stdout)
```

After changing `.env` or `bot.py`, restart:

```bash
sudo systemctl restart rss-watcher
```

> To use a different directory or user, adjust `WorkingDirectory`, `ExecStart`, `ReadWritePaths` and `User` in `rss-watcher.service`, then run `systemctl daemon-reload` again.

## Notes

- Delete `seen.json` (and restart) if you want the bot to treat every post in the feed as new.
- Transient network errors are caught and retried on the next check; if the process dies, systemd restarts it after 10s (`Restart=on-failure`).
