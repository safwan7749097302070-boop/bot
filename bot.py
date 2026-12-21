import requests, time, io, json, threading
import os, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'OK')
    def log_message(self, *a):
        pass
port = int(os.environ.get("PORT", "10000"))
threading.Thread(target=lambda: HTTPServer(("0.0.0.0", port), H).serve_forever(), daemon=True).start()
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

TOKEN = "9187720710:AAG6fFXPS2JglHyJyob2OSRJfP8LE_qCpwQ"
API = f"https://api.telegram.org/bot{TOKEN}/"
CHAT_ID = "1677260243"
stats = {"win": 0, "lose": 0}

PAIRS = {
 "EUR/USD":"EURUSD=X", "CAD/JPY":"CADJPY=X", "AUD/USD":"AUDUSD=X",
 "EUR/CHF":"EURCHF=X", "GBP/CHF":"GBPCHF=X", "GBP/JPY":"GBPJPY=X",
 "NZD/JPY":"NZDJPY=X", "NZD/USD":"NZDUSD=X", "USD/CHF":"USDCHF=X",
 "USD/IDR":"USDIDR=X", "USD/NGN":"USDNGN=X", "الذهب":"GC=F",
 "بيتكوين":"BTC-USD", "GBP/USD":"GBPUSD=X", "USD/JPY":"USDJPY=X",
}

def send(chat, text, buttons=None):
    d = {"chat_id":chat, "text":text}
    if buttons: d["reply_markup"] = {"inline_keyboard":buttons}
    requests.post(API+"sendMessage", json=d)

def edit(chat, msg, text, buttons=None):
    d = {"chat_id":chat, "message_id":msg, "text":text}
    if buttons: d["reply_markup"] = {"inline_keyboard":buttons}
    requests.post(API+"editMessageText", json=d)

def analyze_photo(file_id):
    path = requests.get(API+"getFile", params={"file_id":file_id}).json()["result"]["file_path"]
    data = requests.get(f"https://api.telegram.org/file/bot{TOKEN}/{path}").content
    img = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = img.size
    crop = img.crop((int(w*0.45), int(h*0.20), int(w*0.92), int(h*0.78)))
    green = red = 0
    for r, g, b in crop.getdata():
        if g > 120 and g > r + 40 and g > b + 30: green += 1
        elif r > 120 and r > g + 40 and r > b + 30: red += 1
    total = green + red
    if total < 200:
        return "⚠️ ما قدرت أقرأ الشموع. صور الشارت واضح وارسلها مرة ثانية."
    gp = round(green / total * 100); rp = 100 - gp
    strength = max(gp, rp)
    if strength < 55:
        return f"📸 تحليل OTC من صورتك\nأخضر: {gp}% | أحمر: {rp}%\nالسوق متردد ⚪ لا تدخل، انتظر وارسل صورة ثانية."
    direction = "شراء 🟢 صعود" if gp > rp else "بيع 🔴 هبوط"
    minutes = 5 if strength >= 75 else 3 if strength >= 65 else 2 if strength >= 58 else 1
    return (f"📸 تحليل OTC من صورتك\nأخضر: {gp}% | أحمر: {rp}%\n"
      
        f"الإشارة: {direction}\n⏱ ادخل {minutes} {'دقيقة' if minutes==1 else 'دقائق'}")
