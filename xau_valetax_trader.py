#!/usr/bin/env python3
"""
XAU/USD Auto-Trader for Valetax MT5 (Windows)
Connects to running MT5 terminal and executes trades automatically.

SETUP:
    1. Install Python 3.10+ on Windows (python.org)
    2. Open CMD/PowerShell: pip install MetaTrader5 pandas numpy
    3. Ensure Valetax MT5 is RUNNING and logged in to demo
    4. Edit valetax_config.json
    5. Run: python xau_valetax_trader.py

WARNING:
    - 1:200 leverage with $15 + 0.01 lot = 89% margin usage = VERY DANGEROUS
    - Keep DryRun=true until proven profitable for 1 week
    - ECN broker has commission per trade (check config)
"""

import json
import logging
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

# Check platform
if sys.platform != "win32":
    print("[!] This script must run on Windows with MT5 installed.")
    print("[!] Current platform:", sys.platform)
    sys.exit(1)

try:
    import MetaTrader5 as mt5
except ImportError:
    print("[!] MetaTrader5 package not installed.")
    print("[!] Run: pip install MetaTrader5")
    sys.exit(1)

# Import tracker
try:
    from trade_tracker import TradeTracker
except ImportError:
    TradeTracker = None


# ============ CONFIG LOADER ============
CONFIG_PATH = Path(__file__).parent / "valetax_config.json"


def load_config():
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


# ============ TELEGRAM NOTIFIER ============
class TelegramNotifier:
    def __init__(self, token, chat_id, enabled=True):
        self.token = token
        self.chat_id = chat_id
        self.enabled = enabled
        self.base_url = f"https://api.telegram.org/bot{token}"

    def send(self, message):
        if not self.enabled:
            return
        try:
            url = f"{self.base_url}/sendMessage"
            payload = json.dumps({"chat_id": self.chat_id, "text": message}).encode()
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=5)
        except Exception as e:
            logging.getLogger("XAUTRADER").warning(f"Telegram failed: {e}")


