#!/usr/bin/env python3
"""
XAU/USD MT5 Auto-Trader via MetaTrader5 Python
REQUIRES: MT5 Desktop running on same machine

⚠️  EXTREME WARNING:
- This executes REAL trades on your broker account.
- $15 account can blow in seconds if logic/strategy is wrong.
- Always test in DEMO first for at least 2 weeks.
- Paper mode (dry_run=True) is ENABLED by default.

Installation:
    pip install MetaTrader5

Usage:
    # Paper mode (default - only logs, no trades)
    python3 xau_mt5_trader.py

    # Live mode (DANGEROUS - actually trades!)
    python3 xau_mt5_trader.py --live --symbol XAUUSD --lot 0.01
"""

import argparse
import time
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        RotatingFileHandler("xau_trader.log", maxBytes=1_000_000, backupCount=3),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("XAUTRADER")


class XAUTrader:
    def __init__(self, symbol="XAUUSD", lot=0.01, dry_run=True,
                 sl_pips=15, tp1_pips=15, tp2_pips=30,
                 magic=123456):
        self.symbol = symbol
        self.lot = lot
        self.dry_run = dry_run  # PAPER MODE - True means NO REAL TRADES
        self.sl_pips = sl_pips
        self.tp1_pips = tp1_pips
        self.tp2_pips = tp2_pips
        self.magic = magic
        self.last_signal = None
        self.trades_today = 0
        self.daily_loss = 0.0
        self.max_trades_per_day = 10
        self.max_daily_loss = 0.75  # $0.75 for $15 account (5%)

        self.mt5 = None
        self.connected = False

    def connect(self):
        """Connect to MT5 terminal."""
        try:
            import MetaTrader5 as mt5
            self.mt5 = mt5
            if not self.mt5.initialize():
                logger.error("MT5 initialize failed")
                return False
            account_info = self.mt5.account_info()
            if account_info is None:
                logger.error("Failed to get account info")
                return False

            logger.info(f"Connected to MT5")
            logger.info(f"Account: {account_info.login} | Balance: ${account_info.balance:.2f} | Equity: ${account_info.equity:.2f}")
            logger.info(f"Server: {account_info.server}")
            logger.info(f"MODE: {'PAPER (dry-run)' if self.dry_run else '*** LIVE TRADING ***'}")
            self.connected = True
            return True
        except ImportError:
            logger.error("MetaTrader5 package not installed. Run: pip install MetaTrader5")
            return False
        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False

    def get_data(self, timeframe, count=100):
        """Get historical data from MT5."""
        if not self.connected:
            return None
        tf_map = {
            "M1": self.mt5.TIMEFRAME_M1,
            "M5": self.mt5.TIMEFRAME_M5,
            "M15": self.mt5.TIMEFRAME_M15,
        }
        tf = tf_map.get(timeframe, self.mt5.TIMEFRAME_M1)
        rates = self.mt5.copy_rates_from_pos(self.symbol, tf, 0, count)
        if rates is None or len(rates) == 0:
            return None
        return list(rates)

    def calculate_ema(self, data, period):
        """Calculate EMA from close prices."""
        closes = [d["close"] for d in data]
        if len(closes) < period:
            return None
        multiplier = 2 / (period + 1)
        ema = sum(closes[:period]) / period
        for price in closes[period:]:
            ema = (price - ema) * multiplier + ema
        return ema

    def calculate_rsi(self, data, period=7):
        """Calculate RSI."""
        closes = [d["close"] for d in data]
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

    def calculate_atr(self, data, period=7):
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

    def get_spread(self):
        """Get current spread in pips."""
        if not self.connected:
            return 999
        tick = self.mt5.symbol_info_tick(self.symbol)
        if tick is None:
            return 999
        # For XAU, 1 pip = 0.01, so spread in pips = (ask-bid)/0.01
        spread = (tick.ask - tick.bid) / 0.01
        return spread

    def get_open_positions(self):
        """Get number of open positions."""
        if not self.connected:
            return 0
        positions = self.mt5.positions_get(symbol=self.symbol)
        return len(positions) if positions else 0

    def check_signal(self):
        """Check for trading signal."""
        # Check limits
        if self.trades_today >= self.max_trades_per_day:
            return None, "Max daily trades reached"
        if self.daily_loss >= self.max_daily_loss:
            return None, "Max daily loss reached - STOP TRADING"
        if self.get_open_positions() > 0:
            return None, "Position already open"

        spread = self.get_spread()
        if spread > 30:
            return None, f"Spread too high: {spread:.1f} pips"

        # Get data
        m5_data = self.get_data("M5", 50)
        m1_data = self.get_data("M1", 50)
        if m5_data is None or m1_data is None:
            return None, "Failed to fetch data"

        # M5 Trend
        ema9_m5 = self.calculate_ema(m5_data, 9)
        ema21_m5 = self.calculate_ema(m5_data, 21)
        if ema9_m5 is None or ema21_m5 is None:
            return None, "M5 EMA calculation failed"

        trend_bullish = ema9_m5 > ema21_m5
        trend_bearish = ema9_m5 < ema21_m5
        trend_diff = abs(ema9_m5 - ema21_m5)

        if trend_diff < 0.3:
            return None, "M5 choppy - no clear trend"

        # M1 Entry
        ema9_m1 = self.calculate_ema(m1_data, 9)
        rsi = self.calculate_rsi(m1_data, 7)
        atr = self.calculate_atr(m1_data, 7)

        if ema9_m1 is None or rsi is None or atr is None:
            return None, "M1 indicator failed"

        atr_pips = atr * 100
        if atr_pips > 50:
            return None, f"ATR too high: {atr_pips:.1f}"

        latest = m1_data[-1]
        prev = m1_data[-2]

        tick = self.mt5.symbol_info_tick(self.symbol)
        if tick is None:
            return None, "No tick data"

        signal = None
        entry_price = None

        # BUY Signal
        if trend_bullish:
            if (latest["close"] > latest["open"] and
                prev["close"] < ema9_m1 and
                latest["close"] > ema9_m1 and
                40 <= rsi <= 65):
                signal = "BUY"
                entry_price = tick.ask + 0.02  # 2 pips above

        # SELL Signal
        elif trend_bearish:
            if (latest["close"] < latest["open"] and
                prev["close"] > ema9_m1 and
                latest["close"] < ema9_m1 and
                35 <= rsi <= 60):
                signal = "SELL"
                entry_price = tick.bid - 0.02  # 2 pips below

        if signal == self.last_signal:
            return None, f"Same signal {signal} already processed"

        if signal:
            return signal, f"Entry: {entry_price:.2f}, RSI: {rsi:.1f}, ATR: {atr_pips:.1f}"

        return None, "No valid setup"

    def send_order(self, signal, entry_price, comment=""):
        """Send order to MT5."""
        if self.dry_run:
            logger.info(f"[PAPER] Would {signal} @ {entry_price:.2f} | Lot: {self.lot}")
            self.trades_today += 1
            self.last_signal = signal
            return True

        # LIVE TRADING - DANGEROUS
        logger.warning("*** EXECUTING LIVE TRADE ***")

        point = self.mt5.symbol_info(self.symbol).point
        # For XAUUSD, point is usually 0.01, but let's be safe
        sl_distance = self.sl_pips * 0.01
        tp_distance = self.tp1_pips * 0.01

        if signal == "BUY":
            sl = entry_price - sl_distance
            tp = entry_price + tp_distance
            order_type = self.mt5.ORDER_TYPE_BUY
            price = self.mt5.symbol_info_tick(self.symbol).ask
        else:
            sl = entry_price + sl_distance
            tp = entry_price - tp_distance
            order_type = self.mt5.ORDER_TYPE_SELL
            price = self.mt5.symbol_info_tick(self.symbol).bid

        request = {
            "action": self.mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": self.lot,
            "type": order_type,
            "price": price,
            "sl": sl,
            "tp": tp,
            "magic": self.magic,
            "comment": comment or "XAU_BOT",
            "type_time": self.mt5.ORDER_TIME_GTC,
            "type_filling": self.mt5.ORDER_FILLING_IOC,
        }

        result = self.mt5.order_send(request)
        if result.retcode != self.mt5.TRADE_RETCODE_DONE:
            logger.error(f"Order failed: {result.retcode} - {result.comment}")
            return False

        logger.info(f"Order executed: {signal} {self.lot} lot @ {price:.2f} | SL: {sl:.2f} | TP: {tp:.2f}")
        self.trades_today += 1
        self.last_signal = signal
        return True

    def run(self):
        """Main loop."""
        if not self.connect():
            return

        logger.info("💾 Bot started. Press Ctrl+C to stop.")

        try:
            while True:
                now = datetime.now()
                # Reset daily counters at midnight
                if now.hour == 0 and now.minute == 0:
                    self.trades_today = 0
                    self.daily_loss = 0.0
                    logger.info("Daily counters reset")

                signal, reason = self.check_signal()

                if signal:
                    logger.info(f"🚨 SIGNAL: {signal} | {reason}")
                    tick = self.mt5.symbol_info_tick(self.symbol)
                    entry = tick.ask if signal == "BUY" else tick.bid
                    self.send_order(signal, entry)
                else:
                    logger.debug(f"No signal: {reason}")

                time.sleep(30)  # Check every 30 seconds

        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
        finally:
            if self.mt5:
                self.mt5.shutdown()


def main():
    parser = argparse.ArgumentParser(description="XAU/USD MT5 Auto-Trader")
    parser.add_argument("--live", action="store_true", help="ENABLE LIVE TRADING (DANGEROUS)")
    parser.add_argument("--symbol", default="XAUUSD", help="Symbol to trade")
    parser.add_argument("--lot", type=float, default=0.01, help="Lot size")
    parser.add_argument("--sl", type=int, default=15, help="Stop loss in pips")
    parser.add_argument("--tp", type=int, default=15, help="Take profit in pips")
    args = parser.parse_args()

    if args.live:
        print("\n" + "!" * 50)
        print("!!! LIVE TRADING MODE ENABLED !!!")
        print("!!! REAL MONEY WILL BE RISKED !!!")
        print("!" * 50 + "\n")
        confirm = input("Type 'YES' to confirm live trading: ")
        if confirm.strip() != "YES":
            print("Live trading cancelled. Running in paper mode.")
            args.live = False

    trader = XAUTrader(
        symbol=args.symbol,
        lot=args.lot,
        dry_run=not args.live,
        sl_pips=args.sl,
        tp1_pips=args.tp
    )
    trader.run()


if __name__ == "__main__":
    main()
