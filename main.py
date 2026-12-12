import os
import json
import logging
import sqlite3
import datetime as dt
import threading
import requests
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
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

# index.html лежит рядом с main.py. Если хостинг задаёт PORT (Render / Railway / Fly / VPS),
# бот сам отдаёт этот файл по HTTP. Тогда укажите в WEBAPP_URL публичный https-адрес сервиса.
BASE_DIR = Path(__file__).resolve().parent
INDEX_PATH = BASE_DIR / 'index.html'
WEB_PORT = os.environ.get('PORT') or os.environ.get('WEB_PORT')

CURRENCIES = ['USD', 'EUR', 'KZT', 'GBP', 'CNY', 'JPY', 'TRY', 'UAH', 'AED',
              'CHF', 'CAD', 'AUD', 'KRW', 'INR', 'BRL']

CURRENCY_NAMES = {
    'USD': 'Доллар', 'EUR': 'Евро', 'KZT': 'Тенге', 'GBP': 'Фунт',
    'CNY': 'Юань', 'JPY': 'Йена', 'TRY': 'Лира', 'UAH': 'Гривна',
    'AED': 'Дирхам', 'CHF': 'Франк', 'CAD': 'Канадский доллар',
    'AUD': 'Австралийский доллар', 'KRW': 'Вона', 'INR': 'Рупия', 'BRL': 'Реал',
}

AUTO_CURRENCIES = ['USD', 'EUR', 'KZT']
AUTO_THRESHOLD = 1.0
SUPPORTED_LANGS = ('ru', 'en', 'de', 'fr', 'es', 'tr', 'zh', 'ja', 'ar', 'it', 'pt')

