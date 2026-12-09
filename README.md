# 🎟️ Doomsday Ticket Hunter — Lotte Cinema Gò Vấp (Superflex)

Công cụ chạy **24/7 miễn phí trên GitHub Actions**, tự động kiểm tra lịch chiếu **Lotte Cinema Gò Vấp** mỗi 5 phút để săn vé **Avengers: Doomsday** (tối **18/12/2026**, phòng **Superflex / Superplex**) và gửi thông báo đẩy tức thì về điện thoại qua **ntfy.sh**.

## 📱 Cách nhận thông báo về điện thoại (1 phút)

1. Tải app **ntfy** miễn phí trên [iOS App Store](https://apps.apple.com/app/ntfy/id1625396347) hoặc [Google Play](https://play.google.com/store/apps/details?id=io.heckel.ntfy).
2. Mở app → nhấn **+** (Subscribe) → nhập topic:
   ```text
   doomsday-lotte-gv-qd8291
   ```
3. Bật quyền thông báo cho app `ntfy`.

> **Tùy chọn nâng cao:** Nếu bạn muốn đổi tên topic riêng tư, hoặc dùng thêm Telegram / Discord, vào **Settings → Secrets and variables → Actions** trên repo GitHub này để thêm:
> - `NTFY_TOPIC` (Variables hoặc Secrets)
> - `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` (Secrets)
> - `DISCORD_WEBHOOK_URL` (Secrets)
> - `TARGET_DATE` (mặc định `2026-12-18`), `TIME_START` (`17:00`), `TIME_END` (`23:59`)

## 🌐 Web Dashboard trực tiếp

Truy cập GitHub Pages của repo để xem trạng thái theo dõi mới nhất, test gửi thông báo và mở nhanh trang đặt vé Lotte / MoMo / Moveek.
