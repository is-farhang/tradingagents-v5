"""Independent intraday demo analysis only; never submits or closes orders."""
import json, time, math
from pathlib import Path
import requests
MODEL='ta-qwen3-cloud'
SYSTEM='''You are an intraday decision agent. Use only supplied broker M5 and M15 closed candles, current bid/ask and observed demo outcomes. Consider technical momentum, market structure, execution spread/risk and past outcomes; missing news and macro data are unknown. Past outcomes are not verified signal reasoning. No daily or multi-month strategy. Choose BUY or SELL only for immediate intraday entry, otherwise HOLD. Return only JSON with action, sl, tp, reason. For BUY/SELL give absolute broker prices, SL and TP on correct sides of executable price, respecting spread and minimum stop distance. For HOLD use null levels. No conditional entries. Aim for a trade managed on the selected timeframe, not a guarantee of duration. Never invent evidence.'''

def validate(d,m):
    if not isinstance(d,dict) or set(d)!={'action','sl','tp','reason'} or not isinstance(d['reason'],str): raise ValueError('invalid schema')
    a=d['action']; sl=d['sl']; tp=d['tp']
    if a=='HOLD' and sl is None and tp is None: return d
    if a not in ('BUY','SELL') or any(type(x) not in (float,int) or not math.isfinite(x) or x<=0 for x in (sl,tp)): raise ValueError('invalid action or prices')
    bid,ask=m['bid'],m['ask']; gap=max(m['point'],m['point']*m['stops_level'])
    if a=='BUY' and not (sl<=bid-gap and tp>=ask+gap): raise ValueError('BUY levels invalid')
    if a=='SELL' and not (tp<=bid-gap and sl>=ask+gap): raise ValueError('SELL levels invalid')
    return d


SYSTEM = """
You are an independent intraday trading analyst.
Analyze supplied M5 and M15 closed candles,
current broker prices and past trade outcomes.

Return JSON only:
action: BUY, SELL or HOLD
sl: positive stop-loss DISTANCE in price units
tp: positive take-profit DISTANCE in price units
reason: explanation

SL and TP are distances, NOT absolute prices.
Choose distances based on market structure,
volatility, spread and broker minimum distance.
For HOLD return null for both sl and tp.
Never force an entry.
"""

original_validate = validate

def convert_levels(d, m):
    if d.get("action") == "HOLD":
        return original_validate(d, m)

    action = d.get("action")
    if action not in ("BUY", "SELL"):
        raise ValueError("Invalid action")

    sl = d.get("sl")
    tp = d.get("tp")

    if any(
        type(x) not in (int, float)
        or not math.isfinite(x)
        or x <= 0
        for x in (sl, tp)
    ):
        raise ValueError("Invalid distances")

    bid = m["bid"]
    ask = m["ask"]
    point = m["point"]
    gap = max(point, point * m["stops_level"])

    if sl < ask - bid + gap or tp < gap:
        raise ValueError("Distance too small")

    result = dict(d)

    if action == "BUY":
        result["sl"] = math.floor(
            (ask-sl)/point
        ) * point
        result["tp"] = math.ceil(
            (ask+tp)/point
        ) * point
    else:
        result["sl"] = math.ceil(
            (bid+sl)/point
        ) * point
        result["tp"] = math.floor(
            (bid-tp)/point
        ) * point

    result = original_validate(result, m)
    return result


previous_convert = convert_levels

# Independent risk-validation limits
MAX_SL_ATR = 3.0
MAX_TP_ATR = 6.0

def calculate_atr(m):
    bars = m["bars"]["M5"]
    if len(bars) < 15:
        raise ValueError("Insufficient ATR candles")

    tr = []

    for previous, current in zip(bars[-15:-1], bars[-14:]):
        high = float(current[2])
        low = float(current[3])
        close = float(previous[4])

        tr.append(max(
            high-low,
            abs(high-close),
            abs(low-close)
        ))

    atr = sum(tr) / len(tr)

    if not math.isfinite(atr) or atr <= 0:
        raise ValueError("Invalid ATR")

    return atr

def convert_levels(d, m):

    if d.get("action") == "HOLD":
        return previous_convert(d, m)

    atr = calculate_atr(m)

    for key, limit in (
        ("sl", MAX_SL_ATR),
        ("tp", MAX_TP_ATR)
    ):
        value = d.get(key)

        if type(value) not in (int, float):
            raise ValueError("Invalid distance")

        if not math.isfinite(value) or value <= 0:
            raise ValueError("Invalid distance")

        if value > atr * limit:
            raise ValueError(
                f"{key.upper()} exceeds ATR limit"
            )

    result = previous_convert(d, m)

    print(
        "ATR:", round(atr, 5),
        "| ACTION:", result["action"],
        "| SL:", result["sl"],
        "| TP:", result["tp"],
        flush=True
    )

    return result

