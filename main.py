import os
import logging
import io
import requests
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)

TOKEN = os.environ.get('BOT_TOKEN')
ALLRATES_API_KEY = os.environ.get('ALLRATES_API_KEY')
CHECK_INTERVAL = int(os.environ.get('CHECK_INTERVAL', 86400))

CURRENCIES = ['USD', 'EUR', 'KZT']
ALL_CURRENCIES = ['USD', 'EUR', 'KZT', 'GBP', 'CNY', 'JPY', 'TRY', 'UAH']
CURRENCY_NAMES = {
    'USD': 'Доллар', 'EUR': 'Евро', 'KZT': 'Тенге',
    'GBP': 'Фунт', 'CNY': 'Юань', 'JPY': 'Йена',
    'TRY': 'Лира', 'UAH': 'Гривна'
}

last_rates = {}
thresholds = {}
subscribers = set()

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

ALLRATES_BASE = "https://allratestoday.com/api/v1"


def get_rates(codes=None):
    codes = codes or CURRENCIES
    try:
        url = f"{ALLRATES_BASE}/rates"
        params = {"source": "RUB", "target": ",".join(codes)}
        headers = {"Authorization": f"Bearer {ALLRATES_API_KEY}"}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()
        result = {}
        for item in data:
            target = item.get("target")
            rate = item.get("rate")
            if target and rate and rate > 0:
                result[target] = round(1 / rate, 4)
        return result if result else None
    except Exception as e:
        logging.error(f"Ошибка получения курсов: {e}")
        return None


def main_menu():
    """Главное меню с кнопками."""
    kb = [
        [InlineKeyboardButton("💱 Курсы", callback_data="menu_rate"),
         InlineKeyboardButton("💸 Конвертер", callback_data="menu_convert")],
        [InlineKeyboardButton("📈 График", callback_data="menu_chart"),
         InlineKeyboardButton("💰 Крипта", callback_data="menu_crypto")],
        [InlineKeyboardButton("🔔 Подписки", callback_data="menu_subs"),
         InlineKeyboardButton("📋 Мои подписки", callback_data="menu_mysubs")],
        [InlineKeyboardButton("❓ Помощь", callback_data="menu_help")],
    ]
    return InlineKeyboardMarkup(kb)


def back_menu():
    return InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="menu_back")]])


def currencies_menu(prefix):
    """Меню выбора валюты. prefix = 'cur_' для курса, 'chart_' для графика."""
    kb = [
        [InlineKeyboardButton("🇺🇸 USD", callback_data=f"{prefix}USD"),
         InlineKeyboardButton("🇪🇺 EUR", callback_data=f"{prefix}EUR"),
         InlineKeyboardButton("🇰🇿 KZT", callback_data=f"{prefix}KZT")],
        [InlineKeyboardButton("🇬🇧 GBP", callback_data=f"{prefix}GBP"),
         InlineKeyboardButton("🇨🇳 CNY", callback_data=f"{prefix}CNY"),
         InlineKeyboardButton("🇯🇵 JPY", callback_data=f"{prefix}JPY")],
        [InlineKeyboardButton("◀️ Назад", callback_data="menu_back")],
    ]
    return InlineKeyboardMarkup(kb)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    name = user.first_name or "друг"
    text = (
        f"⚡️ *Привет, {name}!*\n\n"
        "Добро пожаловать в *Валютный Радар* 🛰\n\n"
        "Слежу за курсами валют к рублю, строю графики "
        "и бью тревогу при резких скачках 📈📉\n\n"
        "👇 *Выбирай действие на кнопках ниже*"
    )
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=main_menu())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📖 *Справка*\n\n"
        "💱 `/rate` — курсы\n"
        "🔘 `/buttons` — кнопки\n"
        "📋 `/list` — все валюты\n"
        "💸 `/convert 100 USD` — конвертер\n"
        "📈 `/chart USD` — график\n"
        "💰 `/crypto BTC` — крипта\n"
        "🔔 `/subscribe USD 2` — подписка\n"
        "📋 `/mysubs` — подписки\n"
        "🔕 `/unsubscribe` — отключить",
        parse_mode='Markdown',
        reply_markup=back_menu()
    )


