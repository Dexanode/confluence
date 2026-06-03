"""
Confluence Scanner - Labuu Method
===================================
H4 Zone Scanning: S / R / SBR / RBS
Entry: H1 close + Rejection/Engulfing -> LIMIT ORDER di exact level
SL/TP dari entry: SL=150p, TP=300p
Trailing Stop: progresif setiap 50 pips
Limit order valid sampai H4 candle baru open -> auto cancel
Dashboard push: kirim data real-time ke Linux VPS

Usage:
  python confluence_scanner.py --mode demo
  python confluence_scanner.py --mode live --dashboard http://43.134.160.161:3002
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
import time
import calendar
import logging
import argparse
import requests
import json
import os
import sys
from typing import Dict, List, Optional

# ============================================================================
# ENCODING FIX (Windows cp1252 -> UTF-8)
# ============================================================================

if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr.encoding and sys.stderr.encoding.lower() != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# ============================================================================
# PATHS
# ============================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR  = os.path.join(BASE_DIR, 'logs')
os.makedirs(LOG_DIR, exist_ok=True)

# ============================================================================
# LOGGING
# ============================================================================

_stream_handler = logging.StreamHandler(sys.stdout)
_stream_handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)-8s | %(message)s'))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOG_DIR, 'confluence_scanner.log'), encoding='utf-8'),
        _stream_handler,
    ]
)
logger = logging.getLogger(__name__)

# ============================================================================
# CONFIG
# ============================================================================

# --- Telegram (isi langsung di sini atau pakai env variable) ---
TELEGRAM_TOKEN  = os.environ.get("TELEGRAM_TOKEN",  "8730192261:AAHBZLG3bIqGVkVPdduBTGAEyrqTIXgc_gk")
TELEGRAM_CHATID = os.environ.get("TELEGRAM_CHATID", "5080534253")

# --- Dashboard push ---
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "http://43.134.160.161:3002")
PUSH_TOKEN    = os.environ.get("PUSH_TOKEN",    "confluence2025")

CONFIG = {
    'symbol': 'XAUUSD.vx',
    'timeframes': {
        'H4':  mt5.TIMEFRAME_H4,
        'H1':  mt5.TIMEFRAME_H1,
        'M30': mt5.TIMEFRAME_M30,
        'M15': mt5.TIMEFRAME_M15,
        'M5':  mt5.TIMEFRAME_M5,
    },

    # ---- Scan Settings ----
    'h4_lookback':               100,
    'h1_lookback':               200,
    'confluence_tolerance_pips':  30,
    'touch_tolerance_pips':       30,
    'scan_interval_seconds':      60,
    'status_every_n_scans':        1,

    # ---- Risk Management ----
    'lot_size':        0.01,
    'sl_pips':          150,
    'tp_pips':          300,
    'max_spread_pips':  100,

    # ---- Trailing Stop (Labuu Method) ----
    'trailing_stop_enabled': True,
    'trailing_stop_steps': [
        (20,   5),
        (30,  10),
        (50,  15),
        (100, 50),
        (150, 100),
        (200, 150),
        (250, 200),
    ],

    # ---- SBR/RBS Validity ----
    'break_threshold_pips':   10,
    'reclaim_threshold_pips': 50,
    'sbr_rbs_lookback':       50,

    # ---- Mode ----
    'mode': 'demo',

    # ---- Telegram ----
    'telegram_enabled': bool(TELEGRAM_TOKEN and TELEGRAM_CHATID),
    'telegram_token':   TELEGRAM_TOKEN,
    'chat_id':          TELEGRAM_CHATID,
}

# ============================================================================
# DASHBOARD PUSHER
# ============================================================================

class DashboardPusher:
    def __init__(self, base_url: str, token: str):
        self.base        = base_url.rstrip('/')
        self.token       = token
        self.session     = requests.Session()
        self._log_buffer = []
        self.enabled     = bool(base_url)

    def _post(self, path: str, data: dict) -> bool:
        if not self.enabled:
            return False
        try:
            r = self.session.post(f"{self.base}{path}", json=data, timeout=5)
            return r.status_code == 200
        except Exception as e:
            logger.debug(f"Push failed {path}: {e}")
            return False

    def test_connection(self) -> bool:
        try:
            r = self.session.get(f"{self.base}/api/push/test?token={self.token}", timeout=5)
            return r.status_code == 200
        except Exception:
            return False

    def push_status(self, status: dict, zones: dict, winrate: dict, bot_running: bool):
        # Konversi Labuu zones -> format dashboard {supports, resistances}
        supports    = []
        resistances = []
        for z in zones.get('supports', []) + zones.get('rbs_zones', []):
            supports.append({
                'level':      z['level'],
                'level_type': z['type'],
                'strength':   4,
                'is_golden':  False,
                'aligned_tf': ['H4'],
            })
        for z in zones.get('resistances', []) + zones.get('sbr_zones', []):
            resistances.append({
                'level':      z['level'],
                'level_type': z['type'],
                'strength':   4,
                'is_golden':  False,
                'aligned_tf': ['H4'],
            })

        self._post("/api/push/status", {
            "token":       self.token,
            "status":      status,
            "levels":      {"supports": supports, "resistances": resistances},
            "winrate":     winrate,
            "bot_running": bot_running,
        })

    def push_trade_open(self, trade: dict):
        self._post("/api/push/trade", {
            "token":  self.token,
            "action": "open",
            "trade":  trade,
        })

    def push_trade_close(self, trade: dict):
        self._post("/api/push/trade", {
            "token":  self.token,
            "action": "close",
            "trade":  trade,
        })

    def buffer_log(self, level: str, message: str):
        self._log_buffer.append({"level": level, "message": message})

    def flush_logs(self):
        if not self._log_buffer:
            return
        self._post("/api/push/log", {
            "token": self.token,
            "logs":  self._log_buffer[:50],
        })
        self._log_buffer.clear()

# ============================================================================
# MT5 CONNECTION
# ============================================================================

def connect_mt5() -> bool:
    try:
        if not mt5.initialize():
            logger.error(f"MT5 init failed: {mt5.last_error()}")
            return False
        acc = mt5.account_info()
        logger.info(f"MT5 connected | Account: {acc.login} | Balance: {acc.balance} {acc.currency}")
        if not mt5.symbol_select(CONFIG['symbol']):
            logger.error(f"Cannot select symbol {CONFIG['symbol']}")
            return False
        return True
    except Exception as e:
        logger.error(f"MT5 connection error: {e}")
        return False

def disconnect_mt5():
    mt5.shutdown()
    logger.info("MT5 disconnected")

# ============================================================================
# PRICE DATA
# ============================================================================

def get_candles(tf_key: str, bars: int = 100) -> pd.DataFrame:
    try:
        tf    = CONFIG['timeframes'][tf_key]
        rates = mt5.copy_rates_from_pos(CONFIG['symbol'], tf, 0, bars)
        if rates is None or len(rates) == 0:
            return pd.DataFrame()
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        return df[['time', 'open', 'high', 'low', 'close', 'tick_volume']].copy()
    except Exception as e:
        logger.error(f"get_candles({tf_key}) error: {e}")
        return pd.DataFrame()

def get_current_price() -> Optional[float]:
    tick = mt5.symbol_info_tick(CONFIG['symbol'])
    return round((tick.bid + tick.ask) / 2, 2) if tick else None

def get_account_balance() -> Optional[float]:
    acc = mt5.account_info()
    return acc.balance if acc else None

def get_spread_pips() -> float:
    tick = mt5.symbol_info_tick(CONFIG['symbol'])
    return round((tick.ask - tick.bid) / 0.10, 1) if tick else 999

def get_live_status() -> dict:
    tick      = mt5.symbol_info_tick(CONFIG['symbol'])
    acc       = mt5.account_info()
    price     = round((tick.bid + tick.ask) / 2, 2) if tick else 0
    today     = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    history   = mt5.history_deals_get(today, datetime.now()) or []
    trades_td = sum(1 for d in history if d.entry == 1 and d.symbol == CONFIG['symbol'])
    positions = mt5.positions_get(symbol=CONFIG['symbol']) or []
    return {
        "mode":           CONFIG['mode'],
        "running":        True,
        "current_price":  price,
        "balance":        round(acc.balance, 2) if acc else 0,
        "open_positions": len(positions),
        "trades_today":   trades_td,
        "last_update":    datetime.now().isoformat(),
    }

def get_winrate(days: int = 30) -> dict:
    from_date = datetime.now() - timedelta(days=days)
    history   = mt5.history_deals_get(from_date, datetime.now()) or []
    wins = losses = total_pips = 0
    for d in history:
        if d.entry == 1 and d.symbol == CONFIG['symbol']:
            pips = round(d.profit / (d.volume * 10), 1) if d.volume > 0 else 0
            if d.profit > 0:   wins   += 1
            elif d.profit < 0: losses += 1
            total_pips += pips
    total = wins + losses
    return {
        "winrate":    round(wins / total * 100, 1) if total else 0,
        "wins":       wins,
        "losses":     losses,
        "total":      total,
        "total_pips": round(total_pips, 1),
    }

def get_h4_candle_open_time() -> datetime:
    now_utc    = datetime.now(timezone.utc)
    expiry_utc = (now_utc + timedelta(hours=4)).replace(tzinfo=None)
    logger.info(f"[EXPIRY] Now UTC: {now_utc.replace(tzinfo=None)} | Expiry (+4h): {expiry_utc}")
    return expiry_utc

# ============================================================================
# PIP UTILS
# ============================================================================

def pip(pips: float) -> float:
    return pips * 0.10

def to_pips(price_diff: float) -> float:
    return abs(price_diff) / 0.10

# ============================================================================
# TELEGRAM
# ============================================================================

def send_telegram(msg: str, tag: str = ''):
    if not CONFIG['telegram_enabled']:
        return
    try:
        prefix = f"[{tag}] " if tag else ""
        url = f"https://api.telegram.org/bot{CONFIG['telegram_token']}/sendMessage"
        r = requests.post(url, json={
            'chat_id':    CONFIG['chat_id'],
            'text':       prefix + msg,
            'parse_mode': 'HTML'
        }, timeout=10)
        if r.status_code == 200:
            logger.info(f"Telegram sent: {tag}")
        else:
            logger.warning(f"Telegram failed ({r.status_code}): {r.text[:100]}")
    except Exception as e:
        logger.warning(f"Telegram send failed: {e}")

# ============================================================================
# H4 ZONE SCANNING (Labuu Method)
# S   = Pure Support (swing low, belum pernah di-break)
# R   = Pure Resistance (swing high, belum pernah di-break)
# SBR = Support Break Resistance (flip jadi resistance)
# RBS = Resistance Break Support (flip jadi support)
# ============================================================================

def find_h4_swing_highs(df: pd.DataFrame, left: int = 2, right: int = 2, top_n: int = 10) -> List[float]:
    highs = []
    for i in range(left, len(df) - right):
        window_high = df.iloc[i]['high']
        is_swing = (
            all(window_high > df.iloc[i - j]['high'] for j in range(1, left + 1)) and
            all(window_high > df.iloc[i + j]['high'] for j in range(1, right + 1))
        )
        if is_swing:
            body_top = max(df.iloc[i]['open'], df.iloc[i]['close'])
            highs.append(round(body_top, 2))
    return sorted(set(highs), reverse=True)[:top_n]

def find_h4_swing_lows(df: pd.DataFrame, left: int = 2, right: int = 2, top_n: int = 10) -> List[float]:
    lows = []
    for i in range(left, len(df) - right):
        window_low = df.iloc[i]['low']
        is_swing = (
            all(window_low < df.iloc[i - j]['low'] for j in range(1, left + 1)) and
            all(window_low < df.iloc[i + j]['low'] for j in range(1, right + 1))
        )
        if is_swing:
            body_bottom = min(df.iloc[i]['open'], df.iloc[i]['close'])
            lows.append(round(body_bottom, 2))
    return sorted(set(lows))[:top_n]

def is_level_broken_down(level: float, df: pd.DataFrame, swing_idx: int = 0) -> bool:
    threshold = pip(CONFIG['break_threshold_pips'])
    for i in range(swing_idx + 1, len(df)):
        body_bottom = min(df.iloc[i]['open'], df.iloc[i]['close'])
        if body_bottom < level - threshold:
            return True
    return False

def is_level_broken_up(level: float, df: pd.DataFrame, swing_idx: int = 0) -> bool:
    threshold = pip(CONFIG['break_threshold_pips'])
    for i in range(swing_idx + 1, len(df)):
        body_top = max(df.iloc[i]['open'], df.iloc[i]['close'])
        if body_top > level + threshold:
            return True
    return False

def is_sbr_still_valid(level: float, df: pd.DataFrame, swing_idx: int = 0) -> bool:
    break_thr = pip(CONFIG['break_threshold_pips'])
    last_break_below_idx = -1
    for i in range(swing_idx + 1, len(df)):
        body_bottom = min(df.iloc[i]['open'], df.iloc[i]['close'])
        if body_bottom < level - break_thr:
            last_break_below_idx = i
    if last_break_below_idx == -1:
        return False
    for i in range(last_break_below_idx + 1, len(df)):
        body_top = max(df.iloc[i]['open'], df.iloc[i]['close'])
        if body_top > level:
            return False
    return True

def is_rbs_still_valid(level: float, df: pd.DataFrame, swing_idx: int = 0) -> bool:
    break_thr = pip(CONFIG['break_threshold_pips'])
    last_break_above_idx = -1
    for i in range(swing_idx + 1, len(df)):
        body_top = max(df.iloc[i]['open'], df.iloc[i]['close'])
        if body_top > level + break_thr:
            last_break_above_idx = i
    if last_break_above_idx == -1:
        return False
    for i in range(last_break_above_idx + 1, len(df)):
        body_bottom = min(df.iloc[i]['open'], df.iloc[i]['close'])
        if body_bottom < level:
            return False
    return True

def level_matches(a: float, b: float) -> bool:
    return abs(a - b) <= pip(CONFIG['confluence_tolerance_pips'])

def merge_nearby_zones(zones: List[Dict], merge_pips: float = 50.0) -> List[Dict]:
    if not zones:
        return zones
    merged = []
    used   = set()
    sorted_zones = sorted(zones, key=lambda z: z['level'])
    for i, z in enumerate(sorted_zones):
        if i in used:
            continue
        group = [z]
        for j in range(i + 1, len(sorted_zones)):
            if j in used:
                continue
            if to_pips(abs(sorted_zones[j]['level'] - z['level'])) <= merge_pips:
                group.append(sorted_zones[j])
                used.add(j)
        avg_level    = round(sum(g['level'] for g in group) / len(group), 2)
        merged_zone  = {**group[0], 'level': avg_level}
        if len(group) > 1:
            merged_zone['reason'] += f' [merged {len(group)} zones]'
        merged.append(merged_zone)
        used.add(i)
    return merged

def find_intermediate_rbs_zones(df: pd.DataFrame, current_price: float, proximity_range: float = 200.0) -> List[Dict]:
    threshold    = pip(CONFIG['break_threshold_pips'])
    reclaim_thr  = pip(CONFIG['reclaim_threshold_pips'])
    zones        = []
    candidates   = []
    for i in range(len(df)):
        level      = min(df.iloc[i]['open'], df.iloc[i]['close'])
        broken_up  = False
        for j in range(i + 1, len(df)):
            body_top = max(df.iloc[j]['open'], df.iloc[j]['close'])
            if body_top > level + threshold:
                broken_up = True
                break
        if not broken_up:
            continue
        reclaimed = False
        for j in range(i + 1, len(df)):
            body_bottom = min(df.iloc[j]['open'], df.iloc[j]['close'])
            if body_bottom < level - reclaim_thr:
                reclaimed = True
                break
        if reclaimed:
            continue
        dist = abs(level - current_price)
        if dist <= pip(proximity_range):
            candidates.append(level)
            zones.append({
                'level':     round(level, 2),
                'type':      'RBS',
                'direction': 'BUY',
                'reason':    'Dulu support, di-break atas, masih valid (intermediate)'
            })
    if candidates:
        logger.info(f"[Intermediate RBS] Found {len(candidates)} candidates")
    return zones

def scan_h4_zones() -> Dict:
    result = {
        'supports':    [],
        'resistances': [],
        'sbr_zones':   [],
        'rbs_zones':   [],
        'timestamp':   datetime.now(),
    }
    df_h4 = get_candles('H4', bars=CONFIG['h4_lookback'])
    if len(df_h4) < 5:
        logger.warning("Not enough H4 data for zone scan")
        return result

    current_price_now = get_current_price() or 0
    left, right = 2, 2

    # Swing highs
    swing_highs_with_idx = []
    for i in range(left, len(df_h4) - right):
        window_high = df_h4.iloc[i]['high']
        is_swing = (
            all(window_high > df_h4.iloc[i - j]['high'] for j in range(1, left + 1)) and
            all(window_high > df_h4.iloc[i + j]['high'] for j in range(1, right + 1))
        )
        if is_swing:
            body_top = max(df_h4.iloc[i]['open'], df_h4.iloc[i]['close'])
            swing_highs_with_idx.append((round(body_top, 2), i))
    swing_highs_with_idx = sorted(set(swing_highs_with_idx), key=lambda x: abs(x[0] - current_price_now))[:10]

    # Swing lows
    swing_lows_with_idx = []
    for i in range(left, len(df_h4) - right):
        window_low = df_h4.iloc[i]['low']
        is_swing = (
            all(window_low < df_h4.iloc[i - j]['low'] for j in range(1, left + 1)) and
            all(window_low < df_h4.iloc[i + j]['low'] for j in range(1, right + 1))
        )
        if is_swing:
            body_bottom = min(df_h4.iloc[i]['open'], df_h4.iloc[i]['close'])
            swing_lows_with_idx.append((round(body_bottom, 2), i))
    swing_lows_with_idx = sorted(set(swing_lows_with_idx), key=lambda x: abs(x[0] - current_price_now))[:10]

    # Classify swing highs -> R or RBS
    for high_level, sidx in swing_highs_with_idx:
        broken_up = is_level_broken_up(high_level, df_h4, swing_idx=sidx)
        if broken_up:
            if is_rbs_still_valid(high_level, df_h4, swing_idx=sidx):
                result['rbs_zones'].append({
                    'level': high_level, 'type': 'RBS', 'direction': 'BUY',
                    'reason': 'Dulu resistance, di-break atas, masih valid'
                })
        else:
            result['resistances'].append({
                'level': high_level, 'type': 'R', 'direction': 'SELL',
                'reason': 'Pure resistance, belum di-break'
            })

    # Classify swing lows -> S or SBR
    for low_level, sidx in swing_lows_with_idx:
        broken_down = is_level_broken_down(low_level, df_h4, swing_idx=sidx)
        if broken_down:
            if is_sbr_still_valid(low_level, df_h4, swing_idx=sidx):
                result['sbr_zones'].append({
                    'level': low_level, 'type': 'SBR', 'direction': 'SELL',
                    'reason': 'Dulu support, di-break bawah, masih valid'
                })
        else:
            result['supports'].append({
                'level': low_level, 'type': 'S', 'direction': 'BUY',
                'reason': 'Pure support, belum di-break'
            })

    for key in ['supports', 'resistances', 'sbr_zones', 'rbs_zones']:
        result[key] = merge_nearby_zones(result[key], merge_pips=50)

    # Intermediate RBS
    intermediate_rbs = find_intermediate_rbs_zones(df_h4, current_price_now, proximity_range=200)
    if intermediate_rbs:
        result['rbs_zones'].extend(intermediate_rbs)
        result['rbs_zones'] = merge_nearby_zones(result['rbs_zones'], merge_pips=50)

    price = get_current_price() or 0
    for key in ['supports', 'resistances', 'sbr_zones', 'rbs_zones']:
        result[key].sort(key=lambda x: abs(x['level'] - price))

    logger.info(
        f"[H4 Zones] S:{len(result['supports'])} | R:{len(result['resistances'])} | "
        f"SBR:{len(result['sbr_zones'])} | RBS:{len(result['rbs_zones'])}"
    )
    return result

def get_all_zones(zones: Dict) -> List[Dict]:
    all_zones = []
    all_zones.extend(zones.get('supports', []))
    all_zones.extend(zones.get('resistances', []))
    all_zones.extend(zones.get('sbr_zones', []))
    all_zones.extend(zones.get('rbs_zones', []))
    price = get_current_price() or 0
    all_zones.sort(key=lambda x: abs(x['level'] - price))
    return all_zones

# ============================================================================
# CANDLE PATTERN DETECTION
# ============================================================================

def detect_pinbar(candle) -> Dict:
    body         = abs(candle['close'] - candle['open'])
    upper_shadow = candle['high'] - max(candle['close'], candle['open'])
    lower_shadow = min(candle['close'], candle['open']) - candle['low']
    total_range  = candle['high'] - candle['low']
    if total_range == 0:
        return {'is_pinbar': False, 'direction': None}
    body_ratio = body / total_range
    if lower_shadow >= 2 * body and lower_shadow >= upper_shadow and body_ratio <= 0.4:
        return {'is_pinbar': True, 'direction': 'BUY',
                'reason': f"Bullish pinbar (lower shadow {lower_shadow:.2f} >= 2x body {body:.2f})"}
    if upper_shadow >= 2 * body and upper_shadow >= lower_shadow and body_ratio <= 0.4:
        return {'is_pinbar': True, 'direction': 'SELL',
                'reason': f"Bearish pinbar (upper shadow {upper_shadow:.2f} >= 2x body {body:.2f})"}
    return {'is_pinbar': False, 'direction': None, 'reason': 'Not a pinbar'}

def detect_engulfing(prev, current) -> Dict:
    curr_body_top    = max(current['open'], current['close'])
    curr_body_bottom = min(current['open'], current['close'])
    prev_body_top    = max(prev['open'], prev['close'])
    prev_body_bottom = min(prev['open'], prev['close'])
    curr_body = abs(current['close'] - current['open'])
    prev_body = abs(prev['close']  - prev['open'])
    if curr_body < pip(3) or prev_body < pip(1):
        return {'is_engulfing': False, 'direction': None, 'reason': 'Body too small'}
    bullish = (current['close'] > current['open'] and prev['close'] < prev['open'] and
               curr_body_top >= prev_body_top and curr_body_bottom <= prev_body_bottom)
    if bullish:
        return {'is_engulfing': True, 'direction': 'BUY',
                'reason': f"Bullish engulfing (curr body {curr_body:.2f} > prev {prev_body:.2f})"}
    bearish = (current['close'] < current['open'] and prev['close'] > prev['open'] and
               curr_body_top >= prev_body_top and curr_body_bottom <= prev_body_bottom)
    if bearish:
        return {'is_engulfing': True, 'direction': 'SELL',
                'reason': f"Bearish engulfing (curr body {curr_body:.2f} > prev {prev_body:.2f})"}
    return {'is_engulfing': False, 'direction': None, 'reason': 'Not an engulfing'}

# ============================================================================
# H1 ENTRY SIGNAL (Labuu Method)
# ============================================================================

def check_h1_entry_signal(zone: Dict) -> Dict:
    df = get_candles('H1', bars=3)
    if len(df) < 2:
        return {'ready': False, 'reason': 'Not enough H1 data'}
    current   = df.iloc[-1]
    prev      = df.iloc[-2]
    level     = zone['level']
    tol       = pip(CONFIG['touch_tolerance_pips'])
    direction = zone['direction']
    zone_type = zone['type']
    pinbar    = detect_pinbar(current)
    engulfing = detect_engulfing(prev, current)

    if direction == 'BUY':
        close_above = current['close'] >= level - tol
        if not close_above:
            dist = to_pips(level - current['close'])
            return {'ready': False, 'reason': f"H1 close {current['close']:.2f} masih {dist:.1f}p di bawah {zone_type} {level:.2f}"}
        prev_body_top = max(prev['open'], prev['close'])
        if prev_body_top > level + tol:
            confirm_type   = 'CONFIRMED'
            confirm_reason = f"Prev candle body {prev_body_top:.2f} already crossed {zone_type} {level:.2f}"
        elif pinbar['is_pinbar'] and pinbar['direction'] == 'BUY':
            confirm_type, confirm_reason = 'PINBAR', pinbar['reason']
        elif engulfing['is_engulfing'] and engulfing['direction'] == 'BUY':
            confirm_type, confirm_reason = 'ENGULFING', engulfing['reason']
        else:
            return {'ready': False, 'reason': f"H1 close above {zone_type} {level:.2f} tapi belum ada konfirmasi"}
        tick = mt5.symbol_info_tick(CONFIG['symbol'])
        if tick is None:
            return {'ready': False, 'reason': 'Cannot get market tick'}
        entry  = level if level <= tick.ask else tick.ask - pip(2)
        sl     = entry - pip(CONFIG['sl_pips'])
        tp     = entry + pip(CONFIG['tp_pips'])
        expiry = get_h4_candle_open_time()
        return {
            'ready': True, 'direction': 'BUY', 'order_type': 'BUY_LIMIT',
            'entry': entry, 'sl': sl, 'tp': tp, 'expiry': expiry,
            'confirm_type': confirm_type, 'zone_type': zone_type,
            'reason': f"[{confirm_type}] BUY LIMIT @ {zone_type} {level:.2f} | {confirm_reason} | Expiry: {expiry.strftime('%H:%M')}",
        }

    elif direction == 'SELL':
        close_below = current['close'] <= level + tol
        if not close_below:
            dist = to_pips(current['close'] - level)
            return {'ready': False, 'reason': f"H1 close {current['close']:.2f} masih {dist:.1f}p di atas {zone_type} {level:.2f}"}
        prev_body_bottom = min(prev['open'], prev['close'])
        if prev_body_bottom < level - tol:
            confirm_type   = 'CONFIRMED'
            confirm_reason = f"Prev candle body {prev_body_bottom:.2f} already crossed {zone_type} {level:.2f}"
        elif pinbar['is_pinbar'] and pinbar['direction'] == 'SELL':
            confirm_type, confirm_reason = 'PINBAR', pinbar['reason']
        elif engulfing['is_engulfing'] and engulfing['direction'] == 'SELL':
            confirm_type, confirm_reason = 'ENGULFING', engulfing['reason']
        else:
            return {'ready': False, 'reason': f"H1 close below {zone_type} {level:.2f} tapi belum ada konfirmasi"}
        tick = mt5.symbol_info_tick(CONFIG['symbol'])
        if tick is None:
            return {'ready': False, 'reason': 'Cannot get market tick'}
        entry  = level if level >= tick.bid else tick.bid - pip(2)
        sl     = entry + pip(CONFIG['sl_pips'])
        tp     = entry - pip(CONFIG['tp_pips'])
        expiry = get_h4_candle_open_time()
        return {
            'ready': True, 'direction': 'SELL', 'order_type': 'SELL_LIMIT',
            'entry': entry, 'sl': sl, 'tp': tp, 'expiry': expiry,
            'confirm_type': confirm_type, 'zone_type': zone_type,
            'reason': f"[{confirm_type}] SELL LIMIT @ {zone_type} {level:.2f} | {confirm_reason} | Expiry: {expiry.strftime('%H:%M')}",
        }

    return {'ready': False, 'reason': 'Unknown direction'}

# ============================================================================
# LIMIT ORDER EXECUTION
# ============================================================================

def execute_limit_order(signal: Dict, pusher: DashboardPusher) -> bool:
    spread = get_spread_pips()
    if spread > CONFIG['max_spread_pips']:
        logger.warning(f"Spread too wide: {spread} pips (max {CONFIG['max_spread_pips']})")
        return False

    direction  = signal['direction']
    entry      = round(float(signal['entry']), 2)
    sl         = round(float(signal['sl']),    2)
    tp         = round(float(signal['tp']),    2)
    expiry     = signal['expiry']
    order_type = mt5.ORDER_TYPE_BUY_LIMIT if direction == 'BUY' else mt5.ORDER_TYPE_SELL_LIMIT
    mode_tag   = f"[{CONFIG['mode'].upper()}]"

    # DRY RUN
    if CONFIG['mode'] == 'demo':
        ticket = int(datetime.now().timestamp())
        logger.info(f"[DRY RUN] {direction} LIMIT @ {entry:.2f} | SL:{sl:.2f} TP:{tp:.2f} | Ticket:#{ticket}")
        pusher.push_trade_open({
            'ticket': ticket, 'direction': direction, 'entry_price': entry,
            'entry_time': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'sl_price': sl, 'tp_price': tp, 'status': 'open', 'volume': CONFIG['lot_size'],
        })
        pusher.buffer_log(direction, f"#{ticket} {direction} LIMIT @ ${entry:.2f} | SL:{sl:.2f} TP:{tp:.2f} [DRY RUN]")
        return True

    # LIVE
    request = {
        'action':       mt5.TRADE_ACTION_PENDING,
        'symbol':       CONFIG['symbol'],
        'volume':       CONFIG['lot_size'],
        'type':         order_type,
        'price':        entry,
        'sl':           sl,
        'tp':           tp,
        'type_time':    mt5.ORDER_TIME_SPECIFIED,
        'expiration':   calendar.timegm(expiry.timetuple()),
        'comment':      f"ConfluenceBot {signal['zone_type']} {mode_tag}",
        'type_filling': mt5.ORDER_FILLING_FOK,
    }
    result = mt5.order_send(request)
    if result is None:
        logger.error(f"order_send returned None: {mt5.last_error()}")
        return False

    DONE_CODES = (mt5.TRADE_RETCODE_DONE, 10009)
    if result.retcode in DONE_CODES:
        msg = (
            f"{mode_tag} LIMIT ORDER PLACED!\n"
            f"Type: {signal['order_type']} | Zone: {signal['zone_type']}\n"
            f"Entry: {entry:.2f} | SL: {sl:.2f} | TP: {tp:.2f}\n"
            f"Expiry: {expiry.strftime('%H:%M')} | Ticket: #{result.order}"
        )
        logger.info(f"[ORDER PLACED] {msg}")
        send_telegram(msg, tag='LIMIT_ORDER')
        pusher.push_trade_open({
            'ticket': result.order, 'direction': direction, 'entry_price': entry,
            'entry_time': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'sl_price': sl, 'tp_price': tp, 'status': 'open', 'volume': CONFIG['lot_size'],
        })
        pusher.buffer_log(direction, f"#{result.order} {direction} LIMIT @ ${entry:.2f} | SL:{sl} TP:{tp}")
        return True
    else:
        logger.error(f"Limit order failed: retcode={result.retcode} | {result.comment}")
        send_telegram(f"Limit order FAILED: {result.comment}", tag='ERROR')
        return False

# ============================================================================
# CANCEL EXPIRED LIMIT ORDERS
# ============================================================================

def cancel_expired_limit_orders():
    orders = mt5.orders_get(symbol=CONFIG['symbol'])
    if not orders:
        return
    now       = datetime.now()
    cancelled = 0
    for order in orders:
        if order.type not in (mt5.ORDER_TYPE_BUY_LIMIT, mt5.ORDER_TYPE_SELL_LIMIT):
            continue
        expiry_dt = datetime.fromtimestamp(order.time_expiration)
        if now >= expiry_dt:
            result = mt5.order_send({'action': mt5.TRADE_ACTION_REMOVE, 'order': order.ticket})
            if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                logger.info(f"[ORDER CANCELLED] Ticket {order.ticket} expired at H4 open")
                cancelled += 1
    if cancelled > 0:
        send_telegram(f"Cancelled {cancelled} expired limit order(s) at H4 open", tag='ORDER_CANCEL')

# ============================================================================
# TRAILING STOP (Labuu Method)
# ============================================================================

def update_trailing_stops():
    if not CONFIG['trailing_stop_enabled']:
        return
    positions     = mt5.positions_get(symbol=CONFIG['symbol'])
    current_price = get_current_price()
    if not positions or current_price is None:
        return
    for pos in positions:
        entry      = pos.price_open
        direction  = 'BUY' if pos.type == mt5.ORDER_TYPE_BUY else 'SELL'
        current_sl = pos.sl
        profit_pips = (current_price - entry) / 0.10 if direction == 'BUY' else (entry - current_price) / 0.10
        if profit_pips <= 0:
            continue
        new_sl = None
        for threshold_pips, sl_offset_pips in CONFIG['trailing_stop_steps']:
            if profit_pips >= threshold_pips:
                new_sl = entry + pip(sl_offset_pips) if direction == 'BUY' else entry - pip(sl_offset_pips)
        if new_sl is None:
            continue
        should_update = (direction == 'BUY' and new_sl > current_sl) or (direction == 'SELL' and new_sl < current_sl)
        if not should_update:
            continue
        request = {'action': mt5.TRADE_ACTION_MODIFY, 'position': pos.ticket,
                   'sl': round(new_sl, 2), 'tp': pos.tp}
        result  = mt5.order_send(request)
        if result and result.retcode == mt5.TRADE_RETCODE_DONE:
            logger.info(f"[TRAILING] {direction} #{pos.ticket} | Profit:{profit_pips:.1f}p | SL:{current_sl:.2f}->{new_sl:.2f}")
        else:
            # Fallback SLTP
            result2 = mt5.order_send({'action': mt5.TRADE_ACTION_SLTP, 'position': pos.ticket,
                                      'sl': round(new_sl, 2), 'tp': pos.tp})
            if result2 and result2.retcode == mt5.TRADE_RETCODE_DONE:
                logger.info(f"[TRAILING-SLTP] {direction} #{pos.ticket} SL:{current_sl:.2f}->{new_sl:.2f}")

# ============================================================================
# STATUS & ALERT MESSAGES
# ============================================================================

def build_status_msg(scan_count: int, zones: Dict, price: float) -> str:
    mode_tag  = f"[{CONFIG['mode'].upper()}]"
    balance   = get_account_balance() or 0
    zone_lines = ""
    buy_zones = sorted(
        [z for z in zones['supports'] + zones['rbs_zones']],
        key=lambda x: abs(x['level'] - price)
    )
    seen = set()
    for z in buy_zones[:3]:
        if round(z['level'], 2) in seen: continue
        seen.add(round(z['level'], 2))
        dist = to_pips(price - z['level'])
        zone_lines += f"{z['type']} {z['level']:.2f} | {dist:.0f}p | BUY zone\n"
    sell_zones = sorted(
        [z for z in zones['resistances'] + zones['sbr_zones']],
        key=lambda x: abs(x['level'] - price)
    )
    seen = set()
    for z in sell_zones[:3]:
        if round(z['level'], 2) in seen: continue
        seen.add(round(z['level'], 2))
        dist = to_pips(z['level'] - price)
        zone_lines += f"{z['type']} {z['level']:.2f} | {dist:.0f}p | SELL zone\n"
    if not zone_lines:
        zone_lines = "No H4 zones detected\n"
    positions  = mt5.positions_get(symbol=CONFIG['symbol'])
    orders     = mt5.orders_get(symbol=CONFIG['symbol'])
    next_h4    = get_h4_candle_open_time().strftime('%H:%M')
    return (
        f"{mode_tag} STATUS | Scan #{scan_count}\n"
        f"XAUUSD: {price:.2f} | Balance: ${balance:.2f}\n"
        f"Time: {datetime.now().strftime('%H:%M:%S')}\n\n"
        f"H4 ZONES:\n{zone_lines}\n"
        f"Positions: {len(positions) if positions else 0} | "
        f"Orders: {len(orders) if orders else 0}\n"
        f"Next H4: {next_h4}"
    )

def build_signal_alert(zone: Dict, signal: Dict, price: float) -> str:
    return (
        f"ENTRY SIGNAL CONFIRMED!\n"
        f"Zone: {zone['type']} @ {zone['level']:.2f}\n"
        f"Direction: {signal['direction']} | Order: {signal['order_type']}\n"
        f"Entry: {signal['entry']:.2f} | SL: {signal['sl']:.2f} | TP: {signal['tp']:.2f}\n"
        f"Expiry: {signal['expiry'].strftime('%H:%M')} (H4)\n"
        f"Confirm: {signal['confirm_type']} | Price: {price:.2f}"
    )

# ============================================================================
# MAIN LOOP
# ============================================================================

def run_scanner(pusher: DashboardPusher):
    logger.info(f"=== Confluence Scanner START | Mode: {CONFIG['mode'].upper()} ===")
    logger.info(f"Symbol: {CONFIG['symbol']} | SL:{CONFIG['sl_pips']}p TP:{CONFIG['tp_pips']}p")

    if not connect_mt5():
        logger.error("MT5 connection failed, exiting.")
        return

    acc      = mt5.account_info()
    acc_info = f"Account: {acc.login} | Balance: ${acc.balance:.2f}" if acc else "N/A"
    send_telegram(
        f"Confluence Bot STARTED (Labuu Method)\n"
        f"Mode: {CONFIG['mode'].upper()} | Symbol: {CONFIG['symbol']}\n"
        f"{acc_info} | SL:{CONFIG['sl_pips']}p TP:{CONFIG['tp_pips']}p",
        tag='BOT_START'
    )
    pusher.buffer_log("INFO", f"Confluence Scanner started | {acc_info}")

    scan_count_file = os.path.join(LOG_DIR, 'scan_count.txt')
    try:
        with open(scan_count_file, 'r') as f:
            scan_count = int(f.read().strip())
    except Exception:
        scan_count = 0

    trades_today    = 0
    last_trade_date = None
    active_signals  = set()
    zones           = {'supports': [], 'resistances': [], 'sbr_zones': [], 'rbs_zones': []}

    try:
        while True:
            try:
                scan_count += 1
                try:
                    with open(scan_count_file, 'w') as f:
                        f.write(str(scan_count))
                except Exception:
                    pass

                now = datetime.now(timezone.utc).replace(tzinfo=None)
                logger.info(f"[Scan #{scan_count}] {now.strftime('%H:%M:%S')}")

                # Reset daily trades
                if last_trade_date != now.date():
                    trades_today = 0
                    last_trade_date = now.date()
                    active_signals.clear()

                # Get price
                price = get_current_price()
                if price is None:
                    logger.warning("Cannot get price, skip scan")
                    time.sleep(CONFIG['scan_interval_seconds'])
                    continue

                # Cancel expired orders + trailing stops
                cancel_expired_limit_orders()
                update_trailing_stops()

                # Scan H4 zones (Labuu method)
                zones     = scan_h4_zones()
                all_zones = get_all_zones(zones)

                # Push status ke dashboard (tiap scan)
                status  = get_live_status()
                winrate = get_winrate()
                pusher.push_status(status, zones, winrate, bot_running=True)

                if not all_zones:
                    logger.info(f"[No Zones] Price: {price:.2f} — No H4 zones detected")
                else:
                    for zone in all_zones:
                        level     = zone['level']
                        zone_key  = f"{zone['type']}_{level:.2f}"
                        dist_pips = to_pips(abs(price - level))

                        logger.info(
                            f"[Zone] {zone['type']} @ {level:.2f} | "
                            f"Price:{price:.2f} | Dist:{dist_pips:.1f}p | {zone['direction']}"
                        )

                        if dist_pips > CONFIG['touch_tolerance_pips']:
                            continue
                        if zone_key in active_signals:
                            logger.info(f"[Skip] {zone_key} already has pending order")
                            continue

                        signal = check_h1_entry_signal(zone)
                        if signal['ready']:
                            logger.info(f"[Signal] {signal['reason']}")
                            alert_msg = build_signal_alert(zone, signal, price)
                            send_telegram(alert_msg, tag='SIGNAL')
                            pusher.buffer_log("SIGNAL",
                                f"{signal['direction']} @ {zone['type']} {level:.2f} | {signal['confirm_type']}")

                            success = execute_limit_order(signal, pusher)
                            if success:
                                trades_today += 1
                                active_signals.add(zone_key)
                        else:
                            logger.info(f"[Waiting] {zone['type']} {level:.2f} | {signal['reason']}")

                # Status telegram + flush logs
                if scan_count % CONFIG['status_every_n_scans'] == 0:
                    status_msg = build_status_msg(scan_count, zones, price)
                    send_telegram(status_msg, tag='STATUS')

                pusher.flush_logs()

            except Exception as e:
                logger.error(f"Scan error: {e}", exc_info=True)

            logger.info(f"Next scan in {CONFIG['scan_interval_seconds']}s...")
            time.sleep(CONFIG['scan_interval_seconds'])

    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
        send_telegram("Confluence Bot STOPPED (manual)", tag='BOT_STOP')
        pusher.buffer_log("INFO", "Scanner stopped by user")
        pusher.push_status(status if status else {}, {}, winrate if 'winrate' in dir() else {}, bot_running=False)
        pusher.flush_logs()
    finally:
        disconnect_mt5()

# ============================================================================
# CLI
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description='Confluence Scanner - Labuu Method')
    parser.add_argument('--symbol',    default='XAUUSD.vx', help='Trading symbol')
    parser.add_argument('--mode',      default='demo', choices=['demo', 'live'])
    parser.add_argument('--lot',       type=float, default=0.01)
    parser.add_argument('--sl',        type=int,   default=150)
    parser.add_argument('--tp',        type=int,   default=300)
    parser.add_argument('--interval',  type=int,   default=60)
    parser.add_argument('--dashboard', default=DASHBOARD_URL, help='Dashboard URL')
    parser.add_argument('--token',     default=PUSH_TOKEN,    help='Push token')
    args = parser.parse_args()

    CONFIG['symbol']                = args.symbol
    CONFIG['mode']                  = args.mode
    CONFIG['lot_size']              = args.lot
    CONFIG['sl_pips']               = args.sl
    CONFIG['tp_pips']               = args.tp
    CONFIG['scan_interval_seconds'] = args.interval

    pusher = DashboardPusher(args.dashboard, args.token)
    if pusher.test_connection():
        logger.info(f"[OK] Dashboard connected: {args.dashboard}")
    else:
        logger.warning(f"Dashboard unreachable: {args.dashboard}")

    run_scanner(pusher)

if __name__ == '__main__':
    main()
