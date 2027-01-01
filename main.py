[1/1/2027 8:26 PM] Alisher Aka: import os, re, time, sqlite3, threading, hashlib
import telebot
from telebot import types
from flask import Flask

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not TOKEN:
    raise SystemExit("XATO: BOT_TOKEN muhit o'zgaruvchisi kiritilmagan.")
bot = telebot.TeleBot(TOKEN)
SUPER_ADMINS = {int(x) for x in re.findall(r"\d+", os.environ.get("ADMIN_IDS", ""))}
DB = os.environ.get("DB_PATH", "bot.db")

SEARCH, SELL, WANT, MINE = "🔍 Qidirish", "📝 E'lon berish", "🔔 Menga kerak", "📋 So'rovlarim"
CANCEL, BACK, ALL_REG = "❌ Bekor qilish", "⬅️ Orqaga", "🌐 Barcha hudud"
PANEL, STATS, PENDING = "🛠 Admin panel", "📊 Statistika", "⏳ Kutilayotganlar"
ADD, DEL, HELP = "➕ Namunalarni qo'shish", "🗑 Namunalarni o'chirish", "📢 Kanal qo'shish"
ADD_ADMIN, LIST_ADMINS = "👤 Yordamchi admin qo'shish", "👥 Adminlar ro'yxati"

KINDS = [
    ("car", "🚗 Moshina"),
    ("house", "🏠 Uy"),
    ("job", "💼 Ish"),
    ("product", "📦 Mahsulot"),
    ("goods", "🛍 Tovar"),
    ("news", "📰 Yangilik"),
]
KIND_LABELS = {k: v for k, v in KINDS}
LABEL_TO_KIND = {v: k for k, v in KINDS}

REGIONS = {
    "Toshkent sh.": ["Chilonzor", "Yunusobod", "Mirzo Ulug'bek", "Shayxontohur", "Yakkasaroy", "Sergeli", "Uchtepa", "Olmazor"],
    "Toshkent v.": ["Chirchiq", "Olmaliq", "Angren", "Bekobod", "Zangiota", "Qibray", "Yangiyo'l"],
    "Farg'ona": ["Farg'ona sh.", "Qo'qon", "Marg'ilon", "Bag'dod", "Rishton", "Oltiariq", "Quva"],
    "Andijon": ["Andijon sh.", "Asaka", "Shahrixon", "Xonobod", "Baliqchi", "Xo'jaobod"],
    "Namangan": ["Namangan sh.", "Chust", "Pop", "Kosonsoy", "Uychi", "To'raqo'rg'on"],
    "Samarqand": ["Samarqand sh.", "Urgut", "Kattaqo'rg'on", "Pastdarg'om", "Jomboy", "Bulung'ur"],
    "Buxoro": ["Buxoro sh.", "G'ijduvon", "Kogon", "Vobkent", "Romitan", "Jondor"],
    "Qashqadaryo": ["Qarshi", "Shahrisabz", "Kitob", "Koson", "G'uzor", "Muborak"],
    "Surxondaryo": ["Termiz", "Denov", "Sherobod", "Jarqo'rg'on", "Sho'rchi"],
    "Jizzax": ["Jizzax sh.", "Zomin", "G'allaorol", "Do'stlik", "Paxtakor"],
    "Sirdaryo": ["Guliston", "Yangiyer", "Shirin", "Sirdaryo t.", "Boyovut"],
    "Navoiy": ["Navoiy sh.", "Zarafshon", "Karmana", "Nurota", "Qiziltepa"],
    "Xorazm": ["Urganch", "Xiva", "Gurlan", "Xonqa", "Shovot"],
    "Qoraqalpog'iston": ["Nukus", "Beruniy", "To'rtko'l", "Qo'ng'irot", "Mo'ynoq"],
}

states = {}


def run(sql, args=()):
    con = sqlite3.connect(DB, timeout=20)
    con.row_factory = sqlite3.Row
    try:
        with con:
            cur = con.execute(sql, args)
            # SELECT va PRAGMA natija qaytaradi, INSERT esa yangi ID
            return cur.fetchall() if cur.description else cur.lastrowid
    finally:
        con.close()


def init_db():
    run("""CREATE TABLE IF NOT EXISTS ads(id INTEGER PRIMARY KEY, kind TEXT, title TEXT,
        price INTEGER, cur TEXT, year INTEGER, district TEXT, body TEXT, photo TEXT,
        chat INTEGER, msg INTEGER, link TEXT, user INTEGER, ok INTEGER, hash TEXT)""")
    run("""CREATE TABLE IF NOT EXISTS subs(id INTEGER PRIMARY KEY, user INTEGER, kind TEXT,
        title TEXT, cur TEXT, pmin INTEGER, pmax INTEGER, ymin INTEGER, ymax INTEGER,
        district TEXT)""")
    run("""CREATE TABLE IF NOT EXISTS sub_sources(id INTEGER PRIMARY KEY, sub_id INTEGER,
        source_key TEXT, raw_link TEXT)""")
    run("""CREATE TABLE IF NOT EXISTS admins(user_id INTEGER PRIMARY KEY, added_by INTEGER)""")
    cols = {r["name"] for r in run("PRAGMA table_info(ads)")}
    if "hash" not in cols:
        run("ALTER TABLE ads ADD COLUMN hash TEXT")
    run("CREATE UNIQUE INDEX IF NOT EXISTS idx_ads_hash ON ads(hash) WHERE hash IS NOT NULL")
    run("CREATE INDEX IF NOT EXISTS idx_sub_sources_sub ON sub_sources(sub_id)")


