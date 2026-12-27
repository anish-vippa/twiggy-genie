"""Persistent conversations isolated per authenticated user."""
import json
import time
import uuid

from .auth import LOCAL_GUEST_ID, current_user_id
from .catalogue import connect


def _uid():
    return current_user_id.get() or LOCAL_GUEST_ID


def _use_multiuser(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone())


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS conversations(
          id TEXT PRIMARY KEY, created REAL NOT NULL, user_id TEXT NOT NULL DEFAULT 'local-guest');
        CREATE TABLE IF NOT EXISTS conversation_turns(
          id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
          prompt TEXT NOT NULL, reply TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS conversation_turns_conversation
          ON conversation_turns(conversation_id, id);
        """)
        existing = {r[1] for r in db.execute("PRAGMA table_info(conversations)").fetchall()}
        if "user_id" not in existing:
            db.execute(f"ALTER TABLE conversations ADD COLUMN user_id TEXT NOT NULL DEFAULT '{LOCAL_GUEST_ID}'")


def create():
    uid = _uid()
    ident = str(uuid.uuid4())
    with connect() as db:
        db.execute("INSERT INTO conversations(id,created,user_id) VALUES (?,?,?)", (ident, time.time(), uid))
        if _use_multiuser(db):
            db.execute("INSERT OR REPLACE INTO user_state(user_id,active_conversation_id) VALUES (?,?)",
                       (uid, ident))
        else:
            db.execute("INSERT OR REPLACE INTO settings VALUES (3,?)", (ident,))
    return {"id": ident, "turns": []}


def active():
    uid = _uid()
    with connect() as db:
        if _use_multiuser(db):
            row = db.execute(
                "SELECT c.id FROM conversations c JOIN user_state u ON u.active_conversation_id=c.id "
                "WHERE u.user_id=? AND c.user_id=?", (uid, uid)).fetchone()
        else:
            row = db.execute(
                "SELECT id FROM conversations WHERE id=(SELECT value FROM settings WHERE id=3)").fetchone()
    if not row:
        return create()
    with connect() as db:
        turns = db.execute("SELECT prompt, reply FROM conversation_turns WHERE conversation_id=? ORDER BY id",
                           (row["id"],)).fetchall()
    return {"id": row["id"], "turns": [{"prompt": t["prompt"], "reply": json.loads(t["reply"])} for t in turns]}


def listing():
    uid = _uid()
    with connect() as db:
        rows = db.execute("""SELECT c.id, c.created, (SELECT prompt FROM conversation_turns t
          WHERE t.conversation_id=c.id ORDER BY t.id LIMIT 1) AS title
          FROM conversations c WHERE c.user_id=? ORDER BY c.created DESC""", (uid,)).fetchall()
    return [dict(row) for row in rows]


def select(ident):
    uid = _uid()
    with connect() as db:
        if not db.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?", (ident, uid)).fetchone():
            return None
        if _use_multiuser(db):
            db.execute("INSERT OR REPLACE INTO user_state(user_id,active_conversation_id) VALUES (?,?)",
                       (uid, ident))
        else:
            db.execute("INSERT OR REPLACE INTO settings VALUES (3,?)", (ident,))
    return active()


def append(ident, prompt, reply):
    uid = _uid()
    with connect() as db:
        if db.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?", (ident, uid)).fetchone():
            db.execute("INSERT INTO conversation_turns(conversation_id,prompt,reply) VALUES (?,?,?)",
                       (ident, prompt, json.dumps(reply, ensure_ascii=False)))
