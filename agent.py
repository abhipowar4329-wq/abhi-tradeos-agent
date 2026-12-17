import os
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
import requests
import yfinance as yf
import pandas as pd

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
CAPITAL_INR = float(os.getenv("TRADING_CAPITAL", "50000"))
RISK_PCT = float(os.getenv("RISK_PERCENT", "1.0"))

IST = timezone(timedelta(hours=5, minutes=30))

GLOBAL_SYMBOLS = {
    "Gold (XAU)": "GC=F",
    "Silver": "SI=F",
    "Crude Oil": "CL=F",
    "DXY (Dollar)": "DX-Y.NYB",
    "EUR/USD": "EURUSD=X",
    "USD/INR": "INR=X",
    "NASDAQ 100": "^IXIC",
    "NIFTY 50": "^NSEI",
}

INDIA_STOCKS = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    "SBIN.NS", "BHARTIARTL.NS", "LT.NS", "AXISBANK.NS", "KOTAKBANK.NS",
    "TATASTEEL.NS", "ITC.NS", "SUNPHARMA.NS", "MARUTI.NS", "BAJFINANCE.NS",
    "ADANIENT.NS", "NTPC.NS", "POWERGRID.NS", "M&M.NS", "HINDUNILVR.NS",
]

NEWS_FEEDS = {
    "CNBC Global": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147",
    "MarketWatch US": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "Reuters 24h": "https://news.google.com/rss/search?q=when:24h+site:reuters.com+markets&hl=en-US&gl=US&ceid=US:en",
    "Bloomberg 24h": "https://news.google.com/rss/search?q=when:24h+site:bloomberg.com+markets&hl=en-US&gl=US&ceid=US:en",
    "LiveMint India": "https://www.livemint.com/rss/markets",
    "BBC Business": "http://feeds.bbci.co.uk/news/business/rss.xml",
}

BULL_WORDS = ["surge", "rally", "jump", "gain", "rise", "bull", "record", "cut", "growth", "soar", "beat", "high", "upgrade"]
BEAR_WORDS = ["fall", "drop", "slump", "crash", "bear", "inflation", "war", "fear", "loss", "plunge", "miss", "tariff", "down"]

def fetch_live_news(limit_per_source=2):
    items = []
    for source, url in NEWS_FEEDS.items():
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.content)
            for item in root.findall(".//item")[:limit_per_source]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                low = title.lower()
                b_score = sum(1 for w in BULL_WORDS if w in low)
                r_score = sum(1 for w in BEAR_WORDS if w in low)
                if b_score > r_score:
                    impact = "bullish"
                    impact_label = "🟢 Bullish (तेजी)"
                elif r_score > b_score:
                    impact = "bearish"
                    impact_label = "🔴 Bearish (मंदी)"
                else:
                    impact = "neutral"
                    impact_label = "⚪ Neutral"
                if title:
                    items.append({"source": source, "title": title, "impact": impact, "impact_label": impact_label, "link": link})
        except Exception:
            continue
    return items

def detect_smc_signals(df: pd.DataFrame):
    if df is None or len(df) < 15:
        return {"ob": "—", "fvg": "नाही", "pin": "नाही", "structure": "Sideways", "target": "—", "sl": None, "entry": None, "signal": "WAIT"}

    latest = df.iloc[-1]
    prev2 = df.iloc[-3]
    c_close, c_open = float(latest["Close"]), float(latest["Open"])
    c_high, c_low = float(latest["High"]), float(latest["Low"])

    body = abs(c_close - c_open)
    upper_wick = c_high - max(c_close, c_open)
    lower_wick = min(c_close, c_open) - c_low
    pin_signal = "नाही"
    if upper_wick > body * 2.0 and upper_wick > 0:
        pin_signal = "⚠️ Bearish Pin Bar (EXIT/SELL)"
    elif lower_wick > body * 2.0 and lower_wick > 0:
        pin_signal = "🟢 Bullish Pin Bar (BUY)"

    fvg_signal = "नाही"
    if c_low > float(prev2["High"]):
        fvg_signal = f"🟢 Bull FVG ({float(prev2['High']):.2f}-{c_low:.2f})"
    elif c_high < float(prev2["Low"]):
        fvg_signal = f"🔴 Bear FVG ({c_high:.2f}-{float(prev2['Low']):.2f})"

    recent_high = float(df["High"].iloc[-12:-2].max())
    recent_low = float(df["Low"].iloc[-12:-2].min())
    if c_close > recent_high:
        structure = "🟢 Bullish BOS (ब्रेकआउट)"
    elif c_close < recent_low:
        structure = "🔴 Bearish BOS (ब्रेकडाउन)"
    else:
        structure = "⚪ Range / Consolidation"

    ob_zone, sniper_target, sl_price, entry_price = "—", "—", None, c_close
    signal = "WAIT"
    avg_range = float((df["High"] - df["Low"]).tail(12).mean())

    for i in range(len(df) - 2, 2, -1):
        c, c_prev = df.iloc[i], df.iloc[i - 1]
        c_range = float(c["High"]) - float(c["Low"])
        move = float(c["Close"]) - float(c["Open"])
        if abs(move) > avg_range * 1.1 and c_range > 0:
            ob_low, ob_high = float(c_prev["Low"]), float(c_prev["High"])
            ob_zone = f"{ob_low:.2f} - {ob_high:.2f}"
            step = c_range / 2.6
            if move >= 0:
                tgt = float(c["Close"]) + step
                sniper_target = f"▲ {tgt:.2f} (+{step:.2f})"
                sl_price, entry_price = round(ob_low, 2), round(ob_high, 2)
                signal = "GREEN BUY"
            else:
                tgt = float(c["Close"]) - step
                sniper_target = f"▼ {tgt:.2f} (-{step:.2f})"
                sl_price, entry_price = round(ob_high, 2), round(ob_low, 2)
                signal = "RED SELL"
            break

    return {"ob": ob_zone, "fvg": fvg_signal, "pin": pin_signal, "structure": structure, "target": sniper_target, "sl": sl_price, "entry": entry_price, "signal": signal}

