
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import json, os, time, datetime as dt
from pathlib import Path
import MetaTrader5 as mt5
BROKER_OFFSET = 7200

def broker_utc(timestamp):
    return int(timestamp) - BROKER_OFFSET


ROOT=Path(__file__).resolve().parent
SYMBOLS=('XAUUSD', 'EURUSD', 'GBPUSD', 'Wall Street 30', 'XAGUSD', 'USDJPY', 'GBPJPY', 'EURJPY', 'AUDUSD', 'USDCAD', 'NVDA', 'TSLA', 'AAPL')
while True:
    try:
        if not mt5.initialize(r"C:\Program Files\MetaTrader 5\terminal64.exe"): raise RuntimeError(str(mt5.last_error()))
        try:
            a=mt5.account_info()
            if not a or a.login!=int(os.environ["TA_V5_DEMO_ACCOUNT_ID"]) or a.server.lower()!='metaquotes-demo' or a.currency!='USD' or a.margin_mode!=mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING or a.trade_mode!=mt5.ACCOUNT_TRADE_MODE_DEMO: raise RuntimeError('Wrong demo account')
            now=time.time(); markets={}
            for s in SYMBOLS:
                broker_s='US30' if s=='Wall Street 30' else s
                if not mt5.symbol_select(broker_s,True): continue
                tick=mt5.symbol_info_tick(broker_s); info=mt5.symbol_info(broker_s)
                if tick is None or info is None: continue
                frames={}
                for label,tf,seconds in [('M5',mt5.TIMEFRAME_M5,300),('M15',mt5.TIMEFRAME_M15,900)]:
                    bars=mt5.copy_rates_from_pos(broker_s,tf,0,81)
                    if bars is None: continue
                    frames[label]=[[broker_utc(b['time']),float(b['open']),float(b['high']),float(b['low']),float(b['close']),int(b['tick_volume'])] for b in bars if broker_utc(b['time'])+seconds<=now][-80:]
                markets[s]={'tick_time':broker_utc(tick.time),'bid':tick.bid,'ask':tick.ask,'point':info.point,'digits':info.digits,'stops_level':info.trade_stops_level,'bars':frames}
            tmp=ROOT/'market.tmp'; tmp.write_text(json.dumps({'observed':now,'account':a.login,'markets':markets},allow_nan=False)); os.replace(tmp,ROOT/'market.json')
            print('MARKET UPDATE',len(markets),dt.datetime.now(dt.timezone.utc).isoformat(),flush=True)
        finally: mt5.shutdown()
    except Exception as e: print('RETRY',str(e),flush=True)
    time.sleep(10)
