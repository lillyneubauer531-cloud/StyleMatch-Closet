"""Sign-up / log-in with salted PBKDF2 password hashes (standard library only)."""
import hashlib
import hmac
import os
import re
import sqlite3

from core import db

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), ITERATIONS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def sign_up(email: str, password: str, name: str):
    """Returns (user_id, None) or (None, error message)."""
    email = (email or "").strip().lower()
    name = (name or "").strip()
    if not name:
        return None, "Please enter your name."
    if not EMAIL_RE.match(email):
        return None, "Please enter a valid email address."
    if len(password or "") < 8:
        return None, "Password must be at least 8 characters."
    if db.get_user_by_email(email):
        return None, "Email already registered. Please log in."
    try:
        return db.create_user(email, hash_password(password), name), None
    except sqlite3.IntegrityError:
        return None, "Email already registered. Please log in."


def log_in(email: str, password: str):
    user = db.get_user_by_email(email or "")
    if not user or not verify_password(password or "", user["password_hash"]):
        return None, "Wrong email or password."
    return user["id"], None
