"""
Entry Monitor — runs every 2 minutes during market hours.
Checks watchlist stocks for GTF confirmation candles AT the demand zone.
Sends immediate Telegram alert when entry signal is detected.
Optionally places a real Zerodha order when AUTO_TRADE_ENABLED=true in .env

Confirmation signals (GTF):
  1. Bullish engulfing  — bearish prev candle fully engulfed by bullish candle
  2. Hammer / pin bar   — lower wick >= 2x body, closes bullish
  3. Bullish inside bar — inside bar closing in upper half (continuation)

All checked on 5min chart. Price must be AT or inside the demand zone.
"""
import logging
import time
from datetime import date, datetime, timedelta

import pandas as pd
import pytz
import requests

from kiteconnect import KiteConnect
from screener import build_token_map, check_confirmation, rsi, ema, atr
from watchlist import get_watchlist, mark_alerted, already_alerted

logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")

# ── Auto-trade daily state ─────────────────────────────────────────────────────
_trade_state: dict = {"date": None, "count": 0, "total_loss": 0.0}


def _send_telegram(tg_token: str, chat_id: str, msg: str):
    try:
        requests.post(
            f"https://api.telegram.org/bot{tg_token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"},
            timeout=5,
        )
    except Exception as e:
        logger.warning(f"Telegram failed: {e}")


def _entry_alert_message(stock: dict, candle_type: str, current_price: float,
                          rsi_val: float, vol_ratio: float) -> str:
    zone = stock.get("demand_zone", {})
    return (
        f"🚨 <b>ENTRY ALERT — {stock['symbol']}</b>\n"
        f"\n"
        f"✅ <b>{candle_type}</b> confirmed at {stock['zone_type']} demand zone\n"
        f"\n"
        f"📌 <b>Entry</b>   ₹{stock['entry']}\n"
        f"🛑 <b>SL</b>      ₹{stock['sl']}\n"
        f"🎯 <b>Target</b>  ₹{stock['target']}\n"
        f"\n"
        f"📊 R:R {stock['rr_ratio']}x  |  RSI {rsi_val:.0f}  |  Vol {vol_ratio:.1f}x avg\n"
        f"📉 Zone ₹{zone.get('zone_low','?')}–₹{zone.get('zone_high','?')}\n"
        f"\n"
        f"⚡ <b>Act now</b> — place buy order at ₹{stock['entry']}\n"
        f"🛑 Hard stop at ₹{stock['sl']} — do NOT move it\n"
        f"\n"
        f"⚠️ Not financial advice. Pre-define your risk."
    )


def _place_auto_order(
    kite: KiteConnect,
    symbol: str,
    entry: float,
    sl: float,
    target: float,
    quantity: int,
    tg_token: str,
    chat_id: str,
) -> bool:
    """Place a market buy order and send confirmation. Returns True if placed."""
    global _trade_state
    try:
        order_id = kite.place_order(
            tradingsymbol=symbol,
            exchange=kite.EXCHANGE_NSE,
            transaction_type=kite.TRANSACTION_TYPE_BUY,
            quantity=quantity,
            order_type=kite.ORDER_TYPE_MARKET,
            product=kite.PRODUCT_MIS,      # intraday (MIS)
            variety=kite.VARIETY_REGULAR,
        )
        _trade_state["count"] += 1
        msg = (
            f"🤖 <b>AUTO-TRADE PLACED — {symbol}</b>\n"
            f"Order ID: <code>{order_id}</code>\n"
            f"Qty: {quantity} shares | Entry ~₹{entry}\n"
            f"SL ₹{sl}  |  Target ₹{target}\n"
            f"Orders today: {_trade_state['count']}"
        )
        try:
            requests.post(
                f"https://api.telegram.org/bot{tg_token}/sendMessage",
                json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"},
                timeout=5,
            )
        except Exception:
            pass
        logger.info(f"AUTO-TRADE: {symbol} qty={quantity} order_id={order_id}")
        return True
    except Exception as e:
        logger.error(f"Auto-trade FAILED for {symbol}: {e}")
        try:
            requests.post(
                f"https://api.telegram.org/bot{tg_token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": f"⚠️ <b>Auto-trade FAILED</b> — {symbol}\n{e}",
                    "parse_mode": "HTML",
                },
                timeout=5,
            )
        except Exception:
            pass
        return False


def check_watchlist_for_entries(
    kite: KiteConnect,
    tg_token: str,
    chat_id: str,
    auto_trade: bool = False,
    trade_qty: int = 1,
    max_orders_per_day: int = 3,
) -> list[str]:
    """
    Checks every stock on the watchlist for a live entry confirmation.
    Returns list of symbols that triggered.
    Called every 2 minutes during market hours.
    """
    global _trade_state

    # Reset daily counter on new trading day
    today = date.today()
    if _trade_state["date"] != today:
        _trade_state = {"date": today, "count": 0, "total_loss": 0.0}

    watchlist = get_watchlist()
    if not watchlist:
        return []

    symbols   = [s["symbol"] for s in watchlist]
    token_map = build_token_map(kite, symbols)
    triggered = []
    to_date   = datetime.now()
    from_5m   = to_date - timedelta(days=2)

    for stock in watchlist:
        symbol = stock["symbol"]

        if already_alerted(symbol):
            continue   # already sent alert today — don't repeat

        itoken = token_map.get(symbol)
        if not itoken:
            continue

        try:
            raw_5m = kite.historical_data(itoken, from_5m, to_date, "5minute")
            if not raw_5m or len(raw_5m) < 5:
                continue

            df = pd.DataFrame(raw_5m)
            df.columns = [c.lower() for c in df.columns]

            zone     = stock["demand_zone"]
            z_low    = zone["zone_low"]
            z_high   = zone["zone_high"]

            confirmed, candle_type = check_confirmation(df, z_low, z_high)

            if not confirmed:
                continue

            # Extra filters to avoid false signals
            close_5     = df["close"]
            vol_5       = df["volume"]
            rsi_val     = rsi(close_5, 14).iloc[-1]
            avg_vol     = vol_5.iloc[-20:].mean()
            current_vol = df.iloc[-1]["volume"]
            vol_ratio   = current_vol / avg_vol if avg_vol > 0 else 1
            current_price = df.iloc[-1]["close"]

            # RSI must not be overbought
            if rsi_val > 72:
                logger.info(f"{symbol}: RSI {rsi_val:.0f} too high — skipping")
                continue

            # Decent volume (at least 1.2x avg — some activity at zone)
            if vol_ratio < 1.2:
                logger.info(f"{symbol}: low volume {vol_ratio:.1f}x — skipping")
                continue

            # All good — send alert
            msg = _entry_alert_message(stock, candle_type, current_price, rsi_val, vol_ratio)
            _send_telegram(tg_token, chat_id, msg)
            mark_alerted(symbol)
            triggered.append(symbol)
            logger.info(f"ENTRY ALERT sent: {symbol} — {candle_type}")

            # Auto-trade if enabled and daily limit not hit
            if auto_trade and _trade_state["count"] < max_orders_per_day:
                _place_auto_order(
                    kite, symbol,
                    entry=stock.get("entry", current_price),
                    sl=stock.get("sl", 0),
                    target=stock.get("target", 0),
                    quantity=trade_qty,
                    tg_token=tg_token,
                    chat_id=chat_id,
                )

        except Exception as e:
            logger.warning(f"Monitor error {symbol}: {e}")

        time.sleep(0.4)   # rate limit

    return triggered