TEXTS = {
    'ru': {'menu_app':'📱 Открыть приложение','menu_rate':'💱 Курсы','menu_refresh':'🔄 Обновить',
           'menu_convert':'💸 Конвертер','menu_trend':'📈 Тренд','menu_history':'📊 История',
           'menu_compare':'⚖️ Сравнить','menu_portfolio':'💼 Портфель','menu_alert':'🎯 Целевой',
           'menu_crypto':'💰 Крипта','menu_subs':'🔔 Подписки','menu_lang':'🌐 Язык',
           'menu_back':'◀️ Назад','menu_label':'Меню 👇','lang_ok':'✅ Язык: Русский',
           'no_data':'⚠️ Нет данных'},
    'en': {'menu_app':'📱 Open app','menu_rate':'💱 Rates','menu_refresh':'🔄 Refresh',
           'menu_convert':'💸 Convert','menu_trend':'📈 Trend','menu_history':'📊 History',
           'menu_compare':'⚖️ Compare','menu_portfolio':'💼 Portfolio','menu_alert':'🎯 Alert',
           'menu_crypto':'💰 Crypto','menu_subs':'🔔 Alerts','menu_lang':'🌐 Language',
           'menu_back':'◀️ Back','menu_label':'Menu 👇','lang_ok':'✅ Language: English',
           'no_data':'⚠️ No data'},
    'de': {'menu_app':'📱 App öffnen','menu_rate':'💱 Kurse','menu_refresh':'🔄 Aktualisieren',
           'menu_convert':'💸 Umrechner','menu_trend':'📈 Trend','menu_history':'📊 Verlauf',
           'menu_compare':'⚖️ Vergleichen','menu_portfolio':'💼 Portfolio','menu_alert':'🎯 Alarm',
           'menu_crypto':'💰 Krypto','menu_subs':'🔔 Benachrichtigungen','menu_lang':'🌐 Sprache',
           'menu_back':'◀️ Zurück','menu_label':'Menü 👇','lang_ok':'✅ Sprache: Deutsch',
           'no_data':'⚠️ Keine Daten'},
    'fr': {'menu_app':"📱 Ouvrir l'app",'menu_rate':'💱 Taux','menu_refresh':'🔄 Actualiser',
           'menu_convert':'💸 Convertir','menu_trend':'📈 Tendance','menu_history':'📊 Historique',
           'menu_compare':'⚖️ Comparer','menu_portfolio':'💼 Portefeuille','menu_alert':'🎯 Alerte',
           'menu_crypto':'💰 Crypto','menu_subs':'🔔 Alertes','menu_lang':'🌐 Langue',
           'menu_back':'◀️ Retour','menu_label':'Menu 👇','lang_ok':'✅ Langue : Français',
           'no_data':'⚠️ Pas de données'},
    'es': {'menu_app':'📱 Abrir app','menu_rate':'💱 Tasas','menu_refresh':'🔄 Actualizar',
           'menu_convert':'💸 Convertir','menu_trend':'📈 Tendencia','menu_history':'📊 Historial',
           'menu_compare':'⚖️ Comparar','menu_portfolio':'💼 Portafolio','menu_alert':'🎯 Alerta',
           'menu_crypto':'💰 Cripto','menu_subs':'🔔 Alertas','menu_lang':'🌐 Idioma',
           'menu_back':'◀️ Atrás','menu_label':'Menú 👇','lang_ok':'✅ Idioma: Español',
           'no_data':'⚠️ Sin datos'},
    'tr': {'menu_app':'📱 Uygulamayı aç','menu_rate':'💱 Kurlar','menu_refresh':'🔄 Yenile',
           'menu_convert':'💸 Çevirici','menu_trend':'📈 Trend','menu_history':'📊 Geçmiş',
           'menu_compare':'⚖️ Karşılaştır','menu_portfolio':'💼 Portföy','menu_alert':'🎯 Alarm',
           'menu_crypto':'💰 Kripto','menu_subs':'🔔 Bildirimler','menu_lang':'🌐 Dil',
           'menu_back':'◀️ Geri','menu_label':'Menü 👇','lang_ok':'✅ Dil: Türkçe',
           'no_data':'⚠️ Veri yok'},
    'zh': {'menu_app':'📱 打开应用','menu_rate':'💱 汇率','menu_refresh':'🔄 刷新',
           'menu_convert':'💸 转换','menu_trend':'📈 趋势','menu_history':'📊 历史',
           'menu_compare':'⚖️ 比较','menu_portfolio':'💼 投资组合','menu_alert':'🎯 提醒',
           'menu_crypto':'💰 加密货币','menu_subs':'🔔 订阅','menu_lang':'🌐 语言',
           'menu_back':'◀️ 返回','menu_label':'菜单 👇','lang_ok':'✅ 语言: 中文',
           'no_data':'⚠️ 没有数据'},
    'ja': {'menu_app':'📱 アプリを開く','menu_rate':'💱 レート','menu_refresh':'🔄 更新',
           'menu_convert':'💸 変換','menu_trend':'📈 トレンド','menu_history':'📊 履歴',
           'menu_compare':'⚖️ 比較','menu_portfolio':'💼 ポートフォリオ','menu_alert':'🎯 アラート',
           'menu_crypto':'💰 クリプト','menu_subs':'🔔 通知','menu_lang':'🌐 言語',
           'menu_back':'◀️ 戻る','menu_label':'メニュー 👇','lang_ok':'✅ 言語: 日本語',
           'no_data':'⚠️ データなし'},
    'ar': {'menu_app':'📱 فتح التطبيق','menu_rate':'💱 الأسعار','menu_refresh':'🔄 تحديث',
           'menu_convert':'💸 تحويل','menu_trend':'📈 الاتجاه','menu_history':'📊 السجل',
           'menu_compare':'⚖️ مقارنة','menu_portfolio':'💼 المحفظة','menu_alert':'🎯 تنبيه',
           'menu_crypto':'💰 عملات رقمية','menu_subs':'🔔 اشتراكات','menu_lang':'🌐 اللغة',
           'menu_back':'◀️ رجوع','menu_label':'القائمة 👇','lang_ok':'✅ اللغة: العربية',
           'no_data':'⚠️ لا توجد بيانات'},
    'it': {'menu_app':'📱 Apri app','menu_rate':'💱 Tassi','menu_refresh':'🔄 Aggiorna',
           'menu_convert':'💸 Converti','menu_trend':'📈 Tendenza','menu_history':'📊 Cronologia',
           'menu_compare':'⚖️ Confronta','menu_portfolio':'💼 Portafoglio','menu_alert':'🎯 Avviso',
           'menu_crypto':'💰 Cripto','menu_subs':'🔔 Notifiche','menu_lang':'🌐 Lingua',
           'menu_back':'◀️ Indietro','menu_label':'Menu 👇','lang_ok':'✅ Lingua: Italiano',
           'no_data':'⚠️ Nessun dato'},
    'pt': {'menu_app':'📱 Abrir app','menu_rate':'💱 Taxas','menu_refresh':'🔄 Atualizar',
           'menu_convert':'💸 Converter','menu_trend':'📈 Tendência','menu_history':'📊 Histórico',
           'menu_compare':'⚖️ Comparar','menu_portfolio':'💼 Portfólio','menu_alert':'🎯 Alerta',
           'menu_crypto':'💰 Cripto','menu_subs':'🔔 Alertas','menu_lang':'🌐 Idioma',
           'menu_back':'◀️ Voltar','menu_label':'Menu 👇','lang_ok':'✅ Idioma: Português',
           'no_data':'⚠️ Sem dados'},
}

