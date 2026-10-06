import os
import json
import logging
import sqlite3
import datetime as dt
import requests
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    InlineQueryResultArticle, InputTextMessageContent, WebAppInfo
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    InlineQueryHandler, MessageHandler, filters, ContextTypes
)

TOKEN = os.environ.get('BOT_TOKEN')
ADMIN_ID = int(os.environ.get('ADMIN_ID', 0))
CHECK_INTERVAL = int(os.environ.get('CHECK_INTERVAL', 3600))
DB_PATH = os.environ.get('DB_PATH', 'bot.db')
WEBAPP_URL = os.environ.get('WEBAPP_URL', 'https://shevtcovbogdan08-cpu.github.io/currency-app/')

CURRENCIES = ['USD', 'EUR', 'KZT', 'GBP', 'CNY', 'JPY', 'TRY', 'UAH', 'AED',
              'CHF', 'CAD', 'AUD', 'KRW', 'INR', 'BRL']
CURRENCY_NAMES = {
    'USD': 'Доллар', 'EUR': 'Евро', 'KZT': 'Тенге',
    'GBP': 'Фунт', 'CNY': 'Юань', 'JPY': 'Йена',
    'TRY': 'Лира', 'UAH': 'Гривна', 'AED': 'Дирхам',
    'CHF': 'Франк', 'CAD': 'Канадский доллар', 'AUD': 'Австралийский доллар',
    'KRW': 'Вона', 'INR': 'Рупия', 'BRL': 'Реал',
}

AUTO_CURRENCIES = ['USD', 'EUR', 'KZT']
AUTO_THRESHOLD = 1.0
SUPPORTED_LANGS = ('ru', 'en', 'de', 'fr', 'es', 'tr')

TEXTS = {
    'ru': {
        'menu_app': '📱 Открыть приложение',
        'menu_rate': '💱 Курсы', 'menu_refresh': '🔄 Обновить',
        'menu_convert': '💸 Конвертер', 'menu_trend': '📈 Тренд',
        'menu_history': '📊 История', 'menu_compare': '⚖️ Сравнить',
        'menu_portfolio': '💼 Портфель', 'menu_alert': '🎯 Целевой',
        'menu_crypto': '💰 Крипта', 'menu_subs': '🔔 Подписки',
        'menu_lang': '🌐 Язык', 'menu_back': '◀️ Назад',
        'menu_label': 'Меню 👇',
        'lang_ok': '✅ Язык: Русский',
        'no_data': '⚠️ Нет данных',
    },
    'en': {
        'menu_app': '📱 Open app',
        'menu_rate': '💱 Rates', 'menu_refresh': '🔄 Refresh',
        'menu_convert': '💸 Convert', 'menu_trend': '📈 Trend',
        'menu_history': '📊 History', 'menu_compare': '⚖️ Compare',
        'menu_portfolio': '💼 Portfolio', 'menu_alert': '🎯 Alert',
        'menu_crypto': '💰 Crypto', 'menu_subs': '🔔 Alerts',
        'menu_lang': '🌐 Language', 'menu_back': '◀️ Back',
        'menu_label': 'Menu 👇',
        'lang_ok': '✅ Language: English',
        'no_data': '⚠️ No data',
    },
    'de': {
        'menu_app': '📱 App öffnen',
        'menu_rate': '💱 Kurse', 'menu_refresh': '🔄 Aktualisieren',
        'menu_convert': '💸 Umrechner', 'menu_trend': '📈 Trend',
        'menu_history': '📊 Verlauf', 'menu_compare': '⚖️ Vergleichen',
        'menu_portfolio': '💼 Portfolio', 'menu_alert': '🎯 Alarm',
        'menu_crypto': '💰 Krypto', 'menu_subs': '🔔 Benachrichtigungen',
        'menu_lang': '🌐 Sprache', 'menu_back': '◀️ Zurück',
        'menu_label': 'Menü 👇',
        'lang_ok': '✅ Sprache: Deutsch',
        'no_data': '⚠️ Keine Daten',
    },
    'fr': {
        'menu_app': '📱 Ouvrir l\'app',
        'menu_rate': '💱 Taux', 'menu_refresh': '🔄 Actualiser',
        'menu_convert': '💸 Convertir', 'menu_trend': '📈 Tendance',
        'menu_history': '📊 Historique', 'menu_compare': '⚖️ Comparer',
        'menu_portfolio': '💼 Portefeuille', 'menu_alert': '🎯 Alerte',
        'menu_crypto': '💰 Crypto', 'menu_subs': '🔔 Alertes',
        'menu_lang': '🌐 Langue', 'menu_back': '◀️ Retour',
        'menu_label': 'Menu 👇',
        'lang_ok': '✅ Langue : Français',
        'no_data': '⚠️ Pas de données',
    },
    'es': {
        'menu_app': '📱 Abrir app',
        'menu_rate': '💱 Tasas', 'menu_refresh': '🔄 Actualizar',
        'menu_convert': '💸 Convertir', 'menu_trend': '📈 Tendencia',
        'menu_history': '📊 Historial', 'menu_compare': '⚖️ Comparar',
        'menu_portfolio': '💼 Portafolio', 'menu_alert': '🎯 Alerta',
        'menu_crypto': '💰 Cripto', 'menu_subs': '🔔 Alertas',
        'menu_lang': '🌐 Idioma', 'menu_back': '◀️ Atrás',
        'menu_label': 'Menú 👇',
        'lang_ok': '✅ Idioma: Español',
        'no_data': '⚠️ Sin datos',
    },
    'tr': {
        'menu_app': '📱 Uygulamayı aç',
        'menu_rate': '💱 Kurlar', 'menu_refresh': '🔄 Yenile',
        'menu_convert': '💸 Çevirici', 'menu_trend': '📈 Trend',
        'menu_history': '📊 Geçmiş', 'menu_compare': '⚖️ Karşılaştır',
        'menu_portfolio': '💼 Portföy', 'menu_alert': '🎯 Alarm',
        'menu_crypto': '💰 Kripto', 'menu_subs': '🔔 Bildirimler',
        'menu_lang': '🌐 Dil', 'menu_back': '◀️ Geri',
        'menu_label': 'Menü 👇',
        'lang_ok': '✅ Dil: Türkçe',
        'no_data': '⚠️ Veri yok',
    },
}

