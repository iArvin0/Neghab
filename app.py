import asyncio
import logging
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from telegram import InlineKeyboardMarkup, Update
from telegram.constants import ChatMemberStatus, ChatType
from telegram.error import TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters
from ui import button, text as tr

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("anonchat")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
BASE_DIR = Path(__file__).resolve().parent


def load_local_env():
    path = BASE_DIR / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        os.environ.setdefault(key, value)


load_local_env()
TOKEN = os.getenv("BOT_TOKEN", "")


class RedactToken(logging.Filter):
    def filter(self, record):
        if TOKEN:
            message = record.getMessage()
            if TOKEN in message:
                record.msg = message.replace(TOKEN, "[redacted]")
                record.args = ()
        return True


for handler in logging.getLogger().handlers:
    handler.addFilter(RedactToken())


key_value = os.getenv("DATA_KEY", "")
try:
    CIPHER = Fernet(key_value.encode())
except (ValueError, TypeError):
    CIPHER = None
db_value = os.getenv("DB_PATH", "data/bot.sqlite3")
if os.name == "nt" and db_value.replace("\\", "/") == "/data/bot.sqlite3":
    db_value = "data/bot.sqlite3"
DB_PATH = Path(db_value)
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH
ADMINS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
CHANNEL = os.getenv("REQUIRED_CHANNEL", "").strip()
TTL = max(1, int(os.getenv("MESSAGE_TTL_HOURS", "72"))) * 3600
MAX_BYTES = max(1, int(os.getenv("MAX_MEDIA_MB", "10"))) * 1024 * 1024
RATE_SECONDS = 3
last_sent = {}


