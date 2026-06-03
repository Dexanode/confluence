"""SQLite-backed persistence for Confluence Bot."""
import sqlite3
import json
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'confluence_bot.db')


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _conn() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS bot_status (
                id INTEGER PRIMARY KEY, mode TEXT, running INTEGER,
                current_price REAL, balance REAL, open_positions INTEGER,
                trades_today INTEGER, last_update TEXT
            );
            CREATE TABLE IF NOT EXISTS levels (
                id INTEGER PRIMARY KEY AUTOINCREMENT, level_type TEXT,
                level REAL, strength INTEGER, is_golden INTEGER,
                aligned_tf TEXT, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS trades (
                ticket INTEGER PRIMARY KEY, direction TEXT, entry_price REAL,
                entry_time TEXT, sl_price REAL, tp_price REAL, status TEXT,
                close_price REAL, close_time TEXT, profit_pips REAL
            );
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, level TEXT,
                message TEXT, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS economic_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT,
                country TEXT, name TEXT, importance TEXT,
                forecast TEXT, previous TEXT, actual TEXT, impact TEXT
            );
        """)


init_db()


def update_bot_status(data: dict):
    with _conn() as c:
        c.execute("DELETE FROM bot_status")
        c.execute(
            "INSERT INTO bot_status (mode,running,current_price,balance,open_positions,trades_today,last_update) VALUES (?,?,?,?,?,?,?)",
            (data.get('mode'), int(data.get('running', 0)), data.get('current_price'),
             data.get('balance'), data.get('open_positions'), data.get('trades_today'),
             data.get('last_update', datetime.now().isoformat()))
        )


def get_bot_status() -> dict:
    with _conn() as c:
        row = c.execute("SELECT * FROM bot_status LIMIT 1").fetchone()
        if not row:
            return {'mode': 'demo', 'running': False, 'current_price': 0, 'balance': 0,
                    'open_positions': 0, 'trades_today': 0, 'last_update': None}
        return dict(row)


def save_levels(supports: list, resistances: list):
    with _conn() as c:
        c.execute("DELETE FROM levels")
        for lvl in supports + resistances:
            c.execute(
                "INSERT INTO levels (level_type, level, strength, is_golden, aligned_tf, created_at) VALUES (?,?,?,?,?,?)",
                (lvl.get('level_type'), lvl.get('level'), lvl.get('strength', 0),
                 int(lvl.get('is_golden', False)),
                 json.dumps(lvl.get('aligned_tf', [])), datetime.now().isoformat())
            )


def get_latest_levels() -> dict:
    with _conn() as c:
        rows = c.execute("SELECT * FROM levels ORDER BY created_at DESC").fetchall()
        supports = [dict(r) for r in rows if r['level_type'] in ('S', 'SUP', 'support')]
        resistances = [dict(r) for r in rows if r['level_type'] in ('R', 'RES', 'resistance')]
        for lst in (supports, resistances):
            for item in lst:
                try:
                    item['aligned_tf'] = json.loads(item['aligned_tf'] or '[]')
                except Exception:
                    item['aligned_tf'] = []
        return {'supports': supports, 'resistances': resistances}


def save_trade(trade: dict):
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO trades (ticket,direction,entry_price,entry_time,sl_price,tp_price,status,close_price,close_time,profit_pips) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (trade.get('ticket'), trade.get('direction'), trade.get('entry_price'),
             trade.get('entry_time'), trade.get('sl_price'), trade.get('tp_price'),
             trade.get('status', 'open'), trade.get('close_price'), trade.get('close_time'),
             trade.get('profit_pips'))
        )


def update_trade(ticket: int, data: dict):
    with _conn() as c:
        c.execute(
            "UPDATE trades SET status=?, close_price=?, close_time=?, profit_pips=? WHERE ticket=?",
            (data.get('status'), data.get('close_price'), data.get('close_time'),
             data.get('profit_pips'), ticket)
        )


def get_open_trades() -> list:
    with _conn() as c:
        rows = c.execute("SELECT * FROM trades WHERE status='open' ORDER BY entry_time DESC").fetchall()
        return [dict(r) for r in rows]


def get_trade_history(limit: int = 50) -> list:
    with _conn() as c:
        rows = c.execute("SELECT * FROM trades WHERE status='closed' ORDER BY close_time DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def save_log(level: str, message: str):
    with _conn() as c:
        c.execute("INSERT INTO logs (level, message, created_at) VALUES (?,?,?)",
                  (level, message, datetime.now().isoformat()))


def get_logs(limit: int = 100) -> list:
    with _conn() as c:
        rows = c.execute("SELECT * FROM logs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def save_economic_events(events: list):
    with _conn() as c:
        c.execute("DELETE FROM economic_events")
        for ev in events:
            c.execute(
                "INSERT INTO economic_events (time,country,name,importance,forecast,previous,actual,impact) VALUES (?,?,?,?,?,?,?,?)",
                (ev.get('time'), ev.get('country'), ev.get('name'), ev.get('importance'),
                 ev.get('forecast'), ev.get('previous'), ev.get('actual'), ev.get('impact'))
            )


def get_upcoming_events(hours: int = 24) -> list:
    with _conn() as c:
        rows = c.execute("SELECT * FROM economic_events ORDER BY time ASC").fetchall()
        return [dict(r) for r in rows]
