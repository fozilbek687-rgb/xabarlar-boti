import hashlib
import html
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date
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
 
 
@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()
 
 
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,
                title TEXT, year INTEGER, mileage INTEGER,
                rooms INTEGER, area INTEGER, floor TEXT,
                location TEXT, condition TEXT, price INTEGER,
                phone TEXT, photo TEXT,
                status TEXT DEFAULT 'pending',
                is_demo INTEGER DEFAULT 0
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
BTN_SEARCH = "\U0001F50D Qidirish"
BTN_SELL = "\U0001F4DD E'lon berish"
BTN_MY = "\U0001F4C1 Mening e'lonlarim"
BTN_CANCEL = "\u274C Bekor qilish"
MENU_BUTTONS = {BTN_AUTO, BTN_REALTY, BTN_ALL, BTN_SOURCE, BTN_KEYWORDS, BTN_STATUS,
                BTN_SEND, BTN_ADMIN, BTN_SEARCH, BTN_SELL, BTN_MY, BTN_CANCEL}
TYPE_AUTO = "\U0001F697 Moshina"
TYPE_REALTY = "\U0001F3E0 Uy-joy"
TYPES = {TYPE_AUTO: "auto", TYPE_REALTY: "realty"}
SEARCH_LIMIT = 6
 
# (maydon, savol, turi)
FIELDS = {
    "auto": [
        ("title", "Moshina modeli va pozitsiyasi (masalan: Gentra 3-pozitsiya):", "text"),
        ("year", "Ishlab chiqarilgan yili (masalan: 2021):", "year"),
        ("mileage", "Qancha yurgan, km (masalan: 45000):", "int"),
        ("condition", "Holati: kraskasi, rangi, yoqilg'i turi:", "text"),
        ("location", "Shahar yoki tuman:", "text"),
        ("price", "Narxi, $ (faqat raqam):", "int"),
        ("phone", "Telefon raqamingiz:", "phone"),
        ("photo", "Moshina rasmini yuboring:", "photo"),
    ],
    "realty": [
        ("title", "Nima sotilyapti (kvartira, hovli, uchastka):", "text"),
        ("rooms", "Xonalar soni (uchastka bo'lsa 0):", "int"),
        ("area", "Maydoni, m\u00b2:", "int"),
        ("floor", "Qavati (masalan: 3/9, hovli bo'lsa -):", "text"),
        ("condition", "Holati (ta'mir, hujjatlari):", "text"),
        ("location", "Manzil: shahar, tuman:", "text"),
        ("price", "Narxi, $ (faqat raqam):", "int"),
        ("phone", "Telefon raqamingiz:", "phone"),
        ("photo", "Uy rasmini yuboring:", "photo"),
    ],
}
 
 
def keyboard(*rows) -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for row in rows:
        kb.row(*row)
    return kb
 
 
def inline(*buttons) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.row(*[types.InlineKeyboardButton(t, callback_data=d) for t, d in buttons])
    return kb
 
 
def format_listing(item) -> str:
    e = lambda v: html.escape(str(v))
    num = lambda v: f"{v:,}".replace(",", " ")
    lines = []
    if item["is_demo"]:
        lines.append("\u26A0\uFE0F <b>NAMUNA (haqiqiy e'lon emas)</b>")
    lines.append(f"<b>{e(item['title'])}</b>  #{item['id']}")
    if item["type"] == "auto":
        lines.append(f"Yili: {item['year']}")
        lines.append(f"Yurgani: {num(item['mileage'])} km")
    else:
        lines.append(f"Xonalar: {item['rooms']}")
        lines.append(f"Maydoni: {item['area']} m\u00b2")
        lines.append(f"Qavati: {e(item['floor'])}")
    lines.append(f"Holati: {e(item['condition'])}")
    lines.append(f"Manzil: {e(item['location'])}")
    lines.append(f"Narxi: <b>${num(item['price'])}</b>")
    lines.append(f"Telefon: {e(item['phone'])}")
    return "\n".join(lines)
 
 
