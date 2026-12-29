
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import os,json,time,hashlib,requests
from pathlib import Path
from datetime import datetime,timezone
from portfolio_bridge import build_portfolio
from native_manager_bridge import NativeManager
from symbols_upgrade import SYMBOLS
ROOT=Path(__file__).resolve().parent
TOKEN=os.environ['RELAY_TOKEN']
URL=os.environ['PORTFOLIO_READ_URL'].rstrip('/')
RELAY=os.environ['V5_RELAY_URL'].rstrip('/')
HEADERS={'Authorization':'Bearer '+TOKEN}
def get_positions():
    r=requests.get(URL+'/positions',headers=HEADERS,timeout=20); r.raise_for_status(); d=r.json()
    assert int(d['account'])==int(os.environ["TA_V5_LEGACY_DEMO_ACCOUNT_ID"]) and d['server']=='Deriv-Demo' and d['currency']=='AED'
    assert 0<=time.time()-datetime.fromisoformat(d['updated_utc']).timestamp()<=40
    return d
def main():
    source=ROOT.parent/'intraday_v4.py'; original=source.read_bytes()
    assert hashlib.sha256(original).hexdigest()=='9a37325c70925b58d92fcccf6b5820fa27ec306a7c1df931287ae68400a11397'
    code=original.decode(); old='/content/intraday_decisions.jsonl'
    assert code.count(old)==1
    ns={'__name__':'v5_preview','__file__':str(source)}
    exec(compile(code.replace(old,str(ROOT/'logs/v5_preview.jsonl')),str(source),'exec'),ns)
    print('V4 ORIGINAL STRATEGY LOADED',flush=True)
    ns['run'](RELAY,TOKEN,symbols=SYMBOLS,tf='M5',continuous=False)
    d=get_positions(); print('LIVE POSITIONS:',len(d['positions']),flush=True)
    portfolio=build_portfolio(d['positions'],d['contract_sizes']); portfolio.currency=d['currency']
    manager=NativeManager()
    result=manager.analyze('GC=F',datetime.now(timezone.utc).date().isoformat(),portfolio)
    result['snapshot_time']=d['updated_utc']
    (ROOT/'results/unified_preview.json').write_text(json.dumps(result,indent=2,default=str))
    print(json.dumps(result,indent=2,default=str)); print('UNIFIED PREVIEW COMPLETE - NO ORDERS SENT',flush=True)
if __name__=='__main__': main()
