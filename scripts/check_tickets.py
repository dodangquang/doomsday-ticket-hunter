#!/usr/bin/env python3
"""
Lotte Cinema Go Vap - Doomsday (Superflex/Superplex) Ticket Monitor
Checks Moveek showtimes for Lotte Go Vap, updates data/status.json for the
GitHub Pages dashboard, and sends instant push notifications via ntfy.sh
(plus optional Telegram/Discord) when new matching showtimes appear.
"""

from __future__ import annotations

import html as html_lib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
STATUS_FILE = DATA_DIR / "status.json"
STATE_FILE = DATA_DIR / "state.json"

MOVEEK_CINEMA_URL = os.environ.get(
    "MOVEEK_CINEMA_URL", "https://moveek.com/rap/lotte-go-vap"
)
LOTTE_DIRECT_URL = (
    "https://www.lottecinemavn.com/LCHS/Contents/Cinema/Cinema-Detail.aspx"
    "?divisionCode=1&detailDivisionCode=1&cinemaID=8027"
)
MOMO_DIRECT_URL = "https://www.momo.vn/cinema/rap/lotte-cinema/lotte-go-vap-187"

TARGET_DATE = os.environ.get("TARGET_DATE", "2026-12-18").strip()
MOVIE_KEYWORDS = [
    k.strip().lower()
    for k in os.environ.get("MOVIE_KEYWORDS", "doomsday,avengers,ngày tận thế").split(",")
    if k.strip()
]
FORMAT_KEYWORDS = [
    k.strip().lower()
    for k in os.environ.get("FORMAT_KEYWORDS", "superflex,superplex").split(",")
    if k.strip()
]
TIME_START = os.environ.get("TIME_START", "17:00").strip()
TIME_END = os.environ.get("TIME_END", "23:59").strip()

NTFY_SERVER = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
BURST_COUNT = int(os.environ.get("BURST_COUNT", "8"))
BURST_INTERVAL_SEC = int(os.environ.get("BURST_INTERVAL_SEC", "4"))
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()