def send_listing(chat_id, item, markup=None):
    if item["photo"]:
        bot.send_photo(chat_id, item["photo"], caption=format_listing(item), reply_markup=markup)
    else:
        bot.send_message(chat_id, format_listing(item), reply_markup=markup)
 
 
def cancelled(message) -> bool:
    text = message.text or ""
    if text in MENU_BUTTONS or text.startswith("/"):
        bot.send_message(message.chat.id, "Bekor qilindi. Kerakli tugmani qayta bosing.",
                         reply_markup=main_menu(message.from_user.id))
        return True
    return False
 
 
def ask(message, text, handler, *args, markup=None):
    msg = bot.send_message(message.chat.id, text,
                           reply_markup=markup or keyboard([BTN_CANCEL]))
    bot.register_next_step_handler(msg, handler, *args)
 
 
def main_menu(user_id: int) -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(BTN_SEARCH, BTN_SELL)
    kb.row(BTN_AUTO, BTN_REALTY, BTN_ALL)
    kb.row(BTN_SOURCE, BTN_KEYWORDS)
    kb.row(BTN_STATUS, BTN_MY)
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
    bot.reply_to(message, f"Manba navbatga qo'shildi: <code>{html.escape(url)}</code>\nAdmin tasdiqlagach kuzatuvga tushadi.")
 
 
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
    bot.reply_to(message, f"Kalit so'zlar saqlandi: <code>{html.escape(kw or 'yoq')}</code>")
 
 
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
        f"Kalit so'zlar: <code>{html.escape(kw)}</code>\n"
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
            lines.append(f"\u2022 #{row['id']}: <code>{html.escape(row['source_url'])}</code>")
    bot.reply_to(message, "\n".join(lines),
                 reply_markup=inline(("Namunalarni qo'shish", "demo:add"),
                                     ("Namunalarni o'chirish", "demo:del")))
    with get_db() as conn:
        waiting = conn.execute(
            "SELECT * FROM listings WHERE status = 'pending' ORDER BY id LIMIT 10"
        ).fetchall()
    for item in waiting:
        send_listing(message.chat.id, item, moderation_buttons(item["id"]))
 
 
# ---------- E'lon berish ----------
@bot.message_handler(func=lambda m: m.text in [BTN_SELL, BTN_SEND])
def sell_start(message):
    ask(message, "Nima sotasiz?", sell_type,
        markup=keyboard([TYPE_AUTO, TYPE_REALTY], [BTN_CANCEL]))
 
 
def sell_type(message):
    if cancelled(message):
        return
    kind = TYPES.get(message.text)
    if not kind:
        return ask(message, "Tugmalardan birini tanlang.", sell_type,
                   markup=keyboard([TYPE_AUTO, TYPE_REALTY], [BTN_CANCEL]))
    ask(message, FIELDS[kind][0][1], sell_step, kind, 0, {})
 
 
def parse_value(message, field_type):
    text = (message.text or "").strip()
    if field_type == "photo":
        return message.photo[-1].file_id if message.photo else None
    if field_type == "text":
        return text[:80] or None
    digits = re.sub(r"[\s+()\-]", "", text)
    if not re.fullmatch(r"[0-9]{1,15}", digits):
        return None
    if field_type == "phone":
        return text[:20] if len(digits) >= 9 else None
    number = int(digits)
    if field_type == "year" and not 1950 <= number <= date.today().year + 1:
        return None
    return number
 
 
def sell_step(message, kind, index, data):
    if cancelled(message):
        return
    name, question, field_type = FIELDS[kind][index]
    value = parse_value(message, field_type)
    if value is None:
        return ask(message, "Noto'g'ri qiymat.\n" + question, sell_step, kind, index, data)
    data[name] = value
    if index + 1 < len(FIELDS[kind]):
        return ask(message, FIELDS[kind][index + 1][1], sell_step, kind, index + 1, data)
 
    data.update(type=kind, user_id=message.from_user.id)
    columns = ", ".join(data)
    marks = ", ".join("?" * len(data))
    with get_db() as conn:
        new_id = conn.execute(
            f"INSERT INTO listings ({columns}) VALUES ({marks})", list(data.values())
        ).lastrowid
        item = conn.execute("SELECT * FROM listings WHERE id = ?", (new_id,)).fetchone()
    bot.send_message(message.chat.id, "E'lon qabul qilindi. Admin tasdiqlagach qidiruvda chiqadi.",
                     reply_markup=main_menu(message.from_user.id))
    for admin_id in ADMIN_IDS:
        try:
            send_listing(admin_id, item, moderation_buttons(new_id))
        except Exception as exc:
            print(f"Adminga yuborilmadi {admin_id}: {exc}")
 
 