def sub_admin_ids():
    return {r["user_id"] for r in run("SELECT user_id FROM admins")}


def all_admins():
    return SUPER_ADMINS | sub_admin_ids()


CYR = dict(zip("абвгдежзийклмнопрстуфхэўқғҳ",
               "a b v g d e j z i y k l m n o p r s t u f x e o q g h".split()))
CYR.update({"ё": "yo", "ю": "yu", "я": "ya", "ч": "ch", "ш": "sh", "ц": "s", "ъ": "", "ь": ""})
[1/1/2027 8:26 PM] Alisher Aka: def norm(text):
    text = "".join(CYR.get(c, c) for c in (text or "").lower())
    return re.sub(r"['’‘ʻʼ`]", "", text)


def make_hash(kind, text, price=None):
    cleaned = re.sub(r"\W+", "", norm(text))[:1000]
    raw = f"{kind}|{price or ''}|{cleaned}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def is_duplicate(h):
    return bool(run("SELECT id FROM ads WHERE hash=? LIMIT 1", (h,)))


def parse_source_token(token):
    t = (token or "").strip().rstrip("/.")
    if not t:
        return None
    m = re.match(r"^(?:https?://)?t\.me/c/(\d+)(?:/\d+)*$", t, re.I)
    if m:
        return (f"chat:-100{m.group(1)}", f"https://t.me/c/{m.group(1)}")
    m = re.match(r"^(?:https?://)?(?:t\.me|telegram\.me)/(?:s/)?([A-Za-z0-9_]{3,})(?:/\d+)*$", t, re.I)
    if m:
        uname = m.group(1).lower()
        return (f"user:{uname}", f"https://t.me/{uname}")
    m = re.match(r"^@([A-Za-z0-9_]{3,})$", t)
    if m:
        uname = m.group(1).lower()
        return (f"user:{uname}", f"https://t.me/{uname}")
    if re.fullmatch(r"-100\d+", t):
        return (f"chat:{t}", t)
    return None


def parse_sources_list(text):
    parts = re.split(r"[\s,\n;]+", text or "")
    out = {}
    for p in parts:
        parsed = parse_source_token(p)
        if parsed:
            key, raw = parsed
            out[key] = raw
    return list(out.items())


def ad_source_keys(ad):
    keys = set()
    if ad["chat"]:
        keys.add(f"chat:{ad['chat']}")
    link = ad["link"] or ""
    m = re.match(r"^https?://t\.me/c/(\d+)/", link)
    if m:
        keys.add(f"chat:-100{m.group(1)}")
    m = re.match(r"^https?://t\.me/([A-Za-z0-9_]+)/", link)
    if m:
        keys.add(f"user:{m.group(1).lower()}")
    return keys


def save_sub_sources(sub_id, sources):
    for key, raw in sources:
        exists = run("SELECT id FROM sub_sources WHERE sub_id=? AND source_key=?", (sub_id, key))
        if not exists:
            run("INSERT INTO sub_sources(sub_id,source_key,raw_link) VALUES(?,?,?)", (sub_id, key, raw))


def to_int(text):
    digits = re.sub(r"\D", "", text or "")
    return int(digits) if digits and len(digits) < 16 else None


# 130 000 000 | 130.000.000 | 12500 | 1,5
NUM = r"(?<!\d)(\d{1,3}(?:[ .,]\d{3})+(?!\d)(?:[.,]\d{1,2}(?!\d))?|\d+(?:[.,]\d{1,2}(?!\d))?)"


def parse_num(s):
    s = s.replace(" ", "")
    frac = 0.0
    m = re.search(r".,$", s)
    if m:
        frac = float("0." + m[1])
        s = s[:m.start()]
    digits = re.sub(r"\D", "", s)
    return int(digits) + frac if digits and len(digits) < 16 else None


MULT = {"mlrd": 1_000_000_000, "milliard": 1_000_000_000, "mln": 1_000_000,
        "million": 1_000_000, "milion": 1_000_000, "ming": 1_000}


