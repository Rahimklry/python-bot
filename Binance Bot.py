# BinanceBot.py
import time
import requests
import pandas as pd
import feedparser
from textblob import TextBlob
from datetime import datetime
from binance.client import Client
from binance.enums import *
import matplotlib.pyplot as plt
import io

# ----------------------------
# Binance API
# ----------------------------
BINANCE_API_KEY = "E6J5MW9xJjAv3NrMPuANegZTDf01eyqotnLklJhrti0BPBbwLTMRgF3EC0y8J57n"  # Your Binance API key
BINANCE_API_SECRET = "XPl0byV6EjIHeid6PZ5sCd86wzW5iZZLl1MTIvWeQn3yhpZPxPAHrpTIv4Zn5RUl"  # Your Binance secret
client = Client(BINANCE_API_KEY, BINANCE_API_SECRET)

# ----------------------------
# Coins on Binance
# ----------------------------
FAVORITE_COINS = [
    "BTC","DOT","ATOM","XRP","LTC","NEO","NEAR","BNB","AVAX",
    "UNI","FIL","SOL","LINK","SUI","DASH"
]
SYMBOLS = [coin.upper() + "USDT" for coin in FAVORITE_COINS]
TRADE_QUANTITY = {symbol: 0.01 for symbol in SYMBOLS}
EMA_PERIOD = 20
RSI_PERIOD = 14
STOP_LOSS_PERCENT = 0.5
TAKE_PROFIT_PERCENT = 0.5

# ----------------------------
# Positions, Alerts, Criteria
# ----------------------------
positions = {}
price_alerts = {}
criteria = {}

# ----------------------------
# Telegram
# ----------------------------
TELEGRAM_BOT_TOKEN = "8696234791:AAF_Iadx9h3Ai1dc9o94xQG7F_Mqz-8-wZk"
TELEGRAM_CHAT_ID = "6298675667"  # detected automatically

# ----------------------------
# Detect chat ID
# ----------------------------
def detect_chat_id():
    global TELEGRAM_CHAT_ID
    if TELEGRAM_CHAT_ID:
        return TELEGRAM_CHAT_ID
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    r = requests.get(url).json()
    results = r.get("result", [])
    if not results:
        print("⚠️ No messages found. Send a message to your bot in Telegram first.")
        return None
    for update in results:
        if "message" in update:
            chat = update["message"]["chat"]
            TELEGRAM_CHAT_ID = chat["id"]
            print(f"✅ Detected Telegram chat ID: {TELEGRAM_CHAT_ID}")
            return TELEGRAM_CHAT_ID

# ----------------------------
# Send message/photo
# ----------------------------
def send_telegram_message(msg):
    chat_id = detect_chat_id()
    if not chat_id:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": chat_id, "text": msg})

def send_telegram_photo(buf, caption=""):
    chat_id = detect_chat_id()
    if not chat_id:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
    requests.post(url, files={"photo": buf}, data={"chat_id": chat_id, "caption": caption})

def get_telegram_updates(offset=None):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    if offset:
        url += f"?offset={offset}"
    r = requests.get(url)
    return r.json().get("result", [])

# ----------------------------
# Fetch news + sentiment
# ----------------------------
def fetch_global_news():
    news = []
    feed_cd = feedparser.parse("https://www.coindesk.com/arc/outboundfeeds/rss/")
    news += [entry.title for entry in feed_cd.entries[:10]]
    feed_ct = feedparser.parse("https://cointelegraph.com/rss")
    news += [entry.title for entry in feed_ct.entries[:10]]
    return news

def analyze_sentiment(news_items):
    total = 0
    for n in news_items:
        total += TextBlob(n).sentiment.polarity
    return total / len(news_items) if news_items else 0

# ----------------------------
# Fetch Binance data
# ----------------------------
def fetch_klines(symbol, interval="1d", limit=100):
    try:
        klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
    except:
        return None
    df = pd.DataFrame(klines, columns=[
        "OpenTime","Open","High","Low","Close","Volume",
        "CloseTime","QuoteAssetVolume","Trades","TBBase","TBQuote","Ignore"
    ])
    df["Close"] = df["Close"].astype(float)
    df["EMA20"] = df["Close"].ewm(span=EMA_PERIOD).mean()
    delta = df["Close"].diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    avg_gain = up.rolling(RSI_PERIOD).mean()
    avg_loss = down.rolling(RSI_PERIOD).mean()
    rs = avg_gain / avg_loss
    df["RSI"] = 100 - (100/(1+rs))
    return df

def get_price(symbol):
    try:
        ticker = client.get_symbol_ticker(symbol=symbol)
        return float(ticker["price"])
    except:
        return None

# ----------------------------
# Generate chart
# ----------------------------
def generate_coin_chart(symbol):
    df = fetch_klines(symbol)
    if df is None:
        return None
    plt.figure(figsize=(6,3))
    plt.plot(df["Close"].tail(30), label="Close Price")
    plt.plot(df["EMA20"].tail(30), label="EMA20")
    plt.title(f"{symbol} Price Chart")
    plt.legend()
    buf = io.BytesIO()
    plt.savefig(buf, format="png")
    buf.seek(0)
    plt.close()
    return buf

