import os, re, html, time, sqlite3, threading
import telebot
from telebot import types
from flask import Flask

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])
ADMINS = {int(x) for x in re.findall(r"\d+", os.environ.get("ADMIN_IDS", ""))}
DB = os.environ.get("DB_PATH", "bot.db")

SEARCH, SELL, WANT, MINE = "🔍 Qidirish", "📝 E'lon berish", "🔔 Menga kerak", "📋 So'rovlarim"
CAR, HOUSE, CANCEL = "🚗 Moshina", "🏠 Uy", "❌ Bekor qilish"
states = {}
PANEL, STATS, PENDING = "🛠 Admin panel", "📊 Statistika", "⏳ Kutilayotganlar"
ADD, DEL, HELP, BACK = "➕ Namunalarni qo'shish", "🗑 Namunalarni o'chirish", "📢 Kanal qo'shish", "⬅️ Orqaga"


def run(sql, args=()):
    con = sqlite3.connect(DB, timeout=20)
    con.row_factory = sqlite3.Row
    with con:
        cur = con.execute(sql, args)
        rows, last = cur.fetchall(), cur.lastrowid
    con.close()
    return rows if sql.startswith("SELECT") else last


def init_db():
    run("""CREATE TABLE IF NOT EXISTS ads(id INTEGER PRIMARY KEY, kind TEXT, title TEXT,
        price INTEGER, cur TEXT, year INTEGER, district TEXT, body TEXT, photo TEXT,
        chat INTEGER, msg INTEGER, link TEXT, user INTEGER, ok INTEGER)""")
    run("""CREATE TABLE IF NOT EXISTS subs(id INTEGER PRIMARY KEY, user INTEGER, kind TEXT,
        title TEXT, cur TEXT, pmin INTEGER, pmax INTEGER, ymin INTEGER, ymax INTEGER,
        district TEXT)""")


CYR = dict(zip("абвгдежзийклмнопрстуфхэўқғҳ",
               "a b v g d e j z i y k l m n o p r s t u f x e o q g h".split()))
CYR.update({"ё": "yo", "ю": "yu", "я": "ya", "ч": "ch", "ш": "sh", "ц": "s", "ъ": "", "ь": ""})


def norm(text):
    text = "".join(CYR.get(c, c) for c in (text or "").lower())
    return re.sub(r"['’‘ʻʼ`]", "", text)


def to_int(text):
    digits = re.sub(r"\D", "", text)
    return int(digits) if digits and len(digits) < 13 else None


NUM = r"(\d+(?:[ .,]\d{3})*(?:[.,]\d{1,2})?)"


def parse_price(text):
    t = norm(text)
    m = re.search(r"\$\s*" + NUM, t) or re.search(NUM + r"\s*(?:\$|dollar|y\.?\s?e\b)", t)
    if m:
        return to_int(m[1]), "USD"
    m = re.search(NUM + r"\s*(mln|million|milion)", t)
    if m:
        return int(float(m[1].replace(" ", "").replace(",", ".")) * 1_000_000), "UZS"
    m = re.search(NUM + r"\s*ming\s*(?:som|sum)", t)
    if m:
        return to_int(m[1]) * 1000, "UZS"
    m = re.search(NUM + r"\s*(?:som\b|sum\b)", t)
    if m:
        return to_int(m[1]), "UZS"
    return None, None


def parse_year(text):
    t = norm(text)
    m = (re.search(r"\b(19[89]\d|20[0-2]\d)\s*-?\s*(?:yil|y\b|god|g\b)", t)
         or re.search(r"(?:yili?|god)\s*[:\-]?\s*(19[89]\d|20[0-2]\d)\b", t))
    return int(m[1]) if m else None


def matches(ad, s):
    text = norm(f"{ad['title']} {ad['body']}")
    if s["kind"] != ad["kind"] or (s["title"] and norm(s["title"]) not in text):
        return False
    if s["district"] and norm(s["district"]) not in norm(f"{ad['district']} {ad['body']}"):
        return False
    if s["pmin"] is not None or s["pmax"] is not None:
        if ad["price"] is None or ad["cur"] != s["cur"]:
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
    return True


