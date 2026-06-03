#!/usr/bin/env python3
"""
XAU/USD Signal Bot - Alert Only (Safest for $15 accounts)
Fetches XAU data and sends BUY/SELL alerts via Telegram/Console.
NO actual trading execution. You click manually.

Usage:
    python3 xau_signal_bot.py
    python3 xau_signal_bot.py --telegram YOUR_BOT_TOKEN CHAT_ID
"""

import argparse
import time
import json
import urllib.request
from datetime import datetime

# ============ CONFIG ============
SYMBOL = "XAUUSD"
TIMEFRAME_M5 = "5m"
TIMEFRAME_M1 = "1m"
EMA_FAST = 9
EMA_SLOW = 21
RSI_PERIOD = 7
ATR_PERIOD = 7
SPREAD_MAX_PIPS = 30
ATR_MAX = 50
CHECK_INTERVAL = 60  # seconds

# Polygon.io free API (replace with your key) or use Yahoo Finance
# For demo, we'll use a simple Yahoo Finance scraper
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval={interval}&range=1d"


def fetch_yahoo_data(interval="1m"):
    """Fetch XAU data from Yahoo Finance (delayed, for demo/educational)."""
    try:
        url = YAHOO_URL.format(interval=interval)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        result = data["chart"]["result"][0]
        timestamps = result["timestamp"]
        closes = result["indicators"]["quote"][0]["close"]
        highs = result["indicators"]["quote"][0]["high"]
        lows = result["indicators"]["quote"][0]["low"]
        opens = result["indicators"]["quote"][0]["open"]

        # Remove None values
        candles = []
        for i in range(len(closes)):
            if closes[i] is not None:
                candles.append({
                    "time": timestamps[i],
                    "open": opens[i],
                    "high": highs[i],
                    "low": lows[i],
                    "close": closes[i]
                })
        return candles
    except Exception as e:
        print(f"[ERROR] Fetch failed: {e}")
        return None


def calculate_ema(data, period):
    """Calculate EMA for close prices."""
    closes = [c["close"] for c in data]
    if len(closes) < period:
        return None
    multiplier = 2 / (period + 1)
    ema = sum(closes[:period]) / period
    for price in closes[period:]:
        ema = (price - ema) * multiplier + ema
    return ema


def calculate_rsi(data, period=7):
    """Calculate RSI."""
    closes = [c["close"] for c in data]
    if len(closes) < period + 1:
        return None
    gains = []
    losses = []
    for i in range(1, period + 1):
        change = closes[-i] - closes[-(i + 1)]
        gains.append(max(change, 0))
        losses.append(abs(min(change, 0)))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def calculate_atr(data, period=7):
    """Calculate ATR."""
    if len(data) < period + 1:
        return None
    trs = []
    for i in range(1, period + 1):
        curr = data[-i]
        prev = data[-(i + 1)]
        tr1 = curr["high"] - curr["low"]
        tr2 = abs(curr["high"] - prev["close"])
        tr3 = abs(curr["low"] - prev["close"])
        trs.append(max(tr1, tr2, tr3))
    return sum(trs) / period


