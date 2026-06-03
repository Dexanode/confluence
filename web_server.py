"""FastAPI backend for Confluence Bot Web UI"""
import asyncio
import json
import subprocess
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import aiohttp
from bs4 import BeautifulSoup
import uvicorn
try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    mt5 = None
    MT5_AVAILABLE = False

from bot_database import (
    get_bot_status, update_bot_status, save_levels, get_latest_levels,
    get_open_trades, get_trade_history, save_trade, update_trade,
    get_logs, save_log, get_upcoming_events, save_economic_events
)
from economic_calendar import get_calendar

app = FastAPI(title="Confluence Bot Web UI")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global state
class BotState:
    def __init__(self):
        self.connected_clients: List[WebSocket] = []
        self.bot_process = None
        self.bot_running = False
        self.winrate_cache = {"winrate": 0, "wins": 0, "losses": 0, "total": 0, "total_pips": 0}

bot_state = BotState()

# ============================================================================
# CANDLESTICK DATA
# ============================================================================

def get_candlestick_data(symbol: str = "XAUUSD.vx", timeframe: int = 5, bars: int = 50) -> List[Dict[str, Any]]:
    """
    Get candlestick OHLC data for charting.
    Returns list of candles in format: {time, open, high, low, close}
    """
    try:
        if not MT5_AVAILABLE or not mt5.initialize():
            return []

        candles = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
        if candles is None or len(candles) == 0:
            return []

        candlestick_data = []
        for candle in candles:
            candlestick_data.append({
                'time': int(candle['time']),
                'open': float(candle['open']),
                'high': float(candle['high']),
                'low': float(candle['low']),
                'close': float(candle['close']),
                'volume': int(candle['tick_volume'])
            })

        return candlestick_data
    except Exception as e:
        print(f"Error getting candlestick data: {e}")
        return []

# ============================================================================
# WEBSOCKET
# ============================================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for real-time updates"""
    await websocket.accept()
    bot_state.connected_clients.append(websocket)

    try:
        calendar = get_calendar()

        while True:
            # Send updates every 1 second
            await asyncio.sleep(1)

            status = get_bot_status()
            levels = get_latest_levels()
            trades = get_open_trades()
            events = get_upcoming_events(hours=24)
            candlesticks = get_candlestick_data(bars=50)  # Get last 50 M5 candles

            # Get economic calendar events (next 24 hours)
            calendar_events = calendar.get_upcoming_events(hours_ahead=24)

            # Serialize datetime objects to ISO format
            calendar_events_serialized = []
            for event in calendar_events:
                event_copy = event.copy()
                if hasattr(event_copy.get('time'), 'isoformat'):
                    event_copy['time'] = event_copy['time'].isoformat()
                calendar_events_serialized.append(event_copy)

            data = {
                'timestamp': datetime.now().isoformat(),
                'status': status,
                'levels': levels,
                'trades': trades,
                'events': events[:5],  # Top 5 upcoming events
                'candlesticks': candlesticks,  # Candlestick data
                'economic_calendar': calendar_events_serialized,  # Economic calendar events
                'high_impact_soon': calendar.is_high_impact_soon(minutes_before=60)  # Is high-impact event in next hour?
            }

            await websocket.send_json(data)

    except WebSocketDisconnect:
        bot_state.connected_clients.remove(websocket)
    except Exception as e:
        print(f"WebSocket error: {e}")
        if websocket in bot_state.connected_clients:
            bot_state.connected_clients.remove(websocket)

async def broadcast(data: dict):
    """Broadcast update to all connected clients"""
    disconnected = []
    for client in bot_state.connected_clients:
        try:
            await client.send_json(data)
        except Exception:
            disconnected.append(client)

    for client in disconnected:
        bot_state.connected_clients.remove(client)

# ============================================================================
# API ENDPOINTS
# ============================================================================

