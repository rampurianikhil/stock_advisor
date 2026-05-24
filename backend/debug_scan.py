import time
from kiteconnect import KiteConnect
from screener import find_demand_zones, analyze_stock, build_token_map
from datetime import datetime, timedelta
import pandas as pd

API_KEY = "tdyg9ghlw9bfkzap"
ENV_FILE = r'C:\Users\rampu\Downloads\env_and_token_generator\.env'

token = ""
with open(ENV_FILE) as f:
    for line in f:
        if line.startswith("KITE_ACCESS_TOKEN="):
            token = line.strip().split("=", 1)[1]
            break

kite = KiteConnect(api_key=API_KEY)
kite.set_access_token(token)
print(f"Connected as: {kite.profile()['user_name']}\n")

TEST = [
    'RELIANCE','TCS','HDFCBANK','ICICIBANK','SBIN','INFY','LT',
    'AXISBANK','BAJFINANCE','TATAMOTORS','MARUTI','TITAN',
    'HINDUNILVR','WIPRO','KOTAKBANK','ITC','NTPC','ADANIPORTS',
    'BHARTIARTL','BAJAJFINSV'
]

print("Fetching instrument tokens...")
token_map = build_token_map(kite, TEST)
print(f"Tokens resolved: {len(token_map)}/{len(TEST)}\n")

to_date = datetime.now()

print(f"{'Symbol':<15} {'Price':>8}  {'Zones':>5}  {'Type':>4}  {'Zone':>18}  {'Dist%':>6}  Result")
print("-" * 82)

for symbol in TEST:
    itoken = token_map.get(symbol)
    if not itoken:
        print(f"{symbol:<15} not found in NSE instruments")
        continue
    try:
        raw_d   = kite.historical_data(itoken, to_date-timedelta(days=120), to_date, 'day')
        raw_15m = kite.historical_data(itoken, to_date-timedelta(days=12),  to_date, '15minute')
        raw_5m  = kite.historical_data(itoken, to_date-timedelta(days=3),   to_date, '5minute')

        def to_df(r):
            df = pd.DataFrame(r)
            df.columns = [c.lower() for c in df.columns]
            return df

        df_d, df_15, df_5 = to_df(raw_d), to_df(raw_15m), to_df(raw_5m)
        price = df_5.iloc[-1]['close']
        zones = find_demand_zones(df_15, lookback=80)

        if not zones:
            print(f"{symbol:<15} {price:>8.1f}  {'0':>5}  {'—':>4}  {'no zones':>18}  {'—':>6}")
        else:
            z    = zones[0]
            dist = (price - z['zone_high']) / price * 100
            result = analyze_stock(df_d, df_15, df_5)
            res = "*** SETUP FOUND ***" if result else f"dist {dist:.1f}% away"
            print(f"{symbol:<15} {price:>8.1f}  {len(zones):>5}  {z['type']:>4}  Rs{z['zone_low']:.0f}-{z['zone_high']:.0f}  {dist:>5.1f}%  {res}")

    except Exception as e:
        print(f"{symbol:<15} ERROR: {str(e)[:60]}")

    time.sleep(0.5)

print("\nDone.")
