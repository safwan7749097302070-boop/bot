import os
import io
import requests
from PIL import Image
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

TOKEN = os.environ.get("TOKEN", "9187720710:AAG6fFXPS2JglHyJyob2OSRJfP8LE_qCpwQ")

SYMBOLS = [
    ("EUR/USD", "EURUSD=X"),
    ("CAD/JPY", "CADJPY=X"),
    ("AUD/USD", "AUDUSD=X"),
    ("EUR/CHF", "EURCHF=X"),
    ("GBP/CHF", "GBPCHF=X"),
    ("GBP/JPY", "GBPJPY=X"),
    ("NZD/JPY", "NZDJPY=X"),
    ("NZD/USD", "NZDUSD=X"),
    ("USD/CHF", "USDCHF=X"),
    ("USD/IDR", "USDIDR=X"),
    ("USD/NGN", "USDNGN=X"),
    ("الذهب", "GC=F"),
    ("بيتكوين", "BTC-USD"),
    ("GBP/USD", "GBPUSD=X"),
    ("USD/JPY", "USDJPY=X"),
]

def ema_series(data, period):
    k = 2 / (period + 1)
    out = [data[0]]
    for x in data[1:]:
        out.append(x * k + out[-1] * (1 - k))
    return out

def rsi_series(data, period=14):
    gains, losses = [], []
    for i in range(1, len(data)):
        d = data[i] - data[i-1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    if len(gains) < period:
        return [50]
    out = []
    ag = sum(gains[:period]) / period
    al = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        ag = (ag * (period - 1) + gains[i]) / period
        al = (al * (period - 1) + losses[i]) / period
        rs = ag / al if al != 0 else 100
        out.append(100 - (100 / (1 + rs)))
    return out or [50]

def macd_hist(data):
    if len(data) < 35:
        return 0
    fast = ema_series(data, 12)
    slow = ema_series(data, 26)
    line = [f - s for f, s in zip(fast, slow)]
    sig = ema_series(line, 9)
    return line[-1] - sig[-1]

def fetch_yahoo(ticker):
    headers = {"User-Agent": "Mozilla/5.0"}
    for host in ["query1.finance.yahoo.com", "query2.finance.yahoo.com"]:
        try:
            url = f"https://{host}/v8/finance/chart/{ticker}"
            r = requests.get(url, params={"interval": "1m", "range": "2d"}, headers=headers, timeout=15)
            j = r.json()
            closes = j["chart"]["result"][0]["indicators"]["quote"][0]["close"]
            closes = [float(c) for c in closes if c is not None]
            if len(closes) >= 50:
                return closes[-200:]
        except Exception:
            continue
    return []

def analyze_series(closes):
    if len(closes) < 50:
        return None
    rsi = rsi_series(closes)[-1]
    e9 = ema_series(closes, 9)[-1]
    e21 = ema_series(closes, 21)[-1]
    hist = macd_hist(closes)
    score = 0
    score += 1 if e9 > e21 else -1
    score += 1 if hist > 0 else -1
    if rsi < 35:
        score += 1
    elif rsi > 65:
        score -= 1
    elif rsi > 52:
        score += 1
    elif rsi < 48:
        score -= 1
    direction = "صعود" if score > 0 else "هبوط" if score < 0 else "انتظار"
    arrow = "⬆️" if direction == "صعود" else "⬇️" if direction == "هبوط" else "⏳"
    conf = min(94, 58 + abs(score) * 11)
    return {"price": closes[-1], "rsi": rsi, "e9": e9, "e21": e21, "hist": hist, "score": score, "direction": direction, "arrow": arrow, "conf": conf}

def analyze_image_bytes(data):
    try:
        im = Image.open(io.BytesIO(data)).convert("RGB")
        w, h = im.size
        crop = im.crop((int(w*0.08), int(h*0.12), int(w*0.92), int(h*0.82)))
        pixels = list(crop.getdata())
        green = sum(1 for r, g, b in pixels if g > r + 25 and g > b + 10)
        red = sum(1 for r, g, b in pixels if r > g + 25 and r > b + 10)
        total = green + red
        if total == 0:
            return None
        ratio = green / total
        return ratio
    except Exception:
        return None

def keyboard():
    rows = []
    for i in range(0, len(SYMBOLS), 2):
        row = []
        for label, ticker in SYMBOLS[i:i+2]:
            row.append(InlineKeyboardButton(label, callback_data=ticker))
        rows.append(row)
    rows.append([InlineKeyboardButton("رجوع", callback_data="back")])
    return InlineKeyboardMarkup(rows)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("اختر العملة، وأنا أحدد لك الوقت:", reply_markup=keyboard())

async def on_currency(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    if data == "back":
        await q.edit_message_text("اختر العملة، وأنا أحدد لك الوقت:", reply_markup=keyboard())
        return
    label = next((l for l, t in SYMBOLS if t == data), data)
    ticker = data
    context.user_data["ticker"] = ticker
    context.user_data["label"] = label
    await q.edit_message_text(f"جاري تحليل {label} ...")
    closes = fetch_yahoo(ticker)
    res = analyze_series(closes)
    if not res:
        await q.edit_message_text(f"ما قدرت اجيب بيانات {label} الحين، جرب بعد شوي.\n\nاختر العملة، وأنا أحدد لك الوقت:", reply_markup=keyboard())
        return
    txt = (
        f"العملة: {label}\n"
        f"السعر: {res['price']:.5f}\n"
        f"RSI: {res['rsi']:.1f}\n"
        f"الاتجاه: {res['direction']} {res['arrow']}\n"
        f"الثقة: {res['conf']}%\n"
        f"الوقت: دخول بعد دقيقة من الآن\n\n"
        f"لو معك صورة شارت، ارسلها لي واحللها لك كمان."
    )
    await q.edit_message_text(txt, reply_markup=keyboard())

async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    data = await file.download_as_bytearray()
    ratio = analyze_image_bytes(bytes(data))
    ticker = context.user_data.get("ticker")
    label = context.user_data.get("label", "الشارت")
    res = None
    if ticker:
        closes = fetch_yahoo(ticker)
        res = analyze_series(closes)
    if ratio is None and not res:
        await update.message.reply_text("الصورة ما وضحت، ارسل صورة الشارت كاملة وواضحة.")
        return
    img_dir = None
    if ratio is not None:
        img_dir = "صعود" if ratio > 0.52 else "هبوط" if ratio < 0.48 else "انتظار"
    final = img_dir
    conf = 65
    if res and img_dir:
        score = res["score"] + (1 if img_dir == "صعود" else -1 if img_dir == "هبوط" else 0)
        final = "صعود" if score > 0 else "هبوط" if score < 0 else "انتظار"
        conf = min(95, 62 + abs(score) * 10)
    elif res:
        final = res["direction"]
        conf = res["conf"]
    arrow = "⬆️" if final == "صعود" else "⬇️" if final == "هبوط" else "⏳"
    price_line = f"\nالسعر الحالي: {res['price']:.5f}\nRSI: {res['rsi']:.1f}" if res else ""
    await update.message.reply_text(
        f"تحليل صورة {label}:\n"
        f"الاتجاه: {final} {arrow}\n"
        f"الثقة: {conf}%\n"
        f"الوقت: دخول بعد دقيقة من الآن{price_line}",
        reply_markup=keyboard()
    )

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(on_currency))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.run_polling()

if __name__ == "__main__":
    main()