def moderation_buttons(listing_id):
    return inline(("\u2705 Tasdiqlash", f"ok:{listing_id}"), ("\u274C Rad etish", f"no:{listing_id}"))
 
 
# ---------- Qidiruv ----------
@bot.message_handler(func=lambda m: m.text == BTN_SEARCH)
def search_start(message):
    ask(message, "Nima qidiryapsiz?", search_type,
        markup=keyboard([TYPE_AUTO, TYPE_REALTY], [BTN_CANCEL]))
 
 
def search_type(message):
    if cancelled(message):
        return
    kind = TYPES.get(message.text)
    if not kind:
        return ask(message, "Tugmalardan birini tanlang.", search_type,
                   markup=keyboard([TYPE_AUTO, TYPE_REALTY], [BTN_CANCEL]))
    example = "gentra" if kind == "auto" else "chilonzor"
    ask(message, f"Model yoki tuman yozing (masalan: {example}). Hammasi uchun -", search_query, kind)
 
 
def search_query(message, kind):
    if cancelled(message):
        return
    ask(message, "Eng yuqori narx, $ (cheklovsiz bo'lsa -):", search_price,
        kind, (message.text or "").strip())
 
 
def search_price(message, kind, query):
    if cancelled(message):
        return
    max_price = None
    if (message.text or "").strip() != "-":
        max_price = parse_value(message, "int")
        if max_price is None:
            return ask(message, "Faqat raqam yozing yoki -", search_price, kind, query)
    show_results(message, kind, query, max_price)
 
 
def find_listings(kind=None, query="", max_price=None):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM listings WHERE status = 'approved' ORDER BY is_demo, id DESC"
        ).fetchall()
    words = [] if query == "-" else query.lower().split()
    result = []
    for row in rows:
        haystack = f"{row['title']} {row['location']} {row['condition']}".lower()
        if kind and row["type"] != kind:
            continue
        if max_price is not None and row["price"] > max_price:
            continue
        if all(w in haystack for w in words):
            result.append(row)
    return result[:SEARCH_LIMIT]
 
 
def show_results(message, kind, query, max_price=None):
    items = find_listings(kind, query, max_price)
    text = f"Topildi: {len(items)} ta" if items else "Hozircha mos e'lon yo'q."
    bot.send_message(message.chat.id, text, reply_markup=main_menu(message.from_user.id))
    for item in items:
        send_listing(message.chat.id, item)
 
 
# ---------- Mening e'lonlarim ----------
@bot.message_handler(func=lambda m: m.text == BTN_MY)
def my_listings(message):
    with get_db() as conn:
        items = conn.execute(
            "SELECT * FROM listings WHERE user_id = ? AND status IN ('pending', 'approved') "
            "ORDER BY id DESC LIMIT 10", (message.from_user.id,)
        ).fetchall()
    if not items:
        bot.reply_to(message, "Sizda faol e'lon yo'q.")
    for item in items:
        send_listing(message.chat.id, item, inline(("Sotildi / o'chirish", f"sold:{item['id']}")))
 
 
