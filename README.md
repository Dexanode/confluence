# Confluence Scanner — Labuu Method

> XAU/USD automated trading scanner with live dashboard

![Dashboard](dashboard/power.jpg)

---

## Overview

Confluence Scanner adalah bot trading XAU/USD berbasis **Labuu Method** yang berjalan di Windows (MT5) dan mengirim data real-time ke dashboard di Linux VPS.

**Strategi:**
- **H4 Zone Scanning** → S / R / SBR / RBS
- **H1 Entry Confirmation** → Rejection (Pinbar) atau Engulfing
- **Limit Order** di exact level zone
- **Trailing Stop** progresif setiap milestone profit
- **Auto-cancel** limit order saat H4 candle baru open

---

## Architecture

```
[Windows PC]                        [Linux VPS :3002]
  MT5 Terminal (running)
  confluence_scanner.py
    ├── Scan H4 zones (S/R/SBR/RBS)    POST /api/push/status
    ├── Check H1 entry signal      →→→  POST /api/push/trade
    ├── Place LIMIT ORDER               POST /api/push/log
    └── Trailing stop management        ↓
                                    web_server.py (FastAPI)
                                    SQLite database
                                        ↓
                                    dashboard/index.html
                                    (Polylock-style UI)
```

---

## Zone Types (Labuu Method)

| Zone | Arti | Direction |
|------|------|-----------|
| **S** | Pure Support — swing low, belum pernah di-break | BUY |
| **R** | Pure Resistance — swing high, belum pernah di-break | SELL |
| **SBR** | Support Break Resistance — dulu support, flip jadi resistance | SELL |
| **RBS** | Resistance Break Support — dulu resistance, flip jadi support | BUY |

---

## Setup

### Windows (Scanner)

```bash
pip install MetaTrader5 pandas numpy requests
```

Edit config di `confluence_scanner.py`:
```python
TELEGRAM_TOKEN  = "your_bot_token"
TELEGRAM_CHATID = "your_chat_id"
DASHBOARD_URL   = "http://YOUR_VPS_IP:3002"
PUSH_TOKEN      = "confluence2025"
```

Jalankan:
```bash
# Demo mode (dry run)
python confluence_scanner.py --mode demo

# Live trading
python confluence_scanner.py --mode live

# Custom settings
python confluence_scanner.py --mode demo --sl 150 --tp 300 --interval 60
```

### Linux VPS (Dashboard)

```bash
# Install dependencies
apt install python3-fastapi python3-uvicorn python3-aiohttp python3-bs4

# Install Node deps & build frontend
cd web_frontend && npm install && node_modules/.bin/vite build

# Start dengan PM2
pm2 start ecosystem.config.cjs
pm2 save
```

Dashboard tersedia di `http://YOUR_VPS_IP:3002`

---

## Risk Management

| Parameter | Default | Keterangan |
|-----------|---------|------------|
| `lot_size` | 0.01 | Ukuran lot per trade |
| `sl_pips` | 150 | Stop Loss dari entry |
| `tp_pips` | 300 | Take Profit (R:R 1:2) |
| `max_spread_pips` | 100 | Max spread yang ditoleransi |

### Trailing Stop Steps

| Profit | SL Pindah ke |
|--------|-------------|
| 20 pips | Entry + 5p |
| 50 pips | Entry + 15p |
| 100 pips | Entry + 50p |
| 150 pips | Entry + 100p |
| 200 pips | Entry + 150p |
| 250 pips | Entry + 200p |

---

## Dashboard API Endpoints

| Method | Endpoint | Keterangan |
|--------|----------|------------|
| `GET` | `/api/status` | Status bot + levels + winrate |
| `GET` | `/api/logs` | System logs |
| `GET` | `/api/trades/history` | Trade history |
| `POST` | `/api/push/status` | Push status dari scanner |
| `POST` | `/api/push/trade` | Push trade event |
| `POST` | `/api/push/log` | Push log entries |
| `GET` | `/api/push/test` | Test koneksi |

---

## Project Structure

```
confluence/
├── confluence_scanner.py   # Main scanner (jalankan di Windows)
├── web_server.py           # FastAPI backend (Linux VPS)
├── bot_database.py         # SQLite persistence
├── economic_calendar.py    # Macro events scheduler
├── ecosystem.config.cjs    # PM2 config
├── dashboard/
│   └── index.html          # Single-page dashboard (Polylock style)
└── web_frontend/           # React frontend (legacy, diganti dashboard/)
    └── src/
```

---

## Telegram Notifications

Bot mengirim notifikasi untuk:
- 🚀 Bot start/stop
- 📊 Status scan berkala
- 🎯 Entry signal confirmed
- 📋 Limit order placed
- ✅ Order cancelled (expired H4)

Setup Telegram:
1. Buat bot via [@BotFather](https://t.me/BotFather) → dapat token
2. Dapat chat ID via [@userinfobot](https://t.me/userinfobot)
3. Isi `TELEGRAM_TOKEN` dan `TELEGRAM_CHATID` di config

---

## Disclaimer

> Trading forex/gold mengandung risiko tinggi. Bot ini hanya alat bantu analisis teknikal. Selalu gunakan risk management yang proper dan tidak pernah trading dengan uang yang tidak mampu untuk hilang.
