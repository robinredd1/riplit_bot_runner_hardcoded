import time, sys, datetime as dt
import pandas as pd
import requests
from alpaca_trade_api import REST
from alpaca_trade_api.rest import TimeFrame

import config

api = REST(key_id=config.APCA_API_KEY_ID,
           secret_key=config.APCA_API_SECRET_KEY,
           base_url=config.APCA_PAPER_BASE_URL)

def finnhub_quote(symbol: str):
    try:
        url = f"https://finnhub.io/api/v1/quote?symbol={symbol}&token={config.FINNHUB_API_KEY}"
        r = requests.get(url, timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print("Finnhub error:", e)
    return None

def get_position_qty(symbol: str) -> float:
    try:
        pos = api.get_position(symbol)
        return float(pos.qty)
    except Exception:
        return 0.0

def get_cash() -> float:
    acct = api.get_account()
    return float(acct.cash)

def place_buy(symbol: str, notional: float):
    last = float(api.get_latest_trade(symbol).price)
    qty = max(1, int(notional / last))
    api.submit_order(symbol=symbol, qty=qty, side="buy", type="market", time_in_force="day")
    print(f"[BUY] {symbol} qty={qty} @~{last}")

def place_sell_all(symbol: str):
    qty = get_position_qty(symbol)
    if qty <= 0: return
    api.submit_order(symbol=symbol, qty=qty, side="sell", type="market", time_in_force="day")
    print(f"[SELL] {symbol} qty={qty}")

def bars_closes(symbol: str, limit: int):
    bars = api.get_bars(symbol, TimeFrame.Minute, limit=limit)
    return [b.c for b in bars]

def run():
    print("Replit SMA bot running (hard-coded keys). Press Ctrl+C to stop.")
    print("Symbols:", config.SYMBOLS)
    while True:
        try:
            clock = api.get_clock()
            if not clock.is_open:
                print("Market closed. Sleeping 60s...")
                time.sleep(60)
                continue

            minutes_to_close = (clock.next_close - dt.datetime.now(dt.timezone.utc)).total_seconds()/60.0
            if minutes_to_close <= config.EOD_LIQUIDATE_MINUTES:
                for s in config.SYMBOLS:
                    if get_position_qty(s) > 0:
                        place_sell_all(s)
                time.sleep(config.POLL_SECONDS)
                continue

            open_count = sum(1 for s in config.SYMBOLS if get_position_qty(s) > 0)

            for s in config.SYMBOLS:
                closes = bars_closes(s, limit=max(config.SMA_SLOW, 60))
                if len(closes) < config.SMA_SLOW:
                    continue
                ser = pd.Series(closes)
                fast = ser.rolling(config.SMA_FAST).mean().iloc[-1]
                slow = ser.rolling(config.SMA_SLOW).mean().iloc[-1]
                prev_fast = ser.rolling(config.SMA_FAST).mean().iloc[-2]
                prev_slow = ser.rolling(config.SMA_SLOW).mean().iloc[-2]
                holding = get_position_qty(s) > 0

                if prev_fast <= prev_slow and fast > slow and not holding:
                    if open_count < config.MAX_POSITIONS and get_cash() >= config.DOLLAR_PER_TRADE:
                        place_buy(s, config.DOLLAR_PER_TRADE)
                        open_count += 1

                if prev_fast >= prev_slow and fast < slow and holding:
                    place_sell_all(s)

            time.sleep(config.POLL_SECONDS)
        except KeyboardInterrupt:
            print("Exiting...")
            break
        except Exception as e:
            print("Loop error:", e)
            time.sleep(config.POLL_SECONDS)

if __name__ == "__main__":
    run()