def analyze_photo(file_id):
    path = requests.get(API+"getFile", params={"file_id": file_id}).json()["result"]["file_path"]
    data = requests.get(API.replace("/bot", "/file/bot") + path).content
    img = Image.open(io.BytesIO(data)).convert("RGB")
    
    w, h = img.size
    chart = img.crop((0, int(h*0.18), int(w*0.88), int(h*0.78))).resize((400, 400))
    px = list(chart.getdata())
    candles = []
    total_g = total_r = right_g = right_r = 0
    seg = 40
    seg_w = 400 // seg
    for s in range(seg):
        top, bottom, g, r = 400, -1, 0, 0
        for x in range(s*seg_w, (s+1)*seg_w):
            for y in range(400):
                rr, gg, bb = px[y*400+x]
                is_g = gg > rr+30 and gg > bb+20
                is_r = rr > gg+30 and rr > bb+20
                if is_g or is_r:
                    if y < top: top = y
                    if y > bottom: bottom = y
                    if is_g: g += 1
                    else: r += 1
        total_g += g
        total_r += r
        if s >= 32:
            right_g += g
            right_r += r
        if bottom == -1:
            continue
        is_green = g >= r
        high = 400 - top
        low = 400 - bottom
        close = high if is_green else low
        candles.append((high, low, close))
    if len(candles) < 25 or total_g+total_r == 0:
        return "ما قدرت أقرأ الشموع بوضوح، أرسل صورة أوضح"
    color_pct = round(total_g/(total_g+total_r)*100)
    right_pct = round(right_g/(right_g+right_r)*100) if right_g+right_r > 0 else 50
    closes = [c[2] for c in candles]
    highs = [c[0] for c in candles]
    lows = [c[1] for c in candles]
    def ema(data, p):
        k = 2/(p+1)
        e = data[0]
        out = [e]
        for v in data[1:]:
            e = v*k + e*(1-k)
            out.append(e)
        return out
    ema9 = ema(closes, 9)[-1]
    ema21 = ema(closes, 21)[-1]
    diffs = [closes[i]-closes[i-1] for i in range(1, len(closes))][-14:]
    gains = sum(d for d in diffs if d > 0) / len(diffs)
    losses = sum(-d for d in diffs if d < 0) / len(diffs)
    rsi = 100 if losses == 0 else 100 - 100/(1 + gains/losses)
    macd_line = [a-b for a, b in zip(ema(closes, 12), ema(closes, 26))]
    hist = macd_line[-1] - ema(macd_line, 9)[-1]
    support = min(lows[-20:])
    resistance = max(highs[-20:])
    last = closes[-1]
    pos = (last - support) / ((resistance - support) or 1)
    score = 0
    score += 1 if ema9 > ema21 else -1
    score += 1 if rsi < 35 else -1 if rsi > 65 else 0
    score += 1 if hist > 0 else -1
    score += 1 if pos < 0.25 else -1 if pos > 0.75 else 0
    score += 1 if closes[-1] > closes[-2] else -1
    score += 1 if right_pct >= 60 else -1 if right_pct <= 40 else 0
    trend_text = "صاعد" if ema9 > ema21 else "هابط"
    zone = "قريب من دعم" if pos < 0.25 else "قريب من مقاومة" if pos > 0.75 else "في النص"
    if score >= 3:
        signal = "شراء صعود"+ "\nالدخول: بعد إغلاق الشمعة الحالية مباشرة"
    elif score <= -3:[{"text":"تحليل بصورة","callback_data":"photo"}],
        signal = "بيع هبوط"+ "\nالدخول: بعد إغلاق الشمعة الحالية مباشرة"
    else:
        signal = "انتظار، المؤشرات متضاربة"
        signal += "\nالدخول: بعد إغلاق الشمعة الحالية مباشرة" if "انتظار" not in signal else ""
    return f"تحليل شامل من الصورة:\nالألوان: أخضر {color_pct}% | أحمر {100-color_pct}% | آخر الشموع أخضر {right_pct}%\nRSI: {round(rsi)} | EMA9 {'فوق' if ema9>ema21 else 'تحت'} EMA21 | MACD {'إيجابي' if hist>0 else 'سلبي'}\nالاتجاه: {trend_text} | الموقع: {zone}\nالإشارة: {signal}\nالمدة: 2 دقائق"

menu = [[{"text":"▶️ ابدأ التحليل","callback_data":"analysis"}],[{"text":"تحليل بصورة","callback_data":"photo"}],
        [{"text":"❓ طرح سؤال","callback_data":"ask"}],
        [{"text":"📈 نسبة نجاح البوت","callback_data":"stats"}]]
market_btns = [[{"text":"Real Market داخل البورصة","callback_data":"real"}],
               [{"text":"OTC Market خارج البورصة 📸","callback_data":"otc"}],
               [{"text":"↩️ رجوع","callback_data":"menu"}]]

def pair_btns():
    names = list(PAIRS.keys()); rows = []
    for i in range(0, len(names), 2):
        rows.append([{"text":n, "callback_data":f"p:{n}"} for n in names[i:i+2]])
    rows.append([{"text":"↩️ رجوع","callback_data":"analysis"}])
    return rows

def ema(data, n):
    k = 2 / (n + 1); out = [data[0]]
    for x in data[1:]:
        out.append(x * k + out[-1] * (1 - k))
    return out

