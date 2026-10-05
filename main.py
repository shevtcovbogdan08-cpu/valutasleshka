import os
import json
import sqlite3
import logging
import datetime as dt
import urllib.parse
import requests
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    InlineQueryResultArticle, InputTextMessageContent
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    InlineQueryHandler, ContextTypes
)

TOKEN = os.environ.get('BOT_TOKEN')
CHECK_INTERVAL = int(os.environ.get('CHECK_INTERVAL', 3600))
DB_PATH = os.environ.get('DB_PATH', 'bot.db')

CURRENCIES = ['USD', 'EUR', 'KZT', 'GBP', 'CNY', 'JPY', 'TRY', 'UAH', 'AED']
CURRENCY_NAMES = {
    'USD': 'Доллар', 'EUR': 'Евро', 'KZT': 'Тенге',
    'GBP': 'Фунт', 'CNY': 'Юань', 'JPY': 'Йена',
    'TRY': 'Лира', 'UAH': 'Гривна', 'AED': 'Дирхам'
}

I18N = {
    'ru': {
        'start': "⚡️ *{name}*, привет!\n\n🛰 *Валютный Радар*\n\n"
                 "💱 `/rate` — курсы с трендом\n"
                 "📈 `/trend USD` — тренд за 7 дней\n"
                 "💸 `/convert 100 USD` — конвертер\n"
                 "💰 `/crypto BTC` — крипта\n"
                 "🔔 `/subscribe USD 2` — уведомления\n"
                 "⏰ `/digest 09:00` — ежедневная сводка\n"
                 "🌐 `/lang en` — сменить язык\n"
                 "📋 `/mysubs` — мои подписки",
        'rates': "💱 *Курсы к рублю:*",
        'up': "📈", 'down': "📉", 'flat': "➖",
        'choose_lang': "Выбери язык:", 'lang_set': "✅ Язык: Русский",
        'digest_set': "✅ Сводка будет приходить в {t} МСК",
        'digest_off': "🔕 Сводка отключена",
        'subs': "📋 *Твои подписки:*", 'no_subs': "Нет активных подписок.",
        'no_data': "⚠️ Нет данных", 'trend_7d': "за 7 дней",
    },
    'en': {
        'start': "⚡️ *{name}*, hi!\n\n🛰 *Currency Radar*\n\n"
                 "💱 `/rate` — rates with trend\n"
                 "📈 `/trend USD` — 7-day trend\n"
                 "💸 `/convert 100 USD` — converter\n"
                 "💰 `/crypto BTC` — crypto\n"
                 "🔔 `/subscribe USD 2` — alerts\n"
                 "⏰ `/digest 09:00` — daily digest\n"
                 "🌐 `/lang ru` — change language\n"
                 "📋 `/mysubs` — my subscriptions",
        'rates': "💱 *Rates to RUB:*",
        'up': "📈", 'down': "📉", 'flat': "➖",
        'choose_lang': "Choose language:", 'lang_set': "✅ Language: English",
        'digest_set': "✅ Digest will arrive at {t} MSK",
        'digest_off': "🔕 Digest disabled",
        'subs': "📋 *Your subscriptions:*", 'no_subs': "No active subscriptions.",
        'no_data': "⚠️ No data", 'trend_7d': "over 7 days",
    }
}

last_rates = {}
thresholds_cache = {}
subscribers_cache = set()

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)


