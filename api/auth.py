"""Accounts and sessions.

Citizens : phone number + one-time password (OTP). No SMS gateway is connected,
           so in demo mode (DEMO_OTP=1, the default) the OTP is returned by the API
           and shown on screen. Connect an SMS provider in `send_otp` for real use.
Staff    : employee ID + password (PBKDF2-SHA256, 200k iterations, random salt).
           Roles: engineer (ward engineer), admin, contractor.
Sessions : random bearer token stored in the database, valid for 7 days.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta

from src import db

ROLES = ("citizen", "engineer", "senior", "admin", "contractor")
STAFF_ROLES = ("engineer", "senior", "admin", "contractor")   # senior = Senior / Executive Engineer (escalations)
OTP_TTL = timedelta(minutes=5)
OTP_MAX_TRIES = 5
SESSION_TTL = timedelta(days=7)
PBKDF2_ITER = 200_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    role          TEXT NOT NULL,
    name          TEXT NOT NULL,
    phone         TEXT UNIQUE,                 -- citizens
    employee_id   TEXT UNIQUE,                 -- staff
    password_hash TEXT,                        -- staff
    ward          TEXT,
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS otps (
    phone      TEXT PRIMARY KEY,
    code_hash  TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    tries      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS complaint_assignments (
    complaint_id  TEXT PRIMARY KEY,
    contractor_id INTEGER NOT NULL REFERENCES users(id),
    assigned_by   INTEGER NOT NULL REFERENCES users(id),
    due_date      TEXT,
    assigned_at   TEXT NOT NULL
);
"""


class AuthError(Exception):
    pass


def init_db():
    db.init_db()
    with db.connect() as conn:
        conn.executescript(SCHEMA)
        have = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
        for col in ("email", "area"):
            if col not in have:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")


def demo_otp() -> bool:
    return os.getenv("DEMO_OTP", "1") == "1"


INVISIBLE = "\u200b\u200c\u200d\u2060\ufeff"


def clean(text: str) -> str:
    """Remove spaces / invisible characters that sneak in when copy-pasting (start and end only)."""
    return (text or "").strip().strip(INVISIBLE).strip()


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def hash_password(password: str, salt: bytes = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITER)
    return f"pbkdf2_sha256${PBKDF2_ITER}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        new = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(new.hex(), dk)
    except (ValueError, AttributeError):
        return False


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise AuthError("Enter a valid 10-digit Indian mobile number")
    return digits


# ---------- citizens ----------
def send_otp(phone: str) -> str | None:
    """Create an OTP. Returns the code in demo mode (no SMS gateway), else None."""
    phone = normalize_phone(phone)
    code = f"{secrets.randbelow(1_000_000):06d}"
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO otps (phone, code_hash, expires_at, tries) VALUES (?, ?, ?, 0)",
                     (phone, _sha(phone + code), (datetime.now() + OTP_TTL).isoformat()))
    # Real deployment: send `code` by SMS here and return None.
    return code if demo_otp() else None


def _check_otp(conn, phone: str, code: str):
    row = conn.execute("SELECT * FROM otps WHERE phone = ?", (phone,)).fetchone()
    if row is None or datetime.fromisoformat(row["expires_at"]) < datetime.now():
        raise AuthError("OTP expired. Please request a new one")
    if row["tries"] >= OTP_MAX_TRIES:
        raise AuthError("Too many wrong attempts. Please request a new OTP")
    if not hmac.compare_digest(row["code_hash"], _sha(phone + (code or "").strip())):
        conn.execute("UPDATE otps SET tries = tries + 1 WHERE phone = ?", (phone,))
        conn.commit()
        raise AuthError("Wrong OTP")
    conn.execute("DELETE FROM otps WHERE phone = ?", (phone,))


def verify_otp(phone: str, code: str, name: str = "") -> dict:
    phone = normalize_phone(phone)
    with db.connect() as conn:
        _check_otp(conn, phone, code)
        user = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        if user is None:
            conn.execute("INSERT INTO users (role, name, phone, created_at) VALUES ('citizen', ?, ?, ?)",
                         (name.strip() or "Citizen", phone, db.now()))
            user = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        elif name.strip() and user["name"] == "Citizen":
            conn.execute("UPDATE users SET name = ? WHERE id = ?", (name.strip(), user["id"]))
    return _new_session(user["id"])


