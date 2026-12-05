import os
import logging
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from cryptography.fernet import Fernet

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BOT_TOKEN", "123456:TEST")
os.environ.setdefault("DATA_KEY", Fernet.generate_key().decode())
import app  # noqa: E402
from ui import STRINGS  # noqa: E402


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        app.DB_PATH = Path(self.temp.name) / "test.sqlite3"
        app.init_db()
        app.ensure_user(1, "Private Real Name")
        app.ensure_user(2, "Other Real Name")

    def tearDown(self):
        self.temp.cleanup()

    def test_default_name_and_localized_colored_buttons(self):
        self.assertEqual(app.dec(app.get_user(1)["name"]), "کاربر ناشناس")
        self.assertEqual(app.menu(1).to_dict()["inline_keyboard"][0][0]["style"], "success")
        with app.db() as con:
            con.execute("UPDATE users SET lang='en' WHERE id=1")
        self.assertIn("My link", app.menu(1).to_dict()["inline_keyboard"][0][0]["text"])
        self.assertIn("Profile", app.menu(1).to_dict()["inline_keyboard"][1][0]["text"])
        self.assertEqual(len(app.menu(1).to_dict()["inline_keyboard"]), 3 + int(1 in app.ADMINS))
        self.assertEqual(app.chat_buttons(8, 1).to_dict()["inline_keyboard"][0][1]["style"], "danger")

    def test_translation_keys_and_docker_sources(self):
        self.assertEqual(set(STRINGS["fa"]), set(STRINGS["en"]))
        self.assertGreaterEqual(logging.getLogger("httpx").level, logging.WARNING)
        record = logging.LogRecord("test", logging.ERROR, __file__, 1, "request " + app.TOKEN, (), None)
        app.RedactToken().filter(record)
        self.assertNotIn(app.TOKEN, record.getMessage())
        root = Path(__file__).resolve().parents[1]
        dockerfile = (root / "Dockerfile").read_text()
        self.assertIn("COPY app.py ui.py", dockerfile)
        self.assertIn(".env", (root / ".dockerignore").read_text())

    def test_inbox_pause_is_saved(self):
        with app.db() as con:
            con.execute("UPDATE users SET inbox_open=0 WHERE id=1")
        self.assertEqual(app.get_user(1)["inbox_open"], 0)
        self.assertIn("ادامهٔ دریافت", app.safety_menu(1).to_dict()["inline_keyboard"][0][0]["text"])

    def test_profile_and_safety_buttons_are_grouped(self):
        labels = lambda markup: [button["text"] for row in markup.to_dict()["inline_keyboard"] for button in row]
        main = labels(app.menu(1))
        profile = labels(app.profile_menu(1))
        safety = labels(app.safety_menu(1))
        self.assertFalse(any("مسدودشده‌ها" in label for label in main))
        self.assertFalse(any("تغییر نام" in label for label in main))
        self.assertTrue(any("تغییر نام" in label for label in profile))
        self.assertTrue(any("مسدودشده‌ها" in label for label in safety))

    def test_rotating_link_invalidates_open_compose_session(self):
        old_code = app.get_user(1)["code"]
        self.assertTrue(app.active_link(1, old_code))
        with app.db() as con:
            con.execute("UPDATE users SET code='new-secret' WHERE id=1")
        self.assertFalse(app.active_link(1, old_code))
        self.assertTrue(app.active_link(1, "new-secret"))

    def test_expired_messages_are_removed(self):
        old = int(time.time()) - app.TTL - 1
        with app.db() as con:
            cid = con.execute("INSERT INTO conversations(owner,sender,created,updated) VALUES(1,2,?,?)", (old, old)).lastrowid
            con.execute("INSERT INTO messages(conversation,author,kind,payload,created) VALUES(?,?,?,?,?)", (cid, 2, "text", app.enc("expired"), old))
        self.assertEqual(app.purge_expired(), 1)
        with app.db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 0)

    def test_wrong_key_is_rejected_before_serving_users(self):
        original = app.CIPHER
        app.CIPHER = Fernet(Fernet.generate_key())
        try:
            with self.assertRaisesRegex(RuntimeError, "DATA_KEY"):
                app.init_db()
        finally:
            app.CIPHER = original

    def test_delete_chat_requires_membership_and_preserves_moderation_signal(self):
        now = int(time.time())
        with app.db() as con:
            cid = con.execute("INSERT INTO conversations(owner,sender,created,updated) VALUES(1,2,?,?)", (now, now)).lastrowid
            con.execute("INSERT INTO messages(conversation,author,kind,payload,created) VALUES(?,?,?,?,?)", (cid, 2, "text", app.enc("secret"), now))
            con.execute("INSERT INTO reports(conversation,reporter,reported,created) VALUES(?,?,?,?)", (cid, 1, 2, now))
            con.execute("INSERT INTO moderation_reports(reporter,reported,created) VALUES(?,?,?)", (1, 2, now))
        self.assertFalse(app.delete_conversation(cid, 3))
        self.assertTrue(app.delete_conversation(cid, 1))
        with app.db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 0)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 0)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM moderation_reports").fetchone()[0], 1)

    def test_sticker_and_gif_are_classified_without_accepting_other_files(self):
        base = dict(text=None, photo=None, voice=None, animation=None, document=None, sticker=None)
        sticker = SimpleNamespace(**(base | {"sticker": SimpleNamespace(file_id="sticker-id", file_size=None)}))
        self.assertEqual(app.classify_message(sticker), ("sticker", "sticker-id", None))
        animation = SimpleNamespace(**(base | {"animation": SimpleNamespace(file_id="gif-id", file_size=1000)}))
        self.assertEqual(app.classify_message(animation), ("animation", "gif-id", None))
        gif_file = SimpleNamespace(**(base | {"document": SimpleNamespace(file_id="document-gif", mime_type="image/gif", file_size=1000)}))
        self.assertEqual(app.classify_message(gif_file), ("gif_document", "document-gif", None))
        other_file = SimpleNamespace(**(base | {"document": SimpleNamespace(file_id="pdf", mime_type="application/pdf", file_size=1000)}))
        self.assertEqual(app.classify_message(other_file)[2], "unsupported")

    def test_gif_size_limit(self):
        msg = SimpleNamespace(text=None, photo=None, voice=None, animation=SimpleNamespace(file_id="big", file_size=app.MAX_BYTES + 1), document=None, sticker=None)
        self.assertEqual(app.classify_message(msg)[2], "gif_large")




if __name__ == "__main__":
    unittest.main()