# ─── DB ────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        chat_id INTEGER PRIMARY KEY,
        lang TEXT DEFAULT 'ru',
        digest_time TEXT
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS subs (
        chat_id INTEGER,
        code TEXT,
        threshold REAL,
        PRIMARY KEY (chat_id, code)
    )""")
    conn.commit()
    conn.close()


def db_get_user(chat_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT lang, digest_time FROM users WHERE chat_id=?", (chat_id,)).fetchone()
    if row is None:
        conn.execute("INSERT INTO users (chat_id) VALUES (?)", (chat_id,))
        conn.commit()
        row = ('ru', None)
    conn.close()
    return {'lang': row[0] or 'ru', 'digest_time': row[1]}


def db_set_lang(chat_id, lang):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("INSERT INTO users (chat_id, lang) VALUES (?, ?) "
                 "ON CONFLICT(chat_id) DO UPDATE SET lang=excluded.lang", (chat_id, lang))
    conn.commit(); conn.close()


def db_set_digest(chat_id, time_str):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("INSERT INTO users (chat_id, digest_time) VALUES (?, ?) "
                 "ON CONFLICT(chat_id) DO UPDATE SET digest_time=excluded.digest_time", (chat_id, time_str))
    conn.commit(); conn.close()


def db_add_sub(chat_id, code, thr):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("INSERT OR REPLACE INTO subs (chat_id, code, threshold) VALUES (?, ?, ?)",
                 (chat_id, code, thr))
    conn.commit(); conn.close()
    subscribers_cache.add(chat_id)
    thresholds_cache.setdefault(chat_id, {})[code] = thr


def db_remove_subs(chat_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM subs WHERE chat_id=?", (chat_id,))
    conn.commit(); conn.close()
    subscribers_cache.discard(chat_id)
    thresholds_cache.pop(chat_id, None)


def db_get_subs(chat_id):
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT code, threshold FROM subs WHERE chat_id=?", (chat_id,)).fetchall()
    conn.close()
    return dict(rows)


def db_load_all_subs():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT chat_id, code, threshold FROM subs").fetchall()
    conn.close()
    for chat_id, code, thr in rows:
        subscribers_cache.add(chat_id)
        thresholds_cache.setdefault(chat_id, {})[code] = thr


def db_get_digest_users():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT chat_id, lang FROM users WHERE digest_time IS NOT NULL").fetchall()
    conn.close()
    return rows


# ─── RATES ─────────────────────────────────────────────────
def t(chat_id, key, **kw):
    lang = db_get_user(chat_id)['lang'] if chat_id else 'ru'
    return I18N.get(lang, I18N['ru']).get(key, '').format(**kw) if kw else I18N.get(lang, I18N['ru']).get(key, '')


def get_rates(codes=None):
    codes = codes or CURRENCIES
    try:
        url = "https://latest.currency-api.pages.dev/v1/currencies/rub.json"
        data = requests.get(url, timeout=10).json()
        rub = data.get('rub', {})
        result = {}
        for c in codes:
            rate = rub.get(c.lower())
            if rate and rate > 0:
                result[c] = round(1 / rate, 4)
        return result if result else None
    except Exception as e:
        logging.error(f"Rates error: {e}")
        return None


def get_rate_historical(code, days_ago):
    date = (dt.date.today() - dt.timedelta(days=days_ago)).strftime("%Y-%m-%d")
    try:
        url = f"https://{date}.currency-api.pages.dev/v1/currencies/rub.json"
        data = requests.get(url, timeout=10).json()
        rate = data.get('rub', {}).get(code.lower())
        return round(1 / rate, 4) if rate else None
    except Exception:
        return None


def get_trend(code):
    """Возвращает (arrow, diff) за 7 дней."""
    now = get_rates([code])
    if not now or code not in now:
        return None, None
    old = get_rate_historical(code, 7)
    if not old:
        return None, None
    diff = now[code] - old
    if diff > 0.01: return I18N['ru']['up'], round(diff, 2)
    if diff < -0.01: return I18N['ru']['down'], round(diff, 2)
    return I18N['ru']['flat'], 0


# ─── MENUS ─────────────────────────────────────────────────
def main_menu(chat_id):
    lang = db_get_user(chat_id)['lang']
    if lang == 'en':
        kb = [[InlineKeyboardButton("💱 Rates", callback_data="menu_rate"),
               InlineKeyboardButton("💸 Convert", callback_data="menu_convert")],
              [InlineKeyboardButton("📈 Trend", callback_data="menu_trend"),
               InlineKeyboardButton("💰 Crypto", callback_data="menu_crypto")],
              [InlineKeyboardButton("🔔 Alerts", callback_data="menu_subs"),
               InlineKeyboardButton("🌐 Language", callback_data="menu_lang")]]
    else:
        kb = [[InlineKeyboardButton("💱 Курсы", callback_data="menu_rate"),
               InlineKeyboardButton("💸 Конвертер", callback_data="menu_convert")],
              [InlineKeyboardButton("📈 Тренд", callback_data="menu_trend"),
               InlineKeyboardButton("💰 Крипта", callback_data="menu_crypto")],
              [InlineKeyboardButton("🔔 Подписки", callback_data="menu_subs"),
               InlineKeyboardButton("🌐 Язык", callback_data="menu_lang")]]
    return InlineKeyboardMarkup(kb)


def back_menu():
    return InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="menu_back")]])


def currencies_menu(prefix):
    rows = []
    row = []
    for i, c in enumerate(CURRENCIES):
        row.append(InlineKeyboardButton(c, callback_data=f"{prefix}{c}"))
        if len(row) == 3:
            rows.append(row); row = []
    if row: rows.append(row)
    rows.append([InlineKeyboardButton("◀️ Назад", callback_data="menu_back")])
    return InlineKeyboardMarkup(rows)


# ─── HANDLERS ──────────────────────────────────────────────
async def start(update, context):
    chat_id = update.effective_chat.id
    db_get_user(chat_id)
    name = update.effective_user.first_name or "друг"
    text = t(chat_id, 'start', name=name)
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=main_menu(chat_id))


async def rate(update, context):
    chat_id = update.effective_chat.id
    rates = get_rates()
    if not rates:
        await update.message.reply_text(t(chat_id, 'no_data')); return
    old = {c: get_rate_historical(c, 7) for c in rates}
    lines = [t(chat_id, 'rates')]
    for c, v in rates.items():
        o = old.get(c)
        if o:
            diff = v - o
            arrow = I18N['ru']['up'] if diff > 0.01 else (I18N['ru']['down'] if diff < -0.01 else I18N['ru']['flat'])
        else:
            arrow = ""
        lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): *{v:.2f} ₽* {arrow}")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown', reply_markup=back_menu())


async def trend(update, context):
    chat_id = update.effective_chat.id
    code = context.args[0].upper() if context.args else 'USD'
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    now = get_rates([code])
    old = get_rate_historical(code, 7)
    if not now or not old:
        await update.message.reply_text(t(chat_id, 'no_data')); return
    diff = now[code] - old
    pct = (diff / old) * 100
    arrow = I18N['ru']['up'] if diff > 0 else I18N['ru']['down']
    text = (f"{arrow} *{code}*\n\n"
            f"Сейчас: *{now[code]:.2f} ₽*\n"
            f"7 дней назад: *{old:.2f} ₽*\n"
            f"Изменение: *{diff:+.2f} ₽* ({pct:+.2f}%)")
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=back_menu())


async def convert(update, context):
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /convert 100 USD"); return
    try:
        amount = float(context.args[0].replace(',', '.'))
        code = context.args[1].upper()
    except ValueError:
        await update.message.reply_text("Сумма должна быть числом"); return
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    rates = get_rates([code])
    if not rates or code not in rates:
        await update.message.reply_text("⚠️ Не удалось получить курс"); return
    await update.message.reply_text(f"💱 {amount} {code} = *{amount * rates[code]:.2f} ₽*", parse_mode='Markdown')


async def crypto(update, context):
    if not context.args:
        await update.message.reply_text("Формат: /crypto BTC"); return
    aliases = {'btc': 'bitcoin', 'eth': 'ethereum', 'ton': 'the-open-network',
               'sol': 'solana', 'bnb': 'binancecoin', 'usdt': 'tether'}
    coin = aliases.get(context.args[0].lower(), context.args[0].lower())
    try:
        url = f"https://api.coingecko.com/api/v3/simple/price?ids={coin}&vs_currencies=rub,usd"
        data = requests.get(url, timeout=10).json()
    except Exception:
        await update.message.reply_text("⚠️ Ошибка запроса"); return
    if coin not in data:
        await update.message.reply_text("Монета не найдена"); return
    p = data[coin]
    await update.message.reply_text(
        f"💰 *{coin.upper()}*\n{p.get('rub', '?'):,} ₽\n${p.get('usd', '?')}".replace(',', ' '),
        parse_mode='Markdown')


async def subscribe(update, context):
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /subscribe USD 2"); return
    code = context.args[0].upper()
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    try:
        thr = float(context.args[1].replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Порог должен быть числом"); return
    db_add_sub(update.effective_chat.id, code, thr)
    await update.message.reply_text(f"✅ Уведомлю при изменении {code} на {thr} ₽+")


async def unsubscribe(update, context):
    db_remove_subs(update.effective_chat.id)
    await update.message.reply_text("🔕 Уведомления отключены.")


async def mysubs(update, context):
    chat_id = update.effective_chat.id
    subs = db_get_subs(chat_id)
    if not subs:
        await update.message.reply_text(t(chat_id, 'no_subs')); return
    lines = [t(chat_id, 'subs')]
    for c, thr in subs.items():
        lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): порог {thr} ₽")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def lang_cmd(update, context):
    if not context.args:
        await update.message.reply_text("Формат: /lang ru или /lang en"); return
    code = context.args[0].lower()
    if code not in ('ru', 'en'):
        await update.message.reply_text("Доступно: ru, en"); return
    db_set_lang(update.effective_chat.id, code)
    await update.message.reply_text(t(update.effective_chat.id, 'lang_set'))


async def digest(update, context):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Формат: /digest 09:00 или /digest off"); return
    val = context.args[0].lower()
    if val == 'off':
        db_set_digest(chat_id, None)
        await update.message.reply_text(t(chat_id, 'digest_off')); return
    try:
        h, m = val.split(':'); h, m = int(h), int(m)
        assert 0 <= h < 24 and 0 <= m < 60
    except Exception:
        await update.message.reply_text("Формат: /digest 09:00"); return
    time_str = f"{h:02d}:{m:02d}"
    db_set_digest(chat_id, time_str)
    await update.message.reply_text(t(chat_id, 'digest_set', t=time_str))


# ─── INLINE ────────────────────────────────────────────────
async def inline_query(update, context):
    q = update.inline_query.query.strip().upper()
    rates = get_rates()
    if not rates:
        await update.inline_query.answer([]); return
    codes = [q] if q in rates else CURRENCIES[:6]
    results = []
    for c in codes:
        if c not in rates: continue
        text = f"💱 {c}: *{rates[c]:.2f} ₽*"
        results.append(InlineQueryResultArticle(
            id=c,
            title=f"{CURRENCY_NAMES.get(c, c)} ({c})",
            description=f"{rates[c]:.2f} ₽",
            input_message_content=InputTextMessageContent(text, parse_mode='Markdown')
        ))
    await update.inline_query.answer(results, cache_time=60)


# ─── CALLBACKS ─────────────────────────────────────────────
async def button_click(update, context):
    q = update.callback_query
    await q.answer()
    data = q.data
    chat_id = q.message.chat_id

    if data == "menu_back":
        await q.edit_message_text("Меню 👇", reply_markup=main_menu(chat_id)); return

    if data == "menu_rate":
        rates = get_rates()
        if not rates:
            await q.edit_message_text(t(chat_id, 'no_data'), reply_markup=back_menu()); return
        lines = [t(chat_id, 'rates')]
        for c, v in rates.items():
            lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): *{v:.2f} ₽*")
        await q.edit_message_text("\n".join(lines), parse_mode='Markdown', reply_markup=back_menu()); return

    if data == "menu_convert":
        await q.edit_message_text("💸 `/convert 100 USD`", parse_mode='Markdown', reply_markup=back_menu()); return

    if data == "menu_trend":
        await q.edit_message_text("📈 Выбери валюту:", reply_markup=currencies_menu("trend_")); return

    if data == "menu_crypto":
        await q.edit_message_text("💰 `/crypto BTC`", parse_mode='Markdown', reply_markup=back_menu()); return

    if data == "menu_subs":
        await q.edit_message_text("🔔 `/subscribe USD 2`\n📋 `/mysubs`\n⏰ `/digest 09:00`",
                                   parse_mode='Markdown', reply_markup=back_menu()); return

    if data == "menu_lang":
        kb = [[InlineKeyboardButton("🇷🇺 Русский", callback_data="lang_ru"),
               InlineKeyboardButton("🇬🇧 English", callback_data="lang_en")],
              [InlineKeyboardButton("◀️ Назад", callback_data="menu_back")]]
        await q.edit_message_text(t(chat_id, 'choose_lang'), reply_markup=InlineKeyboardMarkup(kb)); return

    if data.startswith("lang_"):
        lang = data.split("_")[1]
        db_set_lang(chat_id, lang)
        await q.edit_message_text(t(chat_id, 'lang_set'), reply_markup=main_menu(chat_id)); return

    if data.startswith("trend_"):
        code = data.split("_")[1]
        now = get_rates([code]); old = get_rate_historical(code, 7)
        if not now or not old:
            await q.edit_message_text(t(chat_id, 'no_data'), reply_markup=back_menu()); return
        diff = now[code] - old; pct = (diff / old) * 100
        arrow = I18N['ru']['up'] if diff > 0 else I18N['ru']['down']
        text = (f"{arrow} *{code}*\n\nСейчас: *{now[code]:.2f} ₽*\n"
                f"7 дней назад: *{old:.2f} ₽*\nИзменение: *{diff:+.2f} ₽* ({pct:+.2f}%)")
        await q.edit_message_text(text, parse_mode='Markdown', reply_markup=back_menu()); return


# ─── SCHEDULER ─────────────────────────────────────────────
async def check_rates(app):
    global last_rates
    new = get_rates()
    if not new: return
    if not last_rates:
        last_rates = new.copy(); return
    for chat_id in list(subscribers_cache):
        user_thr = thresholds_cache.get(chat_id, {})
        for code, val in new.items():
            old = last_rates.get(code); thr = user_thr.get(code)
            if not old or not thr: continue
            diff = val - old
            if abs(diff) >= thr:
                arrow = "📈" if diff > 0 else "📉"
                try:
                    await app.bot.send_message(chat_id, f"{arrow} {code} {diff:+.2f} ₽ → {val:.2f} ₽")
                except Exception as e:
                    logging.error(f"Send error: {e}")
    last_rates = new.copy()


async def digest_loop(app):
    """Каждую минуту проверяем, кому пора слать сводку (время МСК)."""
    now_msk = (dt.datetime.utcnow() + dt.timedelta(hours=3)).strftime("%H:%M")
    rates = get_rates()
    if not rates: return
    for chat_id, lang in db_get_digest_users():
        user = db_get_user(chat_id)
        if user['digest_time'] != now_msk: continue
        try:
            lines = ["☀️ Доброе утро! Курсы к рублю:" if lang == 'ru' else "☀️ Good morning! Rates to RUB:"]
            for c, v in rates.items():
                lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): *{v:.2f} ₽*")
            await app.bot.send_message(chat_id, "\n".join(lines), parse_mode='Markdown')
        except Exception as e:
            logging.error(f"Digest {chat_id}: {e}")


async def post_init(app):
    init_db()
    db_load_all_subs()
    sched = AsyncIOScheduler()
    sched.add_job(check_rates, 'interval', seconds=CHECK_INTERVAL, args=[app])
    sched.add_job(digest_loop, 'interval', minutes=1, args=[app])
    sched.start()
    logging.info(f"✅ Автопроверка и сводка включены")


# ─── MAIN ──────────────────────────────────────────────────
def main():
    if not TOKEN:
        raise SystemExit("❌ Не задан BOT_TOKEN")

    app = Application.builder().token(TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("rate", rate))
    app.add_handler(CommandHandler("trend", trend))
    app.add_handler(CommandHandler("convert", convert))
    app.add_handler(CommandHandler("crypto", crypto))
    app.add_handler(CommandHandler("subscribe", subscribe))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe))
    app.add_handler(CommandHandler("mysubs", mysubs))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("digest", digest))
    app.add_handler(InlineQueryHandler(inline_query))
    app.add_handler(CallbackQueryHandler(button_click, pattern="^(menu_|lang_|trend_)"))

    print("🤖 Бот запущен.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
