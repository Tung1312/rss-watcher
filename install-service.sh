#!/usr/bin/env bash
# Cài (hoặc cập nhật) rss-watcher thành systemd service trên Arch Linux.
# Cách dùng: sudo ./install-service.sh   (chạy từ thư mục repo, cần có sẵn .env)
set -euo pipefail

APP_DIR=/opt/rss-watcher
APP_USER=rss-watcher
SRC_DIR=$(cd "$(dirname "$0")" && pwd)

[ "$(id -u)" -eq 0 ] || { echo "Cần chạy bằng root: sudo ./install-service.sh"; exit 1; }
[ -f "$SRC_DIR/.env" ] || { echo "Thiếu .env — hãy sao chép .env.example thành .env và điền cấu hình trước."; exit 1; }

# Tạo user chuyên biệt (bỏ qua nếu đã tồn tại)
id "$APP_USER" &>/dev/null || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin "$APP_USER"

mkdir -p "$APP_DIR"
chown "$APP_USER:$APP_USER" "$APP_DIR"
install -m644 "$SRC_DIR/bot.py" "$APP_DIR/bot.py"
install -m600 -o "$APP_USER" -g "$APP_USER" "$SRC_DIR/.env" "$APP_DIR/.env"
install -m644 "$SRC_DIR/rss-watcher.service" /etc/systemd/system/rss-watcher.service
# Giữ lại seen.json cũ (nếu có) để không gửi lại bài cũ
[ -f "$APP_DIR/seen.json" ] && chown "$APP_USER:$APP_USER" "$APP_DIR/seen.json"

systemctl daemon-reload
systemctl enable rss-watcher.service
systemctl restart rss-watcher.service

echo "OK — service đang chạy. Xem log: journalctl -u rss-watcher -f"
