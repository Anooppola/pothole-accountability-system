"""Citizen alerts when a complaint changes status.

Every follower of the complaint (the reporter and everyone who pressed "Me too")
gets an in-app notification. Citizens who linked Telegram also get a Telegram
message from the bot (needs TELEGRAM_BOT_TOKEN in .env; TELEGRAM_CHAT_ID is not needed).

Linking Telegram: the profile page shows a link  t.me/<bot>?start=<one-time code>.
Pressing Start in Telegram sends "/start <code>" to the bot; a background poller
reads it and stores that chat for the citizen.
"""
from __future__ import annotations

import html
import secrets
import threading
import time

from src import complaints, db, telegram_notify

SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    complaint_id TEXT,
    message      TEXT NOT NULL,
    telegram     TEXT,                       -- sent | failed: ... | not_linked | not_configured
    created_at   TEXT NOT NULL,
    read_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, id);
CREATE TABLE IF NOT EXISTS telegram_links (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""

MESSAGES = {  # (English, Kannada)
    "Under Review": ("is being reviewed by BBMP.", "ಬಿಬಿಎಂಪಿ ಪರಿಶೀಲಿಸುತ್ತಿದೆ."),
    "Assigned": ("has been assigned to a contractor for repair.", "ದುರಸ್ತಿಗಾಗಿ ಗುತ್ತಿಗೆದಾರರಿಗೆ ನಿಯೋಜಿಸಲಾಗಿದೆ."),
    "In Repair": ("is being repaired now.", "ಈಗ ದುರಸ್ತಿ ನಡೆಯುತ್ತಿದೆ."),
    "Resolved": ("was reported repaired. Please open the app and tell us if it is really fixed.",
                 "ದುರಸ್ತಿಯಾಗಿದೆ ಎಂದು ವರದಿಯಾಗಿದೆ. ನಿಜವಾಗಿಯೂ ಸರಿಯಾಗಿದೆಯೇ ಎಂದು ಆ್ಯಪ್‌ನಲ್ಲಿ ತಿಳಿಸಿ."),
    "Closed": ("is closed. Thank you for reporting!", "ಮುಚ್ಚಲಾಗಿದೆ. ವರದಿ ಮಾಡಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು!"),
    "Reopened": ("was reopened – the repair will be done again.", "ಮತ್ತೆ ತೆರೆಯಲಾಗಿದೆ – ದುರಸ್ತಿ ಮತ್ತೆ ಮಾಡಲಾಗುವುದು."),
    "Duplicate": ("was merged with an earlier report of the same pothole.", "ಅದೇ ಗುಂಡಿಯ ಹಿಂದಿನ ವರದಿಯೊಂದಿಗೆ ಸೇರಿಸಲಾಗಿದೆ."),
    "Registered": ("is registered again.", "ಮತ್ತೆ ದಾಖಲಿಸಲಾಗಿದೆ."),
}


def init_db():
    db.init_db()
    with db.connect() as conn:
        conn.executescript(SCHEMA)
        have = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
        if "telegram_chat_id" not in have:
            conn.execute("ALTER TABLE users ADD COLUMN telegram_chat_id TEXT")


def text_for(complaint_id: str, status: str) -> str:
    en, kn = MESSAGES.get(status, (f"is now '{status}'.", f"ಈಗ '{status}'."))
    return f"Your complaint {complaint_id} {en}\nನಿಮ್ಮ ದೂರು {complaint_id} {kn}"


def on_status_change(complaint_id: str, old_status: str, new_status: str, notes: str = ""):
    """Registered as a complaints.status_listeners callback."""
    msg = text_for(complaint_id, new_status)
    with db.connect() as conn:
        followers = [dict(r) for r in conn.execute(
            "SELECT u.id, u.telegram_chat_id FROM complaint_followers f JOIN users u ON u.id = f.user_id "
            "WHERE f.complaint_id = ? AND u.role = 'citizen'", (complaint_id,))]
    for u in followers:
        if not telegram_notify.bot_ready():
            tg = "not_configured"
        elif not u["telegram_chat_id"]:
            tg = "not_linked"
        else:
            ok, err = telegram_notify.send_to(u["telegram_chat_id"], html.escape(msg))
            tg = "sent" if ok else f"failed: {err}"
        with db.connect() as conn:
            conn.execute("INSERT INTO notifications (user_id, complaint_id, message, telegram, created_at) VALUES (?, ?, ?, ?, ?)",
                         (u["id"], complaint_id, msg, tg, db.now()))


def notify_user(user_id: int, message: str, complaint_id: str = None):
    """In-app (and Telegram, if linked) message to one user - used for staff escalation alerts."""
    with db.connect() as conn:
        r = conn.execute("SELECT telegram_chat_id FROM users WHERE id = ?", (user_id,)).fetchone()
    tg = "not_linked"
    if r and r["telegram_chat_id"] and telegram_notify.bot_ready():
        ok, err = telegram_notify.send_to(r["telegram_chat_id"], html.escape(message))
        tg = "sent" if ok else f"failed: {err}"
    with db.connect() as conn:
        conn.execute("INSERT INTO notifications (user_id, complaint_id, message, telegram, created_at) VALUES (?, ?, ?, ?, ?)",
                     (user_id, complaint_id, message, tg, db.now()))


def list_for(user_id: int, limit: int = 30) -> dict:
    with db.connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, complaint_id, message, telegram, created_at, read_at FROM notifications WHERE user_id = ? "
            "ORDER BY id DESC LIMIT ?", (user_id, limit))]
        unread = conn.execute("SELECT COUNT(*) FROM notifications WHERE user_id = ? AND read_at IS NULL", (user_id,)).fetchone()[0]
    return {"unread": unread, "items": rows}