# ============ MAIN TRADER CLASS ============
class XAUAutoTrader:
    def __init__(self, config):
        self.cfg = config
        self.symbol = config["broker"]["symbol"]
        self.dry_run = config["mode"]["dry_run"]
        self.leverage = config["broker"]["leverage"]
        self.lot = config["trading"]["lot_size"]
        self.sl_pips = config["trading"]["sl_pips"]
        self.tp1_pips = config["trading"]["tp1_pips"]
        self.tp2_pips = config["trading"]["tp2_pips"]
        self.magic = config["trading"]["magic_number"]
        self.max_spread = config["trading"]["max_spread_pips"]
        self.max_trades_day = config["trading"]["max_trades_per_day"]
        self.max_daily_loss = config["trading"]["max_daily_loss_usd"]
        self.atr_max = config["trading"]["atr_max_pips"]

        self.telegram = TelegramNotifier(
            config["telegram"]["token"],
            config["telegram"]["chat_id"],
            config["telegram"]["enabled"]
        )

        self.logger = self._setup_logger()
        self.tracker = TradeTracker() if TradeTracker else None
        self.trades_today = 0
        self.daily_loss = 0.0
        self.current_day = datetime.now().date()
        self.last_signal = None
        self.position_open = False

    def _setup_logger(self):
        log_cfg = self.cfg["logging"]
        log_dir = Path(log_cfg["file"]).parent
        log_dir.mkdir(parents=True, exist_ok=True)

        logger = logging.getLogger("XAUTRADER")
        logger.setLevel(getattr(logging, log_cfg["level"], logging.INFO))

        handler = RotatingFileHandler(
            log_cfg["file"],
            maxBytes=log_cfg["max_size_mb"] * 1024 * 1024,
            backupCount=log_cfg["backup_count"]
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)

        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        logger.addHandler(console)

        return logger

    def connect(self):
        self.logger.info("=" * 50)
        self.logger.info("   XAU/USD Valetax Auto-Trader Starting")
        self.logger.info("=" * 50)

        if self.dry_run:
            self.logger.info("MODE: PAPER (DryRun=True) - NO REAL TRADES")
        else:
            self.logger.info("MODE: LIVE TRADING - REAL MONEY AT RISK")

        if not mt5.initialize():
            self.logger.error("MT5 initialize failed. Is Valetax MT5 running?")
            self.telegram.send("\u274c MT5 not running! Start Valetax MT5 first.")
            return False

        # Account info
        info = mt5.account_info()
        if info is None:
            self.logger.error("Failed to get account info")
            return False

        self.logger.info(f"Account: {info.login}")
        self.logger.info(f"Server: {info.server}")
        self.logger.info(f"Balance: ${info.balance:.2f}")
        self.logger.info(f"Equity: ${info.equity:.2f}")
        self.logger.info(f"Margin: ${info.margin:.2f}")
        self.logger.info(f"Free Margin: ${info.margin_free:.2f}")
        self.logger.info(f"Leverage: 1:{info.leverage}")
        self.logger.info(f"Lot Size: {self.lot}")

        # Check for EXISTING positions on startup
        existing = mt5.positions_get(symbol=self.symbol)
        if existing and len(existing) > 0:
            self.logger.warning(f"Found {len(existing)} existing position(s) in MT5!")
            self.position_open = True
            self.last_signal = "BUY" if existing[0].type == 0 else "SELL"
            for pos in existing:
                self.logger.info(f"  Position #{pos.ticket}: {self.last_signal} {pos.volume} lot @ {pos.price_open}, SL={pos.sl}, TP={pos.tp}, P&L=${pos.profit:.2f}")
        else:
            self.position_open = False

        # MARGIN WARNING for $15 + 1:200 + 0.01 lot
        margin_needed = self._calc_margin()
        if margin_needed > 0:
            margin_pct = (margin_needed / info.balance) * 100
            self.logger.warning(f"One trade needs ${margin_needed:.2f} margin ({margin_pct:.1f}% of balance)")
            if margin_pct > 50:
                self.logger.warning("HIGH MARGIN USAGE! Consider smaller lot or bigger balance.")

        # Symbol check - auto-detect XAU/GOLD symbols
        sym_info = None
        symbol_candidates = [
            "XAUUSD.vx", "XAUUSD", "GOLD", "XAUUSD.m", "XAUUSD.c", 
            "XAUUSD#", "XAUEUR", "XAUUSD.a", "XAUUSD.r", "XAUUSD.s",
            "GOLD.vx", "XAUUSD.ecn", "XAUUSD.pro"
        ]
        detected_symbol = None
        
        for sym in symbol_candidates:
            if mt5.symbol_select(sym, True):
                info = mt5.symbol_info(sym)
                if info is not None:
                    detected_symbol = sym
                    sym_info = info
                    self.logger.info(f"Found symbol: {sym}")
                    break
        
        if detected_symbol is None:
            # List available symbols for debugging
            self.logger.error(f"Cannot find XAU/GOLD symbol. Checked: {symbol_candidates}")
            self.logger.error("Please check Market Watch in MT5 for the correct symbol name.")
            self.telegram.send("\u274c Cannot find XAU/GOLD symbol. Check Market Watch in MT5.")
            return False
        
        # Update symbol
        self.symbol = detected_symbol
        
        self.logger.info(f"Symbol: {self.symbol}")
        self.logger.info(f"Spread: {sym_info.spread} points ({sym_info.spread * sym_info.point:.2f} $)")
        self.logger.info(f"Point: {sym_info.point}")
        self.logger.info(f"Contract Size: {sym_info.trade_contract_size}")
        self.logger.info(f"Trade mode: {sym_info.trade_mode} (0=Disabled, 1=Long, 2=Short, 3=CloseOnly, 4=Full)")

        # MT5 trade_mode: 0=Disabled, 1=LongOnly, 2=ShortOnly, 3=CloseOnly, 4=FullAccess
        if sym_info.trade_mode == 0:
            self.logger.error("Trading DISABLED on this symbol!")
            self.telegram.send("\u274c Trading DISABLED on XAUUSD.vx.\nCheck: Tools > Options > Expert Advisors > Allow DLL imports")
            return False
        elif sym_info.trade_mode == 3:
            self.logger.error("Close Only mode - cannot open new positions!")
            self.telegram.send("\u274c Symbol in Close Only mode. Cannot open new positions.")
            return False
        elif sym_info.trade_mode == 1:
            self.logger.warning("LONG ONLY mode - shorts will be blocked!")
        elif sym_info.trade_mode == 2:
            self.logger.warning("SHORT ONLY mode - longs will be blocked!")
        
        # SAFETY: Detect LIVE account
        # Note: Some brokers use "Live" in demo server names (e.g., "Live2")
        # Check account info properly - demo accounts typically have "demo" in login or server
        info = mt5.account_info()
        server_name = info.server if info else ""
        login_str = str(info.login) if info else ""
        
        # More reliable live detection: check if company/broker name indicates live
        # Most demo accounts have "demo" in server or login starts with specific pattern
        # User confirmed this is DEMO despite "Live2" in server name
        is_live = False  # Trust user - they confirmed it's demo
        
        if is_live:
            self.logger.warning("=" * 50)
            self.logger.warning("!!! LIVE ACCOUNT DETECTED !!!")
            self.logger.warning(f"Server: {server_name}")
            self.logger.warning("DryRun will STAY ENABLED for safety")
            self.logger.warning("=" * 50)
            self.dry_run = True  # FORCE dry_run
            self.telegram.send(
                "\u26a0\ufe0f LIVE ACCOUNT DETECTED!\n"
                f"Server: {server_name}\n"
                "DryRun FORCED to TRUE for safety.\n"
                "Contact support to switch to DEMO if you want to test."
            )

        self.telegram.send(
            f"\ud83d\udcbe XAU Trader Started\n"
            f"Mode: {'PAPER' if self.dry_run else 'LIVE'}\n"
            f"Balance: ${info.balance:.2f}\n"
            f"Lot: {self.lot}\n"
            f"SL: {self.sl_pips}p | TP: {self.tp1_pips}p/{self.tp2_pips}p\n"
            f"Existing positions: {len(existing) if existing else 0}"
        )
        return True

    def _calc_margin(self):
        price = mt5.symbol_info_tick(self.symbol).ask if mt5.symbol_info_tick(self.symbol) else 2685
        # Margin = (Volume * Contract Size * Price) / Leverage
        # For XAU: contract size usually 100 oz per lot
        contract_size = mt5.symbol_info(self.symbol).trade_contract_size if mt5.symbol_info(self.symbol) else 100
        volume_oz = self.lot * contract_size
        margin = (volume_oz * price) / self.leverage
        return margin

    def check_time_filter(self):
        now = datetime.now()
        tf = self.cfg["time_filter"]

        if not tf["enabled"]:
            return True

        # Day filter (Monday=0, Sunday=6)
        if now.weekday() not in tf["days_trade"]:
            return False

        # WIB to UTC (WIB = UTC+7, so UTC hour = WIB hour - 7)
        wib_hour = now.hour + 7
        if wib_hour >= 24:
            wib_hour -= 24

        start = tf["session_start_wib"]
        end = tf["session_end_wib"]

        if end == 24:
            return start <= wib_hour <= 23
        return start <= wib_hour < end

    def reset_daily_counters(self):
        today = datetime.now().date()
        if today != self.current_day:
            self.current_day = today
            self.trades_today = 0
            self.daily_loss = 0
            self.last_signal = None
            self.logger.info("New day - counters reset")
            self.telegram.send("\ud83d\udd04 New trading day started")

    def get_data(self, timeframe, count=50):
        tf_map = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
        }
        tf = tf_map.get(timeframe, mt5.TIMEFRAME_M1)
        rates = mt5.copy_rates_from_pos(self.symbol, tf, 0, count)
        if rates is None or len(rates) == 0:
            return None
        return list(rates)

    def calculate_ema(self, data, period):
        closes = [d["close"] for d in data]
        if len(closes) < period:
            return None
        multiplier = 2 / (period + 1)
        ema = sum(closes[:period]) / period
        for price in closes[period:]:
            ema = (price - ema) * multiplier + ema
        return ema

    def calculate_rsi(self, data, period=7):
        closes = [d["close"] for d in data]
        if len(closes) < period + 1:
            return None
        gains, losses = [], []
        for i in range(1, period + 1):
            change = closes[-i] - closes[-(i + 1)]
            gains.append(max(change, 0))
            losses.append(abs(min(change, 0)))
        avg_gain = sum(gains) / period
        avg_loss = sum(losses) / period
        if avg_loss == 0:
            return 100
        return 100 - (100 / (1 + avg_gain / avg_loss))

    def calculate_atr(self, data, period=7):
        if len(data) < period + 1:
            return None
        trs = []
        for i in range(1, period + 1):
            c = data[-i]
            p = data[-(i + 1)]
            trs.append(max(c["high"] - c["low"], abs(c["high"] - p["close"]), abs(c["low"] - p["close"])))
        return sum(trs) / period

    def check_signal(self):
        self.reset_daily_counters()

        # Check limits
        if self.trades_today >= self.max_trades_day:
            return None, "Max daily trades reached"
        if self.daily_loss >= self.max_daily_loss:
            return None, "Max daily loss reached"
        if self.position_open:
            return None, "Position already open"
        if not self.check_time_filter():
            return None, "Outside trading hours"

        # Spread check
        sym = mt5.symbol_info(self.symbol)
        if sym and sym.spread > self.max_spread * 100:  # MT5 spread is in points
            return None, f"Spread too high: {sym.spread} points"

        # Get data
        m5 = self.get_data("M5", 50)
        m1 = self.get_data("M1", 50)
        if m5 is None or m1 is None:
            return None, "Data fetch failed"

        # M5 trend
        ema9_m5 = self.calculate_ema(m5, self.cfg["indicators"]["ema_fast"])
        ema21_m5 = self.calculate_ema(m5, self.cfg["indicators"]["ema_slow"])
        if ema9_m5 is None or ema21_m5 is None:
            return None, "M5 EMA failed"

        trend_bullish = ema9_m5 > ema21_m5 and (ema9_m5 - ema21_m5) > 0.3
        trend_bearish = ema9_m5 < ema21_m5 and (ema21_m5 - ema9_m5) > 0.3
        choppy = not trend_bullish and not trend_bearish

        if choppy:
            return None, "M5 choppy"

        # M1 indicators
        ema9_m1 = self.calculate_ema(m1, self.cfg["indicators"]["ema_fast"])
        rsi = self.calculate_rsi(m1, self.cfg["indicators"]["rsi_period"])
        atr = self.calculate_atr(m1, self.cfg["indicators"]["atr_period"])

        if ema9_m1 is None or rsi is None or atr is None:
            return None, "M1 indicator failed"

        atr_pips = atr / 0.01  # XAU 1 pip = 0.01
        if atr_pips > self.atr_max:
            return None, f"ATR too high: {atr_pips:.1f}"

        # Latest candles
        latest = m1[-1]
        prev = m1[-2]
        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            return None, "No tick data"

        signal = None
        entry = None
        ind = self.cfg["indicators"]

        # BUY
        if trend_bullish:
            if (latest["close"] > latest["open"] and
                prev["close"] < ema9_m1 and
                latest["close"] > ema9_m1 and
                ind["rsi_buy_min"] <= rsi <= ind["rsi_buy_max"]):
                signal = "BUY"
                entry = tick.ask + 0.02

        # SELL
        elif trend_bearish:
            if (latest["close"] < latest["open"] and
                prev["close"] > ema9_m1 and
                latest["close"] < ema9_m1 and
                ind["rsi_sell_min"] <= rsi <= ind["rsi_sell_max"]):
                signal = "SELL"
                entry = tick.bid - 0.02

        if signal and signal == self.last_signal:
            return None, f"Same signal {signal} already processed"

        if signal:
            details = f"Entry: {entry:.2f}, RSI: {rsi:.1f}, ATR: {atr_pips:.1f}p"
            return signal, details

        self.logger.info(f"Debug: M5 trend_bullish={trend_bullish}, trend_bearish={trend_bearish}, "
                         f"EMA9={ema9_m5:.2f}, EMA21={ema21_m5:.2f}, gap={abs(ema9_m5-ema21_m5):.2f}, "
                         f"RSI={rsi:.1f}, ATR={atr_pips:.1f}p")
        return None, "No valid setup"

    def execute_trade(self, signal, entry):
        point = mt5.symbol_info(self.symbol).point
        sl_dist = self.sl_pips * 0.01
        tp_dist = self.tp1_pips * 0.01

        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            self.logger.error("No tick for execution")
            return False

        if signal == "BUY":
            price = tick.ask
            sl = round(price - sl_dist, 2)
            tp = round(price + tp_dist, 2)
            order_type = mt5.ORDER_TYPE_BUY
        else:
            price = tick.bid
            sl = round(price + sl_dist, 2)
            tp = round(price - tp_dist, 2)
            order_type = mt5.ORDER_TYPE_SELL

        if self.dry_run:
            msg = (f"\ud83d\udccb PAPER TRADE\n"
                   f"Signal: {signal}\n"
                   f"Lot: {self.lot}\n"
                   f"Entry: {price:.2f}\n"
                   f"SL: {sl:.2f}\n"
                   f"TP: {tp:.2f}")
            self.logger.info(msg)
            self.telegram.send(msg)
            
            # Log to tracker
            if self.tracker:
                self.tracker.log_trade(
                    direction=signal,
                    entry_price=price,
                    lot_size=self.lot,
                    sl_pips=self.sl_pips,
                    tp_pips=self.tp1_pips,
                    sl_price=sl,
                    tp_price=tp,
                    balance_before=mt5.account_info().balance if mt5.account_info() else 0,
                    rsi=0,  # Could pass actual RSI
                    atr=0,
                    spread=mt5.symbol_info(self.symbol).spread if mt5.symbol_info(self.symbol) else 0,
                    notes="DryRun - Paper Trade"
                )
            
            self.trades_today += 1
            self.position_open = True
            self.last_signal = signal
            return True

        # LIVE execution - Valetax needs FOK (mode=0) and rounded stops
        # SAFETY: Check if position already exists in MT5
        existing = mt5.positions_get(symbol=self.symbol)
        if existing and len(existing) > 0:
            self.logger.warning(f"SAFETY: {len(existing)} position(s) already open. Skipping new order.")
            self.position_open = True
            return False
        
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": self.lot,
            "type": order_type,
            "price": price,
            "sl": sl,
            "tp": tp,
            "magic": self.magic,
            "comment": "XAU_BOT",
            "deviation": 10,
            "type_filling": mt5.ORDER_FILLING_FOK,
        }

        self.logger.info(f"Sending order: {signal} @ {price:.2f}, SL={sl:.2f}, TP={tp:.2f}")
        result = mt5.order_send(request)
        
        if result is None:
            err = mt5.last_error()
            self.logger.error(f"OrderSend None. Error: {err}")
            self.telegram.send(f"\u274c OrderSend failed: {err}")
            return False

        self.logger.info(f"Result: retcode={result.retcode}, comment={result.comment}")
        
        if result.retcode == 10009 or result.retcode == 10008:
            msg = (f"LIVE TRADE EXECUTED\n"
                   f"{signal} {self.lot} lot @ {result.price:.2f}\n"
                   f"Ticket: {result.order}\n"
                   f"SL: {sl:.2f} | TP: {tp:.2f}")
            self.logger.info(msg)
            self.telegram.send(msg)
            self.trades_today += 1
            self.position_open = True
            self.last_signal = signal
            return True
        else:
            err = mt5.last_error()
            self.logger.error(f"Trade failed. Code: {result.retcode} | {err} | {result.comment}")
            self.telegram.send(f"Trade failed. Code: {result.retcode}\nComment: {result.comment}")
            return False

    def check_position_closed(self):
        """Check if position was closed (SL/TP hit)."""
        if not self.position_open:
            return
        positions = mt5.positions_get(symbol=self.symbol)
        if positions is None or len(positions) == 0:
            # Position closed
            self.position_open = False
            self.last_signal = None  # Reset biar bisa re-entry
            self.logger.info("Position closed (SL/TP or manual)")
            self.telegram.send("\ud83d\udd04 Position closed. Ready for next signal.")

    def run(self):
        if not self.connect():
            self.logger.error("Connection failed. Exiting.")
            return

        self.logger.info("Bot running. Press Ctrl+C to stop.")
        self.telegram.send("\ud83d\ude80 Bot is RUNNING")

        try:
            while True:
                try:
                    self.check_position_closed()
                    signal, reason = self.check_signal()

                    if signal:
                        self.logger.info(f"SIGNAL: {signal} | {reason}")
                        tick = mt5.symbol_info_tick(self.symbol)
                        entry = tick.ask + 0.02 if signal == "BUY" else tick.bid - 0.02
                        self.execute_trade(signal, entry)
                    else:
                        self.logger.info(f"No signal: {reason}")
                except Exception as e:
                    self.logger.error(f"Loop error: {e}")
                    self.telegram.send(f"⚠️ Bot loop error: {e}. Continuing...")

                time.sleep(10)  # Check every 10 seconds

        except KeyboardInterrupt:
            self.logger.info("Stopped by user")
            self.telegram.send("\ud83d\uded1 Bot stopped by user")
        finally:
            mt5.shutdown()


# ============ MAIN ============
if __name__ == "__main__":
    config = load_config()
    trader = XAUAutoTrader(config)
    trader.run()
