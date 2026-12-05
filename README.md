# 🎭 Neghab

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
![Tests: 10 passing](https://img.shields.io/badge/tests-10%20passing-brightgreen)
### Anonymous links. Real conversations. Private identities.

Create a personal Telegram link, receive anonymous messages, and reply without showing either person's Telegram account to the other. Neghab has a Persian/English interface and an admin panel inside Telegram.

**English · [فارسی](#فارسی)**

[Features](#features) · [How it works](#how-it-works) · [Installation](#installation) · [Configuration](#configuration) · [Security](#security-and-privacy) · [Testing](#testing)

> **Project status:** The automated core suite passes (10 tests). Live two-account Telegram delivery and Docker deployment have not been verified in this workspace. This is a Bot API relay, **not end-to-end encryption**.

## Features

| For users | For administrators |
| --- | --- |
| Random personal link and link rotation | In-chat statistics and report counts |
| Two-way text, photo, voice, GIF and sticker chats | Ban and unban users |
| Persian/English UI and editable display name | Required-channel membership setting |
| Grouped Profile and Safety menus | Preview and confirm broadcasts |
| Pause inbox, block and unblock senders | Message and media limits from environment settings |
| Report abuse and delete a chat with confirmation | Moderation counts without message-content access in the panel |

The bot accepts Telegram animations and `image/gif` documents as GIFs. Other files and videos are unsupported. The default media cap is 10 MiB. Stickers are delivered as a single protected message with chat controls.

## How it works

```mermaid
flowchart LR
    A[Sender] -->|Personal deep link| T[Telegram]
    O[Link owner] <--> T
    T <--> B[Neghab bot]
    B <--> D[(SQLite)]
    B -->|Anonymous relay| T
```

Each user receives a random `t.me/YourBot?start=...` link. A visitor starts the bot, sends a supported message, and the owner receives it with Reply, Block, Report and Delete chat buttons. Replies travel through the bot. Rotating a link invalidates sessions opened with the old code; existing conversations can still receive replies unless the recipient pauses their inbox or blocks the sender.

### Menu layout

```text
Main menu
├─ My link
├─ Chats → Reply / Block / Report / Delete chat
├─ Profile → Change name / Language / New link
├─ Safety & settings → Pause inbox / Blocked users / Privacy
├─ Help
└─ Admin panel (configured admins only)
```

## Installation

Requirements: Python 3.12+ or Docker Compose, a BotFather token, your numeric Telegram user ID, and a generated Fernet key. Create the bot with [BotFather](https://t.me/BotFather).

1. Copy the example configuration. In PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

   On Linux/macOS, use `cp .env.example .env`. Do not overwrite an existing `.env`.

2. Generate a key and put its output in `DATA_KEY`:

   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

3. Set `BOT_TOKEN` and replace the sample `ADMIN_IDS=123456789` with **your own numeric Telegram user ID**. Keep `.env` private and back up the key separately from the database.

### Docker Compose

```bash
docker compose up -d --build
docker compose logs --tail=100 bot
```

Compose stores SQLite in a named volume at `/data/bot.sqlite3`. The bot uses long polling, so it needs no inbound port. Do not run two polling instances with the same token.

### Native Python / Windows PowerShell

```powershell
python -m pip install -r requirements.txt
python app.py
```

The bot loads `.env` automatically. Direct runs store SQLite in `data/bot.sqlite3`; the old Windows value `/data/bot.sqlite3` is mapped to that local path. Keep the encryption key when upgrading an existing database.

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `BOT_TOKEN` | BotFather token | Required |
| `ADMIN_IDS` | Comma-separated numeric admin IDs | Required; replace sample |
| `DATA_KEY` | Fernet key for stored content | Required |
| `DB_PATH` | SQLite database path | `data/bot.sqlite3` |
| `REQUIRED_CHANNEL` | Initial required public channel, such as `@channel` | Empty |
| `MESSAGE_TTL_HOURS` | Retention of stored messages | `72` |
| `MAX_MEDIA_MB` | Photo, voice, GIF and sticker size cap | `10` |

The bot must be an administrator of a required channel before the setting can be enabled in the admin panel. Environment values such as the TTL and media cap are read at startup.

## Administration and commands

| Command | Action |
| --- | --- |
| `/start` | Open the menu or a shared personal link |
| `/help` | Show the user guide |
| `/cancel` | Exit message entry |
| `/newlink` | Rotate your personal link |
| `/admin` | Open the admin panel for configured admins |
| `/ban ID`, `/unban ID` | Admin shortcuts for user access |
| `/channel @channel`, `/channel off` | Admin shortcuts for required membership |

The admin panel shows user/chat/message counts, active senders in the last 24 hours, and report counts. Broadcasts require a preview and confirmation. The panel does not display message contents.

## Security and privacy

- Partners do not see each other's Telegram ID or account name. A generic display name is used until the owner chooses one. Users can still identify themselves in their own text, images or sticker packs.
- Text, display names and media file IDs are encrypted with Fernet before storage in SQLite. Numeric Telegram IDs and routing/moderation metadata remain in the database so the bot can deliver messages and manage abuse. Media files remain on Telegram.
- Forwarded messages are rejected during anonymous sending. Outgoing messages use Telegram's `protect_content`; this limits normal forwarding/saving but cannot prevent screenshots or other copies.
- Stored message records expire after the configured TTL. Deleting a chat removes its stored content and conversation for both participants, while minimal report counts remain for moderation. Delivered Telegram messages and external backups are unaffected.
- The bot and Telegram process each message. This is **not end-to-end encryption**. Anyone with both the SQLite database and `DATA_KEY` can read its encrypted fields. Losing the key makes those fields unreadable.
- Each user can send one message every three seconds. This in-memory rate limit resets on process restart. The bot does not support arbitrary documents or video.

## Testing

```bash
python -m unittest discover -s tests -v
docker compose config
```

The 10 automated tests cover localized menus, media classification, encrypted-key checks, link rotation, message expiry, and deletion authorization. They do **not** prove live Telegram delivery or a successful Docker build. Before deployment, use two test accounts to check links, replies, GIFs, stickers, blocks, inbox pause and chat deletion. Keep `.env`, `data/` and SQLite files out of commits; `.gitignore` and `.dockerignore` exclude them.

## Project structure

```text
app.py              Bot handlers, persistence and admin actions
ui.py               Persian/English text and button styles
tests/              Automated core checks
Dockerfile          Non-root Python image
docker-compose.yml  Bot service and persistent volume
.env.example        Configuration template (no real secrets)
```

---

## فارسی

### دربارهٔ نقاب

نقاب یک بات تلگرام برای گفتگوی ناشناس دوطرفه است. هر کاربر لینک شخصی تصادفی می‌سازد؛ دیگران با آن لینک پیام می‌فرستند و صاحب لینک از داخل بات پاسخ می‌دهد، بدون اینکه شناسهٔ تلگرام طرفین به هم نمایش داده شود. رابط کاربر و پنل ادمین فارسی و انگلیسی هستند.

> **وضعیت پروژه:** ۱۰ آزمون خودکار هسته موفق‌اند. ارسال واقعی میان دو حساب تلگرام و اجرای Docker در این محیط هنوز تأیید نشده‌اند. نقاب رمزگذاری سرتاسری ندارد.

### قابلیت‌ها

| کاربران | ادمین‌ها |
| --- | --- |
| لینک تصادفی و امکان تعویض آن | آمار و تعداد گزارش‌ها در خود تلگرام |
| گفتگوی دوطرفه با متن، عکس، ویس، گیف و استیکر | مسدودسازی و رفع مسدودی کاربران |
| نام نمایشی و انتخاب زبان فارسی/انگلیسی | تنظیم عضویت اجباری کانال |
| منوی پروفایل و امنیت | پیام همگانی با پیش‌نمایش و تأیید |
| توقف دریافت و مدیریت افراد مسدودشده | محدودیت حجم و عمر پیام از تنظیمات محیطی |
| گزارش تخلف و حذف گفتگو با تأیید | آمار گزارش بدون دیدن متن گفتگو در پنل |

گیف تلگرام و سند با نوع `image/gif` پذیرفته می‌شوند. ویدیو و فایل‌های دیگر پشتیبانی نمی‌شوند. سقف پیش‌فرض رسانه ۱۰ مگابایت است.

### روند کار و منو

کاربر از «لینک من» نشانی `t.me/YourBot?start=...` می‌گیرد. فرستنده بات را شروع می‌کند و پیام می‌فرستد. گیرنده دکمه‌های پاسخ، مسدودسازی، گزارش و حذف گفتگو را می‌بیند. لینک جدید، نشست‌های بازشده با لینک قبلی را نامعتبر می‌کند؛ گفتگوهای موجود تا زمانی که دریافت متوقف یا فرستنده مسدود نشده باشد، امکان پاسخ دارند.

```text
منوی اصلی
├─ لینک من
├─ گفتگوها → پاسخ / مسدود / گزارش / حذف گفتگو
├─ پروفایل → تغییر نام / زبان / لینک جدید
├─ امنیت و تنظیمات → توقف دریافت / مسدودشده‌ها / حریم خصوصی
├─ راهنما
└─ پنل ادمین (فقط ادمین‌های تنظیم‌شده)
```

### نصب و اجرا

به Python 3.12 یا جدیدتر، یا Docker Compose نیاز دارید. بات و توکن را از [BotFather](https://t.me/BotFather) بگیرید. فایل نمونه را کپی کنید، کلید بسازید و در `.env` مقدارهای `BOT_TOKEN`، `ADMIN_IDS` و `DATA_KEY` را تنظیم کنید:

```powershell
Copy-Item .env.example .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

خروجی دستور دوم را در `DATA_KEY` بگذارید. شناسهٔ نمونهٔ `123456789` را با شناسهٔ عددی حساب خودتان جایگزین کنید. اگر `.env` قبلاً وجود دارد، دوباره روی آن کپی نکنید. توکن و کلید را در GitHub یا چت منتشر نکنید.

**اجرای مستقیم در PowerShell:**

```powershell
python -m pip install -r requirements.txt
python app.py
```

**اجرای کانتینری:**

```bash
docker compose up -d --build
docker compose logs --tail=100 bot
```

فایل `.env` خودکار خوانده می‌شود. اجرای مستقیم از `data/bot.sqlite3` استفاده می‌کند و Docker پایگاه داده را در volume نگه می‌دارد. یک توکن را هم‌زمان در دو نمونهٔ polling اجرا نکنید.

### تنظیمات و فرمان‌ها

متغیرهای `.env` عبارت‌اند از `BOT_TOKEN`، `ADMIN_IDS`، `DATA_KEY`، `DB_PATH`، `REQUIRED_CHANNEL`، `MESSAGE_TTL_HOURS` و `MAX_MEDIA_MB`. مقدار پیش‌فرض عمر پیام ۷۲ ساعت و سقف رسانه ۱۰ مگابایت است. بات باید پیش از فعال‌کردن عضویت اجباری، ادمین کانال باشد.

`/start` منو یا لینک شخصی را باز می‌کند؛ `/help` راهنما را نشان می‌دهد؛ `/cancel` حالت نوشتن را لغو می‌کند؛ `/newlink` لینک را عوض می‌کند. ادمین با `/admin` پنل را می‌بیند و می‌تواند از `/ban ID`، `/unban ID`، `/channel @channel` و `/channel off` هم استفاده کند. پیام همگانی پیش از ارسال، پیش‌نمایش و دکمهٔ تأیید دارد.

### امنیت و حریم خصوصی

- نام پیش‌فرض عمومی است و شناسهٔ تلگرام دو طرف به هم نشان داده نمی‌شود. کاربر نباید نام، شماره یا تصویر شناسایی‌کنندهٔ خود را در پیام بفرستد.
- متن، نام نمایشی و `file_id` رسانه‌ها با Fernet در SQLite رمزگذاری می‌شوند. شناسه‌های عددی و فرادادهٔ لازم برای ارسال و رسیدگی به تخلف ذخیره می‌شوند؛ خود فایل رسانه روی تلگرام می‌ماند.
- ارسال فوروارد در گفتگوی ناشناس رد می‌شود. `protect_content` امکان معمول فوروارد و ذخیره را محدود می‌کند، ولی جلوی اسکرین‌شات و کپی دیگر را نمی‌گیرد.
- پیام‌های ذخیره‌شده پس از مدت تعیین‌شده پاک می‌شوند. حذف گفتگو دادهٔ ذخیره‌شدهٔ آن را برای دو طرف پاک می‌کند، اما آمار حداقلی گزارش باقی می‌ماند. پیام‌های تحویل‌شده در تلگرام و نسخه‌های پشتیبان پاک نمی‌شوند.
- این بات **رمزگذاری سرتاسری ندارد**. بات و تلگرام پیام‌ها را پردازش می‌کنند. کسی که هم پایگاه داده و هم `DATA_KEY` را داشته باشد می‌تواند فیلدهای رمزگذاری‌شده را بخواند؛ گم‌شدن کلید هم این داده‌ها را غیرقابل‌خواندن می‌کند.
- نرخ ارسال هر کاربر یک پیام در هر سه ثانیه است و بعد از راه‌اندازی دوبارهٔ برنامه صفر می‌شود.

### آزمون پیش از انتشار

```bash
python -m unittest discover -s tests -v
docker compose config
```

آزمون‌های خودکار منوها، نوع رسانه، کلید رمزگذاری، تعویض لینک، انقضای پیام و مجوز حذف را بررسی می‌کنند. برای تأیید عملی، بات را با دو حساب تلگرام آزمایش کنید. `.env`، پوشهٔ `data/` و فایل‌های SQLite را در commit قرار ندهید.