# ---------- profile ----------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def update_profile(user_id: int, name: str = None, email: str = None, area: str = None) -> dict:
    fields = {}
    if name is not None:
        name = name.strip()
        if not 2 <= len(name) <= 60:
            raise AuthError("Name must be 2 to 60 characters")
        fields["name"] = name
    if email is not None:
        email = email.strip()
        if email and not EMAIL_RE.match(email):
            raise AuthError("Enter a valid email address, or leave it empty")
        fields["email"] = email or None
    if area is not None:
        area = area.strip()
        if len(area) > 80:
            raise AuthError("Area must be at most 80 characters")
        fields["area"] = area or None
    if fields:
        with db.connect() as conn:
            conn.execute(f"UPDATE users SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                         (*fields.values(), user_id))
    return get_user(user_id)


def request_phone_change(user_id: int, new_phone: str) -> str | None:
    new_phone = normalize_phone(new_phone)
    with db.connect() as conn:
        other = conn.execute("SELECT id FROM users WHERE phone = ? AND id != ?", (new_phone, user_id)).fetchone()
        me = conn.execute("SELECT phone FROM users WHERE id = ?", (user_id,)).fetchone()
    if me and me["phone"] == new_phone:
        raise AuthError("This is already your number")
    if other:
        raise AuthError("This number is already registered to another account")
    return send_otp(new_phone)


def confirm_phone_change(user_id: int, new_phone: str, code: str) -> dict:
    new_phone = normalize_phone(new_phone)
    with db.connect() as conn:
        _check_otp(conn, new_phone, code)
        if conn.execute("SELECT id FROM users WHERE phone = ? AND id != ?", (new_phone, user_id)).fetchone():
            raise AuthError("This number is already registered to another account")
        conn.execute("UPDATE users SET phone = ? WHERE id = ?", (new_phone, user_id))
    return get_user(user_id)


# ---------- staff ----------
def create_staff(employee_id: str, name: str, role: str, password: str, ward: str = None) -> int:
    if role not in STAFF_ROLES:
        raise AuthError(f"Role must be one of {STAFF_ROLES}")
    password = clean(password)
    if len(password) < 8:
        raise AuthError("Password must have at least 8 characters")
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (role, name, employee_id, password_hash, ward, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (role, name, clean(employee_id).upper(), hash_password(password), ward, db.now()))
        return cur.lastrowid


def staff_login(employee_id: str, password: str) -> dict:
    with db.connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE employee_id = ? AND active = 1",
                            (clean(employee_id).upper(),)).fetchone()
    if user is None or not verify_password(clean(password), user["password_hash"]):
        raise AuthError("Wrong employee ID or password")
    return _new_session(user["id"])


# ---------- sessions ----------
def _new_session(user_id: int) -> dict:
    token = secrets.token_urlsafe(32)
    with db.connect() as conn:
        conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                     (_sha(token), user_id, (datetime.now() + SESSION_TTL).isoformat()))
    return {"token": token, "user": get_user(user_id)}


def user_for_token(token: str) -> dict | None:
    if not token:
        return None
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE token_hash = ?", (_sha(token),)).fetchone()
        if row is None:
            return None
        if datetime.fromisoformat(row["expires_at"]) < datetime.now():
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (row["token_hash"],))
            return None
    u = get_user(row["user_id"])
    return u if u and u["active"] else None


def logout(token: str):
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_sha(token or ""),))


def get_user(user_id: int) -> dict | None:
    with db.connect() as conn:
        r = conn.execute("SELECT id, role, name, phone, email, area, employee_id, ward, active, created_at FROM users WHERE id = ?",
                         (user_id,)).fetchone()
    return dict(r) if r else None


def reset_password(employee_id: str, new_password: str):
    new_password = clean(new_password)
    if len(new_password) < 8:
        raise AuthError("Password must have at least 8 characters")
    with db.connect() as conn:
        cur = conn.execute("UPDATE users SET password_hash = ? WHERE employee_id = ?",
                           (hash_password(new_password), clean(employee_id).upper()))
        if cur.rowcount == 0:
            raise AuthError(f"No staff account {employee_id}")
        conn.execute("DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE employee_id = ?)",
                     (clean(employee_id).upper(),))


def list_staff(role: str = None) -> list:
    sql = "SELECT id, role, name, employee_id, ward, active FROM users WHERE role != 'citizen'"
    args = ()
    if role:
        sql += " AND role = ?"
        args = (role,)
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY name", args)]
