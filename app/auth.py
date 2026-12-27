"""Authentication, scrypt password hashing, hashed bearer tokens, and per-user profiles."""
import hashlib
import hmac
import json
import re
import secrets
import time
import uuid
from contextvars import ContextVar

from .catalogue import ALLERGENS, CITIES, canonical, connect
from .config import eval_token_ttl_seconds, session_ttl_seconds

LOCAL_GUEST_ID = "local-guest"
VALID_DIETS = ("veg", "jain", "eggetarian", "nonveg")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Scoped per async HTTP/MCP request so concurrent users never share state.
current_user_id: ContextVar[str | None] = ContextVar("current_user_id", default=None)


class AuthError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

    def as_dict(self):
        return {"code": self.code, "message": self.message}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    parts = stored.split("$")
    if len(parts) != 3:
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    candidate = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return hmac.compare_digest(candidate, expected)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _normalize_profile_fields(city: str, diet: str, allergens: list[str] | None,
                              budget: int, name: str = "Guest", address: str = "",
                              language: str = "English") -> dict:
    city = (city or "").strip()
    diet = (diet or "").strip().lower()
    if city not in CITIES:
        raise AuthError("INVALID_INPUT", f"Unsupported city '{city}'. Choose one of: {', '.join(CITIES)}.", 400)
    if diet not in VALID_DIETS:
        raise AuthError("INVALID_INPUT", f"Unsupported diet '{diet}'. Choose one of: {', '.join(VALID_DIETS)}.", 400)
    try:
        budget_int = int(budget)
    except (TypeError, ValueError):
        raise AuthError("INVALID_INPUT", "Budget must be a positive integer.", 400)
    if not 1 <= budget_int <= 100000:
        raise AuthError("INVALID_INPUT", "Budget must be between 1 and 100000 rupees.", 400)
    raw_allergens = allergens or []
    if not isinstance(raw_allergens, list) or len(raw_allergens) > 20:
        raise AuthError("INVALID_INPUT", "Provide up to 20 listed allergens.", 400)
    norm_allergens = sorted({canonical(str(a)) for a in raw_allergens if str(a).strip()})
    if not set(norm_allergens) <= ALLERGENS:
        raise AuthError("INVALID_INPUT",
                        "Supported allergens are dairy, gluten, soy, peanut, tree_nut, egg and shellfish.", 400)
    return {
        "name": (name or "Guest").strip()[:80] or "Guest",
        "address": (address or "").strip()[:240],
        "city": city,
        "diet": diet,
        "allergens": norm_allergens,
        "budget": budget_int,
        "language": (language or "English").strip()[:40] or "English",
    }


def _row_to_profile(row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "address": row["address"] or "",
        "city": row["city"],
        "diet": row["diet"],
        "allergens": json.loads(row["allergens"]),
        "budget": row["budget"],
        "language": row["language"] or "English",
        "is_eval": bool(row["is_eval"]),
    }


