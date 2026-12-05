# Neghab | نقاب 🎭

**[فارسی](#فارسی) · [English](#english)**

An anonymous, two-way Telegram messenger built with Python. Each user gets a random personal link; visitors can send a message and receive a reply without seeing each other's Telegram identity.

> **Privacy boundary:** Neghab hides user identities from chat partners. It is **not end-to-end encrypted**. The bot and Telegram process messages, and delivered messages remain in Telegram chats.

## فارسی

### قابلیت‌ها

- لینک شخصی تصادفی به شکل `t.me/YourBot?start=random-code` و امکان عوض‌کردن لینک
- گفتگوی دوطرفه با اعلان پاسخ؛ متن، عکس، ویس، گیف و استیکر
- نام نمایشی قابل‌تغییر، رابط فارسی و انگلیسی و منوهای دسته‌بندی‌شده
- توقف موقت دریافت، مسدودسازی، گزارش تخلف و حذف گفتگو با تأیید
- پنل ادمین در تلگرام: آمار، گزارش‌ها، مسدودسازی کاربر، پیام همگانی با پیش‌نمایش و عضویت اجباری کانال
- رمزگذاری متن و شناسهٔ فایل‌های رسانه در SQLite، حذف زمان‌بندی‌شدهٔ پیام‌های ذخیره‌شده و محدودیت نرخ و حجم

### نقشهٔ منو

```text
منوی اصلی
├─ 🔗 لینک من
├─ 📥 گفتگوها → پاسخ / مسدود / گزارش / حذف گفتگو
├─ 👤 پروفایل → تغییر نام / زبان / لینک جدید
├─ 🛡 امنیت و تنظیمات → توقف دریافت / مسدودشده‌ها / حریم خصوصی
├─ ❔ راهنما
└─ 🛠 پنل ادمین (فقط ادمین)
```

### پیش‌نیاز و تنظیمات

Python 3.12 یا جدیدتر برای اجرای مستقیم، یا Docker Compose برای اجرای کانتینری لازم است. از [BotFather](https://t.me/BotFather) بات و توکن بگیرید. فایل نمونه را کپی کنید و مقادیر نمونه را در `.env` تغییر دهید:

```powershell
Copy-Item .env.example .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

خروجی دستور دوم را در `DATA_KEY` بگذارید. توکن را در `BOT_TOKEN` و شناسهٔ عددی **حساب تلگرام خودتان** را در `ADMIN_IDS` قرار دهید. مقدار نمونهٔ `123456789` مجاز نیست. شناسه را می‌توانید از بخش اطلاعات حساب تلگرام یا یک بات نمایش شناسه بگیرید. توکن و کلید را در چت، GitHub یا اسکرین‌شات منتشر نکنید.

| متغیر | کاربرد | پیش‌فرض/نمونه |
| --- | --- | --- |
| `BOT_TOKEN` | توکن BotFather | ضروری |
| `ADMIN_IDS` | شناسه‌های عددی ادمین، جداشده با ویرگول | ضروری |
| `DATA_KEY` | کلید Fernet برای داده‌های ذخیره‌شده | ضروری |
| `DB_PATH` | مسیر SQLite | `data/bot.sqlite3` |
| `REQUIRED_CHANNEL` | کانال اجباری اولیه، مثل `@channel` | خالی |
| `MESSAGE_TTL_HOURS` | عمر پیام‌های ذخیره‌شده | `72` |
| `MAX_MEDIA_MB` | سقف عکس، ویس و گیف | `10` |

### اجرا

**Windows PowerShell، بدون Docker:**

```powershell
pip install -r requirements.txt
python app.py
```

فایل `.env` کنار `app.py` خودکار خوانده می‌شود. اگر قبلاً آن را ساخته‌اید، دوباره فایل نمونه را روی آن کپی نکنید. پایگاه داده در `data/bot.sqlite3` ساخته می‌شود. مقدار قدیمی `/data/bot.sqlite3` در ویندوز به همین مسیر محلی هدایت می‌شود.

**Docker Compose:**

```bash
docker compose up -d --build
docker compose logs --tail=100 bot
```

Docker از volume برای `/data/bot.sqlite3` استفاده می‌کند؛ دامنه یا پورت ورودی لازم نیست، چون بات با long polling کار می‌کند. یک توکن را هم‌زمان در دو نمونهٔ polling اجرا نکنید.

### استفاده و مدیریت

- `/start`: ساخت حساب یا بازکردن منوی اصلی. بازکردن لینک شخصی دیگری حالت ارسال ناشناس را فعال می‌کند.
- `/help`: راهنمای داخل بات. `/cancel`: لغو حالت نوشتن.
- «لینک من»: نمایش لینک فعلی. «لینک جدید» یا `/newlink`: باطل‌کردن لینک قبلی؛ نشست‌های بازشده با لینک قدیمی هم هنگام ارسال رد می‌شوند.
- «گفتگوها»: نمایش ۲۰ گفتگوی اخیر. هر طرف می‌تواند پاسخ بدهد، طرف مقابل را مسدود یا گزارش کند، یا گفتگو را برای هر دو طرف از پایگاه داده حذف کند.
- «امنیت و تنظیمات»: توقف یا ادامهٔ دریافت پیام تازه، دیدن افراد مسدودشده و رفع مسدودی، و توضیح حریم خصوصی.
- `/admin`: پنل ادمین. دستورهای `/ban ID`، `/unban ID`، `/channel @channel` و `/channel off` نیز در دسترس ادمین هستند. بات باید پیش از فعال‌کردن عضویت اجباری، ادمین همان کانال باشد.

### حریم خصوصی و محدودیت‌ها

- نام پیش‌فرض عمومی است؛ شناسه و نام حساب تلگرام به طرف گفتگو نشان داده نمی‌شود. خود کاربر نباید اطلاعات شناسایی‌کننده را در نام نمایشی، متن یا تصویر بفرستد.
- متن، نام نمایشی و `file_id` رسانه در SQLite با Fernet رمزگذاری می‌شوند. شناسه‌های عددی کاربران و فرادادهٔ لازم برای رساندن پیام، مسدودسازی و گزارش در پایگاه داده ذخیره می‌شوند. خود رسانه روی سرور تلگرام می‌ماند.
- پیام فورواردشده در حالت ارسال ناشناس رد می‌شود. پیام‌های تحویلی با `protect_content` فرستاده می‌شوند، اما گیرنده همچنان می‌تواند اسکرین‌شات یا نسخهٔ دیگری از محتوا تهیه کند.
- پیام‌های ذخیره‌شده پس از مدت تعیین‌شده پاک می‌شوند. حذف گفتگو، محتوای ذخیره‌شده را برای هر دو طرف پاک می‌کند؛ آمار حداقلی گزارش تخلف باقی می‌ماند. این عملیات پیام‌های قبلاً تحویل‌شده در تلگرام یا نسخه‌های پشتیبان را پاک نمی‌کند.
- گیف‌های تلگرام و سند با نوع `image/gif` پذیرفته می‌شوند. ویدیو و فایل‌های دیگر پشتیبانی نمی‌شوند. سقف رسانه با `MAX_MEDIA_MB` تعیین می‌شود؛ نرخ ارسال هر کاربر یک پیام در هر سه ثانیه است و پس از راه‌اندازی دوبارهٔ فرایند صفر می‌شود.
- کلید `DATA_KEY` را جدا از نسخهٔ پشتیبان پایگاه داده نگه دارید. گم‌شدن کلید، داده‌های رمزگذاری‌شده را غیرقابل‌خواندن می‌کند؛ در اختیار داشتن هم‌زمان کلید و پایگاه داده، امکان خواندن آن‌ها را می‌دهد.

### آزمون پیش از انتشار

```bash
python -m unittest discover -s tests -v
docker compose config
```

با دو حساب تلگرام روی یک بات آزمایشی، لینک، پاسخ، گیف، استیکر، مسدودسازی، توقف دریافت و حذف گفتگو را امتحان کنید. پیش از `git push` مطمئن شوید `.env`، پوشهٔ `data/` و فایل‌های SQLite در commit نیستند؛ `.gitignore` و `.dockerignore` این موارد را کنار می‌گذارند.

## English

### Features

- Random personal deep links and link rotation
- Two-way anonymous chats with reply notifications; text, photos, voice messages, GIFs and stickers
- Editable display name, Persian and English UI, and grouped menus
- Inbox pause, block/unblock, abuse reports and confirmed chat deletion
- In-bot admin panel with statistics, reports, bans, broadcast preview and required-channel membership
- Fernet-encrypted stored content and media IDs, message expiry, and size and rate limits

### Menu map

```text
Main menu
├─ 🔗 My link
├─ 📥 Chats → Reply / Block / Report / Delete chat
├─ 👤 Profile → Change name / Language / New link
├─ 🛡 Safety & settings → Pause inbox / Blocked users / Privacy
├─ ❔ Help
└─ 🛠 Admin panel (admins only)
```

### Setup

Use Python 3.12+ or Docker Compose. Create a bot with [BotFather](https://t.me/BotFather), copy `.env.example` to `.env`, and set `BOT_TOKEN`, your numeric Telegram user ID in `ADMIN_IDS`, and a Fernet `DATA_KEY`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Do not leave the example admin ID `123456789`. Keep `.env` out of GitHub and back up the encryption key separately from the database. `DB_PATH` defaults to `data/bot.sqlite3` for direct runs. Docker Compose overrides it with a persistent volume at `/data/bot.sqlite3`. `REQUIRED_CHANNEL` is optional; `MESSAGE_TTL_HOURS` defaults to 72 and `MAX_MEDIA_MB` to 10.

**Run locally:**

```bash
pip install -r requirements.txt
python app.py
```

**Run with Docker:**

```bash
docker compose up -d --build
docker compose logs --tail=100 bot
```

The bot loads `.env` automatically and uses long polling, so no inbound port is needed. Do not run two polling instances with the same token.

### Commands and administration

`/start` opens the menu or a shared link; `/help` explains the flow; `/cancel` exits message entry; `/newlink` rotates your link. Users manage chats, profile and safety controls through the buttons. Admins use `/admin` for statistics, reports, bans, a confirmed broadcast and required-channel settings. Text shortcuts are `/ban ID`, `/unban ID`, `/channel @channel` and `/channel off`. Make the bot a channel admin before enabling the membership requirement.

### Security model and limits

Neghab hides Telegram identities from chat partners, but the bot and Telegram can process messages. It does **not** provide end-to-end encryption. Text, display names and media file IDs are encrypted in SQLite; numeric user IDs and routing/moderation metadata are stored to operate the service. Media files remain on Telegram. Forwarded messages are rejected during anonymous sending, and delivered content uses Telegram's `protect_content`, which cannot prevent screenshots or copies made by recipients.

Stored message records expire after the configured TTL. Deleting a chat removes its stored content for both sides but cannot remove messages already delivered in Telegram or external backups; minimal report counts remain for moderation. Only Telegram GIFs and `image/gif` documents are accepted alongside text, photos, voice and stickers. Other documents and videos are rejected. The per-user rate limit resets when the process restarts.

### Verification

```bash
python -m unittest discover -s tests -v
docker compose config
```

Before publishing, test two accounts against a test bot, including replies, GIFs, stickers, blocking, inbox pause and chat deletion. Keep `.env`, `data/` and SQLite files out of commits.