# ---------- Inline tugmalar ----------
DEMO = [
    ("auto", "Cobalt 4-pozitsiya", 2022, 38000, None, None, None, "Chilonzor", "Kraska toza", 11500),
    ("auto", "Gentra 3-pozitsiya", 2021, 52000, None, None, None, "Yunusobod", "Benzin-gaz", 12800),
    ("auto", "Nexia 3", 2019, 90000, None, None, None, "Sergeli", "Holati yaxshi", 8200),
    ("auto", "Spark", 2020, 47000, None, None, None, "Olmazor", "Avtomat", 7900),
    ("auto", "Malibu 2", 2020, 70000, None, None, None, "Mirobod", "Ideal", 21000),
    ("auto", "Damas", 2023, 15000, None, None, None, "Bektemir", "Yangi", 8500),
    ("realty", "Kvartira", None, None, 2, 54, "3/9", "Chilonzor", "Ta'mirlangan", 52000),
    ("realty", "Kvartira", None, None, 3, 72, "5/9", "Yunusobod", "Evro ta'mir", 78000),
    ("realty", "Kvartira", None, None, 1, 36, "2/4", "Sergeli", "O'rtacha", 31000),
    ("realty", "Hovli", None, None, 5, 200, "-", "Olmazor", "Hujjati tayyor", 120000),
    ("realty", "Novostroyka", None, None, 2, 60, "7/12", "Mirzo Ulug'bek", "Qora suvoq", 48000),
    ("realty", "Kvartira", None, None, 4, 95, "4/5", "Yakkasaroy", "Ta'mirlangan", 99000),
]
 
 
@bot.callback_query_handler(func=lambda c: True)
def on_button(call):
    action, _, value = call.data.partition(":")
    uid = call.from_user.id
    if action != "sold" and not is_admin(uid):
        return bot.answer_callback_query(call.id, "Faqat adminlar uchun.")
    answer = "Bajarildi"
    with get_db() as conn:
        if action == "demo":
            conn.execute("DELETE FROM listings WHERE is_demo = 1")
            if value == "add":
                conn.executemany(
                    "INSERT INTO listings (user_id, type, title, year, mileage, rooms, area, floor, "
                    "location, condition, price, phone, status, is_demo) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '-', 'approved', 1)",
                    [(uid, *d) for d in DEMO],
                )
        elif action == "sold":
            conn.execute(
                "UPDATE listings SET status = 'sold' WHERE id = ? AND user_id = ?", (value, uid)
            )
        else:
            status = "approved" if action == "ok" else "rejected"
            changed = conn.execute(
                "UPDATE listings SET status = ? WHERE id = ? AND status = 'pending'", (status, value)
            ).rowcount
            item = conn.execute("SELECT * FROM listings WHERE id = ?", (value,)).fetchone()
            if not changed:
                answer = "Bu e'lon allaqachon ko'rib chiqilgan."
    bot.answer_callback_query(call.id, answer)
    if action in ("ok", "no") and changed:
        try:
            bot.send_message(item["user_id"], f"E'loningiz #{value} "
                             + ("tasdiqlandi \u2705" if action == "ok" else "rad etildi \u274C"))
        except Exception:
            pass
        if action == "ok":
            notify_subscribers(item)
 
 
def notify_subscribers(item):
    with get_db() as conn:
        subs = conn.execute("SELECT user_id, category, keywords FROM users WHERE active = 1").fetchall()
    text = format_listing(item).lower()
    for sub in subs:
        kws = [k.strip() for k in (sub["keywords"] or "").split(",") if k.strip()]
        if sub["user_id"] == item["user_id"] or sub["category"] not in ("all", item["type"]):
            continue
        if kws and not any(k in text for k in kws):
            continue
        try:
            send_listing(sub["user_id"], item)
        except Exception:
            continue
 
 
@bot.message_handler(func=lambda m: True, content_types=["text", "photo"])
def handle_listing_or_text(message):
    text = (message.text or message.caption or "").strip()
    if text == BTN_CANCEL:
        bot.reply_to(message, "Asosiy menyu.", reply_markup=main_menu(message.from_user.id))
        return
    if len(text) < 15:
        # qisqa matn (masalan "gentra") - qidiruv
        if len(text) >= 2:
            show_results(message, None, text)
        else:
            bot.reply_to(message, "Menyudan foydalaning.")
        return
 
    if is_duplicate(text):
        bot.reply_to(message, "Bu e'lon avval ko'rilgan (dublikat o'tkazib yuborildi).")
        return
 
    category = detect_category(text)
    alert_text = f"\U0001F6A8 Yangi e'lon (<b>{category}</b>):\n\n{html.escape(text[:3000])}"
 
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
 