def _ensure_column(db, table: str, column: str, definition: str):
    existing = {r[1] for r in db.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def initialize():
    """Create auth & per-user isolation tables and non-destructively migrate legacy rows."""
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY,
          email TEXT UNIQUE,
          password_hash TEXT,
          name TEXT NOT NULL,
          address TEXT NOT NULL DEFAULT '',
          city TEXT NOT NULL,
          diet TEXT NOT NULL,
          allergens TEXT NOT NULL DEFAULT '[]',
          budget INTEGER NOT NULL,
          language TEXT NOT NULL DEFAULT 'English',
          is_eval INTEGER NOT NULL DEFAULT 0,
          created REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
          token_hash TEXT PRIMARY KEY,
          user_id TEXT NOT NULL,
          created REAL NOT NULL,
          expires_at REAL NOT NULL,
          is_eval INTEGER NOT NULL DEFAULT 0,
          FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions(user_id);
        CREATE TABLE IF NOT EXISTS cart_items (
          user_id TEXT NOT NULL,
          dish_id TEXT NOT NULL,
          quantity INTEGER NOT NULL CHECK(quantity >= 1 AND quantity <= 20),
          PRIMARY KEY(user_id, dish_id),
          FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
          FOREIGN KEY(dish_id) REFERENCES dishes(id)
        );
        CREATE TABLE IF NOT EXISTS user_rules (
          user_id TEXT PRIMARY KEY,
          rules TEXT NOT NULL,
          FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS user_state (
          user_id TEXT PRIMARY KEY,
          active_conversation_id TEXT,
          FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)
        # Ensure legacy tables carry user_id for strict per-user isolation.
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "previews" in tables:
            _ensure_column(db, "previews", "user_id", f"TEXT NOT NULL DEFAULT '{LOCAL_GUEST_ID}'")
            db.execute("CREATE INDEX IF NOT EXISTS previews_user_idx ON previews(user_id)")
        if "orders" in tables:
            _ensure_column(db, "orders", "user_id", f"TEXT NOT NULL DEFAULT '{LOCAL_GUEST_ID}'")
            db.execute("CREATE INDEX IF NOT EXISTS orders_user_idx ON orders(user_id, created DESC)")
        if "conversations" in tables:
            _ensure_column(db, "conversations", "user_id", f"TEXT NOT NULL DEFAULT '{LOCAL_GUEST_ID}'")
            db.execute("CREATE INDEX IF NOT EXISTS conversations_user_idx ON conversations(user_id, created DESC)")

        # Migrate legacy single-profile settings row (id=1) into LOCAL_GUEST_ID once.
        if not db.execute("SELECT 1 FROM users WHERE id=?", (LOCAL_GUEST_ID,)).fetchone():
            legacy = None
            if "settings" in tables:
                row = db.execute("SELECT value FROM settings WHERE id=1").fetchone()
                if row:
                    legacy = json.loads(row[0])
            legacy = legacy or {
                "name": "Guest", "city": "Bengaluru", "diet": "veg",
                "allergens": ["peanut"], "budget": 500, "language": "English",
            }
            db.execute(
                "INSERT INTO users(id,email,password_hash,name,address,city,diet,allergens,budget,language,is_eval,created) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,0,?)",
                (LOCAL_GUEST_ID, None, None, legacy.get("name", "Guest"), legacy.get("address", ""),
                 legacy.get("city", "Bengaluru"), legacy.get("diet", "veg"),
                 json.dumps(sorted({canonical(a) for a in legacy.get("allergens", [])})),
                 int(legacy.get("budget", 500)), legacy.get("language", "English"), time.time()),
            )
            if "cart" in tables:
                for crow in db.execute("SELECT dish_id, quantity FROM cart").fetchall():
                    if 1 <= crow["quantity"] <= 20:
                        db.execute("INSERT OR IGNORE INTO cart_items VALUES (?,?,?)",
                                   (LOCAL_GUEST_ID, crow["dish_id"], crow["quantity"]))
            if "settings" in tables:
                rrow = db.execute("SELECT value FROM settings WHERE id=2").fetchone()
                if rrow:
                    db.execute("INSERT OR IGNORE INTO user_rules VALUES (?,?)", (LOCAL_GUEST_ID, rrow[0]))
                crow = db.execute("SELECT value FROM settings WHERE id=3").fetchone()
                if crow:
                    db.execute("INSERT OR IGNORE INTO user_state VALUES (?,?)", (LOCAL_GUEST_ID, crow[0]))
                frow = db.execute("SELECT value FROM settings WHERE id=4").fetchone()
                if frow and "favorites" in tables:
                    db.execute("UPDATE OR IGNORE favorites SET profile_id=? WHERE profile_id=?",
                               (LOCAL_GUEST_ID, frow[0]))
        # Clean up any expired sessions opportunistically.
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))


def issue_token(user_id: str, *, ttl: int | None = None, is_eval: bool = False) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    expires = now + (ttl if ttl is not None else (eval_token_ttl_seconds() if is_eval else session_ttl_seconds()))
    with connect() as db:
        db.execute("INSERT INTO sessions(token_hash,user_id,created,expires_at,is_eval) VALUES (?,?,?,?,?)",
                   (hash_token(token), user_id, now, expires, int(is_eval)))
    return token


def revoke_token(token: str | None):
    if not token:
        return
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (hash_token(token),))