def get_mt5_open_positions():
    """Read open positions directly from MT5 (live, not DB)"""
    if not MT5_AVAILABLE:
        return []
    try:
        if not mt5.initialize():
            return []
        positions = mt5.positions_get(symbol="XAUUSD.vx")
        if not positions:
            return []
        result = []
        for p in positions:
            tick = mt5.symbol_info_tick("XAUUSD.vx")
            current = (tick.bid + tick.ask) / 2 if tick else p.price_open
            profit_pips = round((current - p.price_open) / 0.10, 1) if p.type == 0 else round((p.price_open - current) / 0.10, 1)
            result.append({
                'ticket': p.ticket,
                'direction': 'BUY' if p.type == 0 else 'SELL',
                'entry_price': p.price_open,
                'entry_time': datetime.fromtimestamp(p.time).strftime('%Y-%m-%d %H:%M'),
                'sl_price': p.sl,
                'tp_price': p.tp,
                'current_price': round(current, 2),
                'profit_pips': profit_pips,
                'volume': p.volume,
                'comment': p.comment,
            })
        return result
    except Exception as e:
        print(f"MT5 positions error: {e}")
        return []

def get_mt5_winrate():
    """Calculate winrate from MT5 closed trade history"""
    if not MT5_AVAILABLE:
        return {'winrate': 0, 'wins': 0, 'losses': 0, 'total': 0, 'total_pips': 0}
    try:
        if not mt5.initialize():
            return {'winrate': 0, 'wins': 0, 'losses': 0, 'total': 0, 'total_pips': 0}
        from_date = datetime.now() - timedelta(days=30)
        history = mt5.history_deals_get(from_date, datetime.now())
        if not history:
            return {'winrate': 0, 'wins': 0, 'losses': 0, 'total': 0, 'total_pips': 0}
        wins = losses = total_pips = 0
        for deal in history:
            if deal.entry == 1:  # exit deal
                pips = round(deal.profit / (deal.volume * 10), 1) if deal.volume > 0 else 0
                if deal.profit > 0:
                    wins += 1
                elif deal.profit < 0:
                    losses += 1
                total_pips += pips
        total = wins + losses
        return {
            'winrate': round((wins / total * 100), 1) if total > 0 else 0,
            'wins': wins,
            'losses': losses,
            'total': total,
            'total_pips': round(total_pips, 1)
        }
    except Exception as e:
        print(f"MT5 winrate error: {e}")
        return {'winrate': 0, 'wins': 0, 'losses': 0, 'total': 0, 'total_pips': 0}

def get_mt5_live_status():
    """Get fully live status from MT5 — balance, price, positions, trades today"""
    if not MT5_AVAILABLE:
        return None
    try:
        if not mt5.initialize():
            return None

        # Live price
        tick = mt5.symbol_info_tick("XAUUSD.vx")
        current_price = round((tick.bid + tick.ask) / 2, 2) if tick else 0

        # Live account balance
        acc = mt5.account_info()
        balance = round(acc.balance, 2) if acc else 0

        # Live open positions count
        positions = mt5.positions_get(symbol="XAUUSD.vx")
        open_positions = len(positions) if positions else 0

        # Trades executed today (closed exits today)
        today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        today_history = mt5.history_deals_get(today_start, datetime.now())
        trades_today = 0
        if today_history:
            for deal in today_history:
                if deal.entry == 1 and deal.symbol == "XAUUSD.vx":
                    trades_today += 1

        return {
            'mode': 'demo',
            'running': True,
            'current_price': current_price,
            'balance': balance,
            'open_positions': open_positions,
            'trades_today': trades_today,
            'last_update': datetime.now().isoformat()
        }
    except Exception as e:
        print(f"MT5 live status error: {e}")
        return None