def fetch_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def clean_text(raw: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", raw)
    return " ".join(html_lib.unescape(no_tags).split())


def parse_moveek_page(page_html: str) -> tuple[list[str], list[dict]]:
    dates = sorted(set(re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"', page_html)))
    movies: list[dict] = []

    details_blocks = re.findall(
        r"<details[^>]*data-movie-row=\"[^\"]+\"[^>]*>.*?</details>",
        page_html,
        re.S,
    )

    for block in details_blocks:
        title_match = re.search(
            r'<a[^>]+href="(/phim/[^"]+)"[^>]*>(.*?)</a>', block, re.S
        )
        if not title_match:
            continue
        movie_path = title_match.group(1)
        movie_title = clean_text(title_match.group(2))

        showtimes: list[dict] = []
        # Split by format containers
        format_chunks = re.split(r'(?=<div[^>]+data-format=")', block)
        for chunk in format_chunks:
            fmt_attr_m = re.match(r'<div[^>]+data-format="([^"]+)"', chunk)
            if not fmt_attr_m:
                continue
            format_code = fmt_attr_m.group(1)
            label_m = re.search(r"<p[^>]*>(.*?)</p>", chunk, re.S)
            format_label = clean_text(label_m.group(1)) if label_m else format_code

            for chip_m in re.finditer(r"<a\b([^>]+)>", chunk, re.S):
                attrs = chip_m.group(1)
                href_m = re.search(r'href="([^"]+)"', attrs)
                ref_m = re.search(r'data-reference="([^"]+)"', attrs)
                starts_m = re.search(r'data-starts-at="([^"]+)"', attrs)
                if not starts_m:
                    continue
                starts_at = starts_m.group(1)
                date_part = starts_at[:10]
                time_part = starts_at[11:16] if len(starts_at) >= 16 else ""
                href = href_m.group(1) if href_m else ""
                booking_url = (
                    f"https://moveek.com{href}"
                    if href.startswith("/")
                    else (href or MOVEEK_CINEMA_URL)
                )
                ref_id = ref_m.group(1) if ref_m else f"{movie_title}|{starts_at}|{format_code}"

                showtimes.append(
                    {
                        "reference": ref_id,
                        "date": date_part,
                        "time": time_part,
                        "starts_at": starts_at,
                        "format_code": format_code,
                        "format_label": format_label,
                        "booking_url": booking_url,
                    }
                )

        if showtimes:
            movies.append(
                {
                    "title": movie_title,
                    "movie_url": f"https://moveek.com{movie_path}",
                    "showtimes": showtimes,
                }
            )

    return dates, movies


def matches_keywords(text: str, keywords: list[str]) -> bool:
    low = text.lower()
    return any(k in low for k in keywords)


def in_time_window(hhmm: str, start: str, end: str) -> bool:
    if not re.match(r"^\d{2}:\d{2}$", hhmm):
        return False
    return start <= hhmm <= end


def send_ntfy(title: str, message: str, click_url: str, priority: str = "urgent") -> bool:
    if not NTFY_TOPIC:
        return False
    url = f"{NTFY_SERVER}/{urllib.parse.quote(NTFY_TOPIC)}"
    actions = (
        f"view, Mở Lotte Gò Vấp, {LOTTE_DIRECT_URL}, clear=true; "
        f"view, Mở MoMo, {MOMO_DIRECT_URL}; "
        f"view, Mở Moveek, {click_url}"
    )
    req = urllib.request.Request(
        url,
        data=message.encode("utf-8"),
        method="POST",
        headers={
            "Title": title.encode("utf-8"),
            "Priority": priority,
            "Tags": "ticket,rotating_light,clapper",
            "Click": click_url,
            "Actions": actions,
            "Content-Type": "text/plain; charset=utf-8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            print(f"[ntfy] Sent notification -> HTTP {resp.status}")
            return 200 <= resp.status < 300
    except urllib.error.URLError as exc:
        print(f"[ntfy] Failed: {exc}", file=sys.stderr)
        return False


def send_telegram(message: str) -> bool:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "disable_web_page_preview": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            print(f"[telegram] Sent -> HTTP {resp.status}")
            return 200 <= resp.status < 300
    except urllib.error.URLError as exc:
        print(f"[telegram] Failed: {exc}", file=sys.stderr)
        return False


def send_discord(message: str) -> bool:
    if not DISCORD_WEBHOOK_URL:
        return False
    payload = json.dumps({"content": message}).encode("utf-8")
    req = urllib.request.Request(
        DISCORD_WEBHOOK_URL,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            print(f"[discord] Sent -> HTTP {resp.status}")
            return 200 <= resp.status < 300
    except urllib.error.URLError as exc:
        print(f"[discord] Failed: {exc}", file=sys.stderr)
        return False


def load_json(path: Path, default: dict) -> dict:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    now_vn = datetime.now(VN_TZ)
    state = load_json(STATE_FILE, {"notified_refs": [], "target_date_notified": False})
    notified_refs: set[str] = set(state.get("notified_refs", []))

    target_url = f"{MOVEEK_CINEMA_URL}?date={TARGET_DATE}"
    error_msg = None
    available_dates: list[str] = []
    movies: list[dict] = []

    try:
        page_html = fetch_text(target_url)
        available_dates, movies = parse_moveek_page(page_html)
    except Exception as exc:
        error_msg = str(exc)
        print(f"[error] Failed to fetch Moveek: {exc}", file=sys.stderr)

    target_date_open = TARGET_DATE in available_dates or any(
        st["date"] == TARGET_DATE for m in movies for st in m["showtimes"]
    )

    target_date_movies: list[dict] = []
    perfect_matches: list[dict] = []
    doomsday_any_matches: list[dict] = []

    for movie in movies:
        on_target = [st for st in movie["showtimes"] if st["date"] == TARGET_DATE]
        if not on_target:
            continue
        target_date_movies.append(
            {
                "title": movie["title"],
                "movie_url": movie["movie_url"],
                "showtimes": on_target,
            }
        )

        if matches_keywords(movie["title"], MOVIE_KEYWORDS):
            for st in on_target:
                fmt_text = f"{st['format_code']} {st['format_label']}"
                is_superflex = matches_keywords(fmt_text, FORMAT_KEYWORDS)
                is_evening = in_time_window(st["time"], TIME_START, TIME_END)
                entry = {
                    "movie": movie["title"],
                    "date": st["date"],
                    "time": st["time"],
                    "format_code": st["format_code"],
                    "format_label": st["format_label"],
                    "is_superflex": is_superflex,
                    "is_evening": is_evening,
                    "reference": st["reference"],
                    "booking_url": st["booking_url"],
                }
                doomsday_any_matches.append(entry)
                if is_superflex and is_evening:
                    perfect_matches.append(entry)

    # Determine new alerts to send
    new_matches = [
        m for m in doomsday_any_matches if m["reference"] not in notified_refs
    ]

    if new_matches:
        perfect_new = [m for m in new_matches if m["is_superflex"] and m["is_evening"]]
        focus = perfect_new if perfect_new else new_matches
        lines = [
            f"🎬 {m['movie']} | {m['time']} ({m['format_label']})"
            for m in focus[:10]
        ]
        if perfect_new:
            alert_title = f"🚨 CÓ VÉ DOOMSDAY SUPERFLEX {TARGET_DATE}!"
            priority = "max"
        else:
            alert_title = f"🎟️ Doomsday đã mở lịch ngày {TARGET_DATE} (Lotte Gò Vấp)"
            priority = "max"

        body = (
            f"Rạp: Lotte Cinema Gò Vấp\n"
            f"Ngày: {TARGET_DATE}\n\n"
            + "\n".join(lines)
            + f"\n\n👉 Đặt ngay tại Lotte: {LOTTE_DIRECT_URL}\n"
            f"👉 Hoặc MoMo: {MOMO_DIRECT_URL}"
        )
        click_url = focus[0]["booking_url"]
        for i in range(1, max(1, BURST_COUNT) + 1):
            burst_title = (
                f"[{i}/{BURST_COUNT}] {alert_title}"
                if BURST_COUNT > 1
                else alert_title
            )
            send_ntfy(burst_title, body, click_url, priority=priority)
            if i < BURST_COUNT:
                time.sleep(BURST_INTERVAL_SEC)
        send_telegram(f"{alert_title}\n\n{body}")
        send_discord(f"**{alert_title}**\n{body}")

        for m in new_matches:
            notified_refs.add(m["reference"])
    elif target_date_open and not state.get("target_date_notified", False):
        # Notify once when Dec 18 schedule opens at Lotte Go Vap even before Doomsday is listed
        alert_title = f"📅 Lotte Gò Vấp đã mở lịch ngày {TARGET_DATE}!"
        body = (
            f"Ngày {TARGET_DATE} đã xuất hiện trên lịch chiếu Lotte Gò Vấp "
            f"(hiện có {len(target_date_movies)} phim, chưa thấy từ khóa Doomsday).\n"
            f"👉 Kiểm tra ngay: {LOTTE_DIRECT_URL}"
        )
        send_ntfy(alert_title, body, target_url, priority="default")
        send_telegram(f"{alert_title}\n{body}")
        send_discord(f"**{alert_title}**\n{body}")
        state["target_date_notified"] = True

    state["notified_refs"] = sorted(notified_refs)
    state["last_run_at"] = now_vn.isoformat()
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    status_payload = {
        "cinema": "Lotte Cinema Gò Vấp",
        "cinema_id": "8027",
        "target_date": TARGET_DATE,
        "movie_keywords": MOVIE_KEYWORDS,
        "format_keywords": FORMAT_KEYWORDS,
        "time_window": f"{TIME_START} - {TIME_END}",
        "last_checked_at": now_vn.isoformat(),
        "last_checked_human": now_vn.strftime("%H:%M:%S %d/%m/%Y (GMT+7)"),
        "error": error_msg,
        "available_dates": available_dates,
        "target_date_open": target_date_open,
        "perfect_matches_count": len(perfect_matches),
        "doomsday_matches_count": len(doomsday_any_matches),
        "perfect_matches": perfect_matches,
        "doomsday_matches": doomsday_any_matches,
        "target_date_movies": target_date_movies,
        "links": {
            "lotte": LOTTE_DIRECT_URL,
            "momo": MOMO_DIRECT_URL,
            "moveek": target_url,
        },
    }
    STATUS_FILE.write_text(
        json.dumps(status_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"[{now_vn.strftime('%Y-%m-%d %H:%M:%S')}] "
        f"dates={available_dates} | target_open={target_date_open} | "
        f"perfect={len(perfect_matches)} | doomsday_any={len(doomsday_any_matches)}"
    )
    return 0


def run_cli() -> int:
    loop_seconds = int(os.environ.get("LOOP_SECONDS", "0"))
    interval_seconds = int(os.environ.get("INTERVAL_SECONDS", "60"))

    if "--watch" in sys.argv:
        loop_seconds = max(loop_seconds, 86400 * 30)

    if loop_seconds <= 0:
        return main()

    deadline = time.monotonic() + loop_seconds
    while True:
        try:
            main()
        except Exception as exc:
            print(f"[loop error] {exc}", file=sys.stderr)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(interval_seconds, remaining))
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