def parse_price(text):
    t = norm(text).replace("\xa0", " ")
    unit = r"(mlrd|milliard|mln|million|milion|ming)"
    usd = r"(?:\$|dollar|y\.?\s?e\b)"
    patterns = [
        (r"\$\s*" + NUM + r"(?:\s*" + unit + r"\b)?", "USD"),
        (NUM + r"\s*(?:" + unit + r"\s*)?" + usd, "USD"),
        (NUM + r"\s*" + unit + r"\b", "UZS"),
        (NUM + r"\s*()(?:som\b|sum\b)", "UZS"),
    ]
    for pattern, cur in patterns:
        m = re.search(pattern, t)
        if m:
            value = parse_num(m[1])
            if value is not None:
                return int(round(value * MULT.get(m[2], 1))), cur
    return None, None


def read_amount(text):
    """Foydalanuvchi yozgan narx: 40000000, 40 000 000, 40 mln, 500 ming."""
    m = re.fullmatch(r"\s*\$?\s*([\d .,]+?)\s*(mlrd|milliard|mln|million|milion|ming)?\s*(?:som|sum|\$|dollar|y\.?e\.?)?\s*",
                     norm(text))
    if not m:
        return None
    value = parse_num(m[1].strip())
    return None if value is None else int(round(value * MULT.get(m[2], 1)))


def parse_year(text):
    t = norm(text)
    m = (re.search(r"\b(19[89]\d|20[0-3]\d)\s*-?\s*(?:yil|y\b|god|g\b)", t)
         or re.search(r"(?:yili?|god)\s*[:\-]?\s*(19[89]\d|20[0-3]\d)\b", t))
    return int(m[1]) if m else None
[1/1/2027 8:26 PM] Alisher Aka: def detect_kind(text):
    t = norm(text)
    if re.search(r"kvartira|xonali|hovli|sotix|uchastka|ijara|\buy(?:lar|i|im)?\b", t):
        return "house"
    if re.search(r"vakansiya|ish kerak|ishga|ishchi|maosh|oylik|\bresume\b", t):
        return "job"
    if re.search(r"yangilik|matbuot|hodisa|\bpressa\b|\bxabar(?:lar)?\b(?!\s*(?:ber|qil|yoz))", t):
        return "news"
    if re.search(r"\btovar|optom|ulgurji|sklad", t):
        return "goods"
    if re.search(r"mahsulot|maxsulot|ishlab chiqar", t):
        return "product"
    return "car"


def make_link(chat, msg_id):
    if getattr(chat, "username", None):
        return f"https://t.me/{chat.username}/{msg_id}"
    cid = str(chat.id)
    if cid.startswith("-100"):
        return f"https://t.me/c/{cid[4:]}/{msg_id}"
    return ""


def web_link(ad):
    """Faqat haqiqiy havolani qaytaradi ('NAMUNA' belgisi havola emas)."""
    link = ad["link"] or ""
    return link if link.startswith("http") else ""


def place_matches(wanted, ad):
    loc = norm(f"{ad['district'] or ''} {ad['body'] or ''}")
    region, _, district = wanted.partition(", ")
    short = lambda name: re.sub(r"\s+(sh|v|t)\.$", "", norm(name)).strip()
    if district:
        return short(district) in loc
    names = [short(d) for d in REGIONS.get(region, [])]
    has_district = any(re.search(r"\b" + re.escape(n), loc) for n in names)
    if region == "Toshkent v.":
        return has_district or bool(re.search(r"toshkent v", loc))
    if region == "Toshkent sh.":
        return has_district or ("toshkent" in loc and not re.search(r"toshkent v", loc))
    return short(region) in loc or has_district


def matches(ad, s, sub_sources_map=None):
    text = norm(f"{ad['title']} {ad['body']}")
    if s["kind"] != ad["kind"] or (s["title"] and norm(s["title"]) not in text):
        return False
    if s["district"] and not place_matches(s["district"], ad):
        return False
    if s["pmin"] is not None or s["pmax"] is not None:
        if ad["price"] is None or (s["cur"] and ad["cur"] != s["cur"]):
            return False
        if s["pmin"] is not None and ad["price"] < s["pmin"]:
            return False
        if s["pmax"] is not None and ad["price"] > s["pmax"]:
            return False
    if s["ymin"] is not None or s["ymax"] is not None:
        if ad["year"] is None:
            return False
        if s["ymin"] is not None and ad["year"] < s["ymin"]:
            return False
        if s["ymax"] is not None and ad["year"] > s["ymax"]:
            return False
    if sub_sources_map is not None:
        wanted_keys = sub_sources_map.get(s["id"], set())
        if wanted_keys and not (wanted_keys & ad_source_keys(ad)):
            return False
    return True


def send_ad(user, ad):
    link = web_link(ad)
    if ad["msg"] and ad["chat"]:
        try:
            bot.forward_message(user, ad["chat"], ad["msg"])
        except Exception:
            pass
        else:
            if link:
                bot.send_message(user, f"🔗 Xabarga o'tish: {link}")
            return
    body = ad["body"] or "E'lon"
    extra = f"\n🔗 Xabar havolasi: {link}" if link else ""
    if ad["photo"]:
        bot.send_photo(user, ad["photo"], caption=body[:1024 - len(extra)] + extra)
    else:
        bot.send_message(user, body[:4000] + extra)