def get_mt5_trade_history(limit: int = 50):
    """Get closed trade history directly from MT5 deal history"""
    if not MT5_AVAILABLE:
        return []
    try:
        if not mt5.initialize():
            return []

        from_date = datetime.now() - timedelta(days=30)
        deals = mt5.history_deals_get(from_date, datetime.now())
        if not deals:
            return []

        # Group by position_id: match entry deal → exit deal
        positions = {}
        for deal in deals:
            if deal.symbol != "XAUUSD.vx":
                continue
            pid = deal.position_id
            if pid not in positions:
                positions[pid] = {'entry': None, 'exit': None}
            if deal.entry == 0:    # entry deal
                positions[pid]['entry'] = deal
            elif deal.entry == 1:  # exit deal
                positions[pid]['exit'] = deal

        trades = []
        for pid, pos in positions.items():
            exit_deal = pos['exit']
            if exit_deal is None:
                continue  # still open, skip

            entry_deal = pos['entry']
            direction = 'BUY' if (entry_deal.type == 0 if entry_deal else exit_deal.type == 1) else 'SELL'
            entry_price = round(entry_deal.price, 2) if entry_deal else round(exit_deal.price, 2)
            close_price = round(exit_deal.price, 2)

            if direction == 'BUY':
                profit_pips = round((close_price - entry_price) / 0.10, 1)
            else:
                profit_pips = round((entry_price - close_price) / 0.10, 1)

            trades.append({
                'ticket': pid,
                'direction': direction,
                'entry_price': entry_price,
                'entry_time': datetime.fromtimestamp(entry_deal.time).strftime('%Y-%m-%d %H:%M') if entry_deal else '-',
                'sl_price': None,
                'tp_price': None,
                'status': 'closed',
                'close_price': close_price,
                'close_time': datetime.fromtimestamp(exit_deal.time).strftime('%Y-%m-%d %H:%M'),
                'profit_pips': profit_pips
            })

        # Sort newest first
        trades.sort(key=lambda x: x['close_time'], reverse=True)
        return trades[:limit]
    except Exception as e:
        print(f"MT5 trade history error: {e}")
        return []

# ============================================================================
# PUSH ENDPOINTS — menerima data dari confluence_scanner.py di Windows
# ============================================================================

# Simple token auth — ganti sesuai kebutuhan
PUSH_TOKEN = os.environ.get("PUSH_TOKEN", "confluence2025")

def _check_token(token: str):
    if token != PUSH_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid push token")

@app.post("/api/push/status")
async def push_status(payload: Dict[str, Any]):
    """
    Terima status + levels + winrate dari scanner Windows.
    Body: { token, status:{...}, levels:{supports,resistances}, winrate:{...}, bot_running }
    """
    _check_token(payload.get("token", ""))

    if "status" in payload and payload["status"]:
        update_bot_status(payload["status"])

    if "levels" in payload and payload["levels"]:
        lvl = payload["levels"]
        save_levels(lvl.get("supports", []), lvl.get("resistances", []))

    if "winrate" in payload and payload["winrate"]:
        bot_state.winrate_cache = payload["winrate"]

    if "bot_running" in payload:
        bot_state.bot_running = bool(payload["bot_running"])

    return {"ok": True}


@app.post("/api/push/trade")
async def push_trade(payload: Dict[str, Any]):
    """
    Terima event trade dari scanner (open/close).
    Body: { token, action:"open"|"close"|"update", trade:{...} }
    """
    _check_token(payload.get("token", ""))

    trade = payload.get("trade", {})
    action = payload.get("action", "open")

    if action == "open":
        save_trade(trade)
        save_log("BUY" if trade.get("direction") == "BUY" else "SELL",
                 f"{trade.get('direction')} {trade.get('entry_price')} | SL:{trade.get('sl_price')} TP:{trade.get('tp_price')}")
    elif action in ("close", "update"):
        update_trade(trade.get("ticket"), trade)
        pips = trade.get("profit_pips", 0)
        result = "WIN" if pips and pips > 0 else "LOSS"
        save_log(result, f"#{trade.get('ticket')} closed @ {trade.get('close_price')} | {pips:+.1f} pips")

    return {"ok": True}


@app.post("/api/push/log")
async def push_log(payload: Dict[str, Any]):
    """
    Terima log entry dari scanner.
    Body: { token, level:"INFO"|"WARN"|..., message:"..." }
          ATAU { token, logs:[{level, message}, ...] }
    """
    _check_token(payload.get("token", ""))

    # batch logs
    if "logs" in payload:
        for entry in payload["logs"]:
            save_log(entry.get("level", "INFO"), entry.get("message", ""))
    else:
        save_log(payload.get("level", "INFO"), payload.get("message", ""))

    return {"ok": True}


@app.get("/api/push/test")
async def push_test(token: str = ""):
    """Test koneksi dari scanner Windows"""
    _check_token(token)
    return {"ok": True, "server": "confluence-dashboard", "time": datetime.now().isoformat()}


# ============================================================================
# READ ENDPOINTS
# ============================================================================

