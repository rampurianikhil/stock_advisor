"""
Background scheduler — scans Nifty 200 every 5 minutes during market hours.
Market hours: Mon–Fri, 09:15–15:30 IST
Results are cached and served instantly to the mobile app via /latest endpoint.
"""

import asyncio
import logging
from datetime import datetime
import pytz

from apscheduler.schedulers.asyncio import AsyncIOScheduler

logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")

# ── Shared state (module-level cache) ────────────────────────────────────────
_cache: dict = {
    "recommendations": [],
    "last_scan": None,          # datetime in IST
    "next_scan": None,          # datetime in IST
    "scan_count": 0,
    "status": "idle",           # idle | scanning | done | error
    "error": None,
}

# Callback set by main.py so scheduler can call screen_stocks
_scan_callback = None


def get_cache() -> dict:
    return _cache


def register_scan_callback(fn):
    global _scan_callback
    _scan_callback = fn


def is_market_open() -> bool:
    now = datetime.now(IST)
    if now.weekday() >= 5:          # Saturday / Sunday
        return False
    market_open  = now.replace(hour=9,  minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now <= market_close


_post_scan_hook = None   # set by main.py to trigger Telegram


def register_post_scan_hook(fn):
    global _post_scan_hook
    _post_scan_hook = fn


async def run_scan():
    global _cache
    if _scan_callback is None:
        return
    if not is_market_open():
        _cache["status"] = "idle"
        return

    _cache["status"] = "scanning"
    _cache["error"] = None
    try:
        results = await asyncio.to_thread(_scan_callback)
        now_ist = datetime.now(IST)
        _cache["recommendations"] = results
        _cache["last_scan"] = now_ist.strftime("%H:%M:%S IST")
        _cache["scan_count"] += 1
        _cache["status"] = "done"
        logger.info(f"Scan #{_cache['scan_count']} complete — {len(results)} setups found")
        if _post_scan_hook:
            await _post_scan_hook()
    except Exception as e:
        _cache["status"] = "error"
        _cache["error"] = str(e)
        logger.error(f"Scan failed: {e}")


_entry_monitor_callback = None


def register_entry_monitor(fn):
    global _entry_monitor_callback
    _entry_monitor_callback = fn


async def run_entry_monitor():
    """Runs every 2 min during market hours — checks for live entry confirmations."""
    if not is_market_open():
        return
    if _entry_monitor_callback:
        await asyncio.to_thread(_entry_monitor_callback)


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=IST)

    # Full scan every 5 min (updates watchlist)
    scheduler.add_job(
        run_scan,
        trigger="cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute="*/5",
        second=30,
        id="market_scan",
        replace_existing=True,
        misfire_grace_time=60,
    )

    # Entry monitor every 2 min (checks confirmation candles on watchlist)
    scheduler.add_job(
        run_entry_monitor,
        trigger="cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute="*/2",
        second=45,
        id="entry_monitor",
        replace_existing=True,
        misfire_grace_time=30,
    )

    return scheduler