def fresh(m,tf,now):
    seconds={'M5':300,'M15':900}[tf]
    if not 0<=now-m['observed']<=40 or not 0<=now-m['tick_time']<=90: return False
    if not 0<m['bid']<=m['ask']: return False
    for label,sec in [('M5',300),('M15',900)]:
        bars=m['bars'].get(label,[])
        if len(bars)<30 or not 0<=now-(bars[-1][0]+sec)<sec+30: return False
        if any(b[0]+sec>now for b in bars): return False
    return True

def run(url,token,symbols=('XAUUSD',),tf='M5',continuous=False):
    seconds={'M5':300,'M15':900}[tf]
    assert url.startswith('https://') and len(token)>=32
    session=requests.Session(); session.headers['Authorization']='Bearer '+token
    seen=set()
    def get(path,s):
        r=session.get(url.rstrip('/')+path,params={'symbol':s},timeout=15);r.raise_for_status();return r.json()
    while True:
        for s in symbols:
            try:
                m=get('/market',s); now=time.time()
                if not fresh(m,tf,now): print(s,'WAIT: market closed/stale or insufficient candles',flush=True);continue
                bar=m['bars'][tf][-1][0]; key=(s,tf,bar)
                if key in seen: continue
                seen.add(key)
                outcomes=get('/memory',s)['outcomes']
                payload={'timeframe':tf,'market':m,'observed_closed_demo_outcomes':outcomes}
                print(s,tf,'CLOSED BAR',bar,'MEMORY OUTCOMES',len(outcomes),flush=True)
                for attempt in range(3):
                    m = get('/market', s)

                    if not fresh(m, tf, time.time()):
                        raise ValueError('stale market data')

                    if m['bars'][tf][-1][0] != bar:
                        raise ValueError('candle changed')

                    payload['market'] = m
                    payload['atr_limits'] = {
                        'atr_m5': calculate_atr(m),
                        'max_sl_distance': calculate_atr(m)*3,
                        'max_tp_distance': calculate_atr(m)*6
                    }

                    bid, ask = m['bid'], m['ask']
                    gap = max(m['point'],
                              m['point'] * m['stops_level'])

                    payload['valid_levels'] = {
                        'BUY_SL_max': bid-gap,
                        'BUY_TP_min': ask+gap,
                        'SELL_SL_min': ask+gap,
                        'SELL_TP_max': bid-gap
                    }

                    try:
                        r = requests.post(
                            'http://127.0.0.1:11434/api/chat',
                            json={
                                'model': MODEL,
                                'stream': False,
                                'format': 'json',
                                'options': {
                                    'temperature': 0,
                                    'num_predict': 512
                                },
                                'messages': [
                                    {'role': 'system',
                                     'content': SYSTEM},
                                    {'role': 'user',
                                     'content': json.dumps({
        **payload,
        'distance_units': 'price units',
        'minimum_sl_distance':
            m['ask']-m['bid']+gap,
        'minimum_tp_distance': gap
    })}
                                ]
                            },
                            timeout=90
                        )
                        r.raise_for_status()
                        d = convert_levels(
                            json.loads(r.json()['message']['content']),
                            m
                        )

                        latest = get('/market', s)

                        if not fresh(latest, tf, time.time()):
                            raise ValueError('stale quote')

                        if latest['bars'][tf][-1][0] != bar:
                            raise ValueError('decision expired')

                        validate(d, latest)
                        break

                    except ValueError as e:
                        print(s, 'RETRY', attempt+1, str(e),
                              flush=True)
                        payload['previous_error'] = str(e)
                        if attempt == 2:
                            raise

                record={'symbol':s,'timeframe':tf,'bar':bar,'time':time.time(),'memory_count':len(outcomes),'decision':d,'mode':'DRY RUN'}
                with Path('/content/intraday_decisions.jsonl').open('a') as f: f.write(json.dumps(record)+'\n')
                print('DRY RUN',json.dumps(record,indent=2),flush=True)
            except Exception as e: print(s,'SKIP',type(e).__name__,str(e),flush=True)
        if not continuous: break
        time.sleep(10)