def notify(ad_id):
    rows = run("SELECT * FROM ads WHERE id=?", (ad_id,))
    if not rows:
        return
    ad = rows[0]
    sub_sources_map = {}
    for r in run("SELECT sub_id, source_key FROM sub_sources"):
        sub_sources_map.setdefault(r["sub_id"], set()).add(r["source_key"])
    sent = set()
    for s in run("SELECT * FROM subs"):
        if s["user"] not in sent and s["user"] != ad["user"] and matches(ad, s, sub_sources_map):
            sent.add(s["user"])
            try:
[1/1/2027 8:26 PM] Alisher Aka: link = web_link(ad)
                src_note = f"\n🔗 Havola: {link}" if link else ""
                bot.send_message(s["user"], f"🔔 Kuzatuv so'rovingizga mos e'lon chiqdi!{src_note}")
                send_ad(s["user"], ad)
            except Exception as exc:
                print("Xabar yuborilmadi:", exc, flush=True)


def keyboard(*rows):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for row in rows:
        kb.row(*row)
    return kb


def chunk_rows(items, n=2):
    return [items[i:i + n] for i in range(0, len(items), n)]


def kind_keyboard():
    return keyboard(*chunk_rows([v for _, v in KINDS], 2), [CANCEL])


def region_keyboard(allow_all=True):
    rows = chunk_rows(list(REGIONS.keys()), 2)
    if allow_all:
        rows.append([ALL_REG])
    rows.append([CANCEL])
    return keyboard(*rows)


def district_keyboard(region, allow_all=True):
    rows = chunk_rows(REGIONS.get(region, []), 2)
    if allow_all:
        rows.append([ALL_REG])
    rows.append([CANCEL])
    return keyboard(*rows)


def menu(chat):
    rows = [[SEARCH, SELL], [WANT, MINE]]
    if chat in all_admins():
        rows.append([PANEL])
    return keyboard(*rows)


def approval(ad_id):
    kb = types.InlineKeyboardMarkup()
    kb.row(types.InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"ok:{ad_id}"),
           types.InlineKeyboardButton("❌ Rad etish", callback_data=f"no:{ad_id}"))
    return kb


def add_samples():
    run("DELETE FROM ads WHERE link='NAMUNA'")
    samples = [
        ("car", "Cobalt", 130_000_000, 2020, "Toshkent sh., Chilonzor"),
        ("house", "2 xonali kvartira", 500_000_000, None, "Farg'ona, Bag'dod"),
        ("job", "Python dasturchi", 10_000_000, None, "Toshkent sh., Yunusobod"),
        ("product", "Organik asal", 120_000, None, "Farg'ona, Rishton"),
        ("goods", "Simsiz quloqchin", 250_000, None, "Samarqand, Samarqand sh."),
        ("news", "Yangi metro bekati ochildi", None, None, "Toshkent sh., Sergeli"),
    ]
    for kind, title, price, year, loc in samples:
        body = f"NAMUNA\n{title}\nHudud: {loc}"
        if price:
            body += f"\nNarxi: {price} so'm"
        if year:
            body += f"\nYili: {year}"
        h = make_hash(kind, body, price)
        run("INSERT OR IGNORE INTO ads(kind,title,price,cur,year,district,body,link,user,ok,hash) "
            "VALUES(?,?,?,'UZS',?,?,?,'NAMUNA',0,1,?)", (kind, title, price, year, loc, body, h))


def admin_kb():
    return keyboard([STATS, PENDING], [ADD, DEL], [ADD_ADMIN, LIST_ADMINS], [HELP, BACK])


def admin(chat, text):
    kb = admin_kb()
    reply = "Admin panel:"
    if text == STATS:
        count = lambda q: run("SELECT COUNT(*) FROM " + q)[0][0]
        reply = (f"E'lonlar: {count('ads WHERE ok=1')}\nKutilayotgan: {count('ads WHERE ok=0')}\n"
                 f"Kuzatuv so'rovlari: {count('subs')}\nKuzatilayotgan manbalar: {count('sub_sources')}\n"
                 f"Yordamchi adminlar: {count('admins')}")
    elif text == PENDING:
        total = run("SELECT COUNT(*) FROM ads WHERE ok=0")[0][0]
        for ad in run("SELECT * FROM ads WHERE ok=0 ORDER BY id LIMIT 10"):
            link = web_link(ad)
            caption = (ad["body"] or "E'lon") + (f"\n🔗 {link}" if link else "")
            try:
                if ad["photo"]:
                    bot.send_photo(chat, ad["photo"], caption=caption[:1024], reply_markup=approval(ad["id"]))
                else:
                    bot.send_message(chat, caption[:4000], reply_markup=approval(ad["id"]))
            except Exception as exc:
                print("Kutilayotgan e'lon yuborilmadi:", exc, flush=True)
        reply = f"{total} ta e'lon kutilmoqda."
    elif text == ADD:
        add_samples()
        reply = "6 ta yo'nalish bo'yicha namunalar qo'shildi."