@app.get("/api/status")
async def get_status():
    """Get bot current status — MT5 live jika tersedia, fallback ke DB push data"""
    live_status = get_mt5_live_status()
    status      = live_status or get_bot_status()
    levels      = get_latest_levels()
    positions   = get_mt5_open_positions() or get_open_trades()
    winrate     = get_mt5_winrate() if MT5_AVAILABLE else bot_state.winrate_cache

    return {
        'status':      status,
        'levels':      levels,
        'trades':      positions,
        'winrate':     winrate,
        'bot_running': bot_state.bot_running,
    }

@app.get("/api/positions")
async def get_positions():
    """Get open positions directly from MT5"""
    return {'positions': get_mt5_open_positions()}

@app.get("/api/candlesticks")
async def get_candlesticks(symbol: str = "XAUUSD.vx", bars: int = 50):
    """Get candlestick data for chart"""
    candles = get_candlestick_data(symbol=symbol, bars=bars)
    return {'candlesticks': candles}

@app.get("/api/trades/history")
async def get_trades(limit: int = 50):
    """Get closed trade history from MT5 (live, not DB)"""
    return {'trades': get_mt5_trade_history(limit)}

@app.get("/api/logs")
async def get_bot_logs(limit: int = 100):
    """Get bot logs"""
    return {'logs': get_logs(limit)}

@app.get("/api/economic-calendar")
async def get_economic_calendar(hours: int = 24):
    """Get economic calendar events for next N hours"""
    calendar = get_calendar()
    calendar_events = calendar.get_upcoming_events(hours_ahead=hours)

    # Serialize datetime objects
    events_serialized = []
    for event in calendar_events:
        event_copy = event.copy()
        if hasattr(event_copy.get('time'), 'isoformat'):
            event_copy['time'] = event_copy['time'].isoformat()
        events_serialized.append(event_copy)

    return {
        'events': events_serialized,
        'high_impact_soon': calendar.is_high_impact_soon(minutes_before=60),
        'total_events': len(events_serialized),
        'high_impact_count': sum(1 for e in events_serialized if e.get('impact', 0) >= 3)
    }

@app.get("/api/economic-calendar/next-event")
async def get_next_event():
    """Get info about next high-impact economic event"""
    calendar = get_calendar()
    event_info = calendar.get_high_impact_event_info()

    return event_info if event_info else {
        'status': 'No upcoming high-impact events in next 24 hours'
    }

@app.get("/api/events")
async def get_events(hours: int = 24):
    """Get upcoming economic events"""
    return {'events': get_upcoming_events(hours)}

@app.post("/api/bot/start")
async def start_bot():
    """Start bot"""
    try:
        print(f"[DEBUG] Bot state running: {bot_state.bot_running}")
        print(f"[DEBUG] Bot process: {bot_state.bot_process}")
        
        # Check if process actually still running
        if bot_state.bot_process and bot_state.bot_process.poll() is None:
            print(f"[DEBUG] Bot already running (PID {bot_state.bot_process.pid})")
            return {'status': 'already_running', 'running': True, 'message': 'Bot is already running'}
        
        # Reset state if process dead
        print(f"[DEBUG] Resetting bot state")
        bot_state.bot_running = False
        bot_state.bot_process = None

        # Start confluence_scanner.py - write output to log file directly
        bot_dir = os.path.dirname(os.path.abspath(__file__))
        print(f"[DEBUG] Starting bot from {bot_dir}")
        log_dir = os.path.join(bot_dir, 'logs')
        os.makedirs(log_dir, exist_ok=True)
        log_file = open(os.path.join(log_dir, 'confluence_scanner.log'), 'a', encoding='utf-8')
        bot_state.bot_process = subprocess.Popen(
            ['python3', '-u', 'confluence_scanner.py', '--mode', 'demo'],
            cwd=bot_dir,
            stdout=log_file,
            stderr=log_file
        )
        bot_state.bot_running = True
        print(f"[DEBUG] Bot process started: {bot_state.bot_process.pid}")
        save_log('INFO', 'Bot started from web UI')

        return {'status': 'started', 'running': True}
    except Exception as e:
        print(f"[ERROR] Failed to start bot: {e}")
        print(f"[ERROR] Exception type: {type(e)}")
        import traceback
        traceback.print_exc()
        save_log('ERROR', f'Failed to start bot: {str(e)}')
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/bot/stop")
async def stop_bot():
    """Stop bot"""
    try:
        print(f"[DEBUG] Stopping bot...")
        if bot_state.bot_process:
            print(f"[DEBUG] Terminating process {bot_state.bot_process.pid}")
            bot_state.bot_process.terminate()
            try:
                bot_state.bot_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                print(f"[DEBUG] Force killing process")
                bot_state.bot_process.kill()
                bot_state.bot_process.wait()
        
        bot_state.bot_running = False
        bot_state.bot_process = None
        print(f"[DEBUG] Bot stopped")
        save_log('INFO', 'Bot stopped from web UI')

        return {'status': 'stopped', 'running': False}
    except Exception as e:
        print(f"[ERROR] Failed to stop bot: {e}")
        import traceback
        traceback.print_exc()
        save_log('ERROR', f'Failed to stop bot: {str(e)}')
        raise HTTPException(status_code=500, detail=str(e))
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/bot/running")
async def is_bot_running():
    """Check if bot is running"""
    return {'running': bot_state.bot_running}