async def rate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    rates = get_rates()
    if not rates:
        await update.message.reply_text("⚠️ Не удалось получить курсы.")
        return
    lines = ["💱 *Курсы к рублю:*"]
    for c, v in rates.items():
        lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): *{v:.4f} ₽*")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown',
                                     reply_markup=back_menu())


async def list_currencies(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("📋 Доступные: " + ", ".join(ALL_CURRENCIES))


async def convert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /convert 100 USD")
        return
    try:
        amount = float(context.args[0].replace(',', '.'))
        code = context.args[1].upper()
    except ValueError:
        await update.message.reply_text("Сумма должна быть числом")
        return
    if code not in ALL_CURRENCIES:
        await update.message.reply_text(f"Валюта {code} не поддерживается. См. /list")
        return
    rates = get_rates([code])
    if not rates or code not in rates:
        await update.message.reply_text("⚠️ Курс не получен")
        return
    rub = amount * rates[code]
    await update.message.reply_text(f"💱 {amount} {code} = *{rub:.2f} ₽*", parse_mode='Markdown')


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Выбери валюту:", reply_markup=currencies_menu("cur_"))


async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data

    # Главное меню
    if data == "menu_back":
        await query.edit_message_text("Главное меню 👇", reply_markup=main_menu())
        return

    if data == "menu_help":
        await query.edit_message_text(
            "📖 *Справка*\n\n"
            "💱 Курсы — актуальные курсы\n"
            "💸 Конвертер — `/convert 100 USD`\n"
            "📈 График — график за 7 дней\n"
            "💰 Крипта — `/crypto BTC`\n"
            "🔔 Подписки — `/subscribe USD 2`\n"
            "📋 Мои подписки — список\n"
            "🔕 Отключить — `/unsubscribe`",
            parse_mode='Markdown', reply_markup=back_menu()
        )
        return

    if data == "menu_rate":
        rates = get_rates()
        if not rates:
            await query.edit_message_text("⚠️ Не удалось получить курсы.", reply_markup=back_menu())
            return
        lines = ["💱 *Курсы к рублю:*"]
        for c, v in rates.items():
            lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): *{v:.4f} ₽*")
        await query.edit_message_text("\n".join(lines), parse_mode='Markdown',
                                       reply_markup=back_menu())
        return

    if data == "menu_convert":
        await query.edit_message_text(
            "💸 *Конвертер*\n\n"
            "Напиши сумму и валюту:\n"
            "`/convert 100 USD`",
            parse_mode='Markdown', reply_markup=back_menu()
        )
        return

    if data == "menu_chart":
        await query.edit_message_text("📈 Выбери валюту для графика:",
                                       reply_markup=currencies_menu("chart_"))
        return

    if data == "menu_crypto":
        await query.edit_message_text(
            "💰 *Крипта*\n\n"
            "Напиши тикер:\n"
            "`/crypto BTC`\n`/crypto ETH`\n`/crypto TON`",
            parse_mode='Markdown', reply_markup=back_menu()
        )
        return

    if data == "menu_subs":
        await query.edit_message_text(
            "🔔 *Подписка на уведомления*\n\n"
            "Формат: `/subscribe USD 2`\n"
            "Бот пришлёт пинг, если курс изменится на 2 ₽ и больше.\n\n"
            "Доступно: USD, EUR, KZT",
            parse_mode='Markdown', reply_markup=back_menu()
        )
        return

    if data == "menu_mysubs":
        chat_id = query.message.chat_id
        subs = thresholds.get(chat_id, {})
        if not subs:
            await query.edit_message_text("Нет активных подписок.", reply_markup=back_menu())
            return
        lines = ["📋 *Ваши подписки:*"]
        for c, t in subs.items():
            lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): порог {t} ₽")
        await query.edit_message_text("\n".join(lines), parse_mode='Markdown',
                                       reply_markup=back_menu())
        return

    # Выбор валюты для курса
    if data.startswith("cur_"):
        code = data.split("_")[1]
        rates = get_rates([code])
        if not rates or code not in rates:
            await query.edit_message_text(f"⚠️ Не удалось получить курс {code}",
                                           reply_markup=back_menu())
            return
        await query.edit_message_text(
            f"💱 {CURRENCY_NAMES.get(code, code)} ({code}): *{rates[code]:.4f} ₽*",
            parse_mode='Markdown', reply_markup=back_menu()
        )
        return

    # График по валюте
    if data.startswith("chart_"):
        code = data.split("_")[1]
        await query.edit_message_text(f"⏳ Строю график {code}...")
        try:
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
        except ImportError:
            await query.edit_message_text("⚠️ Графики временно недоступны",
                                           reply_markup=back_menu())
            return

        try:
            url = "https://allratestoday.com/api/historical-rates"
            params = {"source": "RUB", "target": code, "period": "7d"}
            headers = {"Authorization": f"Bearer {ALLRATES_API_KEY}"}
            data_resp = requests.get(url, params=params, headers=headers, timeout=15).json()
        except Exception as e:
            logging.error(f"Chart error: {e}")
            await query.edit_message_text("⚠️ Не удалось получить данные",
                                           reply_markup=back_menu())
            return

        points = data_resp if isinstance(data_resp, list) else data_resp.get("rates", [])
        if not points:
            await query.edit_message_text("⚠️ Нет данных", reply_markup=back_menu())
            return

        dates = [p.get("date") or p.get("time") for p in points]
        values = []
        for p in points:
            rv = p.get("rate")
            if rv and rv > 0:
                values.append(round(1 / rv, 4))

        if not values:
            await query.edit_message_text("⚠️ Нет данных", reply_markup=back_menu())
            return

        plt.figure(figsize=(8, 4))
        plt.plot(dates[:len(values)], values, marker='o', color='#2E86DE')
        plt.title(f"{code} к рублю за 7 дней")
        plt.xlabel("Дата"); plt.ylabel("₽")
        plt.xticks(rotation=45); plt.grid(alpha=0.3); plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100)
        buf.seek(0); plt.close()

        await query.message.delete()
        await context.bot.send_photo(
            chat_id=query.message.chat_id,
            photo=buf,
            caption=f"📈 {code}/RUB за 7 дней",
            reply_markup=back_menu()
        )
        return