last_rates = {}
thresholds_cache = {}
subscribers_cache = set()

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)


# ─── DB ────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (chat_id INTEGER PRIMARY KEY, lang TEXT DEFAULT 'ru', digest_time TEXT);
    CREATE TABLE IF NOT EXISTS subs (chat_id INTEGER, code TEXT, threshold REAL, PRIMARY KEY (chat_id, code));
    CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, code TEXT, direction TEXT, target REAL);
    CREATE TABLE IF NOT EXISTS portfolio (chat_id INTEGER, code TEXT, amount REAL, PRIMARY KEY (chat_id, code));
    """)
    conn.commit(); conn.close()


def db_exec(q, p=(), fetch=None):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(q, p)
    r = cur.fetchone() if fetch == 'one' else (cur.fetchall() if fetch == 'all' else None)
    conn.commit(); conn.close()
    return r


def db_get_user(chat_id):
    row = db_exec("SELECT lang, digest_time FROM users WHERE chat_id=?", (chat_id,), 'one')
    if row is None:
        db_exec("INSERT INTO users (chat_id) VALUES (?)", (chat_id,))
        return {'lang': 'ru', 'digest_time': None}
    return {'lang': row[0] or 'ru', 'digest_time': row[1]}


def db_set_lang(chat_id, lang):
    db_exec("INSERT INTO users (chat_id, lang) VALUES (?, ?) ON CONFLICT(chat_id) DO UPDATE SET lang=excluded.lang", (chat_id, lang))


def db_set_digest(chat_id, t):
    db_exec("INSERT INTO users (chat_id, digest_time) VALUES (?, ?) ON CONFLICT(chat_id) DO UPDATE SET digest_time=excluded.digest_time", (chat_id, t))


def db_add_sub(chat_id, code, thr):
    db_exec("INSERT OR REPLACE INTO subs VALUES (?, ?, ?)", (chat_id, code, thr))
    subscribers_cache.add(chat_id); thresholds_cache.setdefault(chat_id, {})[code] = thr


def db_remove_subs(chat_id):
    db_exec("DELETE FROM subs WHERE chat_id=?", (chat_id,))
    subscribers_cache.discard(chat_id); thresholds_cache.pop(chat_id, None)


def db_get_subs(chat_id):
    return dict(db_exec("SELECT code, threshold FROM subs WHERE chat_id=?", (chat_id,), 'all'))


def db_load_all_subs():
    for chat_id, code, thr in db_exec("SELECT chat_id, code, threshold FROM subs", (), 'all'):
        subscribers_cache.add(chat_id); thresholds_cache.setdefault(chat_id, {})[code] = thr


def db_get_digest_users():
    return db_exec("SELECT chat_id, lang FROM users WHERE digest_time IS NOT NULL", (), 'all')


# ─── RATES ─────────────────────────────────────────────────
def get_rates(codes=None):
    codes = codes or CURRENCIES
    try:
        data = requests.get("https://latest.currency-api.pages.dev/v1/currencies/rub.json", timeout=10).json()
        rub = data.get('rub', {})
        result = {}
        for c in codes:
            r = rub.get(c.lower())
            if r and r > 0:
                result[c] = round(1 / r, 4)
        return result if result else None
    except Exception as e:
        logging.error(f"Rates error: {e}"); return None


def get_rate_historical(code, days_ago):
    d = (dt.date.today() - dt.timedelta(days=days_ago)).strftime("%Y-%m-%d")
    try:
        data = requests.get(f"https://{d}.currency-api.pages.dev/v1/currencies/rub.json", timeout=10).json()
        r = data.get('rub', {}).get(code.lower())
        return round(1 / r, 4) if r else None
    except Exception:
        return None


def tr(chat_id, key):
    lang = db_get_user(chat_id)['lang']
    return TEXTS.get(lang, TEXTS['ru']).get(key, key)


# ─── MENUS ─────────────────────────────────────────────────
def main_menu(chat_id):
    kb = [
        [InlineKeyboardButton(tr(chat_id, 'menu_app'), web_app=WebAppInfo(url=WEBAPP_URL))],
        [InlineKeyboardButton(tr(chat_id, 'menu_rate'), callback_data="menu_rate"),
         InlineKeyboardButton(tr(chat_id, 'menu_refresh'), callback_data="menu_refresh")],
        [InlineKeyboardButton(tr(chat_id, 'menu_convert'), callback_data="menu_convert"),
         InlineKeyboardButton(tr(chat_id, 'menu_trend'), callback_data="menu_trend")],
        [InlineKeyboardButton(tr(chat_id, 'menu_history'), callback_data="menu_history"),
         InlineKeyboardButton(tr(chat_id, 'menu_compare'), callback_data="menu_compare")],
        [InlineKeyboardButton(tr(chat_id, 'menu_portfolio'), callback_data="menu_portfolio"),
         InlineKeyboardButton(tr(chat_id, 'menu_alert'), callback_data="menu_alert")],
        [InlineKeyboardButton(tr(chat_id, 'menu_crypto'), callback_data="menu_crypto"),
         InlineKeyboardButton(tr(chat_id, 'menu_subs'), callback_data="menu_subs")],
        [InlineKeyboardButton(tr(chat_id, 'menu_lang'), callback_data="menu_lang")],
    ]
    return InlineKeyboardMarkup(kb)


def back_menu(chat_id):
    return InlineKeyboardMarkup([[InlineKeyboardButton(tr(chat_id, 'menu_back'), callback_data="menu_back")]])


def currencies_menu(prefix):
    rows, row = [], []
    for c in CURRENCIES:
        row.append(InlineKeyboardButton(c, callback_data=f"{prefix}{c}"))
        if len(row) == 3:
            rows.append(row); row = []
    if row: rows.append(row)
    rows.append([InlineKeyboardButton("◀️", callback_data="menu_back")])
    return InlineKeyboardMarkup(rows)


def rates_text(rates):
    lines = ["💱 *Курсы к рублю:*"]
    for c, v in rates.items():
        old = get_rate_historical(c, 7)
        arrow = ""
        if old:
            diff = v - old
            arrow = " 📈" if diff > 0.01 else (" 📉" if diff < -0.01 else " ➖")
        lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): *{v:.2f} ₽*{arrow}")
    return "\n".join(lines)


# ─── HANDLERS ──────────────────────────────────────────────
async def start(update, context):
    chat_id = update.effective_chat.id
    db_get_user(chat_id)
    if not db_get_subs(chat_id):
        for c in AUTO_CURRENCIES:
            db_add_sub(chat_id, c, AUTO_THRESHOLD)
    name = update.effective_user.first_name or "друг"
    lang = db_get_user(chat_id)['lang']
    if lang == 'ru':
        text = (
            f"⚡️ *{name}*, привет!\n\n🛰 *Валютный Радар*\n\n"
            "🔔 Автоуведомления включены: сообщу, если USD/EUR/KZT изменится на 1 ₽+\n\n"
            "📱 В приложении всё наглядно\n\n"
            "🌐 /lang en|de|fr|es|tr — сменить язык\n"
            "🔕 /autosub off — выключить уведомления"
        )
    else:
        text = (
            f"⚡️ *{name}*, hi!\n\n🛰 *Currency Radar*\n\n"
            "🔔 Auto-notifications ON: USD/EUR/KZT changed by 1 ₽+\n\n"
            "📱 Open the app for details\n\n"
            "🌐 /lang ru|de|fr|es|tr — change language\n"
            "🔕 /autosub off — disable notifications"
        )
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=main_menu(chat_id))


async def autosub(update, context):
    chat_id = update.effective_chat.id
    if not context.args or context.args[0].lower() not in ('on', 'off'):
        await update.message.reply_text("Формат: /autosub on | /autosub off")
        return
    if context.args[0].lower() == 'on':
        for c in AUTO_CURRENCIES:
            db_add_sub(chat_id, c, AUTO_THRESHOLD)
        await update.message.reply_text("🔔 Автоуведомления включены (USD, EUR, KZT · порог 1 ₽)")
    else:
        for c in AUTO_CURRENCIES:
            db_exec("DELETE FROM subs WHERE chat_id=? AND code=?", (chat_id, c))
        subs_left = db_get_subs(chat_id)
        if not subs_left:
            subscribers_cache.discard(chat_id)
            thresholds_cache.pop(chat_id, None)
        else:
            thresholds_cache[chat_id] = subs_left
        await update.message.reply_text("🔕 Автоуведомления отключены")


async def rate(update, context):
    rates = get_rates()
    if not rates:
        await update.message.reply_text("⚠️ Нет данных"); return
    await update.message.reply_text(rates_text(rates), parse_mode='Markdown',
                                     reply_markup=back_menu(update.effective_chat.id))


async def trend(update, context):
    code = context.args[0].upper() if context.args else 'USD'
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    now = get_rates([code]); old = get_rate_historical(code, 7)
    if not now or not old:
        await update.message.reply_text("⚠️ Нет данных"); return
    diff = now[code] - old; pct = (diff / old) * 100
    arrow = "📈" if diff > 0 else "📉"
    await update.message.reply_text(
        f"{arrow} *{code}*\n\nСейчас: *{now[code]:.2f} ₽*\n7 дней назад: *{old:.2f} ₽*\n"
        f"Изменение: *{diff:+.2f} ₽* ({pct:+.2f}%)",
        parse_mode='Markdown', reply_markup=back_menu(update.effective_chat.id))


async def convert(update, context):
    if len(context.args) not in (2, 3):
        await update.message.reply_text(
            "Формат:\n"
            "`/convert 100 USD` — в рубли\n"
            "`/convert 100 USD EUR` — между валютами",
            parse_mode='Markdown'); return
    try:
        amount = float(context.args[0].replace(',', '.'))
        from_code = context.args[1].upper()
        to_code = context.args[2].upper() if len(context.args) == 3 else 'RUB'
    except ValueError:
        await update.message.reply_text("Сумма должна быть числом"); return

    if from_code not in CURRENCIES:
        await update.message.reply_text(f"Валюта {from_code} не поддерживается"); return
    if to_code != 'RUB' and to_code not in CURRENCIES:
        await update.message.reply_text(f"Валюта {to_code} не поддерживается"); return

    if to_code == 'RUB':
        rates = get_rates([from_code])
        if not rates or from_code not in rates:
            await update.message.reply_text("⚠️ Нет курса"); return
        result = amount * rates[from_code]
        await update.message.reply_text(
            f"💱 {amount} {from_code} = *{result:.2f} ₽*", parse_mode='Markdown')
    else:
        try:
            data = requests.get(
                f"https://latest.currency-api.pages.dev/v1/currencies/{from_code.lower()}.json",
                timeout=10).json()
            rate_val = data[from_code.lower()][to_code.lower()]
            result = amount * rate_val
            await update.message.reply_text(
                f"💱 {amount} {from_code} = *{result:.4f} {to_code}*", parse_mode='Markdown')
        except Exception:
            await update.message.reply_text("⚠️ Не удалось сконвертировать")


async def history(update, context):
    code = context.args[0].upper() if context.args else 'USD'
    days = int(context.args[1]) if len(context.args) > 1 else 30
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    days = min(days, 90)
    step = max(1, days // 15)
    lines = [f"📊 *{code}/RUB за {days} дней:*"]
    for i in range(days, -1, -step):
        d = (dt.date.today() - dt.timedelta(days=i)).strftime("%d.%m")
        r = get_rate_historical(code, i)
        if r:
            lines.append(f"{d}: *{r:.2f} ₽*")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown',
                                     reply_markup=back_menu(update.effective_chat.id))


async def compare(update, context):
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /compare USD EUR"); return
    c1, c2 = context.args[0].upper(), context.args[1].upper()
    if c1 not in CURRENCIES or c2 not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    rates = get_rates([c1, c2])
    if not rates or c1 not in rates or c2 not in rates:
        await update.message.reply_text("⚠️ Нет данных"); return
    r1, r2 = rates[c1], rates[c2]
    o1, o2 = get_rate_historical(c1, 7), get_rate_historical(c2, 7)
    t1 = ((r1 - o1) / o1 * 100) if o1 else 0
    t2 = ((r2 - o2) / o2 * 100) if o2 else 0
    better = c1 if t1 > t2 else c2
    await update.message.reply_text(
        f"⚖️ *Сравнение за 7 дней*\n\n"
        f"{c1}: *{r1:.2f} ₽* ({t1:+.2f}%)\n"
        f"{c2}: *{r2:.2f} ₽* ({t2:+.2f}%)\n\n"
        f"📈 Сильнее вырос: *{better}*",
        parse_mode='Markdown', reply_markup=back_menu(update.effective_chat.id))


async def add_to_portfolio(update, context):
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /add 100 USD"); return
    try:
        amount = float(context.args[0].replace(',', '.'))
        code = context.args[1].upper()
    except ValueError:
        await update.message.reply_text("Сумма должна быть числом"); return
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    chat_id = update.effective_chat.id
    old = db_exec("SELECT amount FROM portfolio WHERE chat_id=? AND code=?", (chat_id, code), 'one')
    new_amount = (old[0] if old else 0) + amount
    db_exec("INSERT OR REPLACE INTO portfolio VALUES (?, ?, ?)", (chat_id, code, new_amount))
    await update.message.reply_text(f"✅ {code}: {new_amount:.2f} в портфеле")


async def portfolio(update, context):
    chat_id = update.effective_chat.id
    rows = db_exec("SELECT code, amount FROM portfolio WHERE chat_id=?", (chat_id,), 'all')
    if not rows:
        await update.message.reply_text("💼 Портфель пуст. Добавь: /add 100 USD"); return
    rates = get_rates([r[0] for r in rows])
    if not rates:
        await update.message.reply_text("⚠️ Нет данных"); return
    total = 0; lines = ["💼 *Твой портфель:*\n"]
    for code, amount in rows:
        rate_val = rates.get(code, 0); value = amount * rate_val; total += value
        lines.append(f"{code}: {amount:.2f} × {rate_val:.2f} = *{value:,.2f} ₽*".replace(',', ' '))
    lines.append(f"\n💰 *Итого: {total:,.2f} ₽*".replace(',', ' '))
    lines.append("\n_Удалить: /remove USD_")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown',
                                     reply_markup=back_menu(chat_id))


async def remove_from_portfolio(update, context):
    if not context.args:
        await update.message.reply_text("Формат: /remove USD"); return
    code = context.args[0].upper()
    db_exec("DELETE FROM portfolio WHERE chat_id=? AND code=?", (update.effective_chat.id, code))
    await update.message.reply_text(f"🗑 {code} удалён")


async def alert(update, context):
    if len(context.args) != 3:
        await update.message.reply_text("Формат: /alert USD > 95"); return
    code = context.args[0].upper(); direction = context.args[1]
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    if direction not in ('>', '<'):
        await update.message.reply_text("Направление: > или <"); return
    try:
        target = float(context.args[2].replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Цель — число"); return
    db_exec("INSERT INTO alerts (chat_id, code, direction, target) VALUES (?, ?, ?, ?)",
            (update.effective_chat.id, code, direction, target))
    await update.message.reply_text(f"🎯 Алерт: {code} {direction} {target} ₽")


async def myalerts(update, context):
    rows = db_exec("SELECT id, code, direction, target FROM alerts WHERE chat_id=?",
                   (update.effective_chat.id,), 'all')
    if not rows:
        await update.message.reply_text("Нет алертов. /alert USD > 95"); return
    lines = ["🎯 *Твои алерты:*"]
    for i, c, d, t in rows:
        lines.append(f"#{i} {c} {d} {t} ₽")
    lines.append("\n_Удалить: /delalert 1_")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def delalert(update, context):
    if not context.args:
        await update.message.reply_text("Формат: /delalert 1"); return
    try:
        i = int(context.args[0])
    except ValueError:
        await update.message.reply_text("ID — число"); return
    db_exec("DELETE FROM alerts WHERE id=? AND chat_id=?", (i, update.effective_chat.id))
    await update.message.reply_text(f"🗑 Алерт #{i} удалён")


async def mysubs_webapp(update, context):
    subs = db_get_subs(update.effective_chat.id)
    if not subs:
        await update.message.reply_text("_Пусто_", parse_mode='Markdown')
        return
    lines = ["📋 *Подписки:*"]
    for c, t in subs.items():
        lines.append(f"{c}: порог {t} ₽")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def myalerts_webapp(update, context):
    rows = db_exec("SELECT id, code, direction, target FROM alerts WHERE chat_id=?",
                   (update.effective_chat.id,), 'all')
    if not rows:
        await update.message.reply_text("_Пусто_", parse_mode='Markdown')
        return
    lines = ["🎯 *Алерты:*"]
    for i, c, d, t in rows:
        lines.append(f"#{i} {c} {d} {t} ₽")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def crypto(update, context):
    if not context.args:
        await update.message.reply_text("Формат: /crypto BTC"); return
    aliases = {'btc': 'bitcoin', 'eth': 'ethereum', 'ton': 'the-open-network',
               'sol': 'solana', 'bnb': 'binancecoin', 'usdt': 'tether'}
    coin = aliases.get(context.args[0].lower(), context.args[0].lower())
    try:
        data = requests.get(f"https://api.coingecko.com/api/v3/simple/price?ids={coin}&vs_currencies=rub,usd", timeout=10).json()
    except Exception:
        await update.message.reply_text("⚠️ Ошибка"); return
    if coin not in data:
        await update.message.reply_text("Монета не найдена"); return
    p = data[coin]
    await update.message.reply_text(f"💰 *{coin.upper()}*\n{p.get('rub', '?'):,} ₽\n${p.get('usd', '?')}".replace(',', ' '), parse_mode='Markdown')


async def subscribe(update, context):
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /subscribe USD 2"); return
    code = context.args[0].upper()
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    try:
        thr = float(context.args[1].replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Порог — число"); return
    db_add_sub(update.effective_chat.id, code, thr)
    await update.message.reply_text(f"✅ Уведомлю при изменении {code} на {thr} ₽+")


async def unsubscribe(update, context):
    db_remove_subs(update.effective_chat.id)
    await update.message.reply_text("🔕 Все уведомления отключены.")


async def mysubs(update, context):
    subs = db_get_subs(update.effective_chat.id)
    if not subs:
        await update.message.reply_text("Нет подписок."); return
    lines = ["📋 *Подписки:*"]
    for c, t in subs.items():
        lines.append(f"{c}: порог {t} ₽")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def lang_cmd(update, context):
    if not context.args or context.args[0].lower() not in SUPPORTED_LANGS:
        await update.message.reply_text(f"Формат: /lang {'|'.join(SUPPORTED_LANGS)}"); return
    chat_id = update.effective_chat.id
    db_set_lang(chat_id, context.args[0].lower())
    await update.message.reply_text(tr(chat_id, 'lang_ok'), reply_markup=main_menu(chat_id))


async def digest(update, context):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Формат: /digest 09:00 или /digest off"); return
    val = context.args[0].lower()
    if val == 'off':
        db_set_digest(chat_id, None)
        await update.message.reply_text("🔕 Сводка отключена"); return
    try:
        h, m = map(int, val.split(':'))
        assert 0 <= h < 24 and 0 <= m < 60
    except Exception:
        await update.message.reply_text("Формат: /digest 09:00"); return
    t = f"{h:02d}:{m:02d}"
    db_set_digest(chat_id, t)
    await update.message.reply_text(f"✅ Сводка будет в {t} МСК")


async def stats(update, context):
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Нет доступа"); return
    users = db_exec("SELECT COUNT(*) FROM users", (), 'one')[0]
    subs_count = db_exec("SELECT COUNT(*) FROM subs", (), 'one')[0]
    alerts_count = db_exec("SELECT COUNT(*) FROM alerts", (), 'one')[0]
    portfolios = db_exec("SELECT COUNT(DISTINCT chat_id) FROM portfolio", (), 'one')[0]
    await update.message.reply_text(
        f"📊 *Статистика бота*\n\n"
        f"👥 Пользователей: *{users}*\n"
        f"🔔 Подписок: *{subs_count}*\n"
        f"🎯 Алертов: *{alerts_count}*\n"
        f"💼 Портфелей: *{portfolios}*",
        parse_mode='Markdown')


async def inline_query(update, context):
    q = update.inline_query.query.strip().upper()
    rates = get_rates()
    if not rates:
        await update.inline_query.answer([]); return
    codes = [q] if q in rates else CURRENCIES[:6]
    results = []
    for c in codes:
        if c not in rates: continue
        results.append(InlineQueryResultArticle(
            id=c, title=f"{CURRENCY_NAMES.get(c, c)} ({c})",
            description=f"{rates[c]:.2f} ₽",
            input_message_content=InputTextMessageContent(f"💱 {c}: *{rates[c]:.2f} ₽*", parse_mode='Markdown')
        ))
    await update.inline_query.answer(results, cache_time=60)


async def webapp_data(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        data = update.effective_message.web_app_data.data
        payload = json.loads(data)
        cmd = payload.get('cmd', '')
    except Exception:
        cmd = update.effective_message.web_app_data.data if update.effective_message.web_app_data else ''

    if not cmd.startswith('/'):
        await update.message.reply_text(f"Команда: {cmd}")
        return

    parts = cmd[1:].split()
    if not parts:
        return
    cmd_name = parts[0]
    context.args = parts[1:]

    handlers = {
        'rate': rate, 'lang': lang_cmd, 'mysubs': mysubs,
        'myalerts': myalerts, 'subscribe': subscribe,
        'alert': alert, 'history': history, 'compare': compare,
        'digest': digest, 'portfolio': portfolio,
        'mysubs_webapp': mysubs_webapp, 'myalerts_webapp': myalerts_webapp,
        'autosub': autosub,
    }
    if cmd_name in handlers:
        await handlers[cmd_name](update, context)
    else:
        await update.message.reply_text(f"Неизвестная команда: {cmd}")


async def button_click(update, context):
    q = update.callback_query
    await q.answer()
    data = q.data
    chat_id = q.message.chat_id

    if data == "menu_back":
        await q.edit_message_text(tr(chat_id, 'menu_label'), reply_markup=main_menu(chat_id)); return
    if data == "menu_refresh":
        rates = get_rates()
        if not rates:
            await q.edit_message_text(tr(chat_id, 'no_data'), reply_markup=main_menu(chat_id)); return
        await q.edit_message_text(rates_text(rates), parse_mode='Markdown', reply_markup=main_menu(chat_id)); return
    if data == "menu_rate":
        rates = get_rates()
        if not rates:
            await q.edit_message_text(tr(chat_id, 'no_data'), reply_markup=back_menu(chat_id)); return
        await q.edit_message_text(rates_text(rates), parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_convert":
        await q.edit_message_text("💸 `/convert 100 USD`\n`/convert 100 USD EUR`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_trend":
        await q.edit_message_text("📈 Выбери валюту:", reply_markup=currencies_menu("trend_")); return
    if data == "menu_history":
        await q.edit_message_text("📊 `/history USD 30`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_compare":
        await q.edit_message_text("⚖️ `/compare USD EUR`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_portfolio":
        rows = db_exec("SELECT code, amount FROM portfolio WHERE chat_id=?", (chat_id,), 'all')
        if not rows:
            await q.edit_message_text("💼 Портфель пуст.\nДобавь: `/add 100 USD`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
        rates = get_rates([r[0] for r in rows])
        if not rates:
            await q.edit_message_text(tr(chat_id, 'no_data'), reply_markup=back_menu(chat_id)); return
        total = 0; lines = ["💼 *Портфель:*\n"]
        for code, amount in rows:
            rate_val = rates.get(code, 0); value = amount * rate_val; total += value
            lines.append(f"{code}: {amount:.2f} × {rate_val:.2f} = *{value:,.2f} ₽*".replace(',', ' '))
        lines.append(f"\n💰 *Итого: {total:,.2f} ₽*".replace(',', ' '))
        await q.edit_message_text("\n".join(lines), parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_alert":
        await q.edit_message_text("🎯 `/alert USD > 95`\n📋 `/myalerts`\n🗑 `/delalert 1`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_crypto":
        await q.edit_message_text("💰 `/crypto BTC`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_subs":
        await q.edit_message_text("🔔 `/subscribe USD 2`\n📋 `/mysubs`\n⏰ `/digest 09:00`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_lang":
        kb = [[InlineKeyboardButton("🇷🇺 Русский", callback_data="lang_ru"),
               InlineKeyboardButton("🇬🇧 English", callback_data="lang_en")],
              [InlineKeyboardButton("🇩🇪 Deutsch", callback_data="lang_de"),
               InlineKeyboardButton("🇫🇷 Français", callback_data="lang_fr")],
              [InlineKeyboardButton("🇪🇸 Español", callback_data="lang_es"),
               InlineKeyboardButton("🇹🇷 Türkçe", callback_data="lang_tr")],
              [InlineKeyboardButton(tr(chat_id, 'menu_back'), callback_data="menu_back")]]
        await q.edit_message_text("Язык / Language:", reply_markup=InlineKeyboardMarkup(kb)); return
    if data.startswith("lang_"):
        db_set_lang(chat_id, data.split("_")[1])
        await q.edit_message_text(tr(chat_id, 'lang_ok'), reply_markup=main_menu(chat_id)); return
    if data.startswith("trend_"):
        code = data.split("_")[1]
        now = get_rates([code]); old = get_rate_historical(code, 7)
        if not now or not old:
            await q.edit_message_text(tr(chat_id, 'no_data'), reply_markup=back_menu(chat_id)); return
        diff = now[code] - old; pct = (diff / old) * 100
        arrow = "📈" if diff > 0 else "📉"
        await q.edit_message_text(
            f"{arrow} *{code}*\n\nСейчас: *{now[code]:.2f} ₽*\n7 дней назад: *{old:.2f} ₽*\n"
            f"Изменение: *{diff:+.2f} ₽* ({pct:+.2f}%)",
            parse_mode='Markdown', reply_markup=back_menu(chat_id)); return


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
                    await app.bot.send_message(
                        chat_id,
                        f"{arrow} {code} {'вырос' if diff > 0 else 'упал'} на {abs(diff):.2f} ₽\n"
                        f"Сейчас: *{val:.2f} ₽*\nБыло: {old:.2f} ₽",
                        parse_mode='Markdown')
                except Exception as e:
                    logging.error(e)
    for i, chat_id, code, direction, target in db_exec(
            "SELECT id, chat_id, code, direction, target FROM alerts", (), 'all'):
        val = new.get(code)
        if not val: continue
        hit = (direction == '>' and val >= target) or (direction == '<' and val <= target)
        if hit:
            try:
                await app.bot.send_message(chat_id, f"🎯 {code} {direction} {target} ₽ → *{val:.2f} ₽*", parse_mode='Markdown')
                db_exec("DELETE FROM alerts WHERE id=?", (i,))
            except Exception as e:
                logging.error(e)
    last_rates = new.copy()


async def digest_loop(app):
    now_msk = (dt.datetime.utcnow() + dt.timedelta(hours=3)).strftime("%H:%M")
    rates = get_rates()
    if not rates: return
    for chat_id, lang in db_get_digest_users():
        if db_get_user(chat_id)['digest_time'] != now_msk: continue
        try:
            lines = ["☀️ Доброе утро! Курсы:"]
            for c, v in rates.items():
                lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): *{v:.2f} ₽*")
            await app.bot.send_message(chat_id, "\n".join(lines), parse_mode='Markdown')
        except Exception as e:
            logging.error(e)


async def post_init(app):
    init_db()
    db_load_all_subs()
    sched = AsyncIOScheduler()
    sched.add_job(check_rates, 'interval', seconds=CHECK_INTERVAL, args=[app])
    sched.add_job(digest_loop, 'interval', minutes=1, args=[app])
    sched.start()
    logging.info(f"✅ Автопроверка запущена. WebApp: {WEBAPP_URL}")


def main():
    if not TOKEN:
        raise SystemExit("❌ Не задан BOT_TOKEN")
    app = Application.builder().token(TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("autosub", autosub))
    app.add_handler(CommandHandler("rate", rate))
    app.add_handler(CommandHandler("trend", trend))
    app.add_handler(CommandHandler("convert", convert))
    app.add_handler(CommandHandler("history", history))
    app.add_handler(CommandHandler("compare", compare))
    app.add_handler(CommandHandler("add", add_to_portfolio))
    app.add_handler(CommandHandler("remove", remove_from_portfolio))
    app.add_handler(CommandHandler("portfolio", portfolio))
    app.add_handler(CommandHandler("alert", alert))
    app.add_handler(CommandHandler("myalerts", myalerts))
    app.add_handler(CommandHandler("delalert", delalert))
    app.add_handler(CommandHandler("mysubs_webapp", mysubs_webapp))
    app.add_handler(CommandHandler("myalerts_webapp", myalerts_webapp))
    app.add_handler(CommandHandler("crypto", crypto))
    app.add_handler(CommandHandler("subscribe", subscribe))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe))
    app.add_handler(CommandHandler("mysubs", mysubs))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("digest", digest))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(InlineQueryHandler(inline_query))
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, webapp_data))
    app.add_handler(CallbackQueryHandler(button_click, pattern="^(menu_|lang_|trend_)"))

    print("🤖 Бот запущен.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