# ----------------------------
# Place order
# ----------------------------
def place_order(symbol, side, quantity):
    try:
        order = client.create_order(symbol=symbol, side=side, type=ORDER_TYPE_MARKET, quantity=quantity)
        price = float(order['fills'][0]['price'])
        send_telegram_message(f"✅ Order executed: {side} {symbol} {quantity} at {price}")
        return price
    except Exception as e:
        send_telegram_message(f"❌ Error placing order: {e}")
        return None

# ----------------------------
# Daily analysis
# ----------------------------
def daily_analysis():
    news_items = fetch_global_news()
    sentiment = analyze_sentiment(news_items)
    for symbol in SYMBOLS:
        df = fetch_klines(symbol)
        if df is None:
            continue
        latest = df.iloc[-1]
        price = latest["Close"]
        ema = latest["EMA20"]
        rsi = latest["RSI"]
        trend_bullish = price > ema and rsi < 60
        trend_bearish = price < ema and rsi > 40
        recommendation = "HOLD"
        if sentiment > 0.1 and trend_bullish:
            recommendation = "BUY"
        elif sentiment < -0.1 and trend_bearish:
            recommendation = "SELL"
        send_telegram_message(
            f"📊 Daily Recommendation for {symbol}:\n"
            f"Price={price:.2f}, EMA20={ema:.2f}, RSI={rsi:.2f}, Sentiment={sentiment:.2f}, Recommendation={recommendation}\n"
            "Use /buy SYMBOL or /sell SYMBOL to execute trade"
        )