last_rates = {}
thresholds_cache = {}
subscribers_cache = set()

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)


# ─── DB ────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (chat_id INTEGER PRIMARY KEY, lang TEXT DEFAULT 'ru', digest_time TEXT, username TEXT, first_name TEXT, joined TEXT);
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


def db_register_user(chat_id, username, first_name):
    db_exec("""INSERT INTO users (chat_id, username, first_name, joined) VALUES (?, ?, ?, ?)
               ON CONFLICT(chat_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name""",
            (chat_id, username or '', first_name or '', dt.datetime.utcnow().isoformat()))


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


def db_all_users():
    return db_exec("SELECT chat_id FROM users", (), 'all')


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


def get_metals():
    try:
        data = requests.get("https://www.cbr-xml-daily.ru/daily_json.js", timeout=10).json()
        vals = data.get('Valute', {})
        result = {}
        for code in ['XAU', 'XAG', 'XPT', 'XPD']:
            v = vals.get(code)
            if v and v.get('Value'):
                result[code] = round(v['Value'] / (v.get('Nominal', 1) or 1), 2)
        return result if result else None
    except Exception as e:
        logging.error(f"Metals error: {e}"); return None


def get_oil():
    result = {}
    for name, ticker in [('BRENT', 'BZ=F'), ('WTI', 'CL=F')]:
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=1d"
            data = requests.get(url, timeout=10, headers={'User-Agent': 'Mozilla/5.0'}).json()
            price = data['chart']['result'][0]['meta']['regularMarketPrice']
            result[name] = round(price, 2)
        except Exception as e:
            logging.warning(f"Oil {name} error: {e}")
    return result if result else None


def get_stocks():
    tickers = {
        'S&P 500': '^GSPC',
        'Газпром': 'GAZP.ME',
        'Сбер': 'SBER.ME',
        'Мосбиржа': 'IMOEX.ME',
        'Apple': 'AAPL',
        'Tesla': 'TSLA',
    }
    result = {}
    for name, ticker in tickers.items():
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=1d"
            data = requests.get(url, timeout=10, headers={'User-Agent': 'Mozilla/5.0'}).json()
            meta = data['chart']['result'][0]['meta']
            price = meta.get('regularMarketPrice')
            prev = meta.get('chartPreviousClose') or meta.get('previousClose')
            change = ((price - prev) / prev * 100) if (price and prev) else 0
            result[name] = {'price': round(price, 2), 'change': round(change, 2)}
        except Exception as e:
            logging.warning(f"Stock {name}: {e}")
    return result if result else None


def get_forecast(code):
    values = []
    for i in range(29, -1, -1):
        v = get_rate_historical(code, i)
        if v: values.append(v)
    if len(values) < 5:
        return None
    n = len(values)
    x_mean = (n - 1) / 2
    y_mean = sum(values) / n
    num = sum((i - x_mean) * (values[i] - y_mean) for i in range(n))
    den = sum((i - x_mean) ** 2 for i in range(n))
    slope = num / den if den else 0
    forecast = values[-1] + slope
    ss_tot = sum((v - y_mean) ** 2 for v in values)
    ss_res = sum((values[i] - (y_mean + slope * (i - x_mean))) ** 2 for i in range(n))
    r2 = 1 - ss_res / ss_tot if ss_tot else 0
    return {
        'tomorrow': round(forecast, 2),
        'slope': round(slope, 4),
        'r2': round(max(0, min(1, r2)), 2),
        'trend': 'up' if slope > 0.01 else ('down' if slope < -0.01 else 'flat'),
    }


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
    u = update.effective_user
    db_register_user(chat_id, u.username, u.first_name)
    if not db_get_subs(chat_id):
        for c in AUTO_CURRENCIES:
            db_add_sub(chat_id, c, AUTO_THRESHOLD)
    name = u.first_name or "друг"
    text = (
        f"⚡️ *{name}*, привет!\n\n🛰 *Валютный Радар*\n\n"
        "🔔 Автоуведомления: USD/EUR/KZT (порог 1 ₽)\n"
        "📱 WebApp: курсы, металлы, нефть, акции, прогноз\n\n"
        "🌐 /lang en|de|fr|es|tr|zh|ja|ar|it|pt\n"
        "🔕 /autosub off — выключить уведомления"
    )
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=main_menu(chat_id))