@contextmanager
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA secure_delete=ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY, name BLOB NOT NULL, code TEXT UNIQUE NOT NULL,
          created INTEGER NOT NULL, banned INTEGER NOT NULL DEFAULT 0,
          lang TEXT NOT NULL DEFAULT 'fa', inbox_open INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS conversations (
          id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL,
          sender INTEGER NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL,
          UNIQUE(owner,sender), FOREIGN KEY(owner) REFERENCES users(id),
          FOREIGN KEY(sender) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS messages (
          id INTEGER PRIMARY KEY AUTOINCREMENT, conversation INTEGER NOT NULL,
          author INTEGER NOT NULL, kind TEXT NOT NULL, payload BLOB NOT NULL,
          created INTEGER NOT NULL, FOREIGN KEY(conversation) REFERENCES conversations(id));
        CREATE TABLE IF NOT EXISTS reports (
          id INTEGER PRIMARY KEY AUTOINCREMENT, conversation INTEGER NOT NULL,
          reporter INTEGER NOT NULL, reported INTEGER NOT NULL, created INTEGER NOT NULL,
          UNIQUE(conversation,reporter));
        CREATE TABLE IF NOT EXISTS moderation_reports (
          reporter INTEGER NOT NULL, reported INTEGER NOT NULL, created INTEGER NOT NULL,
          PRIMARY KEY(reporter,reported));
        CREATE TABLE IF NOT EXISTS blocks (
          owner INTEGER NOT NULL, blocked INTEGER NOT NULL, PRIMARY KEY(owner,blocked));
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created);
        """)
        columns = {row[1] for row in con.execute("PRAGMA table_info(users)")}
        if "lang" not in columns:
            con.execute("ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT 'fa'")
        if "inbox_open" not in columns:
            con.execute("ALTER TABLE users ADD COLUMN inbox_open INTEGER NOT NULL DEFAULT 1")
        con.execute("INSERT OR IGNORE INTO moderation_reports(reporter,reported,created) SELECT reporter,reported,created FROM reports")
        check = con.execute("SELECT value FROM settings WHERE key='crypto_check'").fetchone()
        try:
            if check:
                if dec(check[0].encode()) != "anonchat-v1":
                    raise InvalidToken
            else:
                sample = con.execute("SELECT name FROM users LIMIT 1").fetchone()
                if sample:
                    dec(sample[0])
                con.execute("INSERT INTO settings(key,value) VALUES('crypto_check',?)", (enc("anonchat-v1").decode(),))
        except InvalidToken as exc:
            raise RuntimeError("DATA_KEY does not match the existing database") from exc


def enc(value):
    return CIPHER.encrypt(value.encode())


def dec(value):
    return CIPHER.decrypt(value).decode()


def get_user(uid):
    with db() as con:
        return con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def active_link(uid, code):
    user = get_user(uid)
    return bool(user and user["code"] == code and not user["banned"])


def lang(uid):
    user = get_user(uid)
    return user["lang"] if user and user["lang"] in ("fa", "en") else "fa"


def t(uid, key, **values):
    return tr(lang(uid), key, **values)


def ensure_user(uid, first_name):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO users(id,name,code,created) VALUES(?,?,?,?)",
                    (uid, enc("کاربر ناشناس"), secrets.token_urlsafe(12), int(time.time())))
        return con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def setting(key, default=""):
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def conversation(cid):
    with db() as con:
        return con.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()


def menu(uid):
    b = lambda key, data, style="primary": button(t(uid, key), data, style)
    return InlineKeyboardMarkup([
        [b("link", "my_link", "success"), b("inbox", "inbox")],
        [b("profile", "profile"), b("safety", "safety")],
        [b("help", "help")],
        *([[b("admin", "admin:menu")]] if uid in ADMINS else []),
    ])


def profile_menu(uid):
    return InlineKeyboardMarkup([
        [button(t(uid, "rename"), "rename"), button(t(uid, "language"), "language")],
        [button(t(uid, "newlink"), "newlink", "danger")],
        [button(t(uid, "back_home"), "home")],
    ])


def safety_menu(uid):
    user = get_user(uid)
    inbox_open = not user or user["inbox_open"]
    return InlineKeyboardMarkup([
        [button(t(uid, "pause_inbox" if inbox_open else "resume_inbox"),
                "pause_inbox" if inbox_open else "resume_inbox", "danger" if inbox_open else "success")],
        [button(t(uid, "blocked"), "blocked"), button(t(uid, "privacy"), "privacy")],
        [button(t(uid, "back_home"), "home")],
    ])


def chat_buttons(cid, uid):
    return InlineKeyboardMarkup([
        [button(t(uid, "reply"), f"reply:{cid}", "success"), button(t(uid, "block"), f"block:{cid}", "danger")],
        [button(t(uid, "report"), f"report:{cid}", "danger"), button(t(uid, "delete"), f"delete:{cid}", "danger")],
    ])


def delete_buttons(cid, uid):
    return InlineKeyboardMarkup([[button(t(uid, "yes"), f"confirm_delete:{cid}", "danger"),
                                  button(t(uid, "no"), f"cancel_delete:{cid}")]])


def delete_conversation(cid, uid):
    with db() as con:
        row = con.execute("SELECT owner,sender FROM conversations WHERE id=?", (cid,)).fetchone()
        if not row or uid not in (row["owner"], row["sender"]):
            return False
        con.execute("DELETE FROM messages WHERE conversation=?", (cid,))
        con.execute("DELETE FROM reports WHERE conversation=?", (cid,))
        con.execute("DELETE FROM conversations WHERE id=?", (cid,))
    # Remove freed pages and truncate WAL so deleted ciphertext is not left in DB files.
    with db() as con:
        con.execute("VACUUM")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return True


def admin_menu(uid):
    return InlineKeyboardMarkup([
        [button(t(uid, "stats"), "admin:stats"), button(t(uid, "broadcast"), "admin:broadcast", "success")],
        [button(t(uid, "reports"), "admin:reports"), button(t(uid, "settings"), "admin:settings")],
        [button(t(uid, "ban_user"), "admin:ban", "danger"), button(t(uid, "unban_user"), "admin:unban", "success")],
        [button(t(uid, "channel"), "admin:channel")],
        [button(t(uid, "back"), "home")],
    ])


async def allowed(update, context):
    uid = update.effective_user.id
    if get_user(uid) and get_user(uid)["banned"]:
        await update.effective_message.reply_text(t(uid, "banned"))
        return False
    required = setting("channel", CHANNEL)
    if required and uid not in ADMINS:
        try:
            member = await context.bot.get_chat_member(required, uid)
            if member.status not in (ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                await update.effective_message.reply_text(t(uid, "join", channel=required))
                return False
        except TelegramError:
            log.exception("Channel membership check failed")
            await update.effective_message.reply_text(t(uid, "join_error"))
            return False
    return True


async def valid_required_channel(bot, channel):
    if not channel:
        return True
    try:
        me = await bot.get_me()
        member = await bot.get_chat_member(channel, me.id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except TelegramError:
        return False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    u = ensure_user(update.effective_user.id, update.effective_user.first_name)
    if not await allowed(update, context):
        return
    context.user_data.clear()
    if context.args:
        code = context.args[0]
        with db() as con:
            target = con.execute("SELECT id,name,inbox_open FROM users WHERE code=? AND banned=0", (code,)).fetchone()
        if not target or target["id"] == u["id"]:
            await update.message.reply_text(t(u["id"], "invalid_link"))
            return
        with db() as con:
            blocked = con.execute("SELECT 1 FROM blocks WHERE owner=? AND blocked=?", (target["id"], u["id"])).fetchone()
        if not target["inbox_open"] or blocked:
            await update.message.reply_text(t(u["id"], "recipient_unavailable"))
            return
        context.user_data["compose_to"] = target["id"]
        context.user_data["compose_code"] = code
        context.user_data.pop("reply_to", None)
        await update.message.reply_text(t(u["id"], "compose", name=dec(target["name"])))
        return
    await update.message.reply_text(t(u["id"], "welcome"), reply_markup=menu(u["id"]))


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    context.user_data.clear()
    uid = update.effective_user.id
    await update.message.reply_text(t(uid, "cancelled"), reply_markup=menu(uid))


async def newlink(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    ensure_user(update.effective_user.id, update.effective_user.first_name)
    if not await allowed(update, context):
        return
    context.user_data.clear()
    await rotate_link(update.effective_user.id, update.message, context)


async def rotate_link(uid, message, context):
    code = secrets.token_urlsafe(12)
    with db() as con:
        con.execute("UPDATE users SET code=? WHERE id=?", (code, uid))
    me = await context.bot.get_me()
    await message.reply_text(t(uid, "new_link", url=f"https://t.me/{me.username}?start={code}"), reply_markup=profile_menu(uid))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type == ChatType.PRIVATE:
        uid = update.effective_user.id
        ensure_user(uid, update.effective_user.first_name)
        context.user_data.clear()
        await update.message.reply_text(t(uid, "help_text", size=MAX_BYTES // 1048576), reply_markup=menu(uid))


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id in ADMINS and update.effective_chat.type == ChatType.PRIVATE:
        context.user_data.clear()
        await update.message.reply_text(t(update.effective_user.id, "admin_title"), reply_markup=admin_menu(update.effective_user.id))


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMINS or update.effective_chat.type != ChatType.PRIVATE:
        return
    args = context.args
    action = update.message.text.split()[0].split("@")[0]
    if action in ("/ban", "/unban") and len(args) == 1 and args[0].isdigit():
        with db() as con:
            cur = con.execute("UPDATE users SET banned=? WHERE id=?", (int(action == "/ban"), int(args[0])))
        await update.message.reply_text(t(update.effective_user.id, "admin_done" if cur.rowcount else "user_missing"))
    elif action == "/channel" and len(args) == 1 and (args[0] == "off" or args[0].startswith("@")):
        value = "" if args[0] == "off" else args[0]
        if not await valid_required_channel(context.bot, value):
            await update.message.reply_text(t(update.effective_user.id, "channel_require_admin"))
            return
        with db() as con:
            con.execute("INSERT INTO settings(key,value) VALUES('channel',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (value,))
        await update.message.reply_text(t(update.effective_user.id, "channel_set"))
    else:
        await update.message.reply_text(t(update.effective_user.id, "admin_commands"))


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if not q.message or q.message.chat.type != ChatType.PRIVATE:
        return
    uid = q.from_user.id
    data = q.data
    if data.startswith("admin:"):
        if uid not in ADMINS:
            return
        if data == "admin:menu":
            context.user_data.clear()
            await q.message.reply_text(t(uid, "admin_title"), reply_markup=admin_menu(uid))
            return
        if data in ("admin:ban", "admin:unban", "admin:channel"):
            context.user_data.clear()
            context.user_data["admin_input"] = data.split(":", 1)[1]
            await q.message.reply_text(t(uid, "admin_channel_prompt" if data == "admin:channel" else "admin_id_prompt"))
            return
        if data == "admin:cancel_broadcast":
            context.user_data.pop("broadcast_draft", None)
            context.user_data.pop("broadcast_token", None)
            await q.message.edit_text(t(uid, "cancelled"))
            return
        if data.startswith("admin:confirm_broadcast:"):
            if data.rsplit(":", 1)[1] != context.user_data.get("broadcast_token"):
                return
            context.user_data.pop("broadcast_token", None)
            draft = context.user_data.pop("broadcast_draft", None)
            if draft:
                with db() as con:
                    ids = [r[0] for r in con.execute("SELECT id FROM users WHERE banned=0")]
                sent = 0
                for target in ids:
                    try:
                        await context.bot.send_message(target, ("📣 پیام مدیریت\n\n" if lang(target) == "fa" else "📣 Admin message\n\n") + draft)
                        sent += 1
                    except TelegramError:
                        pass
                    await asyncio.sleep(0.05)
                await q.message.edit_text(t(uid, "broadcast_done", sent=sent, total=len(ids)))
            return
        if data in ("admin:stats", "admin:reports", "admin:settings"):
            context.user_data.clear()
        with db() as con:
            if data == "admin:stats":
                users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                active = con.execute("SELECT COUNT(DISTINCT author) FROM messages WHERE created>=?", (int(time.time())-86400,)).fetchone()[0]
                chats = con.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
                messages = con.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
                reports = con.execute("SELECT COUNT(*) FROM moderation_reports").fetchone()[0]
                banned = con.execute("SELECT COUNT(*) FROM users WHERE banned=1").fetchone()[0]
                await q.message.reply_text(t(uid, "stats_text", users=users, active=active, chats=chats, messages=messages, reports=reports, banned=banned), reply_markup=admin_menu(uid))
            elif data == "admin:reports":
                rows = con.execute("SELECT reported,COUNT(*) n FROM moderation_reports GROUP BY reported ORDER BY n DESC LIMIT 20").fetchall()
                await q.message.reply_text(t(uid, "reports_title", rows="\n".join(f"{r['reported']} / {r['n']}" for r in rows) or t(uid, "none")), reply_markup=admin_menu(uid))
            elif data == "admin:settings":
                await q.message.reply_text(t(uid, "settings_text", channel=setting("channel", CHANNEL) or t(uid, "off"), size=MAX_BYTES//1048576, ttl=TTL//3600), reply_markup=admin_menu(uid))
            elif data == "admin:broadcast":
                context.user_data.clear()
                context.user_data["broadcast"] = True
                await q.message.reply_text(t(uid, "broadcast_prompt"))
        return
    u = get_user(uid)
    if not u or not await allowed(update, context):
        return
    if data in {"help", "privacy", "language", "newlink", "blocked", "my_link", "rename", "inbox", "pause_inbox", "resume_inbox", "profile", "safety"}:
        context.user_data.clear()
    if data == "home":
        context.user_data.clear()
        await q.message.reply_text(t(uid, "welcome"), reply_markup=menu(uid))
    elif data == "profile":
        await q.message.reply_text(t(uid, "profile_title"), reply_markup=profile_menu(uid))
    elif data == "safety":
        await q.message.reply_text(t(uid, "safety_title"), reply_markup=safety_menu(uid))
    elif data == "help":
        await q.message.reply_text(t(uid, "help_text", size=MAX_BYTES//1048576), reply_markup=InlineKeyboardMarkup([[button(t(uid, "back"), "home")]]))
    elif data == "privacy":
        await q.message.reply_text(t(uid, "privacy_text", ttl=TTL//3600), reply_markup=InlineKeyboardMarkup([[button(t(uid, "back_safety"), "safety")]]))
    elif data == "language":
        await q.message.reply_text(t(uid, "language_text"), reply_markup=InlineKeyboardMarkup([
            [button("🇮🇷 فارسی", "lang:fa", "success"), button("🇬🇧 English", "lang:en", "success")],
            [button(t(uid, "back_profile"), "profile")],
        ]))
    elif data in ("lang:fa", "lang:en"):
        selected = data.split(":", 1)[1]
        with db() as con:
            con.execute("UPDATE users SET lang=? WHERE id=?", (selected, uid))
        await q.message.reply_text(t(uid, "language_set"), reply_markup=profile_menu(uid))
    elif data == "newlink":
        token = secrets.token_hex(6)
        context.user_data["rotate_token"] = token
        await q.message.reply_text(t(uid, "newlink_confirm"), reply_markup=InlineKeyboardMarkup([
            [button(t(uid, "yes"), f"rotate:confirm:{token}", "danger"), button(t(uid, "no"), "rotate:cancel")]
        ]))
    elif data.startswith("rotate:confirm:"):
        if data.rsplit(":", 1)[1] != context.user_data.get("rotate_token"):
            return
        context.user_data.pop("rotate_token", None)
        await q.message.edit_text(t(uid, "admin_done"))
        await rotate_link(uid, q.message, context)
    elif data == "rotate:cancel":
        context.user_data.pop("rotate_token", None)
        await q.message.edit_text(t(uid, "cancelled"))
    elif data in ("pause_inbox", "resume_inbox"):
        enabled = int(data == "resume_inbox")
        with db() as con:
            con.execute("UPDATE users SET inbox_open=? WHERE id=?", (enabled, uid))
        await q.message.reply_text(t(uid, "inbox_resumed" if enabled else "inbox_paused"), reply_markup=safety_menu(uid))
    elif data == "blocked":
        with db() as con:
            ids = [r[0] for r in con.execute("SELECT blocked FROM blocks WHERE owner=? ORDER BY blocked LIMIT 30", (uid,))]
        context.user_data["blocked_ids"] = ids
        if not ids:
            await q.message.reply_text(t(uid, "blocked_empty"), reply_markup=InlineKeyboardMarkup([[button(t(uid, "back_safety"), "safety")]]))
        else:
            rows = [[button(t(uid, "blocked_item", number=i+1) + " · " + t(uid, "unblock"), f"unblock:{i}", "success")] for i in range(len(ids))]
            rows.append([button(t(uid, "back_safety"), "safety")])
            await q.message.reply_text(t(uid, "blocked"), reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("unblock:"):
        index = data.split(":", 1)[1]
        ids = context.user_data.get("blocked_ids", [])
        if index.isdigit() and int(index) < len(ids):
            with db() as con:
                con.execute("DELETE FROM blocks WHERE owner=? AND blocked=?", (uid, ids[int(index)]))
            await q.message.reply_text(t(uid, "unblocked_done"), reply_markup=safety_menu(uid))
    elif data == "my_link":
        me = await context.bot.get_me()
        await q.message.reply_text(t(uid, "my_link", name=dec(u["name"]), url=f"https://t.me/{me.username}?start={u['code']}"), reply_markup=InlineKeyboardMarkup([
            [button(t(uid, "newlink"), "newlink", "danger"), button(t(uid, "back_profile"), "profile")]
        ]))
    elif data == "rename":
        context.user_data["rename"] = True
        await q.message.reply_text(t(uid, "rename_prompt"))
    elif data == "inbox":
        with db() as con:
            rows = con.execute("SELECT id,updated FROM conversations WHERE owner=? OR sender=? ORDER BY updated DESC LIMIT 20", (uid, uid)).fetchall()
        if not rows:
            await q.message.reply_text(t(uid, "empty_inbox"), reply_markup=menu(uid))
        else:
            for row in rows:
                await q.message.reply_text(t(uid, "chat", cid=row["id"]), reply_markup=chat_buttons(row["id"], uid))
    elif ":" in data:
        action, raw = data.split(":", 1)
        if not raw.isdigit():
            return
        cid = int(raw)
        chat = conversation(cid)
        if not chat or uid not in (chat["owner"], chat["sender"]):
            return
        other = chat["sender"] if uid == chat["owner"] else chat["owner"]
        if action == "reply":
            context.user_data.clear()
            context.user_data["reply_to"] = cid
            await q.message.reply_text(t(uid, "reply_prompt"))
        elif action == "block":
            context.user_data.clear()
            with db() as con:
                con.execute("INSERT OR IGNORE INTO blocks(owner,blocked) VALUES(?,?)", (uid, other))
            await q.message.reply_text(t(uid, "blocked_done"), reply_markup=menu(uid))
        elif action == "report":
            context.user_data.clear()
            with db() as con:
                con.execute("INSERT OR IGNORE INTO reports(conversation,reporter,reported,created) VALUES(?,?,?,?)", (cid, uid, other, int(time.time())))
                con.execute("INSERT OR IGNORE INTO moderation_reports(reporter,reported,created) VALUES(?,?,?)", (uid, other, int(time.time())))
                con.execute("INSERT OR IGNORE INTO blocks(owner,blocked) VALUES(?,?)", (uid, other))
            await q.message.reply_text(t(uid, "report_done"), reply_markup=menu(uid))
        elif action == "delete":
            context.user_data.clear()
            await q.message.reply_text(t(uid, "delete_prompt"), reply_markup=delete_buttons(cid, uid))
        elif action == "cancel_delete":
            await q.message.edit_text(t(uid, "delete_cancel"))
        elif action == "confirm_delete":
            if delete_conversation(cid, uid):
                if context.user_data.get("reply_to") == cid:
                    context.user_data.pop("reply_to", None)
                await q.message.edit_text(t(uid, "delete_done"))
            else:
                await q.message.edit_text(t(uid, "chat_missing"))


async def deliver(bot, recipient, kind, payload, cid, label):
    markup = chat_buttons(cid, recipient)
    if kind == "text":
        await bot.send_message(recipient, f"{label}\n\n{payload}", reply_markup=markup, protect_content=True, disable_web_page_preview=True)
    elif kind == "photo":
        await bot.send_photo(recipient, payload, caption=label, reply_markup=markup, protect_content=True)
    elif kind == "voice":
        await bot.send_voice(recipient, payload, caption=label, reply_markup=markup, protect_content=True)
    elif kind == "animation":
        await bot.send_animation(recipient, payload, caption=label, reply_markup=markup, protect_content=True)
    elif kind == "gif_document":
        await bot.send_document(recipient, payload, caption=label, reply_markup=markup, protect_content=True)
    elif kind == "sticker":
        await bot.send_sticker(recipient, payload, reply_markup=markup, protect_content=True)


def classify_message(msg):
    if msg.text:
        if len(msg.text) > 4000:
            return None, None, "text_long"
        return "text", msg.text, None
    if msg.photo:
        media = msg.photo[-1]
        if media.file_size is None or media.file_size > MAX_BYTES:
            return None, None, "photo_large"
        return "photo", media.file_id, None
    if msg.voice:
        if msg.voice.file_size is None or msg.voice.file_size > MAX_BYTES:
            return None, None, "voice_large"
        return "voice", msg.voice.file_id, None
    if msg.animation:
        if msg.animation.file_size is None or msg.animation.file_size > MAX_BYTES:
            return None, None, "gif_large"
        return "animation", msg.animation.file_id, None
    if msg.document and msg.document.mime_type == "image/gif":
        if msg.document.file_size is None or msg.document.file_size > MAX_BYTES:
            return None, None, "gif_large"
        return "gif_document", msg.document.file_id, None
    if msg.sticker:
        if msg.sticker.file_size is not None and msg.sticker.file_size > MAX_BYTES:
            return None, None, "sticker_large"
        return "sticker", msg.sticker.file_id, None
    return None, None, "unsupported"


async def incoming(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    uid = update.effective_user.id
    if not get_user(uid):
        ensure_user(uid, update.effective_user.first_name)
    if not await allowed(update, context):
        return
    msg = update.message
    if (msg.forward_origin or msg.external_reply) and (context.user_data.get("reply_to") or context.user_data.get("compose_to")):
        await msg.reply_text(t(uid, "forward_rejected"))
        return
    admin_input = context.user_data.get("admin_input") if uid in ADMINS else None
    if admin_input:
        value = (msg.text or "").strip()
        if admin_input in ("ban", "unban"):
            if not value.isdigit():
                await msg.reply_text(t(uid, "admin_invalid_id"))
                return
            with db() as con:
                cur = con.execute("UPDATE users SET banned=? WHERE id=?", (int(admin_input == "ban"), int(value)))
            await msg.reply_text(t(uid, "admin_done" if cur.rowcount else "user_missing"), reply_markup=admin_menu(uid))
        elif admin_input == "channel":
            if value != "off" and not re.fullmatch(r"@[A-Za-z0-9_]{5,32}", value):
                await msg.reply_text(t(uid, "admin_invalid_channel"))
                return
            if not await valid_required_channel(context.bot, "" if value == "off" else value):
                await msg.reply_text(t(uid, "channel_require_admin"))
                return
            with db() as con:
                con.execute("INSERT INTO settings(key,value) VALUES('channel',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", ("" if value == "off" else value,))
            await msg.reply_text(t(uid, "channel_set"), reply_markup=admin_menu(uid))
        context.user_data.pop("admin_input", None)
        return
    if context.user_data.pop("rename", False):
        name = (msg.text or "").strip()
        if not 2 <= len(name) <= 32 or "\n" in name or re.search(r"[\x00-\x1f]", name):
            context.user_data["rename"] = True
            await msg.reply_text(t(uid, "rename_invalid"))
            return
        with db() as con:
            con.execute("UPDATE users SET name=? WHERE id=?", (enc(name), uid))
        await msg.reply_text(t(uid, "renamed"), reply_markup=profile_menu(uid))
        return
    if context.user_data.pop("broadcast", False):
        if uid not in ADMINS or not msg.text:
            context.user_data["broadcast"] = True
            await msg.reply_text(t(uid, "broadcast_only_text"))
            return
        if len(msg.text) > 3500:
            context.user_data["broadcast"] = True
            await msg.reply_text(t(uid, "broadcast_long"))
            return
        with db() as con:
            count = con.execute("SELECT COUNT(*) FROM users WHERE banned=0").fetchone()[0]
        context.user_data["broadcast_draft"] = msg.text
        token = secrets.token_hex(6)
        context.user_data["broadcast_token"] = token
        await msg.reply_text(t(uid, "broadcast_confirm", count=count, text=msg.text), reply_markup=InlineKeyboardMarkup([
            [button(t(uid, "confirm_send"), f"admin:confirm_broadcast:{token}", "success"), button(t(uid, "no"), "admin:cancel_broadcast", "danger")]
        ]))
        return
    cid = context.user_data.get("reply_to")
    target = context.user_data.get("compose_to")
    if cid:
        chat = conversation(cid)
        if not chat or uid not in (chat["owner"], chat["sender"]):
            context.user_data.pop("reply_to", None)
            await msg.reply_text(t(uid, "chat_missing"))
            return
        target = chat["sender"] if uid == chat["owner"] else chat["owner"]
    elif not target:
        await msg.reply_text(t(uid, "no_context"), reply_markup=menu(uid))
        return
    if not cid:
        if not active_link(target, context.user_data.get("compose_code")):
            context.user_data.pop("compose_to", None)
            context.user_data.pop("compose_code", None)
            await msg.reply_text(t(uid, "link_expired"), reply_markup=menu(uid))
            return
    recipient_user = get_user(target)
    if not recipient_user or recipient_user["banned"] or not recipient_user["inbox_open"]:
        await msg.reply_text(t(uid, "recipient_unavailable"))
        return
    now = time.time()
    if now - last_sent.get(uid, 0) < RATE_SECONDS:
        await msg.reply_text(t(uid, "slow_down"))
        return
    kind, payload, error = classify_message(msg)
    if error:
        await msg.reply_text(t(uid, error))
        return
    with db() as con:
        if con.execute("SELECT 1 FROM blocks WHERE owner=? AND blocked=?", (target, uid)).fetchone():
            await msg.reply_text(t(uid, "blocked_target"))
            return
        if not cid:
            row = con.execute("SELECT id FROM conversations WHERE owner=? AND sender=?", (target, uid)).fetchone()
            if row:
                cid = row[0]
            else:
                cid = con.execute("INSERT INTO conversations(owner,sender,created,updated) VALUES(?,?,?,?)", (target, uid, int(now), int(now))).lastrowid
        con.execute("INSERT INTO messages(conversation,author,kind,payload,created) VALUES(?,?,?,?,?)", (cid, uid, kind, enc(payload), int(now)))
        con.execute("UPDATE conversations SET updated=? WHERE id=?", (int(now), cid))
    last_sent[uid] = now
    label = t(target, "new_reply" if context.user_data.get("reply_to") else "new_message", cid=cid)
    try:
        await deliver(context.bot, target, kind, payload, cid, label)
        await msg.reply_text(t(uid, "sent"), reply_markup=chat_buttons(cid, uid))
    except TelegramError:
        await msg.reply_text(t(uid, "delivery_failed"))


def purge_expired():
    cutoff = int(time.time()) - TTL
    with db() as con:
        deleted = con.execute("DELETE FROM messages WHERE created<?", (cutoff,)).rowcount
    if deleted:
        with db() as con:
            con.execute("VACUUM")
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return deleted


async def cleanup(context: ContextTypes.DEFAULT_TYPE):
    purge_expired()


def main():
    missing = []
    if not TOKEN or TOKEN == "replace_me":
        missing.append("BOT_TOKEN: paste the token from BotFather into .env")
    if CIPHER is None:
        missing.append("DATA_KEY: generate a Fernet key; see README.md")
    if not ADMINS or 123456789 in ADMINS:
        missing.append("ADMIN_IDS: replace 123456789 with your numeric Telegram user ID")
    if missing:
        raise SystemExit("Complete .env before starting Neghab:\n- " + "\n- ".join(missing))
    init_db()
    purge_expired()
    app = Application.builder().token(TOKEN).build()
    if app.job_queue is None:
        raise SystemExit("Install python-telegram-bot[job-queue] with: pip install -r requirements.txt")
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("newlink", newlink))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("admin", admin))
    for name in ("ban", "unban", "channel"):
        app.add_handler(CommandHandler(name, admin_command))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, incoming))
    app.job_queue.run_repeating(cleanup, interval=3600, first=60)
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