[1/1/2027 8:26 PM] Alisher Aka: elif text == DEL:
        run("DELETE FROM ads WHERE link='NAMUNA'")
        reply = "Namunalar o'chirildi."
    elif text == ADD_ADMIN:
        if chat not in SUPER_ADMINS:
            return bot.send_message(chat, "Faqat bosh admin yordamchi admin qo'sha oladi.", reply_markup=kb)
        states[chat] = {"mode": "add_admin"}
        return bot.send_message(chat, "Yordamchi adminning Telegram ID sini yuboring (yoki undan xabar forward qiling):",
                                reply_markup=keyboard([CANCEL]))
    elif text == LIST_ADMINS:
        super_txt = ", ".join(str(x) for x in sorted(SUPER_ADMINS)) or "yo'q"
        rows = run("SELECT user_id FROM admins ORDER BY user_id")
        bot.send_message(chat, f"👑 Bosh adminlar: {super_txt}\n👤 Yordamchi adminlar: {len(rows)} ta",
                         reply_markup=kb)
        for r in rows:
            uid = r["user_id"]
            mk = None
            if chat in SUPER_ADMINS:
                mk = types.InlineKeyboardMarkup()
                mk.add(types.InlineKeyboardButton("🗑 O'chirish", callback_data=f"deladm:{uid}"))
            bot.send_message(chat, f"ID: <code>{uid}</code>", parse_mode="HTML", reply_markup=mk)
        return
    elif text == HELP:
        reply = ("Kanal: kanal → Administrators → Add Admin → botni tanlang.\n"
                 "Guruh: Add Members → botni qo'shing (avval @BotFather → /setprivacy → Disable).\n"
                 "Bot faqat shundan keyingi yangi e'lonlarni ko'radi.")
    bot.send_message(chat, reply, reply_markup=kb)


def questions(mode, kind):
    prompts = {
        "car": "Model (masalan: Cobalt)",
        "house": "Uy turi (kvartira, hovli)",
        "job": "Kasb yoki lavozim",
        "product": "Mahsulot nomi",
        "goods": "Tovar nomi",
        "news": "Yangilik sarlavhasi",
    }
    name = prompts[kind]
    cur = ("cur", "Valyutani tanlang:")
    if mode == "sell":
        q = [("title", name), cur, ("price", "Narxi (yoki 0 agar yo'q bo'lsa):")]
        if kind == "car":
            q += [("year", "Yili:"), ("km", "Yurgan km:"), ("state", "Holati:")]
        elif kind == "house":
            q += [("rooms", "Xonalar soni:"), ("area", "Maydoni, m²:"), ("floor", "Qavati:")]
        elif kind == "job":
            q += [("schedule", "Ish grafigi:"), ("exp", "Tajriba:")]
        return q + [("region", "Viloyatni tanlang:"), ("district", "Tumanni tanlang yoki yozing:"),
                    ("phone", "Aloqa / manba:"), ("photo", "Rasm yuboring:")]
    q = [("title", name + ", farqi yo'q bo'lsa -"), cur,
         ("pmin", "Eng kam narx (yoki -):"), ("pmax", "Eng yuqori narx (yoki -):")]
    if kind == "car":
        q += [("ymin", "Qaysi yildan (yoki -):"), ("ymax", "Qaysi yilgacha (yoki -):")]
    q += [("region", "Viloyatni tanlang (yoki Barcha hudud):"),
          ("district", "Tumanni tanlang yoki yozing (yoki Barcha hudud):")]
    if mode == "want":
        q += [("sources", "Kuzatmoqchi bo'lgan kanal/guruh linklarini yuboring (vergul yoki yangi qatorda, ixtiyoriy -):")]
    return q


def ask(chat):
    st = states[chat]
    key, text = st["q"][st["i"]]
    allow_all = st["mode"] != "sell"
    if key == "cur":
        kb = keyboard(["So'm", "Dollar"], [CANCEL])
    elif key == "region":
        kb = region_keyboard(allow_all=allow_all)
    elif key == "district":
        kb = district_keyboard(st["data"].get("region"), allow_all=allow_all)
    elif key == "sources":
        kb = keyboard([ALL_REG], [CANCEL])
    else:
        kb = keyboard([CANCEL])
    bot.send_message(chat, text, reply_markup=kb)


@bot.message_handler(commands=["start"], chat_types=["private"])
def start(m):
    states.pop(m.chat.id, None)
    bot.send_message(m.chat.id, "Assalomu alaykum! Kerakli tugmani bosing.", reply_markup=menu(m.chat.id))


