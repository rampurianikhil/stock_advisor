from kiteconnect import KiteConnect
from screener import find_demand_zones, analyze_stock, build_token_map, check_confirmation, daily_trend_bullish, is_uptrend_structure
from datetime import datetime, timedelta
import pandas as pd, time

kite = KiteConnect(api_key='tdyg9ghlw9bfkzap')
kite.set_access_token('B1BvGXIEkeI5SiCY0zyJki0TnwiOev7R')

SYMBOLS = ['BAJFINANCE', 'AXISBANK']
token_map = build_token_map(kite, SYMBOLS)
to = datetime.now()

for sym in SYMBOLS:
    t = token_map[sym]
    df_d  = pd.DataFrame(kite.historical_data(t, to-timedelta(days=120), to, 'day'))
    df_15 = pd.DataFrame(kite.historical_data(t, to-timedelta(days=12),  to, '15minute'))
    df_5  = pd.DataFrame(kite.historical_data(t, to-timedelta(days=3),   to, '5minute'))
    for df in [df_d, df_15, df_5]:
        df.columns = [c.lower() for c in df.columns]

    price = df_5.iloc[-1]['close']
    zones = find_demand_zones(df_15, lookback=80)

    print(f"\n{'='*50}")
    print(f"  {sym} @ Rs{price:.1f}")
    print(f"{'='*50}")

    if not zones:
        print("  No demand zones found at all")
    else:
        z = zones[0]
        in_zone   = z['zone_low'] <= price <= z['zone_high'] * 1.003
        confirmed, ctype = check_confirmation(df_5, z['zone_low'], z['zone_high'])
        d_bull    = daily_trend_bullish(df_d)
        uptrend   = is_uptrend_structure(df_15, 30)

        ztype = z['type']
        zlo   = z['zone_low']
        zhi   = z['zone_high']
        sl    = z['sl_level']
        dist  = (price - zhi) / price * 100

        print(f"  Zone type  : {ztype}")
        print(f"  Zone range : Rs{zlo} - Rs{zhi}  (SL Rs{sl})")
        print(f"  Distance   : {dist:.2f}% from zone high")
        print(f"  In zone?   : {in_zone}")
        print(f"  Confirmed? : {confirmed} — {ctype}")
        print(f"  Daily bull : {d_bull}")
        print(f"  HH+HL str  : {uptrend}")
        print(f"  Last candle: O{df_5.iloc[-1]['open']:.1f} H{df_5.iloc[-1]['high']:.1f} L{df_5.iloc[-1]['low']:.1f} C{df_5.iloc[-1]['close']:.1f}")
        print(f"  Prev candle: O{df_5.iloc[-2]['open']:.1f} H{df_5.iloc[-2]['high']:.1f} L{df_5.iloc[-2]['low']:.1f} C{df_5.iloc[-2]['close']:.1f}")

        result = analyze_stock(df_d, df_15, df_5)
        print(f"\n  FINAL RESULT: {'SETUP FOUND - Score ' + str(result['score']) if result else 'FILTERED OUT'}")
        if not result:
            # show what blocked it
            if not in_zone:
                print(f"  BLOCKED BY: price not in zone (dist {dist:.2f}%)")
            elif not confirmed:
                print(f"  BLOCKED BY: no confirmation candle (market closed)")
            elif not d_bull and ztype == 'DBR':
                print(f"  BLOCKED BY: daily trend not bullish for DBR")
            else:
                print(f"  BLOCKED BY: score < 55 or other filter")

    time.sleep(0.5)
