import hashlib
import os
import re
import sqlite3
import threading
from flask import Flask
import telebot
from telebot import types

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_IDS_RAW = os.environ.get("ADMIN_IDS", "")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN environment variable o'rnatilmagan!")

ADMIN_IDS = {
    int(x.strip()) for x in ADMIN_IDS_RAW.split(",") if x.strip().isdigit()
}

DB_PATH = os.environ.get("DB_PATH", "xabarber.db")

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
app = Flask(__name__)

AUTO_KEYWORDS = [
    "cobalt", "gentra", "lacetti", "nexia", "matiz", "damas", "tracker",
    "equinox", "malibu", "spark", "byd", "kia", "hyundai", "moshina", "avto",
]
REALTY_KEYWORDS = [
    "kvartira", "uy", "hovli", "uchastka", "xona", "ijara", "arenda",
    "novostroyka", "dom", "yer", "makler",
]


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                category TEXT DEFAULT 'all',
                keywords TEXT DEFAULT '',
                active INTEGER DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                source_url TEXT NOT NULL,
                status TEXT DEFAULT 'pending'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_ads (
                ad_hash TEXT PRIMARY KEY,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def detect_category(text: str) -> str:
    low = text.lower()
    has_auto = any(k in low for k in AUTO_KEYWORDS)
    has_realty = any(k in low for k in REALTY_KEYWORDS)
    if has_auto and not has_realty:
        return "auto"
    if has_realty and not has_auto:
        return "realty"
    return "other"


def normalize_hash(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def is_duplicate(text: str) -> bool:
    h = normalize_hash(text)
    with get_db() as conn:
        row = conn.execute("SELECT 1 FROM seen_ads WHERE ad_hash = ?", (h,)).fetchone()
        if row:
            return True
        conn.execute("INSERT INTO seen_ads (ad_hash) VALUES (?)", (h,))
        conn.commit()
    return False


BTN_AUTO = "\U0001F697 Avto"
BTN_REALTY = "\U0001F3E0 Ko'chmas mulk"
BTN_ALL = "\U0001F310 Barchasi"
BTN_SOURCE = "\u2795 Kanal qo'shish"
BTN_KEYWORDS = "\U0001F50E Kalit so'zlar"
BTN_STATUS = "\U0001F4CA Holat"
BTN_SEND = "\U0001F4E4 E'lon yuborish"
BTN_ADMIN = "\U0001F6E0 Admin panel"


def main_menu(user_id: int) -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(BTN_AUTO, BTN_REALTY, BTN_ALL)
    kb.row(BTN_SOURCE, BTN_KEYWORDS)
    kb.row(BTN_STATUS, BTN_SEND)
    if is_admin(user_id):
        kb.row(BTN_ADMIN)
    return kb


@app.route("/")
def health():
    return "XabarBer Bot ishlayapti", 200


@bot.message_handler(commands=["start"])
def cmd_start(message):
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (message.from_user.id,),
        )
        conn.commit()
    bot.send_message(
        message.chat.id,
        "<b>XabarBer Bot</b>ga xush kelibsiz!\n\n"
        "\u2022 Filtrni tanlang (<b>Avto</b> / <b>Ko'chmas mulk</b> / <b>Barchasi</b>)\n"
        "\u2022 Kuzatish uchun kanal/guruh havolasini yuboring\n"
        "\u2022 E'lonni forward qiling \u2014 dublikat bo'lmasa filtrlash va tarqatish ishlaydi.",
        reply_markup=main_menu(message.from_user.id),
    )


@bot.message_handler(func=lambda m: m.text in [BTN_AUTO, BTN_REALTY, BTN_ALL])
def set_category(message):
    mapping = {BTN_AUTO: "auto", BTN_REALTY: "realty", BTN_ALL: "all"}
    cat = mapping[message.text]
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (message.from_user.id,),
        )
        conn.execute(
            "UPDATE users SET category = ? WHERE user_id = ?",
            (cat, message.from_user.id),
        )
        conn.commit()
    bot.reply_to(message, f"Filtr yangilandi: <b>{message.text}</b>")


@bot.message_handler(func=lambda m: m.text == BTN_SOURCE)
def ask_source(message):
    msg = bot.reply_to(
        message,
        "Kuzatmoqchi bo'lgan ommaviy kanal yoki guruh havolasini yuboring (masalan: <code>https://t.me/namuna_kanal</code>):",
    )
    bot.register_next_step_handler(msg, save_source)


