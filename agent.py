import os
import requests
import yfinance as yf
import pandas as pd

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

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
    "TATAMOTORS.NS", "TATASTEEL.NS", "ITC.NS", "SUNPHARMA.NS", "MARUTI.NS",
    "BAJFINANCE.NS", "ADANIENT.NS", "NTPC.NS", "POWERGRID.NS", "M&M.NS",
]

def analyze_smart_money(df: pd.DataFrame):
    """Order Block (OB), Pin Bar Exit आणि Range ÷ 2.6 Sniper Target शोधतो."""
    if df is None or len(df) < 10:
        return "—", "—", "—"

    latest = df.iloc[-1]
    body = abs(float(latest["Close"]) - float(latest["Open"]))
    upper_wick = float(latest["High"]) - max(float(latest["Close"]), float(latest["Open"]))
    lower_wick = min(float(latest["Close"]), float(latest["Open"])) - float(latest["Low"])

    # Pin Bar / Rejection Exit Signal
    pin_signal = "नाही"
    if upper_wick > body * 2.0 and upper_wick > 0:
        pin_signal = "⚠️ Bearish Pin Bar (Exit/Sell)"
    elif lower_wick > body * 2.0 and lower_wick > 0:
        pin_signal = "🟢 Bullish Pin Bar (Support/Buy)"

    # Order Block + Range / 2.6 Formula
    ob_zone = "—"
    sniper_target = "—"
    avg_range = float((df["High"] - df["Low"]).tail(12).mean())

    for i in range(len(df) - 2, 2, -1):
        c = df.iloc[i]
        c_prev = df.iloc[i - 1]
        c_range = float(c["High"]) - float(c["Low"])
        move = float(c["Close"]) - float(c["Open"])
        if abs(move) > avg_range * 1.1 and c_range > 0:
            ob_zone = f"{float(c_prev['Low']):.2f} - {float(c_prev['High']):.2f}"
            step = c_range / 2.6
            if move >= 0:
                tgt = float(c["Close"]) + step
                sniper_target = f"▲ {tgt:.2f} (+{step:.2f})"
            else:
                tgt = float(c["Close"]) - step
                sniper_target = f"▼ {tgt:.2f} (-{step:.2f})"
            break

    return ob_zone, pin_signal, sniper_target

def analyze_symbol(name: str, ticker: str, interval: str = "15m"):
    try:
        df = yf.Ticker(ticker).history(period="2d", interval=interval)
        if df.empty or len(df) < 5:
            return None
        last_close = float(df["Close"].iloc[-1])
        first_open = float(df["Open"].iloc[0])
        chg_pct = ((last_close - first_open) / first_open) * 100
        ob_zone, pin_signal, sniper_target = analyze_smart_money(df)
        return {
            "name": name,
            "price": last_close,
            "chg": chg_pct,
            "ob": ob_zone,
            "pin": pin_signal,
            "target": sniper_target,
            "bias": "bullish" if chg_pct >= 0 else "bearish",
        }
    except Exception:
        return None

def send_telegram(text: str):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram Secrets नाहीत:\n", text)
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML"}, timeout=15)

def main():
    global_results = [r for name, sym in GLOBAL_SYMBOLS.items() if (r := analyze_symbol(name, sym, "15m"))]
    stock_results = [r for sym in INDIA_STOCKS if (r := analyze_symbol(sym.replace(".NS", ""), sym, "15m"))]

    bulls = sorted([s for s in stock_results if s["bias"] == "bullish"], key=lambda x: x["chg"], reverse=True)
    bears = sorted([s for s in stock_results if s["bias"] == "bearish"], key=lambda x: x["chg"])

    total_s = max(1, len(bulls) + len(bears))
    bull_pct = round((len(bulls) / total_s) * 100)
    bear_pct = 100 - bull_pct
    direction = "🟢 LONG / BUYING लिक्विडिटी" if bull_pct >= bear_pct else "🔴 SHORT / SELLING लिक्विडिटी"

    lines = [
        "<b>🤖 ABHI TradeOS v3 — LIVE SMART MONEY AGENT</b>",
        f"दिशा: <b>{direction}</b> (▲ {bull_pct}% | ▼ {bear_pct}%)",
        "",
        "<b>🌍 ग्लोबल + गोल्ड + फॉरेक्स (OB + Range÷2.6):</b>",
    ]
    for g in global_results:
        icon = "🟢" if g["bias"] == "bullish" else "🔴"
        lines.append(
            f"{icon} <b>{g['name']}</b>: {g['price']:.2f} ({g['chg']:+.2f}%)\n"
            f"   OB: {g['ob']} | Tgt: {g['target']} | {g['pin']}"
        )

    lines.append("\n<b>🔥 टॉप 3 BUYING स्टॉक्स (Smart Money Long):</b>")
    for s in bulls[:3]:
        lines.append(f"▲ <b>{s['name']}</b>: ₹{s['price']:.1f} ({s['chg']:+.2f}%) | OB: {s['ob']} | Tgt: {s['target']}")

    lines.append("\n<b>❄️ टॉप 3 SELLING स्टॉक्स (Smart Money Short):</b>")
    for s in bears[:3]:
        lines.append(f"▼ <b>{s['name']}</b>: ₹{s['price']:.1f} ({s['chg']:+.2f}%) | OB: {s['ob']} | Tgt: {s['target']}")

    lines.append("\n<i>नियम: OB वर एंट्री प्लान करा, Range÷2.6 वर टार्गेट ठेवा आणि Pin Bar वर एक्झिट घ्या.</i>")
    send_telegram("\n".join(lines))

if __name__ == "__main__":
    main()
