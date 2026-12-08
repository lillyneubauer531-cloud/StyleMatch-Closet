"""SQLite storage for StyleMatch Closet. All queries are scoped to one user_id."""
import json
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "stylematch.db"

CATEGORIES = ["top", "bottom", "dress", "outerwear", "shoes", "bag", "accessory"]
WARMTH = ["light", "medium", "warm"]
FORMALITY = ["casual", "smart_casual", "formal"]
SEASONS = ["spring", "summer", "autumn", "winter"]
STATUSES = ["active", "to_sell", "archived"]

DEFAULT_DOMAINS = [
    "bottegaveneta.com", "ysl.com", "prada.com", "gucci.com", "celine.com", "loewe.com",
    "chloe.com", "miumiu.com", "burberry.com", "mulberry.com", "coach.com", "toryburch.com",
    "polene-paris.com", "demellierlondon.com", "strathberry.com", "cos.com", "arket.com",
    "net-a-porter.com", "mytheresa.com", "matchesfashion.com", "selfridges.com", "harrods.com",
    "farfetch.com", "ssense.com", "harveynichols.com", "libertylondon.com", "johnlewis.com",
    "vestiairecollective.com",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    city TEXT DEFAULT 'London',
    latitude REAL DEFAULT 51.5265,
    longitude REAL DEFAULT -0.1550,
    style_preferences TEXT DEFAULT '',
    monthly_budget REAL DEFAULT 60,
    disliked_combinations TEXT DEFAULT '[]',
    onboarded INTEGER DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS clothing_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    colour TEXT DEFAULT '',
    warmth TEXT DEFAULT 'medium',
    waterproof INTEGER DEFAULT 0,
    formality TEXT DEFAULT 'casual',
    seasons TEXT DEFAULT '[]',
    purchase_price REAL,
    photo_path TEXT,
    times_worn INTEGER DEFAULT 0,
    last_worn TEXT,
    status TEXT DEFAULT 'active',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS wear_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_ids TEXT NOT NULL,
    date TEXT NOT NULL,
    occasion TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS outfit_suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_ids TEXT NOT NULL,
    reason TEXT,
    weather_note TEXT,
    feedback TEXT,
    worn INTEGER DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    payload TEXT DEFAULT '{}',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS purchase_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    description TEXT, price REAL, category TEXT, colour TEXT,
    verdict TEXT, reasons TEXT, projected_cpw REAL, duplicates INTEGER,
    outfits_unlocked INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS shop_searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    query TEXT, filters TEXT, results TEXT, rejected_count INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS retailer_domains (domain TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS validation_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    task TEXT, reason TEXT, detail TEXT, created_at TEXT
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.executescript(SCHEMA)
        c.executemany("INSERT OR IGNORE INTO retailer_domains(domain) VALUES (?)",
                      [(d,) for d in DEFAULT_DOMAINS])


# ---------------- users ----------------
def create_user(email: str, password_hash: str, name: str) -> int:
    with connect() as c:
        cur = c.execute(
            "INSERT INTO users(email, password_hash, name, created_at) VALUES (?,?,?,?)",
            (email.lower().strip(), password_hash, name.strip(), _now()))
        return cur.lastrowid


def get_user_by_email(email: str):
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE email = ?", (email.lower().strip(),)).fetchone()
        return _user(row)


def get_user(user_id: int):
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _user(row)


def _user(row):
    if row is None:
        return None
    u = dict(row)
    try:
        u["disliked_combinations"] = json.loads(u.get("disliked_combinations") or "[]")
    except json.JSONDecodeError:
        u["disliked_combinations"] = []
    return u


def update_user(user_id: int, **fields) -> None:
    allowed = {"name", "city", "latitude", "longitude", "style_preferences",
               "monthly_budget", "disliked_combinations", "onboarded"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if "disliked_combinations" in fields and not isinstance(fields["disliked_combinations"], str):
        fields["disliked_combinations"] = json.dumps(fields["disliked_combinations"])
    if not fields:
        return
    sets = ", ".join(f"{k} = ?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE users SET {sets} WHERE id = ?", (*fields.values(), user_id))


# ---------------- clothing items ----------------
def _item(row):
    if row is None:
        return None
    it = dict(row)
    try:
        it["seasons"] = json.loads(it.get("seasons") or "[]")
    except json.JSONDecodeError:
        it["seasons"] = []
    it["waterproof"] = bool(it.get("waterproof"))
    return it


def add_item(user_id: int, name: str, category: str, colour: str = "", warmth: str = "medium",
             waterproof: bool = False, formality: str = "casual", seasons=None,
             purchase_price=None, photo_path=None, times_worn: int = 0, last_worn=None,
             created_at=None) -> int:
    with connect() as c:
        cur = c.execute(
            """INSERT INTO clothing_items(user_id, name, category, colour, warmth, waterproof,
               formality, seasons, purchase_price, photo_path, times_worn, last_worn, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'active', ?)""",
            (user_id, name.strip(), category, colour.strip(), warmth, int(bool(waterproof)), formality,
             json.dumps(seasons or []), purchase_price, photo_path, int(times_worn), last_worn,
             created_at or _now()))
        return cur.lastrowid


def update_item(user_id: int, item_id: int, **fields) -> None:
    allowed = {"name", "category", "colour", "warmth", "waterproof", "formality", "seasons",
               "purchase_price", "photo_path", "times_worn", "last_worn", "status"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if "seasons" in fields:
        fields["seasons"] = json.dumps(fields["seasons"] or [])
    if "waterproof" in fields:
        fields["waterproof"] = int(bool(fields["waterproof"]))
    if not fields:
        return
    sets = ", ".join(f"{k} = ?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE clothing_items SET {sets} WHERE id = ? AND user_id = ?",
                  (*fields.values(), item_id, user_id))


def delete_item(user_id: int, item_id: int) -> None:
    item = get_item(user_id, item_id)
    if item and item.get("photo_path"):
        try:
            Path(item["photo_path"]).unlink(missing_ok=True)
        except OSError:
            pass
    with connect() as c:
        c.execute("DELETE FROM clothing_items WHERE id = ? AND user_id = ?", (item_id, user_id))


def get_item(user_id: int, item_id: int):
    with connect() as c:
        row = c.execute("SELECT * FROM clothing_items WHERE id = ? AND user_id = ?",
                        (item_id, user_id)).fetchone()
        return _item(row)


def get_items(user_id: int, status=None):
    """status: None = all, a string, or a list of statuses."""
    q = "SELECT * FROM clothing_items WHERE user_id = ?"
    params = [user_id]
    if isinstance(status, str):
        q += " AND status = ?"
        params.append(status)
    elif status:
        q += f" AND status IN ({','.join('?' * len(status))})"
        params.extend(status)
    q += " ORDER BY created_at DESC, id DESC"
    with connect() as c:
        return [_item(r) for r in c.execute(q, params).fetchall()]


# ---------------- wears + outfits ----------------
def log_wear(user_id: int, item_ids, occasion=None, on_date=None) -> int:
    d = (on_date or date.today()).isoformat()
    ids = [int(i) for i in item_ids]
    with connect() as c:
        cur = c.execute("INSERT INTO wear_logs(user_id, item_ids, date, occasion, created_at) VALUES (?,?,?,?,?)",
                        (user_id, json.dumps(ids), d, occasion, _now()))
        for i in ids:
            c.execute("""UPDATE clothing_items SET times_worn = times_worn + 1,
                         last_worn = CASE WHEN last_worn IS NULL OR last_worn < ? THEN ? ELSE last_worn END
                         WHERE id = ? AND user_id = ?""", (d, d, i, user_id))
        return cur.lastrowid


def get_wear_logs(user_id: int, since=None):
    q = "SELECT * FROM wear_logs WHERE user_id = ?"
    params = [user_id]
    if since:
        q += " AND date >= ?"
        params.append(since.isoformat())
    q += " ORDER BY date DESC, id DESC"
    with connect() as c:
        out = []
        for r in c.execute(q, params).fetchall():
            d = dict(r)
            d["item_ids"] = json.loads(d["item_ids"])
            out.append(d)
        return out


def save_outfit(user_id: int, item_ids, reason: str, weather_note: str) -> int:
    with connect() as c:
        cur = c.execute("""INSERT INTO outfit_suggestions(user_id, item_ids, reason, weather_note, created_at)
                           VALUES (?,?,?,?,?)""",
                        (user_id, json.dumps([int(i) for i in item_ids]), reason, weather_note, _now()))
        return cur.lastrowid


def get_outfit(user_id: int, outfit_id: int):
    with connect() as c:
        row = c.execute("SELECT * FROM outfit_suggestions WHERE id = ? AND user_id = ?",
                        (outfit_id, user_id)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["item_ids"] = json.loads(d["item_ids"])
        return d


def update_outfit(user_id: int, outfit_id: int, **fields) -> None:
    fields = {k: v for k, v in fields.items() if k in {"feedback", "worn"}}
    if not fields:
        return
    sets = ", ".join(f"{k} = ?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE outfit_suggestions SET {sets} WHERE id = ? AND user_id = ?",
                  (*fields.values(), outfit_id, user_id))


# ---------------- chat ----------------
def add_chat_message(user_id: int, role: str, content: str, payload=None) -> int:
    with connect() as c:
        cur = c.execute("INSERT INTO chat_messages(user_id, role, content, payload, created_at) VALUES (?,?,?,?,?)",
                        (user_id, role, content, json.dumps(payload or {}), _now()))
        return cur.lastrowid


def get_chat_messages(user_id: int, limit: int = 20):
    with connect() as c:
        rows = c.execute("SELECT * FROM chat_messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                         (user_id, limit)).fetchall()
    out = []
    for r in reversed(rows):
        d = dict(r)
        d["payload"] = json.loads(d.get("payload") or "{}")
        out.append(d)
    return out


def clear_chat(user_id: int) -> None:
    with connect() as c:
        c.execute("DELETE FROM chat_messages WHERE user_id = ?", (user_id,))


# ---------------- purchases + searches ----------------
def add_purchase_check(user_id: int, **f) -> int:
    with connect() as c:
        cur = c.execute(
            """INSERT INTO purchase_checks(user_id, description, price, category, colour, verdict, reasons,
               projected_cpw, duplicates, outfits_unlocked, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (user_id, f.get("description"), f.get("price"), f.get("category"), f.get("colour"),
             f.get("verdict"), json.dumps(f.get("reasons") or []), f.get("projected_cpw"),
             f.get("duplicates"), f.get("outfits_unlocked"), _now()))
        return cur.lastrowid


def get_purchase_checks(user_id: int, limit: int = 20):
    with connect() as c:
        rows = c.execute("SELECT * FROM purchase_checks WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                         (user_id, limit)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["reasons"] = json.loads(d.get("reasons") or "[]")
        out.append(d)
    return out


def add_shop_search(user_id: int, query: str, filters: dict, results: list, rejected: int) -> None:
    with connect() as c:
        c.execute("""INSERT INTO shop_searches(user_id, query, filters, results, rejected_count, created_at)
                     VALUES (?,?,?,?,?,?)""",
                  (user_id, query, json.dumps(filters), json.dumps(results), rejected, _now()))


def get_domains():
    with connect() as c:
        return [r["domain"] for r in c.execute("SELECT domain FROM retailer_domains").fetchall()]


# ---------------- validation log ----------------
def log_validation(user_id, task: str, reason: str, detail: str = "") -> None:
    try:
        with connect() as c:
            c.execute("INSERT INTO validation_log(user_id, task, reason, detail, created_at) VALUES (?,?,?,?,?)",
                      (user_id, task, reason, str(detail)[:1000], _now()))
    except sqlite3.Error:
        pass


def validation_counts(user_id: int) -> dict:
    with connect() as c:
        rows = c.execute("SELECT reason, COUNT(*) n FROM validation_log WHERE user_id = ? GROUP BY reason",
                         (user_id,)).fetchall()
    return {r["reason"]: r["n"] for r in rows}


# ---------------- export / delete ----------------
def export_user_data(user_id: int) -> dict:
    u = get_user(user_id) or {}
    u.pop("password_hash", None)
    return {
        "user": u,
        "items": get_items(user_id),
        "wear_logs": get_wear_logs(user_id),
        "purchase_checks": get_purchase_checks(user_id, limit=1000),
        "chat": get_chat_messages(user_id, limit=1000),
    }


def delete_user(user_id: int) -> None:
    with connect() as c:
        for t in ["clothing_items", "wear_logs", "outfit_suggestions", "chat_messages",
                  "purchase_checks", "shop_searches", "validation_log"]:
            c.execute(f"DELETE FROM {t} WHERE user_id = ?", (user_id,))
        c.execute("DELETE FROM users WHERE id = ?", (user_id,))
    shutil.rmtree(UPLOAD_DIR / str(user_id), ignore_errors=True)


# ---------------- demo data ----------------
DEMO_ITEMS = [
    # name, category, colour, warmth, waterproof, formality, seasons, price, times_worn, days_ago
    ("Camel wool coat", "outerwear", "camel", "warm", False, "smart_casual", ["autumn", "winter"], 120, 30, 3),
    ("Navy rain parka", "outerwear", "navy", "warm", True, "casual", ["autumn", "winter", "spring"], 85, 22, 10),
    ("Blue denim jacket", "outerwear", "blue", "light", False, "casual", ["spring", "autumn"], 40, 15, 120),
    ("Black fitted top", "top", "black", "light", False, "casual", ["spring", "summer", "autumn", "winter"], 15, 25, 2),
    ("Black ribbed top", "top", "black", "light", False, "smart_casual", ["spring", "summer", "autumn", "winter"], 22, 12, 7),
    ("Black long-sleeve top", "top", "black", "medium", False, "casual", ["autumn", "winter", "spring"], 18, 9, 21),
    ("White shirt", "top", "white", "light", False, "smart_casual", ["spring", "summer", "autumn", "winter"], 35, 10, 14),
    ("Green wool jumper", "top", "green", "warm", False, "smart_casual", ["autumn", "winter"], 45, 3, 150),
    ("Grey hoodie", "top", "grey", "medium", False, "casual", ["autumn", "winter", "spring"], 30, 40, 1),
    ("Cream knit cardigan", "top", "cream", "medium", False, "smart_casual", ["autumn", "winter", "spring"], 38, 4, 90),
    ("Blue straight jeans", "bottom", "blue", "medium", False, "casual", ["spring", "summer", "autumn", "winter"], 50, 45, 1),
    ("Black tailored trousers", "bottom", "black", "medium", False, "smart_casual", ["spring", "autumn", "winter"], 55, 14, 14),
    ("Grey wide-leg trousers", "bottom", "grey", "medium", False, "smart_casual", ["autumn", "winter", "spring"], 42, 2, 180),
    ("Black midi skirt", "bottom", "black", "light", False, "smart_casual", ["spring", "summer", "autumn"], 35, 6, 60),
    ("Black satin dress", "dress", "black", "light", False, "formal", ["spring", "summer", "autumn"], 70, 2, 240),
    ("White trainers", "shoes", "white", "light", False, "casual", ["spring", "summer", "autumn"], 65, 50, 1),
    ("Black leather ankle boots", "shoes", "black", "medium", True, "smart_casual", ["autumn", "winter", "spring"], 90, 28, 4),
    ("Black loafers", "shoes", "black", "light", False, "smart_casual", ["spring", "summer", "autumn"], 60, 8, 30),
    ("Black leather shoulder bag", "bag", "black", "light", False, "smart_casual", ["spring", "summer", "autumn", "winter"], 150, 35, 2),
    ("Gold hoop earrings", "accessory", "gold", "light", False, "smart_casual", ["spring", "summer", "autumn", "winter"], 25, 20, 7),
]


def seed_demo_closet(user_id: int) -> int:
    today = date.today()
    created = (datetime.now() - timedelta(days=200)).isoformat(timespec="seconds")
    n = 0
    for (name, cat, col, warm, wp, form, seas, price, worn, days_ago) in DEMO_ITEMS:
        add_item(user_id, name, cat, col, warm, wp, form, seas, price, None, worn,
                 (today - timedelta(days=days_ago)).isoformat(), created_at=created)
        n += 1
    return n