def check_signal(candles_m5, candles_m1, last_signal):
    """Check for BUY/SELL signal based on strategy."""
    if not candles_m5 or not candles_m1:
        return None, "No data"

    # M5 Analysis (Trend Filter)
    ema9_m5 = calculate_ema(candles_m5, EMA_FAST)
    ema21_m5 = calculate_ema(candles_m5, EMA_SLOW)
    if ema9_m5 is None or ema21_m5 is None:
        return None, "Insufficient M5 data"

    trend_bullish = ema9_m5 > ema21_m5
    trend_bearish = ema9_m5 < ema21_m5
    trend_choppy = abs(ema9_m5 - ema21_m5) < 0.5  # XAU pips approximation

    if trend_choppy:
        return None, "M5 choppy - NO TRADE"

    # M1 Analysis (Entry)
    if len(candles_m1) < 5:
        return None, "Insufficient M1 data"

    latest = candles_m1[-1]
    prev = candles_m1[-2]
    prev2 = candles_m1[-3]

    ema9_m1 = calculate_ema(candles_m1, EMA_FAST)
    rsi = calculate_rsi(candles_m1, RSI_PERIOD)
    atr = calculate_atr(candles_m1, ATR_PERIOD)

    if ema9_m1 is None or rsi is None or atr is None:
        return None, "Indicator calculation failed"

    # ATR Check
    atr_pips = atr * 100  # Convert to pips for XAU ($0.01 = 1 pip)
    if atr_pips > ATR_MAX:
        return None, f"ATR too high ({atr_pips:.1f} > {ATR_MAX})"

    # Candle analysis
    bullish_reversal = (
        latest["close"] > latest["open"] and  # Green candle
        prev["close"] < ema9_m1 and           # Previous below EMA9
        latest["close"] > ema9_m1 and         # Current above EMA9
        trend_bullish                         # M5 trend up
    )

    bearish_reversal = (
        latest["close"] < latest["open"] and  # Red candle
        prev["close"] > ema9_m1 and           # Previous above EMA9
        latest["close"] < ema9_m1 and         # Current below EMA9
        trend_bearish                         # M5 trend down
    )

    signal = None
    details = []

    if bullish_reversal:
        if 40 <= rsi <= 65:
            signal = "BUY"
            details = [
                f"Price: ${latest['close']:.2f}",
                f"RSI(7): {rsi:.1f}",
                f"ATR: {atr_pips:.1f} pips",
                f"Trend: BULLISH (M5)",
                f"Entry: ~${latest['close'] + 0.02:.2f}",
                f"SL: ${latest['close'] - 0.15:.2f} (-15 pips)",
                f"TP1: ${latest['close'] + 0.15:.2f} (+15 pips)",
                f"TP2: ${latest['close'] + 0.30:.2f} (+30 pips)",
            ]
        else:
            return None, f"Bullish candle but RSI {rsi:.1f} out of zone (40-65)"

    elif bearish_reversal:
        if 35 <= rsi <= 60:
            signal = "SELL"
            details = [
                f"Price: ${latest['close']:.2f}",
                f"RSI(7): {rsi:.1f}",
                f"ATR: {atr_pips:.1f} pips",
                f"Trend: BEARISH (M5)",
                f"Entry: ~${latest['close'] - 0.02:.2f}",
                f"SL: ${latest['close'] + 0.15:.2f} (+15 pips)",
                f"TP1: ${latest['close'] - 0.15:.2f} (-15 pips)",
                f"TP2: ${latest['close'] - 0.30:.2f} (-30 pips)",
            ]
        else:
            return None, f"Bearish candle but RSI {rsi:.1f} out of zone (35-60)"

    if signal and signal == last_signal:
        return None, f"Signal {signal} already sent, waiting for new setup"

    return signal, "\n".join(details) if details else "No valid setup"


def send_alert(signal, details, telegram_token=None, chat_id=None):
    """Send alert to console and optionally Telegram."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    msg = f"\n{'='*40}\n🚨 XAU SIGNAL @ {timestamp}\n{'='*40}\n"
    msg += f"Signal: {signal}\n{details}\n{'='*40}\n"
    print(msg)

    if telegram_token and chat_id:
        try:
            url = f"https://api.telegram.org/bot{telegram_token}/sendMessage"
            payload = json.dumps({"chat_id": chat_id, "text": msg}).encode()
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=5)
            print("📤 Telegram alert sent!\n")
        except Exception as e:
            print(f"[WARN] Telegram failed: {e}\n")


def main():
    parser = argparse.ArgumentParser(description="XAU Signal Bot - Alert Only")
    parser.add_argument("--telegram-token", help="Telegram Bot Token")
    parser.add_argument("--chat-id", help="Telegram Chat ID")
    parser.add_argument("--interval", type=int, default=60, help="Check interval in seconds (default: 60)")
    args = parser.parse_args()

    print("💾 XAU/USD Signal Bot Starting...")
    print("⚠️  This is SIGNAL ONLY. No trades executed.")
    print(f"🕐 Checking every {args.interval}s\n")

    last_signal = None
    no_trade_count = 0

    while True:
        now = datetime.now().strftime("%H:%M:%S")
        candles_m5 = fetch_yahoo_data("5m")
        candles_m1 = fetch_yahoo_data("1m")

        signal, reason = check_signal(candles_m5, candles_m1, last_signal)

        if signal:
            send_alert(signal, reason, args.telegram_token, args.chat_id)
            last_signal = signal
            no_trade_count = 0
        else:
            no_trade_count += 1
            if no_trade_count % 10 == 0:  # Print status every 10 checks
                print(f"[{now}] No signal: {reason}")

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
