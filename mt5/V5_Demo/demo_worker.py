
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import sys,json,time,math
from decimal import Decimal
import MetaTrader5 as mt5
BROKER_OFFSET = 7200

def broker_utc(timestamp):
    return int(timestamp) - BROKER_OFFSET

MAGIC=260529
LOTS={'XAUUSD': 0.1, 'EURUSD': 0.1, 'GBPUSD': 0.1, 'Wall Street 30': 0.1, 'XAGUSD': 0.1, 'USDJPY': 0.1, 'GBPJPY': 0.1, 'EURJPY': 0.1, 'AUDUSD': 0.1, 'USDCAD': 0.1, 'NVDA': 1.0, 'TSLA': 1.0, 'AAPL': 1.0}
def fail(s): raise RuntimeError(s)
def account():
 a=mt5.account_info()
 if not a or (a.login,a.server.lower(),a.currency,a.trade_mode,a.margin_mode)!=(int(os.environ["TA_V5_DEMO_ACCOUNT_ID"]),'metaquotes-demo','USD',mt5.ACCOUNT_TRADE_MODE_DEMO,mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING): fail('wrong account')
 return a

def execute(j,arm):
 a=account(); s=j['symbol']; d=j['decision']; side=d['action']; now=time.time()
 if s not in LOTS or side not in ('BUY','SELL') or j['timeframe']!='M5' or not 0<=now-j['time']<=30 or not 0<=now-(j['bar']+300)<300: fail('invalid or expired signal')
 positions=mt5.positions_get(); orders=mt5.orders_get()
 if positions is None or orders is None: fail('position/order data unavailable')
 broker_s='US30' if s=='Wall Street 30' else s
 i=mt5.symbol_info(broker_s); t=mt5.symbol_info_tick(broker_s)
 if not i or not t or not 0<=now-broker_utc(t.time)<=90 or not 0<t.bid<=t.ask: fail('quote unavailable')
 if i.trade_tick_size<=0 or i.point<=0: fail('invalid symbol increments')
 bars=mt5.copy_rates_from_pos(broker_s,mt5.TIMEFRAME_M5,0,81)
 if bars is None: fail('bars unavailable')
 closed=[b for b in bars if broker_utc(b['time'])+300<=now]
 if len(closed)<30 or broker_utc(closed[-1]['time'])!=j['bar']: fail('bar changed')
 atr=sum(max(float(b['high']-b['low']),abs(float(b['high']-p['close'])),abs(float(b['low']-p['close']))) for p,b in zip(closed[-15:-1],closed[-14:]))/14
 sl,tp=d['sl'],d['tp']; step=Decimal(str(i.trade_tick_size)); levels=[]
 for x in (sl,tp):
  if type(x) not in (float,int) or not math.isfinite(x) or x<=0: fail('invalid price')
  z=Decimal(str(round(x,i.digits)))
  if abs(float(z)-x)>i.point*1e-6 or z%step: fail('off tick grid')
  levels.append(float(z))
 sl,tp=levels; gap=max(i.point,i.point*i.trade_stops_level); price=t.ask if side=='BUY' else t.bid
 if not (sl<=t.bid-gap and tp>=t.ask+gap if side=='BUY' else tp<=t.bid-gap and sl>=t.ask+gap): fail('stop levels invalid now')
 if not math.isfinite(atr) or atr<=0 or abs(price-sl)>3*atr+i.point or abs(price-tp)>6*atr+i.point: fail('ATR bounds at execution')
 v=LOTS[s]
 if not i.volume_min<=v<=i.volume_max or abs(v/i.volume_step-round(v/i.volume_step))>1e-7: fail('invalid volume')
 if s=='Wall Street 30':
  if not i.filling_mode & 2: fail('IOC unavailable')
  filling=mt5.ORDER_FILLING_IOC
 else:
  if not i.filling_mode & 1: fail('FOK unavailable')
  filling=mt5.ORDER_FILLING_FOK
 typ=mt5.ORDER_TYPE_BUY if side=='BUY' else mt5.ORDER_TYPE_SELL
 req=dict(action=mt5.TRADE_ACTION_DEAL,symbol=broker_s,volume=v,type=typ,price=price,sl=sl,tp=tp,deviation=0,magic=MAGIC,comment=j['id'],type_time=mt5.ORDER_TIME_GTC,type_filling=filling)
 check=mt5.order_check(req)
 if check is None or check.retcode!=0: fail('order_check: '+str(check))
 if not arm: return {'status':'CHECK_ONLY','request':req}
 account(); positions=mt5.positions_get(); orders=mt5.orders_get()
 if positions is None or orders is None or time.time()-j['time']>30: fail('final guard')
 result=mt5.order_send(req)
 if (result is not None and result.retcode in (10016, 10018)
     and result.order == 0 and result.deal == 0
     and result.volume == 0):
     return {'status':'REJECTED','retcode':10018,'result':str(result)}
 if result is None or result.retcode!=mt5.TRADE_RETCODE_DONE: return {'status':'UNCERTAIN','result':str(result)}
 return {'status':'DONE','order':result.order,'deal':result.deal,'symbol':s,'action':side}

def main():
 if not mt5.initialize(r'C:\Program Files\MetaTrader 5\terminal64.exe'): fail(str(mt5.last_error()))
 try:
  account()
  if sys.argv[1]=='check': return {'status':'DEMO_HEDGING_OK'}
  return execute(json.loads(sys.argv[2]),sys.argv[1]=='send')
 finally: mt5.shutdown()
if __name__=='__main__':
 try: print('RESULT '+json.dumps(main()),flush=True)
 except Exception as e: print('RESULT '+json.dumps({'status':'REJECTED','error':str(e)}),flush=True)
