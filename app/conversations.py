"""Persistent conversations for the application's single local profile."""
import json
import time
import uuid

from .catalogue import connect


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS conversation_turns(
          id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
          prompt TEXT NOT NULL, reply TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS conversation_turns_conversation
          ON conversation_turns(conversation_id, id);
        """)


def create():
    ident = str(uuid.uuid4())
    with connect() as db:
        db.execute("INSERT INTO conversations VALUES (?,?)", (ident, time.time()))
        db.execute("INSERT OR REPLACE INTO settings VALUES (3,?)", (ident,))
    return {"id": ident, "turns": []}


def active():
    with connect() as db:
        row = db.execute("SELECT id FROM conversations WHERE id=(SELECT value FROM settings WHERE id=3)").fetchone()
    if not row:
        return create()
    with connect() as db:
        turns = db.execute("SELECT prompt, reply FROM conversation_turns WHERE conversation_id=? ORDER BY id",
                           (row["id"],)).fetchall()
    return {"id": row["id"], "turns": [{"prompt": t["prompt"], "reply": json.loads(t["reply"])} for t in turns]}


def listing():
    with connect() as db:
        rows = db.execute("""SELECT c.id, c.created, (SELECT prompt FROM conversation_turns t
          WHERE t.conversation_id=c.id ORDER BY t.id LIMIT 1) AS title
          FROM conversations c ORDER BY c.created DESC""").fetchall()
    return [dict(row) for row in rows]


def select(ident):
    with connect() as db:
        if not db.execute("SELECT 1 FROM conversations WHERE id=?", (ident,)).fetchone():
            return None
        db.execute("INSERT OR REPLACE INTO settings VALUES (3,?)", (ident,))
    return active()


def append(ident, prompt, reply):
    with connect() as db:
        if db.execute("SELECT 1 FROM conversations WHERE id=?", (ident,)).fetchone():
            db.execute("INSERT INTO conversation_turns(conversation_id,prompt,reply) VALUES (?,?,?)",
                       (ident, prompt, json.dumps(reply, ensure_ascii=False)))
