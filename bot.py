import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from threading import Thread
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def log_message(self, *a): pass
try:
    Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), H).serve_forever(), daemon=True).start()
except Exception: pass
import os, io, requests
from PIL import Image
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

TOKEN = os.environ.get("BOT_TOKEN") or os.environ.get("TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    raise SystemExit("BOT_TOKEN missing in Render env")
bot = telebot.TeleBot(TOKEN)

def ema_series(data, p):
    if len(data) < p:
        return data[:]
    k = 2 / (p + 1)
    out = [sum(data[:p]) / p]
    for v in data[p:]:
        out.append(v * k + out[-1] * (1 - k))
    return out

def ema_last(data, p):
    s = ema_series(data, p)
    return s[-1] if s else 0

def rsi_val(data, p=14):
    if len(data) <= p:
        return 50
    gains = []
    losses = []
    for i in range(1, len(data)):
        d = data[i] - data[i-1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    ag = sum(gains[-p:]) / p
    al = sum(losses[-p:]) / p
    if al == 0:
        return 100
    return 100 - 100 / (1 + ag / al)

def macd_last(data):
    if len(data) < 35:
        return 0, 0
    e12 = ema_series(data, 12)
    e26 = ema_series(data, 26)
    macd = [e12[i+14] - e26[i] for i in range(len(e26))]
    sig = ema_series(macd, 9)
    return macd[-1], (sig[-1] if sig else 0)

def analyze_series(closes, green_pct=None, red_pct=None, label=""):
    if len(closes) < 30:
        return "البيانات قليلة، جرب مرة ثانية بصورة أوضح."
    e9 = ema_last(closes, 9)
    e21 = ema_last(closes, 21)
    rsi = rsi_val(closes)
    macd, sig = macd_last(closes)
    last_up = closes[-1] > closes[-2]
    ups = sum(1 for i in range(max(1, len(closes)-10), len(closes)) if closes[i] > closes[i-1])
    up_pct = ups / 10 * 100
    window = closes[-30:]
    lo = min(window)
    hi = max(window)
    pos = (closes[-1] - lo) / (hi - lo) if hi > lo else 0.5
    trend_up = e9 > e21
    trend_down = e9 < e21
    if green_pct is not None:
        buy_cond = [trend_up, macd > sig, last_up, green_pct >= 55, pos <= 0.85, 35 <= rsi <= 72]
        sell_cond = [trend_down, macd < sig, not last_up, red_pct >= 55, pos >= 0.15, 28 <= rsi <= 65]
    else:
        buy_cond = [trend_up, macd > sig, last_up, up_pct >= 60, pos <= 0.85, 35 <= rsi <= 72]
        sell_cond = [trend_down, macd < sig, not last_up, up_pct <= 40, pos >= 0.15, 28 <= rsi <= 65]
    reasons = []
    if pos > 0.85:
        reasons.append("قريب من مقاومة")
    if pos < 0.15:
        reasons.append("قريب من دعم")
    if green_pct is not None and green_pct < 55 and red_pct < 55:
        reasons.append("الألوان مختلطة")
    if 45 <= rsi <= 55:
        reasons.append("RSI محايد")
    if all(buy_cond):
        signal = "شراء صعود"
        conf = 72
    elif all(sell_cond):
        signal = "بيع هبوط"
        conf = 72
    else:
        signal = "انتظار"
        conf = 0
    lines = []
    if label:
        lines.append("التحليل: " + label)
    lines.append("الإشارة: " + signal)
    if conf:
        lines.append("قوة الإشارة: " + str(conf) + "% تقريبا، مو ضمان")
    lines.append("RSI: " + str(round(rsi)) + " | الترند: " + ("صاعد" if trend_up else "هابط") + " | MACD: " + ("إيجابي" if macd > sig else "سلبي"))
    lines.append("الموقع: " + ("قريب من مقاومة" if pos > 0.85 else "قريب من دعم" if pos < 0.15 else "وسط النطاق"))
    if signal == "انتظار":
        lines.append("السبب: الشروط مو مجتمعة كلها")
        if reasons:
            lines.append("ملاحظات: " + "، ".join(reasons))
    lines.append("تنبيه: هذا تحليل تعليمي مو ضمان ربح، والتداول مخاطرة.")
    return "\n".join(lines)

def extract_photo(img):
    w, h = img.size
    crop = img.crop((int(w*0.04), int(h*0.10), int(w*0.88), int(h*0.90)))
    cw, ch = crop.size
    new_w = 800
    new_h = max(50, int(ch * new_w / cw))
    crop = crop.resize((new_w, new_h))
    cw, ch = crop.size
    seg = 40
    seg_w = cw // seg
    closes = []
    gt = 0
    rt = 0
    px = crop.load()
    for i in range(seg):
        g = 0
        r = 0
        g_top = ch
        r_bot = 0
        x0 = i * seg_w
        for x in range(x0, x0 + seg_w, 2):
            for y in range(0, ch, 2):
                R, G, B = px[x, y]
                if G > R + 25 and G > B + 8:
                    g += 1
                    if y < g_top:
                        g_top = y
                elif R > G + 25 and R > B + 8:
                    r += 1
                    if y > r_bot:
                        r_bot = y
        gt += g
        rt += r
        if g == 0 and r == 0:
            continue
        if g >= r:
            closes.append(float(ch - g_top))
        else:
            closes.append(float(ch - r_bot))
    total = gt + rt
    if total == 0 or len(closes) < 20:
        return [], 0, 0
    return closes, gt * 100 / total, rt * 100 / total

def fetch_binance(symbol):
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol, "interval": "1m", "limit": 120}
    r = requests.get(url, params=params, timeout=15)
    r.raise_for_status()
    data = r.json()
    closes = [float(x[4]) for x in data]
    return closes

def main_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add(KeyboardButton("تحليل بصورة"), KeyboardButton("تحليل سوق حقيقي"))
    kb.add(KeyboardButton("مساعدة"))
    return kb

@bot.message_handler(commands=["start"])
def start(m):
    text = "هلا بك في بوت التحليل الجديد.\nارسل صورة الشارت أو اختر تحليل سوق حقيقي.\nالبوت ما يعطي إشارة إلا إذا الشروط قوية كلها، غير كذا يقول انتظار."
    bot.send_message(m.chat.id, text, reply_markup=main_keyboard())

@bot.message_handler(commands=["help"])
def help_cmd(m):
    bot.send_message(m.chat.id, "ارسل صورة شارت واضحة، أو اضغط تحليل سوق حقيقي واختر العملة والمدة.", reply_markup=main_keyboard())

@bot.message_handler(content_types=["text"])
def text_handler(m):
    if m.text == "تحليل بصورة":
        bot.send_message(m.chat.id, "ارسل صورة الشارت الحين، واضحة وكاملة.")
    elif m.text == "مساعدة":
        bot.send_message(m.chat.id, "ارسل صورة شارت واضحة، أو اضغط تحليل سوق حقيقي واختر العملة والمدة.", reply_markup=main_keyboard())
    elif m.text == "تحليل سوق حقيقي":
        symbols = [("BTC", "BTCUSDT"), ("ETH", "ETHUSDT"), ("DOT", "DOTUSDT"), ("SOL", "SOLUSDT"), ("XRP", "XRPUSDT"), ("EUR", "EURUSDT")]
        kb = InlineKeyboardMarkup()
        row = []
        for name, sym in symbols:
            row.append(InlineKeyboardButton(name, callback_data="SYM_" + sym))
            if len(row) == 2:
                kb.add(*row)
                row = []
        if row:
            kb.add(*row)
        bot.send_message(m.chat.id, "اختر العملة:", reply_markup=kb)
    else:
        bot.send_message(m.chat.id, "ارسل صورة شارت، أو اختر تحليل سوق حقيقي.", reply_markup=main_keyboard())

@bot.callback_query_handler(func=lambda c: True)
def callback_handler(call):
    try:
        if call.data.startswith("SYM_"):
            sym = call.data[4:]
            kb = InlineKeyboardMarkup()
            kb.add(InlineKeyboardButton("1 دقيقة", callback_data="DUR_" + sym + "_1"), InlineKeyboardButton("2 دقيقة", callback_data="DUR_" + sym + "_2"), InlineKeyboardButton("5 دقائق", callback_data="DUR_" + sym + "_5"))
            bot.edit_message_text("اختر مدة الصفقة:", call.message.chat.id, call.message.message_id, reply_markup=kb)
        elif call.data.startswith("DUR_"):
            parts = call.data.split("_")
            sym = parts[1]
            mins = parts[2]
            closes = fetch_binance(sym)
            text = analyze_series(closes, label=sym) + "\nالمدة: " + mins + " دقائق"
            bot.send_message(call.message.chat.id, text)
        bot.answer_callback_query(call.id)
    except Exception as e:
        bot.answer_callback_query(call.id, text="صار خطأ، جرب مرة ثانية")
        bot.send_message(call.message.chat.id, "صار خطأ: " + str(e))

@bot.message_handler(content_types=["photo"])
def photo_handler(m):
    try:
        file_id = m.photo[-1].file_id
        info = bot.get_file(file_id)
        data = bot.download_file(info.file_path)
        img = Image.open(io.BytesIO(data)).convert("RGB")
        closes, gp, rp = extract_photo(img)
        if not closes:
            bot.reply_to(m, "ما قدرت اقرأ الصورة، ارسل صورة أوضح.")
            return
        text = "الألوان: أخضر " + str(round(gp)) + "% | أحمر " + str(round(rp)) + "%\n" + analyze_series(closes, green_pct=gp, red_pct=rp, label="الصورة")
        bot.reply_to(m, text)
    except Exception as e:
        bot.reply_to(m, "صار خطأ: " + str(e))

if __name__ == "__main__":
    print("Bot started")
    bot.polling(none_stop=True, timeout=30)