async def chart(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    code = context.args[0].upper() if context.args else 'USD'
    if code not in ALL_CURRENCIES:
        await update.message.reply_text(f"Валюта {code} не поддерживается. См. /list")
        return
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        await update.message.reply_text("⚠️ Графики временно недоступны (нет matplotlib)")
        return

    try:
        url = "https://allratestoday.com/api/historical-rates"
        params = {"source": "RUB", "target": code, "period": "7d"}
        headers = {"Authorization": f"Bearer {ALLRATES_API_KEY}"}
        data = requests.get(url, params=params, headers=headers, timeout=15).json()
    except Exception as e:
        logging.error(f"Chart error: {e}")
        await update.message.reply_text("⚠️ Не удалось получить данные")
        return

    points = data if isinstance(data, list) else data.get("rates", [])
    if not points:
        await update.message.reply_text("⚠️ Нет данных")
        return

    dates = [p.get("date") or p.get("time") for p in points]
    values = []
    for p in points:
        rv = p.get("rate")
        if rv and rv > 0:
            values.append(round(1 / rv, 4))

    if not values:
        await update.message.reply_text("⚠️ Нет данных")
        return

    plt.figure(figsize=(8, 4))
    plt.plot(dates[:len(values)], values, marker='o', color='#2E86DE')
    plt.title(f"{code} к рублю за 7 дней")
    plt.xlabel("Дата"); plt.ylabel("₽")
    plt.xticks(rotation=45); plt.grid(alpha=0.3); plt.tight_layout()

    buf = io.BytesIO()
    plt.savefig(buf, format='png', dpi=100)
    buf.seek(0); plt.close()
    await update.message.reply_photo(buf, caption=f"📈 {code}/RUB за 7 дней")


async def crypto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Формат: /crypto BTC")
        return
    aliases = {'btc': 'bitcoin', 'eth': 'ethereum', 'ton': 'the-open-network',
               'sol': 'solana', 'bnb': 'binancecoin', 'usdt': 'tether'}
    coin = aliases.get(context.args[0].lower(), context.args[0].lower())
    try:
        url = f"https://api.coingecko.com/api/v3/simple/price?ids={coin}&vs_currencies=rub,usd"
        data = requests.get(url, timeout=10).json()
    except Exception as e:
        logging.error(f"Crypto error: {e}")
        await update.message.reply_text("⚠️ Ошибка запроса")
        return
    if coin not in data:
        await update.message.reply_text("Монета не найдена")
        return
    p = data[coin]
    await update.message.reply_text(
        f"💰 *{coin.upper()}*\n{p.get('rub', '?'):,} ₽\n${p.get('usd', '?')}".replace(',', ' '),
        parse_mode='Markdown'
    )


async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) != 2:
        await update.message.reply_text("Формат: /subscribe USD 2")
        return
    code = context.args[0].upper()
    if code not in CURRENCIES:
        await update.message.reply_text(f"Доступно: {', '.join(CURRENCIES)}")
        return
    try:
        thr = float(context.args[1].replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Порог должен быть числом")
        return
    chat_id = update.effective_chat.id
    subscribers.add(chat_id)
    thresholds.setdefault(chat_id, {})[code] = thr
    await update.message.reply_text(f"✅ Уведомлю при изменении {code} на {thr} ₽+")


async def unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    subscribers.discard(chat_id)
    thresholds.pop(chat_id, None)
    await update.message.reply_text("🔕 Уведомления отключены.")


async def mysubs(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    subs = thresholds.get(chat_id, {})
    if not subs:
        await update.message.reply_text("Нет активных подписок.")
        return
    lines = ["📋 *Ваши подписки:*"]
    for c, t in subs.items():
        lines.append(f"{CURRENCY_NAMES.get(c, c)} ({c}): порог {t} ₽")
    await update.message.reply_text("\n".join(lines), parse_mode='Markdown')


async def check_rates(app: Application) -> None:
    global last_rates
    new_rates = get_rates()
    if not new_rates:
        return
    if not last_rates:
        last_rates = new_rates.copy()
        logging.info(f"Стартовые курсы: {last_rates}")
        return
    for chat_id in list(subscribers):
        user_thr = thresholds.get(chat_id, {})
        for code, new_val in new_rates.items():
            old_val = last_rates.get(code)
            thr = user_thr.get(code)
            if not old_val or not thr:
                continue
            diff = new_val - old_val
            if abs(diff) >= thr:
                if diff > 0:
                    msg = f"📈 {code} вырос на {diff:.2f} ₽ → {new_val:.4f} ₽"
                else:
                    msg = f"📉 {code} упал на {abs(diff):.2f} ₽ → {new_val:.4f} ₽"
                try:
                    await app.bot.send_message(chat_id, msg)
                except Exception as e:
                    logging.error(f"Send error {chat_id}: {e}")
    last_rates = new_rates.copy()


async def post_init(app: Application) -> None:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_rates, 'interval', seconds=CHECK_INTERVAL, args=[app])
    scheduler.start()
    logging.info(f"✅ Автопроверка включена (интервал {CHECK_INTERVAL} сек)")


def main() -> None:
    if not TOKEN:
        raise SystemExit("❌ Не задан BOT_TOKEN")
    if not ALLRATES_API_KEY:
        raise SystemExit("❌ Не задан ALLRATES_API_KEY")

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("rate", rate))
    app.add_handler(CommandHandler("list", list_currencies))
    app.add_handler(CommandHandler("convert", convert))
    app.add_handler(CommandHandler("buttons", buttons))
    app.add_handler(CommandHandler("chart", chart))
    app.add_handler(CommandHandler("crypto", crypto))
    app.add_handler(CommandHandler("subscribe", subscribe))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe))
    app.add_handler(CommandHandler("mysubs", mysubs))
    app.add_handler(CallbackQueryHandler(button_click, pattern="^(menu_|cur_|chart_)"))

    print("🤖 Бот запущен.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