def authenticate_token(token: str | None) -> dict | None:
    if not token or len(token) < 16:
        return None
    digest = hash_token(token)
    with connect() as db:
        row = db.execute(
            "SELECT u.*, s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
            (digest,),
        ).fetchone()
    if not row or row["expires_at"] < time.time():
        return None
    return _row_to_profile(row)


def signup(email: str, password: str, *, name: str = "Guest", address: str = "",
           city: str = "Bengaluru", diet: str = "veg", allergens: list[str] | None = None,
           budget: int = 500, language: str = "English") -> tuple[dict, str]:
    email_norm = (email or "").strip().lower()
    if not EMAIL_RE.match(email_norm):
        raise AuthError("INVALID_INPUT", "Enter a valid email address.", 400)
    if not password or len(password) < 8:
        raise AuthError("INVALID_INPUT", "Password must be at least 8 characters.", 400)
    fields = _normalize_profile_fields(city, diet, allergens, budget, name, address, language)
    uid = f"user-{uuid.uuid4()}"
    with connect() as db:
        if db.execute("SELECT 1 FROM users WHERE email=?", (email_norm,)).fetchone():
            raise AuthError("EMAIL_EXISTS", "An account with this email already exists.", 409)
        db.execute(
            "INSERT INTO users(id,email,password_hash,name,address,city,diet,allergens,budget,language,is_eval,created) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,0,?)",
            (uid, email_norm, hash_password(password), fields["name"], fields["address"],
             fields["city"], fields["diet"], json.dumps(fields["allergens"]),
             fields["budget"], fields["language"], time.time()),
        )
    token = issue_token(uid, is_eval=False)
    return get_user(uid), token


def login(email: str, password: str) -> tuple[dict, str]:
    email_norm = (email or "").strip().lower()
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE email=? AND is_eval=0", (email_norm,)).fetchone()
    if not row or not verify_password(password or "", row["password_hash"]):
        raise AuthError("INVALID_CREDENTIALS", "Invalid email or password.", 401)
    token = issue_token(row["id"], is_eval=False)
    return _row_to_profile(row), token


def guest_session() -> tuple[dict, str]:
    initialize()
    token = issue_token(LOCAL_GUEST_ID, is_eval=False)
    return get_user(LOCAL_GUEST_ID), token


def create_eval_user(diet: str = "veg", allergens: list[str] | None = None,
                     city: str = "Hyderabad", budget: int = 500,
                     address: str = "", name: str = "Eval User",
                     language: str = "English") -> tuple[dict, str]:
    fields = _normalize_profile_fields(city, diet, allergens, budget, name, address, language)
    uid = f"eval-{uuid.uuid4()}"
    with connect() as db:
        db.execute(
            "INSERT INTO users(id,email,password_hash,name,address,city,diet,allergens,budget,language,is_eval,created) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,1,?)",
            (uid, None, None, fields["name"], fields["address"],
             fields["city"], fields["diet"], json.dumps(fields["allergens"]),
             fields["budget"], fields["language"], time.time()),
        )
    token = issue_token(uid, is_eval=True)
    return get_user(uid), token


def get_user(user_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return _row_to_profile(row) if row else None


def update_user_profile(user_id: str, data: dict) -> dict:
    current = get_user(user_id)
    if not current:
        raise AuthError("UNAUTHORIZED", "User not found.", 401)
    fields = _normalize_profile_fields(
        city=data.get("city", current["city"]),
        diet=data.get("diet", current["diet"]),
        allergens=data.get("allergens", current["allergens"]),
        budget=data.get("budget", current["budget"]),
        name=data.get("name", current["name"]),
        address=data.get("address", current["address"]),
        language=data.get("language", current["language"]),
    )
    with connect() as db:
        db.execute(
            "UPDATE users SET name=?, address=?, city=?, diet=?, allergens=?, budget=?, language=? WHERE id=?",
            (fields["name"], fields["address"], fields["city"], fields["diet"],
             json.dumps(fields["allergens"]), fields["budget"], fields["language"], user_id),
        )
        db.execute("DELETE FROM user_rules WHERE user_id=?", (user_id,))
    return get_user(user_id)