def send_ad(user, ad):
    if ad["msg"]:
        try:
            bot.forward_message(user, ad["chat"], ad["msg"])
        except Exception:
            bot.send_message(user, html.escape(ad["body"][:3500] + "\n" + (ad["link"] or "")),
                             parse_mode="HTML")
    elif ad["photo"]:
        bot.send_photo(user, ad["photo"], caption=ad["body"][:1024])
    else:
        bot.send_message(user, ad["body"][:4000])


def notify(ad_id):
    ad = run("SELECT * FROM ads WHERE id=?", (ad_id,))[0]
    sent = set()
    for s in run("SELECT * FROM subs"):
        if s["user"] not in sent and s["user"] != ad["user"] and matches(ad, s):
            sent.add(s["user"])
            try:
                bot.send_message(s["user"], "🔔 So'rovingizga mos e'lon chiqdi:")
                send_ad(s["user"], ad)
            except Exception as exc:
                print("Xabar yuborilmadi:", exc, flush=True)


def keyboard(*rows):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for row in rows:
        kb.row(*row)
    return kb


def menu(chat):
    rows = [[SEARCH, SELL], [WANT, MINE]]
    if chat in ADMINS:
        rows.append([PANEL])
    return keyboard(*rows)


def approval(ad_id):
    kb = types.InlineKeyboardMarkup()
    kb.row(types.InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"ok:{ad_id}"),
           types.InlineKeyboardButton("❌ Rad etish", callback_data=f"no:{ad_id}"))
    return kb


def add_samples():
    run("DELETE FROM ads WHERE link='NAMUNA'")
    cars = [("Matiz", 40_000_000, 2010), ("Damas", 75_000_000, 2018), ("Nexia", 70_000_000, 2012),
            ("Cobalt", 130_000_000, 2020), ("Gentra", 150_000_000, 2021), ("Spark", 95_000_000, 2019)]
    houses = [(f"{n} xonali kvartira", n * 250_000_000, None) for n in range(1, 7)]
    for kind, items in (("car", cars), ("house", houses)):
        for title, price, year in items:
            body = f"NAMUNA\n{title}\nNarxi: {price} so'm\nTumani: Chilonzor"
            if year:
                body += f"\nYili: {year}"
            run("INSERT INTO ads(kind,title,price,cur,year,district,body,link,ok) "
                "VALUES(?,?,?,'UZS',?,'Chilonzor',?,'NAMUNA',1)", (kind, title, price, year, body))


def admin(chat, text):
    kb = keyboard([STATS, PENDING], [ADD, DEL], [HELP, BACK])
    reply = "Admin panel:"
    if text == STATS:
        count = lambda q: run("SELECT COUNT(*) FROM " + q)[0][0]
        reply = (f"E'lonlar: {count('ads WHERE ok=1')}\nKutilayotgan: {count('ads WHERE ok=0')}\n"
                 f"Kuzatuv so'rovlari: {count('subs')}")
    elif text == PENDING:
        rows = run("SELECT * FROM ads WHERE ok=0 LIMIT 10")
        for ad in rows:
            bot.send_photo(chat, ad["photo"], caption=ad["body"][:1024], reply_markup=approval(ad["id"]))
        reply = f"{len(rows)} ta e'lon kutilmoqda."
    elif text == ADD:
        add_samples()
        reply = "6 ta moshina va 6 ta uy namunasi qo'shildi."
    elif text == DEL:
        run("DELETE FROM ads WHERE link='NAMUNA'")
        reply = "Namunalar o'chirildi."
    elif text == HELP:
        reply = ("Kanal: kanal → Administrators → Add Admin → botni tanlang.\n"
                 "Guruh: Add Members → botni qo'shing (avval @BotFather → /setprivacy → Disable).\n"
                 "Bot faqat shundan keyingi yangi e'lonlarni ko'radi.")
    bot.send_message(chat, reply, reply_markup=kb)