# ----------------------------
# Send coin dashboard with chart
# ----------------------------
def send_coin_dashboard(symbol):
    df = fetch_klines(symbol)
    if df is None:
        send_telegram_message(f"⚠️ {symbol} not available on Binance")
        return
    latest = df.iloc[-1]
    price = latest["Close"]
    ema = latest["EMA20"]
    rsi = latest["RSI"]
    coin_criteria = criteria.get(symbol, {})
    msg = f"📊 {symbol} Dashboard\nPrice={price:.2f}\nEMA20={ema:.2f}\nRSI={rsi:.2f}\n"
    msg += f"Buy={coin_criteria.get('buy','N/A')}\nSell={coin_criteria.get('sell','N/A')}\n"
    msg += f"Stop-loss={coin_criteria.get('stoploss','N/A')}\nTake-profit={coin_criteria.get('takeprofit','N/A')}"
    buf = generate_coin_chart(symbol)
    if buf:
        send_telegram_photo(buf, caption=msg)
    else:
        send_telegram_message(msg)

        # ----------------------------
        # Stop-loss / Take-profit Live
        # ----------------------------
        def check_positions_sl_tp():
            for symbol, pos in list(positions.items()):
                current_price = get_price(symbol)
                if current_price is None:
                    continue
                buy_price = pos["buy_price"]
                # Stop-loss
                if current_price <= buy_price * (1 - STOP_LOSS_PERCENT / 100):
                    place_order(symbol, SIDE_SELL, TRADE_QUANTITY[symbol])
                    send_telegram_message(f"⚠️ Stop-loss triggered for {symbol} at {current_price}")
                    positions.pop(symbol)
                # Take-profit
                elif current_price >= buy_price * (1 + TAKE_PROFIT_PERCENT / 100):
                    place_order(symbol, SIDE_SELL, TRADE_QUANTITY[symbol])
                    send_telegram_message(f"🎯 Take-profit triggered for {symbol} at {current_price}")
                    positions.pop(symbol)

        # ----------------------------
        # Price Alerts Live
        # ----------------------------
        def check_price_alerts():
            for symbol, alerts in list(price_alerts.items()):
                price = get_price(symbol)
                if price is None:
                    continue
                if "high" in alerts and price >= alerts["high"]:
                    send_telegram_message(f"🔔 {symbol} price reached HIGH alert: {price}")
                    alerts.pop("high")
                if "low" in alerts and price <= alerts["low"]:
                    send_telegram_message(f"🔔 {symbol} price reached LOW alert: {price}")
                    alerts.pop("low")
                if not alerts:
                    price_alerts.pop(symbol)

        # ----------------------------
        # Dashboard (without chart)
        # ----------------------------
        def send_dashboard():
            news_items = fetch_global_news()
            sentiment = analyze_sentiment(news_items)
            dashboard_msg = f"📊 Crypto Dashboard (Sentiment {sentiment:.2f})\n\n"
            for symbol in SYMBOLS:
                df = fetch_klines(symbol)
                if df is None:
                    continue
                latest = df.iloc[-1]
                price = latest["Close"]
                ema = latest["EMA20"]
                rsi = latest["RSI"]
                pos_status = positions.get(symbol, {}).get("side", "NONE")
                dashboard_msg += f"{symbol}: Price={price:.2f}, EMA20={ema:.2f}, RSI={rsi:.2f}, Position={pos_status}\n"
            send_telegram_message(dashboard_msg)

        # ----------------------------
        # Monitor Telegram Commands
        # ----------------------------
        def monitor_telegram_commands(offset=None):
            updates = get_telegram_updates(offset)
            new_offset = offset
            for u in updates:
                new_offset = u["update_id"] + 1
                message = u.get("message")
                if not message:
                    continue
                text = message.get("text", "").lower()
                for symbol in SYMBOLS:
                    if text.startswith("/start"):
                        send_telegram_message(
                            "🤖 Bot running! Commands:\n"
                            "/dashboard\n"
                            "/coin SYMBOL\n"
                            "/buy SYMBOL\n"
                            "/sell SYMBOL\n"
                            "/alert_high SYMBOL PRICE\n"
                            "/alert_low SYMBOL PRICE\n"
                            "/set_buy SYMBOL PRICE\n"
                            "/set_sell SYMBOL PRICE\n"
                            "/set_stoploss SYMBOL PRICE\n"
                            "/set_takeprofit SYMBOL PRICE\n"
                            "/update"
                        )
                    elif text.startswith("/dashboard"):
                        send_dashboard()
                    elif text.startswith("/coin "):
                        coin = text.split()[1].upper()
                        send_coin_dashboard(coin)
                    elif text.startswith(f"/buy {symbol.lower()}"):
                        buy_price = place_order(symbol, SIDE_BUY, TRADE_QUANTITY[symbol])
                        if buy_price:
                            positions[symbol] = {"buy_price": buy_price, "side": "BUY"}
                    elif text.startswith(f"/sell {symbol.lower()}"):
                        if symbol in positions:
                            place_order(symbol, SIDE_SELL, TRADE_QUANTITY[symbol])
                            positions.pop(symbol)
                    # Alerts
                    elif text.startswith(f"/alert_high {symbol.lower()}"):
                        try:
                            price = float(text.split()[2])
                            price_alerts.setdefault(symbol, {})["high"] = price
                            send_telegram_message(f"✅ High price alert set for {symbol} at {price}")
                        except:
                            send_telegram_message("⚠️ Format: /alert_high SYMBOL PRICE")
                    elif text.startswith(f"/alert_low {symbol.lower()}"):
                        try:
                            price = float(text.split()[2])
                            price_alerts.setdefault(symbol, {})["low"] = price
                            send_telegram_message(f"✅ Low price alert set for {symbol} at {price}")
                        except:
                            send_telegram_message("⚠️ Format: /alert_low SYMBOL PRICE")
                    # Criteria
                    elif text.startswith(f"/set_buy {symbol.lower()}"):
                        try:
                            value = float(text.split()[2])
                            criteria.setdefault(symbol, {})["buy"] = value
                            send_telegram_message(f"✅ Buy criteria set for {symbol}: {value}")
                        except:
                            send_telegram_message("⚠️ Format: /set_buy SYMBOL PRICE")
                    elif text.startswith(f"/set_sell {symbol.lower()}"):
                        try:
                            value = float(text.split()[2])
                            criteria.setdefault(symbol, {})["sell"] = value
                            send_telegram_message(f"✅ Sell criteria set for {symbol}: {value}")
                        except:
                            send_telegram_message("⚠️ Format: /set_sell SYMBOL PRICE")
                    elif text.startswith(f"/set_stoploss {symbol.lower()}"):
                        try:
                            value = float(text.split()[2])
                            criteria.setdefault(symbol, {})["stoploss"] = value
                            send_telegram_message(f"✅ Stop-loss set for {symbol}: {value}")
                        except:
                            send_telegram_message("⚠️ Format: /set_stoploss SYMBOL PRICE")
                    elif text.startswith(f"/set_takeprofit {symbol.lower()}"):
                        try:
                            value = float(text.split()[2])
                            criteria.setdefault(symbol, {})["takeprofit"] = value
                            send_telegram_message(f"✅ Take-profit set for {symbol}: {value}")
                        except:
                            send_telegram_message("⚠️ Format: /set_takeprofit SYMBOL PRICE")
                    elif text.startswith("/update"):
                        check_price_alerts()
                        check_positions_sl_tp()
                        send_telegram_message("🔄 Live alerts and positions updated.")
                    elif text.startswith("/"):
                        send_telegram_message("⚠️ Unknown command.")
            return new_offset

        # ----------------------------
        # Run Bot Loop
        # ----------------------------
        def run_bot():
            send_telegram_message("🤖 Telegram Crypto Bot Started (Daily News at 9PM, Live Alerts)")
            last_offset = None
            while True:
                now = datetime.now()
                # Daily analysis at 9 PM
                if now.hour == 21 and now.minute == 0:
                    daily_analysis()
                    time.sleep(60)
                last_offset = monitor_telegram_commands(last_offset)
                check_price_alerts()
                check_positions_sl_tp()
                time.sleep(10)

        # ----------------------------
        # Start
        # ----------------------------
        if __name__ == "__main__":
            run_bot()