@bot.message_handler(content_types=["text", "photo"], chat_types=["private"])
[1/1/2027 8:26 PM] Alisher Aka: def private(m):
    chat, text = m.chat.id, (m.text or "").strip()
    if text in (CANCEL, BACK):
        return start(m)
    if chat in all_admins() and text in (PANEL, STATS, PENDING, ADD, DEL, HELP, ADD_ADMIN, LIST_ADMINS):
        states.pop(chat, None)
        return admin(chat, text)
    if text in (SEARCH, SELL, WANT):
        states[chat] = {"mode": {SEARCH: "search", SELL: "sell", WANT: "want"}[text]}
        return bot.send_message(chat, "Nima kerak? Yo'nalishni tanlang:", reply_markup=kind_keyboard())
    if text == MINE:
        states.pop(chat, None)
        subs = run("SELECT * FROM subs WHERE user=?", (chat,))
        show = lambda v: "-" if v is None else v
        for s in subs:
            srcs = run("SELECT raw_link FROM sub_sources WHERE sub_id=?", (s["id"],))
            src_txt = ", ".join(r["raw_link"] for r in srcs) if srcs else "barcha kanallar"
            kb = types.InlineKeyboardMarkup()
            kb.row(
                types.InlineKeyboardButton("➕ Kanal qo'shish", callback_data=f"addsrc:{s['id']}"),
                types.InlineKeyboardButton("🗑 O'chirish", callback_data=f"del:{s['id']}"),
            )
            klabel = KIND_LABELS.get(s["kind"], s["kind"])
            info = (f"{klabel} | {s['title'] or 'Hammasi'} | narx {show(s['pmin'])}…{show(s['pmax'])} {s['cur'] or ''}"
                    f" | yil {show(s['ymin'])}…{show(s['ymax'])} | {s['district'] or 'barcha hudud'}\n"
                    f"📡 Manbalar: {src_txt}")
            bot.send_message(chat, info[:4000], reply_markup=kb)
        return None if subs else bot.send_message(chat, "So'rov yo'q.", reply_markup=menu(chat))
    st = states.get(chat)
    if not st:
        return start(m)
    if st.get("mode") == "add_admin":
        states.pop(chat, None)
        if chat not in SUPER_ADMINS:
            return bot.send_message(chat, "Ruxsat yo'q.", reply_markup=menu(chat))
        if getattr(m, "forward_from", None):
            uid = m.forward_from.id
        elif getattr(m, "forward_date", None):
            # Forward yashirilgan: matndagi raqamni ID deb olmaymiz
            uid = None
        else:
            uid = int(text) if re.fullmatch(r"\d{5,15}", text) else None
        if not uid:
            return bot.send_message(chat, "ID aniqlanmadi. Faqat raqamli Telegram ID yuboring.", reply_markup=admin_kb())
        if uid in SUPER_ADMINS:
            return bot.send_message(chat, "Bu foydalanuvchi allaqachon bosh admin.", reply_markup=admin_kb())
        run("INSERT OR REPLACE INTO admins(user_id, added_by) VALUES(?, ?)", (uid, chat))
        return bot.send_message(chat, f"✅ {uid} yordamchi admin qilib qo'shildi.", reply_markup=admin_kb())
    if st.get("mode") == "add_sources":
        sub_id = st["sub_id"]
        parsed = parse_sources_list(text)
        states.pop(chat, None)
        if not parsed:
            return bot.send_message(chat, "Yaroqli kanal/guruh havolasi topilmadi (masalan: https://t.me/kanal).",
                                    reply_markup=menu(chat))
        save_sub_sources(sub_id, parsed)
        return bot.send_message(chat, f"✅ {len(parsed)} ta manba qo'shildi.", reply_markup=menu(chat))
    if "kind" not in st:
        if text not in LABEL_TO_KIND:
            return bot.send_message(chat, "Ro'yxatdagi yo'nalish tugmalaridan birini bosing.")
        st.update(kind=LABEL_TO_KIND[text], i=0, data={})
        st["q"] = questions(st["mode"], st["kind"])
        return ask(chat)
    key = st["q"][st["i"]][0]
    skip = (text in ("-", ALL_REG)) and st["mode"] != "sell"
    if key == "photo":
        if not m.photo:
            return bot.send_message(chat, "Iltimos, rasm yuboring.")
        value = m.photo[-1].file_id
    elif not text:
        return bot.send_message(chat, "Matn yozing.")
    elif key == "cur":