def questions(mode, kind):
    car = kind == "car"
    name = "Model (masalan: Matiz)" if car else "Uy turi (kvartira, hovli)"
    cur = ("cur", "Valyutani tanlang:")
    if mode == "sell":
        q = [("title", name), cur, ("price", "Narxi (faqat raqam):")]
        if car:
            q += [("year", "Yili:"), ("km", "Yurgan km:"), ("state", "Holati:")]
        else:
            q += [("rooms", "Xonalar soni:"), ("area", "Maydoni, m²:"), ("floor", "Qavati:")]
        return q + [("district", "Tumani:"), ("phone", "Telefon:"), ("photo", "Rasm yuboring:")]
    q = [("title", name + ", farqi yo'q bo'lsa -"), cur,
         ("pmin", "Eng kam narx (yoki -):"), ("pmax", "Eng yuqori narx (yoki -):")]
    if car:
        q += [("ymin", "Qaysi yildan (yoki -):"), ("ymax", "Qaysi yilgacha (yoki -):")]
    return q + [("district", "Tuman (yoki -):")]


def ask(chat):
    st = states[chat]
    key, text = st["q"][st["i"]]
    rows = [["So'm", "Dollar"]] if key == "cur" else []
    bot.send_message(chat, text, reply_markup=keyboard(*rows, [CANCEL]))


@bot.message_handler(commands=["start"], chat_types=["private"])
def start(m):
    states.pop(m.chat.id, None)
    bot.send_message(m.chat.id, "Assalomu alaykum! Kerakli tugmani bosing.", reply_markup=menu(m.chat.id))


@bot.message_handler(content_types=["text", "photo"], chat_types=["private"])
def private(m):
    chat, text = m.chat.id, (m.text or "").strip()
    if text == CANCEL:
        return start(m)
    if text == BACK:
        return start(m)
    if chat in ADMINS and text in (PANEL, STATS, PENDING, ADD, DEL, HELP):
        states.pop(chat, None)
        return admin(chat, text)
    if text in (SEARCH, SELL, WANT):
        states[chat] = {"mode": {SEARCH: "search", SELL: "sell", WANT: "want"}[text]}
        return bot.send_message(chat, "Nima kerak?", reply_markup=keyboard([CAR, HOUSE], [CANCEL]))
    if text == MINE:
        subs = run("SELECT * FROM subs WHERE user=?", (chat,))
        for s in subs:
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("🗑 O'chirish", callback_data=f"del:{s['id']}"))
            info = (f"{s['title'] or 'Hammasi'} | narx {s['pmin'] or '-'}…{s['pmax'] or '-'} {s['cur']}"
                    f" | yil {s['ymin'] or '-'}…{s['ymax'] or '-'} | {s['district'] or 'barcha tuman'}")
            bot.send_message(chat, info, reply_markup=kb)
        return None if subs else bot.send_message(chat, "So'rov yo'q.")
    st = states.get(chat)
    if not st:
        return start(m)
    if "kind" not in st:
        if text not in (CAR, HOUSE):
            return bot.send_message(chat, "Moshina yoki Uy tugmasini bosing.")
        st.update(kind="car" if text == CAR else "house", i=0, data={})
        st["q"] = questions(st["mode"], st["kind"])
        return ask(chat)
    key = st["q"][st["i"]][0]
    skip = text == "-" and st["mode"] != "sell"
    if key == "photo":
        if not m.photo:
            return bot.send_message(chat, "Iltimos, rasm yuboring.")
        value = m.photo[-1].file_id
    elif key == "cur":
        value = {"So'm": "UZS", "Dollar": "USD"}.get(text)
        if not value:
            return bot.send_message(chat, "So'm yoki Dollar tugmasini bosing.")
    elif skip:
        value = None
    elif key in ("price", "pmin", "pmax", "year", "ymin", "ymax"):
        value = to_int(text)
        if value is None:
            return bot.send_message(chat, "Faqat raqam yozing. Masalan: 40000000")
    else:
        if not text:
            return bot.send_message(chat, "Matn yozing.")
        value = text[:100]
    st["data"][key] = value
    st["i"] += 1
    if st["i"] < len(st["q"]):
        return ask(chat)
    finish(chat, states.pop(chat))