async def autosub(update, context):
    chat_id = update.effective_chat.id
    if not context.args or context.args[0].lower() not in ('on', 'off'):
        await update.message.reply_text("Формат: /autosub on|off"); return
    if context.args[0].lower() == 'on':
        for c in AUTO_CURRENCIES:
            db_add_sub(chat_id, c, AUTO_THRESHOLD)
        await update.message.reply_text("🔔 Включено")
    else:
        for c in AUTO_CURRENCIES:
            db_exec("DELETE FROM subs WHERE chat_id=? AND code=?", (chat_id, c))
        subs_left = db_get_subs(chat_id)
        if not subs_left:
            subscribers_cache.discard(chat_id); thresholds_cache.pop(chat_id, None)
        await update.message.reply_text("🔕 Выключено")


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


async def forecast_cmd(update, context):
    code = context.args[0].upper() if context.args else 'USD'
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
    f = get_forecast(code)
    if not f:
        await update.message.reply_text("⚠️ Мало данных"); return
    arrow = {"up": "📈", "down": "📉", "flat": "➖"}[f['trend']]
    conf = "высокая" if f['r2'] > 0.7 else ("средняя" if f['r2'] > 0.4 else "низкая")
    await update.message.reply_text(
        f"🔮 *Прогноз {code}*\n\nОжидаемый курс: *{f['tomorrow']:.2f} ₽* {arrow}\n"
        f"Тренд: *{f['slope']:+.4f} ₽/день*\nТочность: *{conf}* (R²={f['r2']})\n\n"
        f"_Не финансовый совет._",
        parse_mode='Markdown', reply_markup=back_menu(update.effective_chat.id))


async def metals_cmd(update, context):
    m = get_metals()
    if not m:
        await update.message.reply_text("⚠️ Нет данных"); return
    names = {'XAU': '🥇 Золото', 'XAG': '🥈 Серебро', 'XPT': '⚪ Платина', 'XPD': '⚫ Палладий'}
    lines = ["💎 *Металлы (ЦБ РФ):*"]
    for code, price in m.items():
        lines.append(f"{names.get(code, code)}: *{price:,.2f} ₽*".replace(',', ' '))
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown',
                                     reply_markup=back_menu(update.effective_chat.id))


async def oil_cmd(update, context):
    o = get_oil()
    if not o:
        await update.message.reply_text("⚠️ Нет данных"); return
    lines = ["🛢 *Нефть:*"]
    for name, price in o.items():
        lines.append(f"{name}: *${price}*")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown',
                                     reply_markup=back_menu(update.effective_chat.id))


async def stocks_cmd(update, context):
    s = get_stocks()
    if not s:
        await update.message.reply_text("⚠️ Нет данных"); return
    lines = ["📈 *Акции и индексы:*"]
    for name, d in s.items():
        arrow = "📈" if d['change'] > 0 else ("📉" if d['change'] < 0 else "➖")
        lines.append(f"{name}: *{d['price']}* {arrow} {d['change']:+.2f}%")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown',
                                     reply_markup=back_menu(update.effective_chat.id))