# ============================================================================
# ECONOMIC CALENDAR SCRAPER
# ============================================================================

async def scrape_economic_calendar():
    """Scrape economic events from investing.com"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        async with aiohttp.ClientSession() as session:
            async with session.get(
                'https://www.investing.com/economic-calendar/',
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                html = await resp.text()

        soup = BeautifulSoup(html, 'html.parser')
        events = []

        # Parse calendar table
        table = soup.find('table', {'id': 'economicCalendarTable'})
        if not table:
            return events

        for row in table.find_all('tr')[1:]:  # Skip header
            try:
                cols = row.find_all('td')
                if len(cols) < 6:
                    continue

                # Extract data
                time_str = cols[0].text.strip()
                country = cols[1].text.strip()
                event = cols[2].text.strip()
                importance = cols[3].find('span')
                importance_text = importance.get('title', 'low').lower() if importance else 'low'
                forecast = cols[4].text.strip() or 'N/A'
                previous = cols[5].text.strip() or 'N/A'

                # Parse time
                try:
                    event_datetime = datetime.strptime(time_str, '%H:%M')
                    event_datetime = datetime.now().replace(
                        hour=event_datetime.hour,
                        minute=event_datetime.minute,
                        second=0
                    )

                    if event_datetime < datetime.now():
                        event_datetime += timedelta(days=1)

                    events.append({
                        'time': event_datetime.isoformat(),
                        'country': country,
                        'name': event,
                        'importance': importance_text,
                        'forecast': forecast,
                        'previous': previous,
                        'actual': '',
                        'impact': 'pending'
                    })
                except:
                    continue

            except Exception as e:
                print(f"Error parsing row: {e}")
                continue

        if events:
            save_economic_events(events)

        return events

    except Exception as e:
        print(f"Error scraping economic calendar: {e}")
        return []

async def update_economic_calendar():
    """Update economic calendar every 30 minutes"""
    while True:
        try:
            await scrape_economic_calendar()
            await asyncio.sleep(1800)  # 30 minutes
        except Exception as e:
            print(f"Calendar update error: {e}")
            await asyncio.sleep(1800)

# ============================================================================
# STARTUP & SHUTDOWN
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """Start background tasks"""
    # Start economic calendar updater
    asyncio.create_task(update_economic_calendar())
    save_log('INFO', 'Web server started')

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    if bot_state.bot_process:
        bot_state.bot_process.terminate()
    save_log('INFO', 'Web server stopped')

# ============================================================================
# STATIC FILES
# ============================================================================

# Serve dashboard (single HTML, polylock-style)
dashboard_path = os.path.join(os.path.dirname(__file__), 'dashboard')
if os.path.exists(dashboard_path):
    app.mount("/", StaticFiles(directory=dashboard_path, html=True), name="static")

# ============================================================================
# RUN SERVER
# ============================================================================

if __name__ == "__main__":
    uvicorn.run(
        "web_server:app",
        host="0.0.0.0",  # Listen on all network interfaces (not just localhost)
        port=3002,
        reload=False
    )
