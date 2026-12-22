import os, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")
    def log_message(self, *a):
        pass
threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), H).serve_forever(), daemon=True).start()
import requests, time, io, json, threading
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

TOKEN = os.environ.get("TOKEN")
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
    cw, ch = crop.size
    pix = crop.load()
    def is_g(r,g,b): return g>120 and g>r+40 and g>b+30
    def is_r(r,g,b): return r>120 and r>g+40 and r>b+30
    green=red=0
    ys=[]
    slices_n=20
    slices=[]
    sw=max(1,cw//slices_n)
    for s in range(slices_n):
        sg=sr=0; sy=[]
        for x in range(s*sw, min(cw,(s+1)*sw)):
            for y in range(ch):
                r,g,b=pix[x,y]
                if is_g(r,g,b): sg+=1; sy.append(y)
                elif is_r(r,g,b): sr+=1; sy.append(y)
        slices.append((sg,sr,sy))
    for sg,sr,sy in slices:
        green+=sg; red+=sr; ys+=sy
    total=green+red
    if total<200:
        return "⚠️ ما قدرت أقرأ الشموع. صور الشارت واضح وارسلها مرة ثانية."
    gp=round(green/total*100); rp=100-gp
    # الترند: أول الثلث مقابل آخر الثلث
    def ratio(part):
        g=sum(x[0] for x in part); r=sum(x[1] for x in part)
        return g/(g+r)*100 if g+r else 50
    first=ratio(slices[:7]); last=ratio(slices[-7:])
    trend_txt="صاعد 🟢" if last-first>8 else "هابط 🔴" if first-last>8 else "عرضي ⚪"
    # آخر الشموع
    last5=[]
    for sg,sr,sy in slices[-5:]:
        last5.append("🟢" if sg>sr else "🔴" if sr>sg else "⚪")
    last_sg,last_sr,last_sy=slices[-1]
    prev_sg,prev_sr,prev_sy=slices[-2]
    last_green=last_sg>last_sr
    # streak
    streak=0
    for sg,sr,sy in reversed(slices):
        if (sg>sr)==last_green: streak+=1
        else: break
    # الدعم والمقاومة من الصورة: فوق = مقاومة، تحت = دعم
    if ys and last_sy:
        top=min(ys); bottom=max(ys)
        last_y=sum(last_sy)/len(last_sy)
        pos=(bottom-last_y)/(bottom-top) if bottom>top else 0.5
        if pos>0.8: sr_txt="عند المقاومة 🔴 قريب من القمة، الشراء خطر"
        elif pos<0.2: sr_txt="عند الدعم 🟢 قريب من القاع، البيع خطر"
        elif pos>0.6: sr_txt="قريب من المقاومة"
        elif pos<0.4: sr_txt="قريب من الدعم"
        else: sr_txt="في النص ⚪ انتظر يوصل دعم أو مقاومة"
    else:
        pos=0.5; sr_txt="ما قدرت أحدد الدعم والمقاومة من الصورة"
    # نمط الشمعة
    avg=sum(s[0]+s[1] for s in slices)/len(slices)
    last_total=last_sg+last_sr; prev_total=prev_sg+prev_sr
    pattern="عادية"
    if last_total<avg*0.5: pattern="دوجي ⚪ الشمعة صغيرة، السوق متردد"
    elif (last_sg>last_sr)!=(prev_sg>prev_sr) and last_total>prev_total*1.3:
        pattern="ابتلاع 🟢 انعكاس قوي" if last_green else "ابتلاع 🔴 انعكاس قوي"
    elif streak>=3: pattern=f"زخم {'شراء' if last_green else 'بيع'} {streak} شموع ورا بعض"
    # النقاط
    score=(gp-rp)/15 + (last-first)/20 + (2 if last_green else -2) + (1 if streak>=3 and last_green else -1 if streak>=3 else 0)
    if pos>0.8: score-=1
    if pos<0.2: score+=1
    if "ابتلاع" in pattern: score+= 2 if last_green else -2
    if score>=3: direction="شراء 🟢 صعود"; minutes=5 if score>=5 else 3
    elif score<=-3: direction="بيع 🔴 هبوط"; minutes=5 if score<=-5 else 3
    elif score>=1.5: direction="شراء خفيف 🟢"; minutes=1
    elif score<=-1.5: direction="بيع خفيف 🔴"; minutes=1
    else:
        return (f"📸 تحليل OTC من صورتك\nأخضر: {gp}% | أحمر: {rp}%\n"
                f"الترند: {trend_txt}\nآخر الشموع: {' '.join(last5)}\n"
                f"الدعم/المقاومة: {sr_txt}\nالشمعة الأخيرة: {pattern}\n"
                f"السوق متردد ⚪ لا تدخل، انتظر وارسل صورة ثانية.")
    return (f"📸 تحليل OTC من صورتك\nأخضر: {gp}% | أحمر: {rp}%\n"
            f"الترند: {trend_txt}\nآخر الشموع: {' '.join(last5)}\n"
            f"الدعم/المقاومة: {sr_txt}\nالشمعة الأخيرة: {pattern}\n"
            f"الإشارة: {direction}\n⏱ ادخل {minutes} {'دقيقة' if minutes==1 else 'دقائق'}")
menu = [[{"text":"▶️ ابدأ التحليل","callback_data":"analysis"}],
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