async def convert(update, context):
    if len(context.args) not in (2, 3):
        await update.message.reply_text("Формат: /convert 100 USD [EUR]"); return
    try:
        amount = float(context.args[0].replace(',', '.'))
        from_code = context.args[1].upper()
        to_code = context.args[2].upper() if len(context.args) == 3 else 'RUB'
    except ValueError:
        await update.message.reply_text("Сумма — число"); return
    if from_code not in CURRENCIES:
        await update.message.reply_text(f"Нет валюты {from_code}"); return
    if to_code != 'RUB' and to_code not in CURRENCIES:
        await update.message.reply_text(f"Нет валюты {to_code}"); return
    if to_code == 'RUB':
        rates = get_rates([from_code])
        if not rates or from_code not in rates:
            await update.message.reply_text("⚠️ Нет курса"); return
        result = amount * rates[from_code]
        await update.message.reply_text(f"💱 {amount} {from_code} = *{result:.2f} ₽*", parse_mode='Markdown')
    else:
        try:
            data = requests.get(f"https://latest.currency-api.pages.dev/v1/currencies/{from_code.lower()}.json", timeout=10).json()
            rate_val = data[from_code.lower()][to_code.lower()]
            await update.message.reply_text(f"💱 {amount} {from_code} = *{amount * rate_val:.4f} {to_code}*", parse_mode='Markdown')
        except Exception:
            await update.message.reply_text("⚠️ Ошибка")


async def history(update, context):
    code = context.args[0].upper() if context.args else 'USD'
    days = min(int(context.args[1]) if len(context.args) > 1 else 30, 90)
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}"); return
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
        await update.message.reply_text("Валюта не найдена"); return
    rates = get_rates([c1, c2])
    if not rates:
        await update.message.reply_text("⚠️ Нет данных"); return
    r1, r2 = rates.get(c1, 0), rates.get(c2, 0)
    o1, o2 = get_rate_historical(c1, 7), get_rate_historical(c2, 7)
    t1 = ((r1 - o1) / o1 * 100) if o1 else 0
    t2 = ((r2 - o2) / o2 * 100) if o2 else 0
    better = c1 if t1 > t2 else c2
    await update.message.reply_text(
        f"⚖️ *Сравнение*\n\n{c1}: *{r1:.2f} ₽* ({t1:+.2f}%)\n{c2}: *{r2:.2f} ₽* ({t2:+.2f}%)\n\n"
        f"📈 Сильнее: *{better}*", parse_mode='Markdown', reply_markup=back_menu(update.effective_chat.id))


async def portfolio(update, context):
    chat_id = update.effective_chat.id
    rows = db_exec("SELECT code, amount FROM portfolio WHERE chat_id=?", (chat_id,), 'all')
    if not rows:
        await update.message.reply_text("💼 Портфель пуст. /add 100 USD"); return
    rates = get_rates([r[0] for r in rows])
    if not rates:
        await update.message.reply_text("⚠️ Нет данных"); return
    total = 0; lines = ["💼 *Портфель:*\n"]
    for code, amount in rows:
        v = amount * rates.get(code, 0); total += v
        lines.append(f"{code}: {amount:.2f} × {rates.get(code, 0):.2f} = *{v:,.2f} ₽*".replace(',', ' '))
    lines.append(f"\n💰 *Итого: {total:,.2f} ₽*".replace(',', ' '))
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown', reply_markup=back_menu(chat_id))


async def add_to_portfolio(update, context):
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /add 100 USD"); return
    try:
        amount = float(context.args[0].replace(',', '.'))
        code = context.args[1].upper()
    except ValueError:
        await update.message.reply_text("Сумма — число"); return
    if code not in CURRENCIES:
        await update.message.reply_text("Валюта не найдена"); return
    chat_id = update.effective_chat.id
    old = db_exec("SELECT amount FROM portfolio WHERE chat_id=? AND code=?", (chat_id, code), 'one')
    new_amount = (old[0] if old else 0) + amount
    db_exec("INSERT OR REPLACE INTO portfolio VALUES (?, ?, ?)", (chat_id, code, new_amount))
    await update.message.reply_text(f"✅ {code}: {new_amount:.2f}")


async def remove_from_portfolio(update, context):
    if not context.args:
        await update.message.reply_text("Формат: /remove USD"); return
    db_exec("DELETE FROM portfolio WHERE chat_id=? AND code=?", (update.effective_chat.id, context.args[0].upper()))
    await update.message.reply_text("🗑 Удалено")