def get_data(symbol, interval):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}&range=1d"
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}).json()
    res = r["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    rows = [(t,c,h,l) for t,c,h,l in zip(res["timestamp"], q["close"], q["high"], q["low"]) if c and h and l]
    return rows[-100:]

def get_closes(symbol, interval):
    return [r[1] for r in get_data(symbol, interval)]

def adx(rows, n=14):
    trs, pdm, mdm = [], [], []
    for i in range(1, len(rows)):
        _, c, h, l = rows[i]; pc, ph, pl = rows[i-1][1], rows[i-1][2], rows[i-1][3]
        trs.append(max(h-l, abs(h-pc), abs(l-pc)))
        pdm.append(h-ph if h-ph > pl-l and h-ph > 0 else 0)
        mdm.append(pl-l if pl-l > h-ph and pl-l > 0 else 0)
    tr, p, m = sum(trs[-n:]), sum(pdm[-n:]), sum(mdm[-n:])
    if tr == 0 or p + m == 0: return 0
    return abs(p-m) / (p+m) * 100

def score_of(closes):
    e9, e21 = ema(closes, 9), ema(closes, 21)
    gains = [max(closes[i]-closes[i-1], 0) for i in range(-14, 0)]
    losses = [max(closes[i-1]-closes[i], 0) for i in range(-14, 0)]
    rsi = 50 if sum(gains)+sum(losses) == 0 else 100 if sum(losses) == 0 else 100 - 100/(1 + sum(gains)/sum(losses))
    macd = [a-b for a, b in zip(ema(closes, 12), ema(closes, 26))]
    signal = ema(macd, 9)
    support, resistance, price = min(closes[-30:]), max(closes[-30:]), closes[-1]
    score, reasons = 0, []
    score += 1 if e9[-1] > e21[-1] else -1
    reasons.append("EMA صاعد" if e9[-1] > e21[-1] else "EMA هابط")
    if rsi < 30: score += 1; reasons.append(f"RSI {rsi:.0f} تشبع بيع")
    elif rsi > 70: score -= 1; reasons.append(f"RSI {rsi:.0f} تشبع شراء")
    else: reasons.append(f"RSI {rsi:.0f}")
    score += 1 if macd[-1] > signal[-1] else -1
    reasons.append("MACD صاعد" if macd[-1] > signal[-1] else "MACD هابط")
    if price <= support * 1.001: score += 1; reasons.append("عند الدعم")
    elif price >= resistance * 0.999: score -= 1; reasons.append("عند المقاومة")
    return score, reasons, e9, e21, support, resistance

def check_result(name, entry, direction):
    time.sleep(300)
    try:
        price = get_closes(PAIRS[name], "1m")[-1]
        win = price > entry if direction > 0 else price < entry
        stats["win" if win else "lose"] += 1
        total = stats["win"] + stats["lose"]
        send(CHAT_ID, f"{'✅ صح' if win else '❌ غلط'}: {name}\nالدخول: {entry:.5f} | بعد 5 دقائق: {price:.5f}\nنجاح البوت: {stats['win']}/{total} = {stats['win']/total*100:.0f}%")
    except Exception as e:
        print("نتيجة:", e, flush=True)

def analysis(name, record=False):
    symbol = PAIRS[name]
    rows = get_data(symbol, "5m")
    closes = [r[1] for r in rows]
    # فلتر السوق المسكر أو الثابت
    if time.time() - rows[-1][0] > 900 or len(set(closes[-20:])) <= 2:
        text = f"📊 {name}\nالسعر: {closes[-1]:.5f}\nالاتجاه: السوق مسكر أو ثابت ⚪ لا تدخل\nالسبب: البيانات قديمة وما تتحرك"
        plt.figure(figsize=(8,4)); plt.plot(closes); plt.title(name)
        buf = io.BytesIO(); plt.savefig(buf, format="png"); plt.close(); buf.seek(0)
        return text, buf
    score, reasons, e9, e21, support, resistance = score_of(closes)
    for tf in ["1m", "15m"]:
        s, _, _, _, _, _ = score_of(get_closes(symbol, tf))
        if s >= 2: score += 1; reasons.append(f"فريم {tf} صاعد")
        elif s <= -2: score -= 1; reasons.append(f"فريم {tf} هابط")
    # فلتر ذكي: ترند ضعيف أو السعر في النص
    a = adx(rows)
    middle = support + (resistance-support)*0.35 < closes[-1] < support + (resistance-support)*0.65
    reasons.append(f"قوة الترند ADX {a:.0f}")
    if a < 20:
        score = 0; reasons.append("السوق بالعرض، ممنوع الدخول")
    elif middle and abs(score) < 4:
        score = 0; reasons.append("السعر في النص، انتظر يوصل دعم أو مقاومة")
    if score >= 3: direction = "شراء 🟢 دخول 5 دقائق من بداية الشمعة الجاية"
    elif score <= -3: direction = "بيع 🔴 دخول 5 دقائق من بداية الشمعة الجاية"
    else: direction = "انتظر ⚪ لا تدخل، الإشارة ضعيفة"
    text = (f"📊 {name}\nالسعر: {closes[-1]:.5f}\nالاتجاه: {direction}\n"
            f"السبب: {' + '.join(reasons)}\nنقاط القوة: {score}")
    if record and abs(score) >= 3:
        threading.Thread(target=check_result, args=(name, closes[-1], score), daemon=True).start()
    plt.figure(figsize=(8, 4))
    plt.plot(closes, label="Price"); plt.plot(e9, label="EMA9"); plt.plot(e21, label="EMA21")
    plt.axhline(support, linestyle="--", label="Support")
    plt.axhline(resistance, linestyle="--", label="Resistance")
    plt.legend(); plt.title(name)
    buf = io.BytesIO(); plt.savefig(buf, format="png"); plt.close(); buf.seek(0)
    return text, buf

def auto_alert():
    while True:
        try:
            for name in list(PAIRS)[:4]:
                text, img = analysis(name)
                if any(f"نقاط القوة: {s}" in text for s in [4,5,-4,-5]):
                    requests.post(API + "sendPhoto",
                        data={"chat_id": CHAT_ID, "caption": "🔔 تنبيه تلقائي\n" + text},
                        files={"photo": ("chart.png", img)})
        except Exception as e:
            print("تنبيه:", e, flush=True)
        time.sleep(300)

threading.Thread(target=auto_alert, daemon=True).start()
print("البوت اشتغل بالتطوير الجديد ✅", flush=True)
offset = 0
while True:
    try:
        updates = requests.get(API+"getUpdates", params={"offset":offset,"timeout":20}).json().get("result",[])
        for u in updates:
            offset = u["update_id"] + 1
            if "message" in u:
                m = u["message"]; chat = m["chat"]["id"]
                if "photo" in m:
                    send(chat, "⏳ جاري تحليل صورة OTC...")
                    send(chat, analyze_photo(m["photo"][-1]["file_id"]), menu)
                else:
                    send(chat, "أهلاً بك 👋\nاختر من الأزرار:", menu)
            if "callback_query" in u:
                q = u["callback_query"]
                chat, msg, d = q["message"]["chat"]["id"], q["message"]["message_id"], q["data"]
                requests.post(API+"answerCallbackQuery", json={"callback_query_id":q["id"]})
                if d == "menu":
                    edit(chat, msg, "أهلاً بك 👋\nاختر من الأزرار:", menu)
                elif d == "stats":
                    total = stats["win"] + stats["lose"]
                    txt = "لسه ما في إشارات قوية انقاست." if total == 0 else f"📈 صح: {stats['win']} | غلط: {stats['lose']}\nالنسبة: {stats['win']/total*100:.0f}%"
                    edit(chat, msg, txt, [[{"text":"↩️ رجوع","callback_data":"menu"}]])
                elif d == "ask":
                    edit(chat, msg, "اكتب سؤالك هنا.", [[{"text":"↩️ رجوع","callback_data":"menu"}]])
                elif d == "analysis":
                    edit(chat, msg, "اختر السوق:", market_btns)
                elif d == "real":
                    edit(chat, msg, "اختر العملة، وأنا أحدد لك الوقت:", pair_btns())
                elif d == "otc":
                    edit(chat, msg, "📸 OTC خارج البورصة\nصوّر الشارت من Quotex وارسل الصورة هنا، وأنا أقول لك شراء أو بيع وكم دقيقة تدخل.",
                         [[{"text":"↩️ رجوع","callback_data":"analysis"}]])
                elif d.startswith("p:"):
                    name = d.split(":",1)[1]
                    text, img = analysis(name, record=True)
                    again = [[{"text":"🔄 تحليل ثاني","callback_data":f"p:{name}"}],
                             [{"text":"عملة ثانية","callback_data":"real"}]]
                    requests.post(API+"sendPhoto",
                        data={"chat_id":chat, "caption":text,
                              "reply_markup":json.dumps({"inline_keyboard":again})},
                        files={"photo":("chart.png", img)})
    except Exception as e:
        print(e, flush=True); time.sleep(3)
