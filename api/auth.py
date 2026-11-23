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

ROLES = ("citizen", "engineer", "admin", "contractor")
STAFF_ROLES = ("engineer", "admin", "contractor")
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


def demo_otp() -> bool:
    return os.getenv("DEMO_OTP", "1") == "1"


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


def verify_otp(phone: str, code: str, name: str = "") -> dict:
    phone = normalize_phone(phone)
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM otps WHERE phone = ?", (phone,)).fetchone()
        if row is None or datetime.fromisoformat(row["expires_at"]) < datetime.now():
            raise AuthError("OTP expired. Please request a new one")
        if row["tries"] >= OTP_MAX_TRIES:
            raise AuthError("Too many wrong attempts. Please request a new OTP")
        if not hmac.compare_digest(row["code_hash"], _sha(phone + (code or "").strip())):
            conn.execute("UPDATE otps SET tries = tries + 1 WHERE phone = ?", (phone,))
            raise AuthError("Wrong OTP")
        conn.execute("DELETE FROM otps WHERE phone = ?", (phone,))
        user = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        if user is None:
            conn.execute("INSERT INTO users (role, name, phone, created_at) VALUES ('citizen', ?, ?, ?)",
                         (name.strip() or "Citizen", phone, db.now()))
            user = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        elif name.strip() and user["name"] == "Citizen":
            conn.execute("UPDATE users SET name = ? WHERE id = ?", (name.strip(), user["id"]))
    return _new_session(user["id"])


# ---------- staff ----------
def create_staff(employee_id: str, name: str, role: str, password: str, ward: str = None) -> int:
    if role not in STAFF_ROLES:
        raise AuthError(f"Role must be one of {STAFF_ROLES}")
    if len(password) < 8:
        raise AuthError("Password must have at least 8 characters")
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (role, name, employee_id, password_hash, ward, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (role, name, employee_id.strip().upper(), hash_password(password), ward, db.now()))
        return cur.lastrowid


def staff_login(employee_id: str, password: str) -> dict:
    with db.connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE employee_id = ? AND active = 1",
                            ((employee_id or "").strip().upper(),)).fetchone()
    if user is None or not verify_password(password or "", user["password_hash"]):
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
        r = conn.execute("SELECT id, role, name, phone, employee_id, ward, active FROM users WHERE id = ?",
                         (user_id,)).fetchone()
    return dict(r) if r else None


def list_staff(role: str = None) -> list:
    sql = "SELECT id, role, name, employee_id, ward, active FROM users WHERE role != 'citizen'"
    args = ()
    if role:
        sql += " AND role = ?"
        args = (role,)
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY name", args)]