def save_source(message):
    url = (message.text or "").strip()
    if "t.me/" not in url and not url.startswith("@"):
        bot.reply_to(message, "Noto'g'ri havola. <code>t.me/...</code> yoki <code>@username</code> yuboring.")
        return
    with get_db() as conn:
        conn.execute(
            "INSERT INTO sources (user_id, source_url, status) VALUES (?, ?, 'pending')",
            (message.from_user.id, url),
        )
        conn.commit()
    bot.reply_to(message, f"Manba navbatga qo'shildi: <code>{url}</code>\nAdmin tasdiqlagach kuzatuvga tushadi.")


@bot.message_handler(func=lambda m: m.text == BTN_KEYWORDS)
def ask_keywords(message):
    msg = bot.reply_to(
        message,
        "Kalit so'zlarni vergul bilan yuboring (masalan: <code>gentra, 2-pozitsiya, chilonzor</code>). Tozalash uchun <code>-</code> yozing:",
    )
    bot.register_next_step_handler(msg, save_keywords)


def save_keywords(message):
    raw = (message.text or "").strip()
    kw = "" if raw == "-" else raw.lower()
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET keywords = ? WHERE user_id = ?",
            (kw, message.from_user.id),
        )
        conn.commit()
    bot.reply_to(message, f"Kalit so'zlar saqlandi: <code>{kw or 'yoq'}</code>")


@bot.message_handler(func=lambda m: m.text == BTN_STATUS)
def status_cmd(message):
    with get_db() as conn:
        user = conn.execute(
            "SELECT category, keywords FROM users WHERE user_id = ?",
            (message.from_user.id,),
        ).fetchone()
        src_count = conn.execute(
            "SELECT COUNT(*) AS c FROM sources WHERE user_id = ?",
            (message.from_user.id,),
        ).fetchone()["c"]
    cat = user["category"] if user else "all"
    kw = user["keywords"] if user and user["keywords"] else "yo'q"
    bot.reply_to(
        message,
        f"Kategoriya: <b>{cat}</b>\n"
        f"Kalit so'zlar: <code>{kw}</code>\n"
        f"Yuborilgan manbalar: <b>{src_count}</b>",
    )


@bot.message_handler(func=lambda m: m.text == BTN_ADMIN)
def admin_panel(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "Bu bo'lim faqat adminlar uchun.")
        return
    with get_db() as conn:
        users_cnt = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        ads_cnt = conn.execute("SELECT COUNT(*) AS c FROM seen_ads").fetchone()["c"]
        pending = conn.execute(
            "SELECT id, source_url FROM sources WHERE status = 'pending' LIMIT 10"
        ).fetchall()
    lines = [f"Foydalanuvchilar: <b>{users_cnt}</b>", f"Unikal e'lonlar: <b>{ads_cnt}</b>", "\nKutilayotgan manbalar:"]
    if not pending:
        lines.append("\u2014 Yo'q")
    else:
        for row in pending:
            lines.append(f"\u2022 #{row['id']}: <code>{row['source_url']}</code>")
    bot.reply_to(message, "\n".join(lines))


@bot.message_handler(func=lambda m: True)
def handle_listing_or_text(message):
    text = (message.text or message.caption or "").strip()
    if len(text) < 15:
        bot.reply_to(message, "E'lon matni juda qisqa. Menyudan foydalaning.")
        return

    if is_duplicate(text):
        bot.reply_to(message, "Bu e'lon avval ko'rilgan (dublikat o'tkazib yuborildi).")
        return

    category = detect_category(text)
    alert_text = f"\U0001F6A8 Yangi e'lon (<b>{category}</b>):\n\n{text[:3500]}"

    with get_db() as conn:
        subs = conn.execute(
            "SELECT user_id, category, keywords FROM users WHERE active = 1"
        ).fetchall()

    sent = 0
    for sub in subs:
        if sub["category"] != "all" and sub["category"] != category:
            continue
        kws = [k.strip() for k in (sub["keywords"] or "").split(",") if k.strip()]
        if kws and not any(k in text.lower() for k in kws):
            continue
        try:
            bot.send_message(sub["user_id"], alert_text)
            sent += 1
        except Exception:
            continue

    bot.reply_to(message, f"E'lon qabul qilindi ({category}). Yuborildi: <b>{sent}</b> ta foydalanuvchiga.")


def run_polling():
    bot.infinity_polling(skip_pending=True, timeout=25, long_polling_timeout=15)


if __name__ == "__main__":
    init_db()
    threading.Thread(target=run_polling, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