def finish(chat, st):
    d, kind = st["data"], st["kind"]
    if st["mode"] == "sell":
        labels = {"year": "Yili", "km": "Yurgani, km", "state": "Holati", "rooms": "Xonalar",
                  "area": "Maydoni", "floor": "Qavati", "district": "Tumani", "phone": "Telefon"}
        money = "so'm" if d["cur"] == "UZS" else "$"
        body = "\n".join([d["title"], f"Narxi: {d['price']} {money}"]
                         + [f"{v}: {d[k]}" for k, v in labels.items() if k in d])
        ad = run("INSERT INTO ads(kind,title,price,cur,year,district,body,photo,user,ok) "
                 "VALUES(?,?,?,?,?,?,?,?,?,0)", (kind, d["title"], d["price"], d["cur"],
                 d.get("year"), d["district"], body, d["photo"], chat))
        for admin_id in ADMINS:
            try:
                bot.send_photo(admin_id, d["photo"], caption=body[:1024], reply_markup=approval(ad))
            except Exception as exc:
                print("Adminga yuborilmadi:", exc, flush=True)
        return bot.send_message(chat, "E'lon admin tasdig'iga yuborildi.", reply_markup=menu(chat))
    s = {k: d.get(k) for k in ("title", "cur", "pmin", "pmax", "ymin", "ymax", "district")}
    s["kind"] = kind
    if st["mode"] == "want":
        run("INSERT INTO subs(user,kind,title,cur,pmin,pmax,ymin,ymax,district) "
            "VALUES(?,?,?,?,?,?,?,?,?)", (chat, kind, s["title"], s["cur"], s["pmin"],
            s["pmax"], s["ymin"], s["ymax"], s["district"]))
        return bot.send_message(chat, "✅ Saqlandi. Mos e'lon chiqsa xabar beraman.",
                                reply_markup=menu(chat))
    found = [a for a in run("SELECT * FROM ads WHERE ok=1 ORDER BY id DESC") if matches(a, s)][:6]
    bot.send_message(chat, f"Topildi: {len(found)} ta" if found else "Hozircha mos e'lon yo'q.",
                     reply_markup=menu(chat))
    for ad in found:
        send_ad(chat, ad)


@bot.callback_query_handler(func=lambda c: True)
def callback(c):
    action, num = c.data.split(":")
    if action == "del":
        run("DELETE FROM subs WHERE id=? AND user=?", (num, c.from_user.id))
        return bot.answer_callback_query(c.id, "O'chirildi")
    if c.from_user.id not in ADMINS:
        return bot.answer_callback_query(c.id, "Faqat admin uchun")
    ad = run("SELECT * FROM ads WHERE id=? AND ok=0", (num,))
    if not ad:
        return bot.answer_callback_query(c.id, "Allaqachon ko'rilgan")
    run("UPDATE ads SET ok=? WHERE id=?", (1 if action == "ok" else -1, num))
    bot.answer_callback_query(c.id, "Bajarildi")
    if action == "ok":
        notify(int(num))


def from_chat(m):
    """Kanal yoki guruhdagi e'lonni saqlaydi."""
    text = m.text or m.caption or ""
    price, cur = parse_price(text)
    t = norm(text)
    wanted = any(s["title"] and norm(s["title"]) in t for s in run("SELECT title FROM subs"))
    if price is None and not wanted:
        return
    house = re.search(r"kvartira|xonali|hovli|sotix|uchastka", t)
    link = f"https://t.me/{m.chat.username}/{m.message_id}" if m.chat.username else ""
    ad = run("INSERT INTO ads(kind,title,price,cur,year,district,body,chat,msg,link,ok) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,1)", ("house" if house else "car", "", price, cur,
             parse_year(text), "", text, m.chat.id, m.message_id, link))
    notify(ad)


bot.channel_post_handler(content_types=["text", "photo", "video"])(from_chat)
bot.message_handler(content_types=["text", "photo", "video"],
                    chat_types=["group", "supergroup"])(from_chat)

app = Flask(__name__)


@app.route("/")
def home():
    return "Bot ishlayapti"


def run_polling():
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=25, long_polling_timeout=15,
                                 allowed_updates=["message", "channel_post", "callback_query"])
        except Exception as exc:
            print("Polling xatosi:", exc, flush=True)
        time.sleep(5)


if __name__ == "__main__":
    init_db()
    threading.Thread(target=run_polling, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