async def alert(update, context):
    if len(context.args) != 3:
        await update.message.reply_text("Формат: /alert USD > 95"); return
    code = context.args[0].upper(); d = context.args[1]
    if code not in CURRENCIES or d not in ('>', '<'):
        await update.message.reply_text("Проверь формат"); return
    try:
        target = float(context.args[2].replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Цель — число"); return
    db_exec("INSERT INTO alerts (chat_id, code, direction, target) VALUES (?, ?, ?, ?)",
            (update.effective_chat.id, code, d, target))
    await update.message.reply_text(f"🎯 {code} {d} {target} ₽")


async def myalerts(update, context):
    rows = db_exec("SELECT id, code, direction, target FROM alerts WHERE chat_id=?", (update.effective_chat.id,), 'all')
    if not rows:
        await update.message.reply_text("Нет алертов"); return
    lines = ["🎯 *Алерты:*"]
    for i, c, d, t in rows:
        lines.append(f"#{i} {c} {d} {t} ₽")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def delalert(update, context):
    if not context.args:
        await update.message.reply_text("Формат: /delalert 1"); return
    try:
        i = int(context.args[0])
        db_exec("DELETE FROM alerts WHERE id=? AND chat_id=?", (i, update.effective_chat.id))
        await update.message.reply_text(f"🗑 #{i}")
    except ValueError:
        await update.message.reply_text("ID — число")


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
        await update.message.reply_text("Не найдено"); return
    p = data[coin]
    await update.message.reply_text(f"💰 *{coin.upper()}*\n{p.get('rub', '?'):,} ₽\n${p.get('usd', '?')}".replace(',', ' '), parse_mode='Markdown')


async def subscribe(update, context):
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /subscribe USD 2"); return
    code = context.args[0].upper()
    if code not in CURRENCIES:
        await update.message.reply_text("Валюта не найдена"); return
    try:
        thr = float(context.args[1].replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Порог — число"); return
    db_add_sub(update.effective_chat.id, code, thr)
    await update.message.reply_text(f"✅ {code} порог {thr} ₽")


async def unsubscribe(update, context):
    db_remove_subs(update.effective_chat.id)
    await update.message.reply_text("🔕 Отключено")


async def mysubs(update, context):
    subs = db_get_subs(update.effective_chat.id)
    if not subs:
        await update.message.reply_text("Нет подписок"); return
    lines = ["📋 *Подписки:*"]
    for c, t in subs.items():
        lines.append(f"{c}: {t} ₽")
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
        await update.message.reply_text("Формат: /digest 09:00 | off"); return
    val = context.args[0].lower()
    if val == 'off':
        db_set_digest(chat_id, None)
        await update.message.reply_text("🔕 Отключено"); return
    try:
        h, m = map(int, val.split(':'))
        assert 0 <= h < 24 and 0 <= m < 60
    except Exception:
        await update.message.reply_text("Формат: /digest 09:00"); return
    t = f"{h:02d}:{m:02d}"
    db_set_digest(chat_id, t)
    await update.message.reply_text(f"✅ Сводка в {t} МСК")


# ─── ADMIN ─────────────────────────────────────────────────
async def admin(update, context):
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔"); return
    users = db_exec("SELECT COUNT(*) FROM users", (), 'one')[0]
    subs_count = db_exec("SELECT COUNT(*) FROM subs", (), 'one')[0]
    alerts_count = db_exec("SELECT COUNT(*) FROM alerts", (), 'one')[0]
    portfolios = db_exec("SELECT COUNT(DISTINCT chat_id) FROM portfolio", (), 'one')[0]
    await update.message.reply_text(
        f"👑 *Админ-панель*\n\n"
        f"👥 Пользователей: *{users}*\n🔔 Подписок: *{subs_count}*\n"
        f"🎯 Алертов: *{alerts_count}*\n💼 Портфелей: *{portfolios}*\n\n"
        f"📢 `/broadcast текст`\n📋 `/users`",
        parse_mode='Markdown')


async def broadcast(update, context):
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔"); return
    if not context.args:
        await update.message.reply_text("Формат: /broadcast текст"); return
    text = " ".join(context.args)
    users = db_all_users()
    ok, fail = 0, 0
    await update.message.reply_text(f"📢 Рассылка {len(users)} юзерам...")
    for (chat_id,) in users:
        try:
            await context.bot.send_message(chat_id, f"📢 *Объявление:*\n\n{text}", parse_mode='Markdown')
            ok += 1
        except Exception:
            fail += 1
    await update.message.reply_text(f"✅ Отправлено: {ok}, ошибок: {fail}")


async def users_list(update, context):
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔"); return
    rows = db_exec("SELECT chat_id, username, first_name, lang FROM users LIMIT 50", (), 'all')
    lines = [f"👥 *Пользователи (топ-50):*"]
    for cid, un, fn, lg in rows:
        lines.append(f"`{cid}` @{un or '-'} — {fn or '-'} ({lg})")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def stats(update, context):
    await admin(update, context)



# ─── WEBAPP STATIC SERVER ──────────────────────────────────
class WebAppHandler(BaseHTTPRequestHandler):
    """Отдаёт index.html. Файл читается при каждом запросе — правки видны без перезапуска бота."""

    def _send(self, code, body=b'', ctype='text/plain; charset=utf-8', head=False):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _route(self, head=False):
        path = self.path.split('?', 1)[0]
        if path in ('/', '/index.html'):
            try:
                self._send(200, INDEX_PATH.read_bytes(), 'text/html; charset=utf-8', head)
            except OSError:
                self._send(500, b'index.html not found', head=head)
        elif path in ('/health', '/healthz'):
            self._send(200, b'ok', head=head)
        else:
            self._send(404, b'not found', head=head)

    def do_GET(self):
        self._route()

    def do_HEAD(self):
        self._route(head=True)

    def log_message(self, *args):
        pass


def start_webapp_server():
    if not WEB_PORT:
        return
    if not INDEX_PATH.exists():
        logging.warning(f"index.html не найден: {INDEX_PATH}")
        return
    srv = ThreadingHTTPServer(('0.0.0.0', int(WEB_PORT)), WebAppHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    logging.info(f"WebApp раздаётся на порту {WEB_PORT} (index.html)")


# ─── WEBAPP DATA ───────────────────────────────────────────
async def webapp_data(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        cmd = json.loads(update.effective_message.web_app_data.data).get('cmd', '')
    except Exception:
        cmd = update.effective_message.web_app_data.data or ''
    if not cmd.startswith('/'):
        await update.message.reply_text(f"Команда: {cmd}"); return
    parts = cmd[1:].split()
    if not parts: return
    context.args = parts[1:]
    handlers = {
        'rate': rate, 'lang': lang_cmd, 'mysubs': mysubs, 'myalerts': myalerts,
        'subscribe': subscribe, 'alert': alert, 'history': history, 'compare': compare,
        'digest': digest, 'portfolio': portfolio, 'autosub': autosub,
        'metals': metals_cmd, 'oil': oil_cmd, 'stocks': stocks_cmd,
    }
    if parts[0] in handlers:
        await handlers[parts[0]](update, context)


# ─── BUTTON CLICKS ─────────────────────────────────────────
async def button_click(update, context):
    q = update.callback_query
    await q.answer()
    data = q.data
    chat_id = q.message.chat_id

    if data == "menu_back":
        await q.edit_message_text(tr(chat_id, 'menu_label'), reply_markup=main_menu(chat_id)); return
    if data in ("menu_refresh", "menu_rate"):
        rates = get_rates()
        if not rates:
            await q.edit_message_text(tr(chat_id, 'no_data'), reply_markup=main_menu(chat_id)); return
        await q.edit_message_text(rates_text(rates), parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_convert":
        await q.edit_message_text("💸 `/convert 100 USD`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_trend":
        await q.edit_message_text("📈 Выбери валюту:", reply_markup=currencies_menu("trend_")); return
    if data == "menu_history":
        await q.edit_message_text("📊 `/history USD 30`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_compare":
        await q.edit_message_text("⚖️ `/compare USD EUR`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_portfolio":
        rows = db_exec("SELECT code, amount FROM portfolio WHERE chat_id=?", (chat_id,), 'all')
        if not rows:
            await q.edit_message_text("💼 Пусто. /add 100 USD", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
        rates = get_rates([r[0] for r in rows])
        total = 0; lines = ["💼 *Портфель:*\n"]
        for code, amount in rows:
            v = amount * (rates.get(code, 0) if rates else 0); total += v
            lines.append(f"{code}: {amount:.2f} = *{v:,.2f} ₽*".replace(',', ' '))
        lines.append(f"\n💰 *{total:,.2f} ₽*".replace(',', ' '))
        await q.edit_message_text("\n".join(lines), parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_alert":
        await q.edit_message_text("🎯 `/alert USD > 95`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_crypto":
        await q.edit_message_text("💰 `/crypto BTC`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_subs":
        await q.edit_message_text("🔔 `/subscribe USD 2`", parse_mode='Markdown', reply_markup=back_menu(chat_id)); return
    if data == "menu_lang":
        langs = [['ru','🇷🇺'],['en','🇬🇧'],['de','🇩🇪'],['fr','🇫🇷'],['es','🇪🇸'],['tr','🇹🇷'],
                 ['zh','🇨🇳'],['ja','🇯🇵'],['ar','🇸🇦'],['it','🇮🇹'],['pt','🇵🇹']]
        rows = []
        for i in range(0, len(langs), 4):
            rows.append([InlineKeyboardButton(flag, callback_data=f"lang_{code}") for code, flag in langs[i:i+4]])
        rows.append([InlineKeyboardButton(tr(chat_id, 'menu_back'), callback_data="menu_back")])
        await q.edit_message_text("🌐 Language:", reply_markup=InlineKeyboardMarkup(rows)); return
    if data.startswith("lang_"):
        db_set_lang(chat_id, data.split("_")[1])
        await q.edit_message_text(tr(chat_id, 'lang_ok'), reply_markup=main_menu(chat_id)); return
    if data.startswith("trend_"):
        code = data.split("_")[1]
        now = get_rates([code]); old = get_rate_historical(code, 7)
        if not now or not old:
            await q.edit_message_text("⚠️ Нет данных", reply_markup=back_menu(chat_id)); return
        diff = now[code] - old; pct = (diff / old) * 100
        arrow = "📈" if diff > 0 else "📉"
        await q.edit_message_text(
            f"{arrow} *{code}*\n\nСейчас: *{now[code]:.2f} ₽*\n7д назад: *{old:.2f} ₽*\n"
            f"Δ: *{diff:+.2f} ₽* ({pct:+.2f}%)",
            parse_mode='Markdown', reply_markup=back_menu(chat_id)); return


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
                    await app.bot.send_message(chat_id,
                        f"{arrow} {code} {'вырос' if diff > 0 else 'упал'} на {abs(diff):.2f} ₽\n"
                        f"Сейчас: *{val:.2f} ₽*", parse_mode='Markdown')
                except Exception as e:
                    logging.error(e)
    for i, chat_id, code, direction, target in db_exec("SELECT id, chat_id, code, direction, target FROM alerts", (), 'all'):
        val = new.get(code)
        if not val: continue
        if (direction == '>' and val >= target) or (direction == '<' and val <= target):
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
            lines = ["☀️ Курсы:"]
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
    logging.info(f"✅ Запущено. WebApp: {WEBAPP_URL}")


def main():
    if not TOKEN:
        raise SystemExit("❌ Нет BOT_TOKEN")
    app = Application.builder().token(TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("autosub", autosub))
    app.add_handler(CommandHandler("rate", rate))
    app.add_handler(CommandHandler("trend", trend))
    app.add_handler(CommandHandler("forecast", forecast_cmd))
    app.add_handler(CommandHandler("metals", metals_cmd))
    app.add_handler(CommandHandler("oil", oil_cmd))
    app.add_handler(CommandHandler("stocks", stocks_cmd))
    app.add_handler(CommandHandler("convert", convert))
    app.add_handler(CommandHandler("history", history))
    app.add_handler(CommandHandler("compare", compare))
    app.add_handler(CommandHandler("add", add_to_portfolio))
    app.add_handler(CommandHandler("remove", remove_from_portfolio))
    app.add_handler(CommandHandler("portfolio", portfolio))
    app.add_handler(CommandHandler("alert", alert))
    app.add_handler(CommandHandler("myalerts", myalerts))
    app.add_handler(CommandHandler("delalert", delalert))
    app.add_handler(CommandHandler("crypto", crypto))
    app.add_handler(CommandHandler("subscribe", subscribe))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe))
    app.add_handler(CommandHandler("mysubs", mysubs))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("digest", digest))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("users", users_list))
    app.add_handler(InlineQueryHandler(inline_query))
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, webapp_data))
    app.add_handler(CallbackQueryHandler(button_click, pattern="^(menu_|lang_|trend_)"))

    start_webapp_server()
    print("🤖 Бот запущен.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
