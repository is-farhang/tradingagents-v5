import os

import json, re, time, math
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
HOME=Path.home()
SNAP=Path(__file__).resolve().parent.parent/'live_history.json'
LOGS=HOME/'Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/MQL5/logs'

def outcomes(snapshot, evidence, symbol, now=None):
    now=time.time() if now is None else now
    if (snapshot['account'],snapshot['server'].lower(),snapshot['currency'])!=(int(os.environ["TA_V5_LEGACY_DEMO_ACCOUNT_ID"]),'deriv-demo','AED'):
        raise ValueError('wrong demo account')
    observed=datetime.fromisoformat(snapshot['updated_utc']).timestamp()
    if not 0<=now-observed<=90: raise ValueError('stale snapshot')
    groups=defaultdict(list)
    for d in snapshot['deals']:
        if d['position_id']: groups[d['position_id']].append(d)
    live={p['identifier'] for p in snapshot['positions']}
    result=[]
    for pid, ds in groups.items():
        if pid in live: continue
        ins=[d for d in ds if d['entry']==0]
        outs=[d for d in ds if d['entry']==1]
        if len(ins)!=1 or not outs or len(ds)!=len(ins)+len(outs): continue
        a=ins[0]; side={0:'BUY',1:'SELL'}.get(a['type'])
        if not side or a['symbol'].upper()!=symbol.upper() or a['magic']!=260115: continue
        if (a['order'],symbol.upper(),side) not in evidence: continue
        if len({d['ticket'] for d in ds})!=len(ds): continue
        if any(d['symbol']!=a['symbol'] or d['type']!=1-a['type'] or d['time_msc']<a['time_msc'] for d in outs): continue
        if not math.isclose(sum(d['volume'] for d in outs),a['volume'],abs_tol=1e-8): continue
        if any(not math.isfinite(float(d[k])) for d in ds for k in ('profit','commission','swap','fee','price','volume')): continue
        pnl=round(sum(d[k] for d in ds for k in ('profit','commission','swap','fee')),2)
        result.append(dict(position_id=pid,symbol=symbol.upper(),action=side,entry=a['price'],exit=sum(d['price']*d['volume'] for d in outs)/a['volume'],volume=a['volume'],net_pnl_aed=pnl,entry_order=a['order'],observed_utc=snapshot['updated_utc'],provenance='EA log entry order + MT5 position history; signal ID and reasoning not verified'))
    return sorted(result,key=lambda r:r['position_id'])[-20:]

def read_outcomes(symbol):
    evidence=set()
    for p in LOGS.glob('*.log'):
        raw=p.read_bytes(); enc='utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8'
        for line in raw.decode(enc,errors='replace').splitlines():
            if 'TA_Deriv_Demo_TwoWay' not in line: continue
            m=re.search(r'TWOWAY DEMO:\s+(\S+)\s+(BUY|SELL)\s+\S+\s+ticket=(\d+)',line)
            if m: evidence.add((int(m[3]),m[1].upper(),m[2]))
    return outcomes(json.loads(SNAP.read_text()),evidence,symbol)