[1/1/2027 8:26 PM] Alisher Aka: value = {"So'm": "UZS", "Dollar": "USD"}.get(text)
        if not value:
            return bot.send_message(chat, "So'm yoki Dollar tugmasini bosing.")
    elif key == "region":
        if skip:
            st["data"]["region"] = None
            st["data"]["district"] = None
            st["i"] += 2
            return ask(chat) if st["i"] < len(st["q"]) else finish(chat, states.pop(chat))
        if text not in REGIONS:
            return bot.send_message(chat, "Iltimos, tugmalardan viloyatni tanlang.")
        value = text
    elif key == "district":
        value = None if skip else text[:100]
    elif key == "sources":
        value = [] if skip else parse_sources_list(text)
        if not skip and not value:
            return bot.send_message(chat, "Havola noto'g'ri. Masalan: @kanal yoki https://t.me/kanal (yoki -)")
    elif skip:
        value = None
    elif key in ("price", "pmin", "pmax"):
        value = read_amount(text)
        if value is None:
            return bot.send_message(chat, "Narxni raqamda yozing. Masalan: 40000000 yoki 40 mln")
    elif key in ("year", "ymin", "ymax"):
        value = to_int(text)
        if value is None or not 1900 <= value <= 2100:
            return bot.send_message(chat, "Yilni to'g'ri yozing. Masalan: 2020")
    else:
        value = text[:150]
    data = st["data"]
    if key == "pmax" and value is not None and data.get("pmin") is not None and value < data["pmin"]:
        return bot.send_message(chat, "Eng yuqori narx eng kam narxdan kichik bo'lmasin.")
    if key == "ymax" and value is not None and data.get("ymin") is not None and value < data["ymin"]:
        return bot.send_message(chat, "Bu yil boshlang'ich yildan kichik bo'lmasin.")
    data[key] = value
    st["i"] += 1
    if st["i"] < len(st["q"]):
        return ask(chat)
    finish(chat, states.pop(chat))


def finish(chat, st):
    d, kind = st["data"], st["kind"]
    loc = ", ".join(x for x in (d.get("region"), d.get("district")) if x) or None
    if st["mode"] == "sell":
        labels = {
            "year": "Yili", "km": "Yurgani, km", "state": "Holati",
            "rooms": "Xonalar", "area": "Maydoni", "floor": "Qavati",
            "schedule": "Grafik", "exp": "Tajriba", "phone": "Aloqa"
        }
        money = "so'm" if d["cur"] == "UZS" else "$"
        parts = [f"[{KIND_LABELS[kind]}] {d['title']}", f"Narxi: {d['price']} {money}"]
        if loc:
            parts.append(f"Hudud: {loc}")
        parts += [f"{v}: {d[k]}" for k, v in labels.items() if k in d]
        body = "\n".join(parts)
        h = make_hash(kind, body, d["price"])
        duplicate = "⚠️ Bunday e'lon allaqachon mavjud (dublikat)."
        if is_duplicate(h):
            return bot.send_message(chat, duplicate, reply_markup=menu(chat))
        try:
            ad = run("INSERT INTO ads(kind,title,price,cur,year,district,body,photo,user,ok,hash) "
                     "VALUES(?,?,?,?,?,?,?,?,?,0,?)", (kind, d["title"], d["price"], d["cur"],
                     d.get("year"), loc, body, d["photo"], chat, h))
        except sqlite3.IntegrityError:
            return bot.send_message(chat, duplicate, reply_markup=menu(chat))
        for admin_id in all_admins():
            try:
                bot.send_photo(admin_id, d["photo"], caption=body[:1024], reply_markup=approval(ad))
            except Exception as exc:
                print("Adminga yuborilmadi:", exc, flush=True)
        return bot.send_message(chat, "E'lon admin tasdig'iga yuborildi.", reply_markup=menu(chat))
    s = {k: d.get(k) for k in ("title", "cur", "pmin", "pmax", "ymin", "ymax")}
    s["kind"] = kind
    s["district"] = loc
    if st["mode"] == "want":
        sub_id = run("INSERT INTO subs(user,kind,title,cur,pmin,pmax,ymin,ymax,district) "
                     "VALUES(?,?,?,?,?,?,?,?,?)", (chat, kind, s["title"], s["cur"], s["pmin"],
[1/1/2027 8:26 PM] Alisher Aka: s["pmax"], s["ymin"], s["ymax"], s["district"]))
        sources = d.get("sources") or []
        if sources:
            save_sub_sources(sub_id, sources)
        msg = f"✅ Saqlandi ({len(sources)} ta manba). Mos e'lon chiqsa havola bilan xabar beraman." if sources else \
              "✅ Saqlandi. Mos e'lon chiqsa xabar beraman."
        return bot.send_message(chat, msg, reply_markup=menu(chat))
    found = [a for a in run("SELECT * FROM ads WHERE ok=1 ORDER BY id DESC") if matches(a, s)][:6]
    bot.send_message(chat, f"Topildi: {len(found)} ta" if found else "Hozircha mos e'lon yo'q.",
                     reply_markup=menu(chat))
    for ad in found:
        try:
            send_ad(chat, ad)
        except Exception as exc:
            print("E'lon yuborilmadi:", exc, flush=True)