def mark_read(user_id: int):
    with db.connect() as conn:
        conn.execute("UPDATE notifications SET read_at = ? WHERE user_id = ? AND read_at IS NULL", (db.now(), user_id))


# ---------- Telegram linking ----------
_bot_name = {"value": None, "checked": 0.0}


def bot_name():
    if time.time() - _bot_name["checked"] > 600:
        _bot_name["value"] = telegram_notify.bot_username()
        _bot_name["checked"] = time.time()
    return _bot_name["value"]


def link_status(user_id: int) -> dict:
    with db.connect() as conn:
        r = conn.execute("SELECT telegram_chat_id FROM users WHERE id = ?", (user_id,)).fetchone()
    linked = bool(r and r["telegram_chat_id"])
    out = {"configured": telegram_notify.bot_ready(), "linked": linked, "link_url": None}
    if out["configured"] and not linked:
        name = bot_name()
        if name:
            token = secrets.token_urlsafe(12)
            with db.connect() as conn:
                conn.execute("INSERT INTO telegram_links (token, user_id, created_at) VALUES (?, ?, ?)", (token, user_id, db.now()))
            out["link_url"] = f"https://t.me/{name}?start={token}"
        else:
            out["configured"] = False
    return out


def unlink(user_id: int):
    with db.connect() as conn:
        conn.execute("UPDATE users SET telegram_chat_id = NULL WHERE id = ?", (user_id,))


def handle_update(update: dict) -> bool:
    """Process one Telegram update; returns True if it linked an account."""
    msg = update.get("message") or {}
    text = (msg.get("text") or "").strip()
    chat_id = (msg.get("chat") or {}).get("id")
    if not text.startswith("/start ") or chat_id is None:
        return False
    token = text.split(maxsplit=1)[1].strip()
    with db.connect() as conn:
        r = conn.execute("SELECT user_id FROM telegram_links WHERE token = ?", (token,)).fetchone()
        if r is None:
            return False
        conn.execute("UPDATE users SET telegram_chat_id = ? WHERE id = ?", (str(chat_id), r["user_id"]))
        conn.execute("DELETE FROM telegram_links WHERE user_id = ?", (r["user_id"],))
    telegram_notify.send_to(chat_id, "RoadWatch: Telegram alerts are on. You will get a message when your complaint changes.\n"
                                     "ರೋಡ್‌ವಾಚ್: ಟೆಲಿಗ್ರಾಮ್ ಎಚ್ಚರಿಕೆಗಳು ಆನ್ ಆಗಿವೆ.")
    return True


def _poll_forever(stop: threading.Event):
    offset = None
    while not stop.is_set():
        if not telegram_notify.bot_ready():
            stop.wait(60)
            continue
        updates, err = telegram_notify.get_updates(offset)
        if err:
            stop.wait(15)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            try:
                handle_update(u)
            except Exception as e:
                print(f"Telegram update failed: {e}")


def start_poller() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=_poll_forever, args=(stop,), daemon=True, name="telegram-poller").start()
    return stop


def register():
    if on_status_change not in complaints.status_listeners:
        complaints.status_listeners.append(on_status_change)
