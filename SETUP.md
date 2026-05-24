# Stock Advisor — Setup Guide

## What this app does
Scans Nifty 200 stocks using technical analysis (EMA crossover, RSI, MACD, volume)
and shows top intraday BUY recommendations with Entry, Stop Loss, and Target prices.

---

## Step 1 — Zerodha Kite API setup

1. Go to https://kite.trade and create a developer app
2. Note your **API Key** and **API Secret**
3. Each trading day, generate a fresh **Access Token**:
   - Login to https://kite.zerodha.com/connect/login?api_key=YOUR_API_KEY
   - After login, you get a `request_token` in the URL
   - Exchange it for an `access_token` using the KiteConnect Python library OR use your existing `generate_token.py` in this project

---

## Step 2 — Start the backend (on your PC)

```bash
cd stock_advisor/backend

# Create .env from example
copy .env.example .env
# Edit .env and add your KITE_API_KEY

# Install dependencies
pip install -r requirements.txt

# Start server
uvicorn main:app --host 0.0.0.0 --port 8000
```

Your PC's local IP will be something like `192.168.1.x` — check with `ipconfig`.

---

## Step 3 — Run the mobile app

```bash
cd stock_advisor/mobile

npm install
npx expo start
```

Scan the QR code with **Expo Go** (install from App Store/Play Store).

---

## Step 4 — Connect app to backend

1. Open the app → tap the **Settings** (gear) icon top right
2. Set **Backend URL** to `http://YOUR_PC_IP:8000`
3. Paste your **Zerodha Access Token** (refresh this every morning)
4. Tap Save

---

## Step 5 — Get recommendations

Tap **Scan Nifty 200** — the app will screen stocks and show top picks with:
- Entry price
- Stop Loss (ATR-based, 1.5x ATR below entry)
- Target (3x ATR above entry — ~1:2 R:R)
- Signal reasons (EMA crossover, MACD, RSI, volume spike)

---

## Important notes

- Run the scan **after 9:30 AM IST** when the market opens
- Access token must be refreshed **every trading day**
- This is a signal tool — always verify before placing a trade
- **Not financial advice**
