"""
Stock Advisor — reads token from root .env, scans every 5 min, sends to Telegram.
"""
import os
import asyncio
import logging
from datetime import datetime
from contextlib import asynccontextmanager

import pytz
import requests
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from screener import screen_stocks, is_good_trading_time
from nifty200 import NIFTY200_SYMBOLS
from scheduler import build_scheduler, register_scan_callback, register_post_scan_hook, register_entry_monitor, get_cache, run_scan, is_market_open
from watchlist import save_watchlist, load_watchlist, get_watchlist, clear_alerts
from entry_monitor import check_watchlist_for_entries

# Load from the root .env (where token is saved daily)
ROOT_ENV = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(ROOT_ENV)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

IST       = pytz.timezone("Asia/Kolkata")
API_KEY   = os.getenv("KITE_API_KEY", "")
TG_TOKEN  = os.getenv("TELEGRAM_BOT_TOKEN", "")
TG_CHAT   = os.getenv("TELEGRAM_CHAT_ID", "")

# Auto-trade settings — edit these in .env
AUTO_TRADE         = os.getenv("AUTO_TRADE_ENABLED", "false").lower() == "true"
AUTO_TRADE_QTY     = int(os.getenv("AUTO_TRADE_QUANTITY", "1"))
AUTO_TRADE_MAX_ORD = int(os.getenv("AUTO_TRADE_MAX_ORDERS_PER_DAY", "3"))

_scheduler = None
_last_sent: set = set()   # avoid re-sending same symbol within same session


def get_token() -> str:
    """Always re-reads .env so it picks up today's fresh token."""
    load_dotenv(ROOT_ENV, override=True)
    return os.getenv("KITE_ACCESS_TOKEN", "")


# ── Telegram ──────────────────────────────────────────────────────────────────

def send_telegram(message: str):
    if not TG_TOKEN or not TG_CHAT:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT, "text": message, "parse_mode": "HTML"},
            timeout=5,
        )
    except Exception as e:
        logger.warning(f"Telegram send failed: {e}")


def format_telegram_message(rec: dict) -> str:
    zone_type = rec.get("zone_type", "")
    yearly = rec.get("yearly_zone", {})
    quarterly = rec.get("quarterly_zone", {})
    signals = rec.get("signals", [])
    breakdown = rec.get("multi_timeframe_breakdown", {})

    return (
        f"🟢 <b>{rec['symbol']}</b> — {zone_type} Setup (3-Level)\n"
        f"\n"
        f"📌 <b>Entry</b>   ₹{rec['entry']}\n"
        f"🛑 <b>SL</b>      ₹{rec['sl']}\n"
        f"🎯 <b>Target</b>  ₹{rec['target']}\n"
        f"\n"
        f"📊 <b>R:R</b> {rec['rr_ratio']}x  |  <b>Edge Score</b> {rec['score']}/100\n"
        f"\n"
        f"<b>📈 Yearly Zone</b>\n"
        f"₹{yearly.get('zone_low','?')}–₹{yearly.get('zone_high','?')} | Strength {yearly.get('strength','?')}x\n"
        f"\n"
        f"<b>📊 Quarterly Zone</b>\n"
        f"₹{quarterly.get('zone_low','?')}–₹{quarterly.get('zone_high','?')} | Strength {quarterly.get('strength','?')}x\n"
        f"\n"
        f"<b>Breakdown:</b> Yearly {breakdown.get('yearly_score',0)}pts + Quarterly {breakdown.get('quarterly_score',0)}pts + Alignment {breakdown.get('alignment_bonus',0)}pts\n"
        f"\n"
        f"✅ {chr(10).join(signals[:3])}\n"
        f"\n"
        f"⚠️ Not financial advice. Define risk before entry."
    )


# ── Scan callback ─────────────────────────────────────────────────────────────

def do_scan():
    from kiteconnect import KiteConnect
    token = get_token()
    if not token:
        raise RuntimeError("Access token missing in .env — run generate_token.py first")
    kite = KiteConnect(api_key=API_KEY)
    kite.set_access_token(token)
    wl_mode = not is_market_open()
    return screen_stocks(kite, NIFTY200_SYMBOLS, top_n=7, watchlist_mode=wl_mode)