def calc_qty(entry, sl):
    if not entry or not sl or entry == sl:
        return "—"
    risk_amt = (CAPITAL_INR * RISK_PCT) / 100.0
    qty = max(1, int(risk_amt / abs(entry - sl)))
    return f"{qty} qty (रिस्क ₹{risk_amt:.0f})"

def analyze_symbol(name: str, ticker: str, interval: str = "15m"):
    try:
        df = yf.Ticker(ticker).history(period="3d", interval=interval)
        if df is None or df.empty or len(df) < 5:
            return None
        last_close = float(df["Close"].iloc[-1])
        first_open = float(df["Open"].iloc[0])
        chg_pct = ((last_close - first_open) / first_open) * 100
        smc = detect_smc_signals(df)
        return {
            "name": name, "ticker": ticker,
            "price": round(last_close, 2), "chg": round(chg_pct, 2),
            "bias": "bullish" if chg_pct >= 0 else "bearish",
            "qty_info": calc_qty(smc["entry"], smc["sl"]),
            **smc,
        }
    except Exception:
        return None

def send_telegram(text: str):
    if not BOT_TOKEN or not CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=20)
        print("Telegram Status:", r.status_code)
    except Exception as e:
        print("Telegram Error:", e)

def main():
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    global_results = [r for name, sym in GLOBAL_SYMBOLS.items() if (r := analyze_symbol(name, sym, "15m"))]
    stock_results = [r for sym in INDIA_STOCKS if (r := analyze_symbol(sym.replace(".NS", ""), sym, "15m"))]
    news_items = fetch_live_news(limit_per_source=2)

    bulls = sorted([s for s in stock_results if s["bias"] == "bullish"], key=lambda x: x["chg"], reverse=True)
    bears = sorted([s for s in stock_results if s["bias"] == "bearish"], key=lambda x: x["chg"])

    total_s = max(1, len(bulls) + len(bears))
    bull_pct = round((len(bulls) / total_s) * 100)
    bear_pct = 100 - bull_pct
    direction = "🟢 LONG / BUYING" if bull_pct >= bear_pct else "🔴 SHORT / SELLING"

    nasdaq = next((x for x in global_results if x["ticker"] == "^IXIC"), None)
    dxy = next((x for x in global_results if x["ticker"] == "DX-Y.NYB"), None)
    us_chg = nasdaq["chg"] if nasdaq else 0.0
    dxy_chg = dxy["chg"] if dxy else 0.0
    est_nifty_gap = round((us_chg * 0.55) - (dxy_chg * 0.35), 2)
    gap_label = "Gap Up शक्यता" if est_nifty_gap > 0.15 else ("Gap Down शक्यता" if est_nifty_gap < -0.15 else "Flat ओपनिंग")

    dashboard_payload = {
        "updated_ist": now_ist,
        "sentiment": {"bull_pct": bull_pct, "bear_pct": bear_pct, "direction": direction},
        "us_india_bridge": {"us_nasdaq_chg": us_chg, "dxy_chg": dxy_chg, "est_nifty_gap_pct": est_nifty_gap, "label": gap_label},
        "global": global_results,
        "top_buy": bulls[:5],
        "top_sell": bears[:5],
        "live_news": news_items,
    }
    with open("live_data.json", "w", encoding="utf-8") as f:
        json.dump(dashboard_payload, f, ensure_ascii=False, indent=2)

    msg = (
        f"<b>🤖 ABHI TradeOS v5.0 अपडेट</b>\n"
        f"🕒 {now_ist}\n"
        f"📊 दिशा: <b>{direction}</b> (▲ {bull_pct}% | ▼ {bear_pct}%)\n"
        f"🌙 US➔IND: NIFTY <b>{est_nifty_gap:+.2f}% ({gap_label})</b>\n\n"
        f"🖥️ <b>फुल-स्क्रीन चार्ट व बातम्या पहा:</b>\n"
        f"https://abhipowar4329-wq.github.io/abhi-tradeos-agent/"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()
    
