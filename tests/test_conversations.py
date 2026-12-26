import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import catalogue, conversations


class ConversationTests(unittest.TestCase):
    def test_saved_turns_and_selection_survive_new_connections(self):
        scratch = Path(__file__).resolve().parents[1] / "work"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            with patch.object(catalogue, "DATA", Path(tmp)), patch.object(catalogue, "DB", Path(tmp) / "test.db"):
                with catalogue.connect() as db:
                    db.execute("CREATE TABLE settings(id INTEGER PRIMARY KEY, value TEXT)")
                conversations.initialize()
                first = conversations.create()
                conversations.append(first["id"], "Something sweet", {"message": "Here are some desserts."})
                second = conversations.create()
                self.assertEqual(conversations.active()["id"], second["id"])
                restored = conversations.select(first["id"])
                self.assertEqual(restored["turns"][0]["prompt"], "Something sweet")
                self.assertEqual(len(conversations.listing()), 2)


if __name__ == "__main__":
    unittest.main()