async def on_scan_complete():
    """Called after each scan — saves watchlist + sends summary to Telegram."""
    global _last_sent
    cache = get_cache()
    recs  = cache.get("recommendations", [])

    # Save as watchlist for entry monitor
    if recs:
        save_watchlist(recs)

    new_ones = [r for r in recs if r["symbol"] not in _last_sent]
    if not new_ones:
        return

    now_str  = datetime.now(IST).strftime("%H:%M IST")
    mkt_open = is_market_open()

    header = (
        f"📡 <b>{'Live Scan' if mkt_open else 'Watchlist for Tomorrow'}</b> — {now_str}\n"
        f"{len(recs)} GTF demand zone setup(s) found in Nifty 200\n"
        f"{'Monitoring for entry candles every 2 min...' if mkt_open else 'Alert will fire when entry candle forms at open'}"
    )
    send_telegram(header)

    for rec in new_ones[:5]:
        send_telegram(format_telegram_message(rec))
        _last_sent.add(rec["symbol"])

    if len(_last_sent) > 20:
        _last_sent = set(r["symbol"] for r in recs)


def do_entry_monitor():
    """Called every 2 min by scheduler — checks for live confirmation candles."""
    from kiteconnect import KiteConnect
    token = get_token()
    if not token:
        return
    kite = KiteConnect(api_key=API_KEY)
    kite.set_access_token(token)
    triggered = check_watchlist_for_entries(
        kite, TG_TOKEN, TG_CHAT,
        auto_trade=AUTO_TRADE,
        trade_qty=AUTO_TRADE_QTY,
        max_orders_per_day=AUTO_TRADE_MAX_ORD,
    )
    if triggered:
        logger.info(f"Entry alerts fired: {triggered}")


# ── App startup ───────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler

    register_scan_callback(do_scan)
    register_post_scan_hook(on_scan_complete)
    register_entry_monitor(do_entry_monitor)

    # Load any saved watchlist from last evening scan
    load_watchlist()

    _scheduler = build_scheduler()
    _scheduler.start()

    token = get_token()
    if token:
        send_telegram(
            f"✅ <b>Stock Advisor started</b>\n"
            f"Scanning Nifty 200 every 5 min\n"
            f"Market hours: 9:30–11:30 and 13:30–14:45 IST\n"
            f"⚡ First scan: tap /scan or wait for 9:30 AM"
        )
        logger.info("Startup Telegram message sent")
    else:
        logger.warning("No access token in .env — run generate_token.py")

    yield
    _scheduler.shutdown(wait=False)


app = FastAPI(title="Stock Advisor", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    token = get_token()
    return {
        "status":           "ok",
        "token_set":        bool(token),
        "market_open":      is_market_open(),
        "good_time":        is_good_trading_time(),
        "time_ist":         datetime.now(IST).strftime("%H:%M:%S IST"),
        "last_scan":        get_cache()["last_scan"],
        "scan_count":       get_cache()["scan_count"],
    }


@app.post("/scan")
async def manual_scan():
    """Trigger a scan right now — bypasses market-hours check."""
    import asyncio
    from scheduler import _scan_callback, _cache as sc

    cb = _scan_callback
    if not cb:
        return {"error": "No scan callback registered"}

    sc["status"] = "scanning"
    sc["error"]  = None
    try:
        results = await asyncio.to_thread(cb)
        from datetime import datetime
        sc["recommendations"] = results
        sc["last_scan"]       = datetime.now(IST).strftime("%H:%M:%S IST")
        sc["scan_count"]     += 1
        sc["status"]          = "done"
        await on_scan_complete()
    except Exception as e:
        sc["status"] = "error"
        sc["error"]  = str(e)

    return {
        "recommendations": sc["recommendations"],
        "count":           len(sc["recommendations"]),
        "last_scan":       sc["last_scan"],
        "error":           sc["error"],
    }


@app.get("/latest")
def latest():
    cache = get_cache()
    return {
        "recommendations": cache["recommendations"],
        "count":           len(cache["recommendations"]),
        "last_scan":        cache["last_scan"],
        "market_open":      is_market_open(),
    }