@bot.callback_query_handler(func=lambda c: True)
def callback(c):
    action, _, num = (c.data or "").partition(":")
    if not num.isdigit():
        return bot.answer_callback_query(c.id, "Noto'g'ri tugma")
    num = int(num)
    user = c.from_user.id
    if action == "del":
        run("DELETE FROM sub_sources WHERE sub_id=? AND EXISTS(SELECT 1 FROM subs WHERE id=? AND user=?)",
            (num, num, user))
        run("DELETE FROM subs WHERE id=? AND user=?", (num, user))
        bot.answer_callback_query(c.id, "O'chirildi")
        return bot.edit_message_text("🗑 So'rov o'chirildi.", c.message.chat.id, c.message.message_id)
    if action == "addsrc":
        if not run("SELECT id FROM subs WHERE id=? AND user=?", (num, user)):
            return bot.answer_callback_query(c.id, "So'rov topilmadi")
        states[c.message.chat.id] = {"mode": "add_sources", "sub_id": num}
        bot.answer_callback_query(c.id, "Havolalarni yuboring")
        return bot.send_message(c.message.chat.id,
                                "Qo'shmoqchi bo'lgan kanal/guruh havolalarini yuboring (masalan: https://t.me/kanal1, @kanal2):",
                                reply_markup=keyboard([CANCEL]))
    if action == "deladm":
        if user not in SUPER_ADMINS:
            return bot.answer_callback_query(c.id, "Faqat bosh admin uchun")
        run("DELETE FROM admins WHERE user_id=?", (num,))
        bot.answer_callback_query(c.id, "O'chirildi")
        return bot.edit_message_text(f"🗑 O'chirildi: {num}", c.message.chat.id, c.message.message_id)
    if action not in ("ok", "no"):
        return bot.answer_callback_query(c.id)
    if user not in all_admins():
        return bot.answer_callback_query(c.id, "Faqat admin uchun")
    rows = run("SELECT * FROM ads WHERE id=? AND ok=0", (num,))
    if not rows:
        return bot.answer_callback_query(c.id, "Allaqachon ko'rilgan")
    if action == "ok":
        run("UPDATE ads SET ok=1 WHERE id=?", (num,))
    else:
        # Rad etilgan e'lonni tuzatib qayta yuborish mumkin bo'lsin
        run("UPDATE ads SET ok=-1, hash=NULL WHERE id=?", (num,))
    bot.answer_callback_query(c.id, "Bajarildi")
    try:
        bot.edit_message_reply_markup(c.message.chat.id, c.message.message_id, reply_markup=None)
        bot.send_message(rows[0]["user"], "✅ E'loningiz tasdiqlandi." if action == "ok"
                         else "❌ E'loningiz rad etildi.")
    except Exception as exc:
        print("Natija yuborilmadi:", exc, flush=True)
    if action == "ok":
        notify(num)


def from_chat(m):
    """Kanal yoki guruhdagi e'lonni dublikat tekshiruvi va havola bilan saqlaydi."""
    text = m.text or m.caption or ""
    price, cur = parse_price(text)
    t = norm(text)
    wanted = any(s["title"] and norm(s["title"]) in t for s in run("SELECT title FROM subs"))
    if price is None and not wanted and not m.photo:
        return
    kind = detect_kind(text)
    photo = m.photo[-1].file_id if m.photo else None
[1/1/2027 8:26 PM] Alisher Aka: # Matnsiz rasmlar bir-birining dublikati bo'lib qolmasin
    unique = text or (m.photo[-1].file_unique_id if m.photo else f"{m.chat.id}:{m.message_id}")
    h = make_hash(kind, unique, price)
    if is_duplicate(h):
        return
    link = make_link(m.chat, m.message_id)
    try:
        ad = run("INSERT INTO ads(kind,title,price,cur,year,district,body,photo,chat,msg,link,user,ok,hash) "
                 "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1,?)", (kind, "", price, cur,
                 parse_year(text), "", text, photo, m.chat.id, m.message_id, link, 0, h))
    except sqlite3.IntegrityError:
        return
    notify(ad)


bot.channel_post_handler(content_types=["text", "photo", "video"])(from_chat)
bot.message_handler(content_types=["text", "photo", "video"],
                    chat_types=["group", "supergroup"])(from_chat)

app = Flask(name)


@app.route("/")
def home():
    return "Bot ishlayapti"


def run_polling():
    while True:
        try:
            bot.remove_webhook()  # eski webhook polling'ga xalaqit bermasin
            bot.infinity_polling(skip_pending=True, timeout=25, long_polling_timeout=15,
                                 allowed_updates=["message", "channel_post", "callback_query"])
        except Exception as exc:
            print("Polling xatosi:", exc, flush=True)
        time.sleep(5)


init_db()
threading.Thread(target=run_polling, daemon=True).start()

if name == "main":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
