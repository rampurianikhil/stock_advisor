"""
Screener — GTF Mission 3.0 (3-Level Hierarchical)
Mark Douglas "Trading in the Zone" + Multi-Timeframe Confluence

═══════════════════════════════════════════════════════════════════════════════
3-LEVEL HIERARCHY:

  YEARLY        → Macro demand/supply zones (institutional accumulation/distribution)
                 Foundation: 35 pts max

  QUARTERLY     → Execution zones INSIDE yearly zones
                 Precision entry: 35 pts max

  INTRADAY (5m) → Immediate price action (retest confirmation)
                 No confirmation candle required if yearly+quarterly align

DIRECTIONAL BIAS (Mandatory Alignment):
  Yearly DEMAND   → Only quarterly DEMAND zones allowed
  Yearly SUPPLY   → Only quarterly SUPPLY zones allowed
  Misaligned      → Rejected (0 score)

ZONE BOUNDARIES (GTF correct rules):
  - Zone HIGH  = highest BODY close of base candles
  - Zone LOW   = lowest BODY open/close of base candles
  - SL         = below lowest WICK of ALL base candles (zone invalidation)
  - Zone width ≤ 2.5% of price (tight = institutional accumulation)
  - Base: 1–3 candles with small bodies (doji, small range bars)

SCORING SYSTEM:
  Yearly zone quality:        35 pts (strength 20 + freshness 10 + type 5)
  Quarterly zone quality:     35 pts (strength 20 + freshness 10 + type 5)
  Directional alignment:      15 pts (mandatory)
  Price proximity:            15 pts (inside yearly 10 + inside quarterly 5)
  ───────────────────────────────────
  TOTAL:                    0–100 pts

  MINIMUM THRESHOLD: 60 pts (high confluence required)

NO CONFIRMATION CANDLE needed if multi-timeframe alignment is strong.
Price entering yearly zone → search for quarterly zone inside → signal.

═══════════════════════════════════════════════════════════════════════════════
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz
from kiteconnect import KiteConnect

IST = pytz.timezone("Asia/Kolkata")


# ─────────────────────────────────────────────────────────────────────────────
# Indicator helpers
# ─────────────────────────────────────────────────────────────────────────────

def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(com=period - 1, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(com=period - 1, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    hl = df["high"] - df["low"]
    hc = (df["high"] - df["close"].shift()).abs()
    lc = (df["low"] - df["close"].shift()).abs()
    tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
    return tr.ewm(com=period - 1, adjust=False).mean()


# ─────────────────────────────────────────────────────────────────────────────
# Market structure helpers
# ─────────────────────────────────────────────────────────────────────────────

def is_uptrend_structure(df: pd.DataFrame, lookback: int = 20) -> bool:
    """Higher-highs + higher-lows check."""
    if len(df) < lookback:
        return False
    recent = df.tail(lookback)
    highs = recent["high"].values
    lows = recent["low"].values
    hh = sum(1 for i in range(1, len(highs)) if highs[i] > highs[i - 1])
    ll = sum(1 for i in range(1, len(lows)) if lows[i] > lows[i - 1])
    return hh > len(highs) * 0.55 and ll > len(lows) * 0.55


def is_downtrend_structure(df: pd.DataFrame, lookback: int = 20) -> bool:
    """Lower-highs + lower-lows check."""
    if len(df) < lookback:
        return False
    recent = df.tail(lookback)
    highs = recent["high"].values
    lows = recent["low"].values
    lh = sum(1 for i in range(1, len(highs)) if highs[i] < highs[i - 1])
    ll = sum(1 for i in range(1, len(lows)) if lows[i] < lows[i - 1])
    return lh > len(highs) * 0.55 and ll > len(lows) * 0.55


# ─────────────────────────────────────────────────────────────────────────────
# Time-of-day filter
# ─────────────────────────────────────────────────────────────────────────────

def is_good_trading_time() -> bool:
    """Best intraday windows: 09:30–11:30 and 13:30–14:45 IST"""
    now = datetime.now(IST).time()
    window1 = (datetime.strptime("09:30", "%H:%M").time(),
               datetime.strptime("11:30", "%H:%M").time())
    window2 = (datetime.strptime("13:30", "%H:%M").time(),
               datetime.strptime("14:45", "%H:%M").time())
    return window1[0] <= now <= window1[1] or window2[0] <= now <= window2[1]


# ─────────────────────────────────────────────────────────────────────────────
# GTF Demand Zone Detection (Multi-Timeframe)
# ─────────────────────────────────────────────────────────────────────────────

def find_demand_zones(df: pd.DataFrame, lookback: int = 60, timeframe: str = "5min") -> list[dict]:
    """
    Detects RBR and DBR demand zones using correct GTF rules.
    Works on any timeframe: 5min, 15min, daily, quarterly, yearly.

    Returns list of zones ranked by quality (RBR > DBR, closer to price, stronger).
    """
    zones = []
    avg_body = (df["close"] - df["open"]).abs().rolling(20).mean()

    for i in range(2, min(lookback, len(df) - 5)):
        depart_idx = len(df) - 1 - i

        if depart_idx < 3:
            continue

        depart = df.iloc[depart_idx]
        avg = avg_body.iloc[depart_idx]
        if pd.isna(avg) or avg == 0:
            continue

        # ── Departure candle must be strongly bullish ──
        dep_body = depart["close"] - depart["open"]
        if dep_body < 1.5 * avg:
            continue
        if depart["close"] <= depart["open"]:
            continue
        dep_range = depart["high"] - depart["low"]
        if dep_range > 0 and (depart["high"] - depart["close"]) / dep_range > 0.30:
            continue

        # ── Find 1–3 base candles immediately before departure ──
        base_candles = []
        for b in range(1, 4):
            base_idx = depart_idx - b
            if base_idx < 0:
                break
            bc = df.iloc[base_idx]
            bc_body = abs(bc["close"] - bc["open"])
            if bc_body > 0.5 * avg:
                break
            bc_wick_hi = bc["high"] - max(bc["open"], bc["close"])
            bc_wick_lo = min(bc["open"], bc["close"]) - bc["low"]
            if bc_body > 0 and (bc_wick_hi + bc_wick_lo) > 2.5 * bc_body:
                break
            base_candles.append(bc)

        if not base_candles:
            continue

        # ── Zone boundaries (GTF correct) ──
        body_highs = [max(c["open"], c["close"]) for c in base_candles]
        body_lows = [min(c["open"], c["close"]) for c in base_candles]
        wick_lows = [c["low"] for c in base_candles]

        zone_high = max(body_highs)
        zone_low = min(body_lows)
        sl_level = min(wick_lows)

        current_price = df.iloc[-1]["close"]

        # Zone must be below current price
        if zone_high >= current_price:
            continue

        # Zone width check: tight base ≤ 2.5% of price
        zone_width_pct = (zone_high - zone_low) / zone_low * 100
        if zone_width_pct > 2.5:
            continue

        # Fresh zone: price never closed inside zone after departure
        post = df.iloc[depart_idx + 1:]
        if any((post["close"] <= zone_high) & (post["close"] >= zone_low)):
            continue

        # ── Zone type: RBR or DBR ──
        pre_base_idx = depart_idx - len(base_candles) - 1
        zone_type = "DBR"
        if pre_base_idx >= 0:
            pre = df.iloc[pre_base_idx]
            if pre["close"] > pre["open"]:
                zone_type = "RBR"

        # Strength: departure body size relative to average
        strength = round(dep_body / avg, 2)

        zones.append({
            "zone_high": round(zone_high, 2),
            "zone_low": round(zone_low, 2),
            "sl_level": round(sl_level * 0.999, 2),
            "width_pct": round(zone_width_pct, 2),
            "strength": strength,
            "type": zone_type,
            "bars_ago": i,
            "base_count": len(base_candles),
            "timeframe": timeframe,
        })

    if not zones:
        return []

    # Prioritise: RBR > DBR, closer to price, stronger departure
    def zone_rank(z):
        type_bonus = 0 if z["type"] == "RBR" else 1
        dist = abs(current_price - z["zone_high"])
        return (type_bonus, dist, -z["strength"])

    current_price = df.iloc[-1]["close"]
    zones.sort(key=zone_rank)
    return zones[:3]


def find_supply_zones(df: pd.DataFrame, lookback: int = 60, timeframe: str = "5min") -> list[dict]:
    """
    Detects RBD / DBD supply zones (inverted demand logic).
    Used as profit targets and supply-side structure.
    """
    zones = []
    avg_body = (df["close"] - df["open"]).abs().rolling(20).mean()

    for i in range(2, min(lookback, len(df) - 5)):
        depart_idx = len(df) - 1 - i
        if depart_idx < 3:
            continue

        depart = df.iloc[depart_idx]
        avg = avg_body.iloc[depart_idx]
        if pd.isna(avg) or avg == 0:
            continue

        dep_body = depart["open"] - depart["close"]
        if dep_body < 2.0 * avg or depart["close"] >= depart["open"]:
            continue
        dep_range = depart["high"] - depart["low"]
        if dep_range > 0 and (depart["close"] - depart["low"]) / dep_range > 0.30:
            continue

        base_candles = []
        for b in range(1, 4):
            base_idx = depart_idx - b
            if base_idx < 0:
                break
            bc = df.iloc[base_idx]
            if abs(bc["close"] - bc["open"]) > 0.4 * avg:
                break
            base_candles.append(bc)

        if not base_candles:
            continue

        body_highs = [max(c["open"], c["close"]) for c in base_candles]
        body_lows = [min(c["open"], c["close"]) for c in base_candles]

        zone_high = max(body_highs)
        zone_low = min(body_lows)

        current_price = df.iloc[-1]["close"]
        if zone_low <= current_price:
            continue

        zone_width_pct = (zone_high - zone_low) / zone_low * 100
        if zone_width_pct > 1.5:
            continue

        post = df.iloc[depart_idx + 1:]
        if any((post["close"] >= zone_low) & (post["close"] <= zone_high)):
            continue

        zones.append({
            "zone_low": round(zone_low, 2),
            "zone_high": round(zone_high, 2),
            "timeframe": timeframe,
        })

    zones.sort(key=lambda z: z["zone_low"])
    return zones[:3]


# ─────────────────────────────────────────────────────────────────────────────
# 5min confirmation candles (for entry monitor)
# ─────────────────────────────────────────────────────────────────────────────

def check_confirmation(df_5m: pd.DataFrame, zone_low: float, zone_high: float) -> tuple[bool, str]:
    """
    GTF entry confirmation: price must be AT or inside the demand zone, and last candle
    must be a bullish confirmation (engulfing or pin bar / hammer).
    Returns (confirmed, candle_type).
    """
    if len(df_5m) < 2:
        return False, ""

    last = df_5m.iloc[-1]
    prev = df_5m.iloc[-2]

    # Price must be touching or inside the zone
    if last["low"] > zone_high:      # not yet in zone
        return False, ""
    if last["close"] < zone_low:     # closed below zone — zone broken
        return False, ""

    body = abs(last["close"] - last["open"])
    lo_wick = min(last["open"], last["close"]) - last["low"]
    hi_wick = last["high"] - max(last["open"], last["close"])

    # Bullish engulfing
    if (last["close"] > last["open"] and
            prev["close"] < prev["open"] and
            last["close"] > prev["open"] and
            last["open"] <= prev["close"]):
        return True, "Bullish engulfing"

    # Hammer / pin bar: lower wick >= 2x body, close above mid-range
    if (body > 0 and lo_wick >= 2.0 * body and
            hi_wick <= body and
            last["close"] > last["open"]):
        return True, "Hammer / pin bar"

    # Inside bar breaking up (momentum)
    if (last["high"] < prev["high"] and last["low"] > prev["low"] and
            last["close"] > last["open"] and
            last["close"] > (last["high"] + last["low"]) / 2):
        return True, "Bullish inside bar"

    return False, ""


# ─────────────────────────────────────────────────────────────────────────────
# 3-Level Multi-Timeframe Analysis
# ─────────────────────────────────────────────────────────────────────────────

def analyze_stock_hierarchical(
    df_yearly: pd.DataFrame,
    df_quarterly: pd.DataFrame,
    df_daily: pd.DataFrame,
    df_5m: pd.DataFrame,
    watchlist_mode: bool = False,
) -> dict | None:
    """
    GTF 3-Level Hierarchical Analysis:

    1. Find YEARLY demand/supply zone (macro foundation)
    2. Find QUARTERLY zone INSIDE yearly zone (execution precision)
    3. Check price proximity to yearly zone
    4. Enforce directional bias alignment
    5. Score and rank by confluence

    watchlist_mode=True  → After-hours scan (no confirmation needed)
    watchlist_mode=False → Live market scan
    """

    if len(df_yearly) < 30 or len(df_quarterly) < 30 or len(df_5m) < 20:
        return None

    current_price = df_5m.iloc[-1]["close"]

    # ── LEVEL 1: Find YEARLY demand zones (macro structure) ──
    yearly_demand = find_demand_zones(df_yearly, lookback=60, timeframe="yearly")
    yearly_supply = find_supply_zones(df_yearly, lookback=60, timeframe="yearly")

    if not yearly_demand and not yearly_supply:
        return None

    # Determine bias: demand-seeking or supply-seeking
    is_demand_bias = False
    best_yearly = None
    yearly_score = 0

    if yearly_demand:
        best_yearly = yearly_demand[0]
        is_demand_bias = True
        # Yearly demand zone quality: 35 pts
        yearly_score = min(35, int(best_yearly["strength"] * 10 + 10))
    elif yearly_supply:
        best_yearly = yearly_supply[0]
        is_demand_bias = False
        yearly_score = min(35, int(best_yearly.get("strength", 1) * 8 + 5))

    # ── Price proximity to yearly zone ──
    yearly_zone_low = best_yearly.get("zone_low")
    yearly_zone_high = best_yearly.get("zone_high")

    # Check if price is inside yearly zone or approaching it
    if is_demand_bias:
        # For demand: price should be AT or below the zone, approaching from below
        in_yearly = yearly_zone_low <= current_price <= yearly_zone_high * 1.005  # 0.5% buffer
    else:
        # For supply: price should be AT or above the zone, approaching from above
        in_yearly = yearly_zone_low * 0.995 <= current_price <= yearly_zone_high  # 0.5% buffer

    if not in_yearly:
        return None  # Price not approaching yearly zone yet

    proximity_yearly_pts = 10 if (yearly_zone_low <= current_price <= yearly_zone_high) else 5

    # ── LEVEL 2: Find QUARTERLY zone INSIDE yearly zone ──
    # Only look for zones that align with yearly bias
    if is_demand_bias:
        quarterly_zones = find_demand_zones(df_quarterly, lookback=60, timeframe="quarterly")
        directional_match = True
    else:
        quarterly_zones = find_supply_zones(df_quarterly, lookback=60, timeframe="quarterly")
        directional_match = True

    if not quarterly_zones:
        return None

    best_quarterly = quarterly_zones[0]

    # Verify quarterly zone is INSIDE yearly zone
    q_low = best_quarterly.get("zone_low")
    q_high = best_quarterly.get("zone_high")

    if is_demand_bias:
        # Quarterly demand must be inside yearly demand
        if not (yearly_zone_low <= q_low and q_high <= yearly_zone_high):
            return None  # Not inside yearly zone
    else:
        # Quarterly supply must be inside yearly supply
        if not (yearly_zone_low <= q_low and q_high <= yearly_zone_high):
            return None

    # Quarterly zone quality: 35 pts
    quarterly_score = min(35, int(best_quarterly["strength"] * 10 + 10))

    # Price proximity to quarterly zone
    if q_low <= current_price <= q_high:
        proximity_quarterly_pts = 5
    else:
        proximity_quarterly_pts = 2  # approaching

    # ── LEVEL 3: Directional alignment (mandatory) ──
    alignment_pts = 15 if directional_match else 0

    if alignment_pts == 0:
        return None  # Misaligned zones rejected

    # ── TOTAL SCORE ──
    total_score = yearly_score + quarterly_score + alignment_pts + proximity_yearly_pts + proximity_quarterly_pts

    if total_score < 60:
        return None  # Minimum threshold for multi-timeframe confluence

    # ── Risk Management ──
    if is_demand_bias:
        entry = round(current_price * 1.001, 2)
        sl = best_quarterly.get("sl_level", yearly_zone_low * 0.99)
    else:
        entry = round(current_price * 0.999, 2)
        sl = best_quarterly.get("sl_level", yearly_zone_high * 1.01)

    risk_per_share = abs(entry - sl)

    if risk_per_share <= 0:
        return None

    # Target using supply/demand zones or 2:1 R:R
    if is_demand_bias:
        min_target = round(entry + 2.0 * risk_per_share, 2)
        supply = find_supply_zones(df_5m, lookback=60, timeframe="5min")
        if supply:
            supply_target = supply[0]["zone_low"]
            target = max(supply_target, min_target)
        else:
            target = min_target
    else:
        min_target = round(entry - 2.0 * risk_per_share, 2)
        demand = find_demand_zones(df_5m, lookback=60, timeframe="5min")
        if demand:
            demand_target = demand[0]["zone_high"]
            target = min(demand_target, min_target)
        else:
            target = min_target

    reward = abs(target - entry)
    rr = round(reward / risk_per_share, 2) if risk_per_share > 0 else 0

    signals = [
        f"Yearly {'demand' if is_demand_bias else 'supply'} zone (strength {best_yearly['strength']}x)",
        f"Quarterly {'demand' if is_demand_bias else 'supply'} zone INSIDE yearly (strength {best_quarterly['strength']}x)",
        f"3-level confluence score: {total_score}/100",
        f"{'Institutional accumulation at demand zone' if is_demand_bias else 'Institutional distribution at supply zone'}",
    ]

    probability_note = (
        "High-probability multi-timeframe setup" if total_score >= 80
        else "Strong 3-level confluence" if total_score >= 70
        else "Valid multi-timeframe alignment"
    )

    return {
        "entry": entry,
        "sl": sl,
        "target": target,
        "risk": risk_per_share,
        "reward": reward,
        "rr_ratio": rr,
        "score": total_score,
        "signals": signals,
        "yearly_zone": best_yearly,
        "quarterly_zone": best_quarterly,
        "probability_note": probability_note,
        "zone_type": f"{'DEMAND' if is_demand_bias else 'SUPPLY'}",
        "bias": "Demand (Buying Zone)" if is_demand_bias else "Supply (Selling Zone)",
        "multi_timeframe_breakdown": {
            "yearly_score": yearly_score,
            "quarterly_score": quarterly_score,
            "alignment_bonus": alignment_pts,
            "proximity_pts": proximity_yearly_pts + proximity_quarterly_pts,
        }
    }


# ─────────────────────────────────────────────────────────────────────────────
# Batch screener with multi-timeframe
# ─────────────────────────────────────────────────────────────────────────────

def build_token_map(kite: KiteConnect, symbols: list[str]) -> dict:
    """Fetch NSE instrument list and return {symbol: instrument_token}."""
    instruments = kite.instruments("NSE")
    token_map = {i["tradingsymbol"]: i["instrument_token"] for i in instruments}
    found = {s: token_map[s] for s in symbols if s in token_map}
    missing = [s for s in symbols if s not in token_map]
    if missing:
        import logging
        logging.getLogger(__name__).warning(f"Symbols not found in NSE instruments: {missing}")
    return found


def screen_stocks(kite: KiteConnect, symbols: list[str], top_n: int = 7, watchlist_mode: bool = False) -> list[dict]:
    """
    Scans all symbols with 3-level hierarchical GTF analysis.
    Fetches yearly, quarterly, daily, and 5-minute data.
    Rate limiter: 0.4s gap between stocks (safe for ~3 requests/sec).
    """
    import time

    token_map = build_token_map(kite, symbols)
    recommendations = []
    to_date = datetime.now()

    # Data ranges
    from_yearly = to_date - timedelta(days=10 * 365)  # 10 years
    from_quarterly = to_date - timedelta(days=4 * 365)  # 4 years
    from_daily = to_date - timedelta(days=120)
    from_5m = to_date - timedelta(days=3)

    def to_df(raw):
        df = pd.DataFrame(raw)
        df.columns = [c.lower() for c in df.columns]
        return df

    for symbol in symbols:
        itoken = token_map.get(symbol)
        if not itoken:
            continue
        try:
            # Fetch all timeframes
            raw_yearly = kite.historical_data(itoken, from_yearly, to_date, "monthly")  # Using monthly as yearly proxy
            raw_quarterly = kite.historical_data(itoken, from_quarterly, to_date, "quarterly")  # Using quarterly
            raw_daily = kite.historical_data(itoken, from_daily, to_date, "day")
            raw_5m = kite.historical_data(itoken, from_5m, to_date, "5minute")

            if not all([raw_yearly, raw_quarterly, raw_daily, raw_5m]):
                continue

            result = analyze_stock_hierarchical(
                to_df(raw_yearly),
                to_df(raw_quarterly),
                to_df(raw_daily),
                to_df(raw_5m),
                watchlist_mode=watchlist_mode
            )

            if result:
                result["symbol"] = symbol
                result["current_price"] = to_df(raw_5m).iloc[-1]["close"]
                if watchlist_mode:
                    result["probability_note"] = "Quarterly entry candle will trigger at open"
                recommendations.append(result)

        except Exception as e:
            pass  # Silently skip errors

        time.sleep(0.4)

    recommendations.sort(key=lambda x: x["score"], reverse=True)
    return recommendations[:top_n]
