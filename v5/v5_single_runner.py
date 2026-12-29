"""One sequential demo runner. Original entry source stays byte-identical.
Only execution/log hooks are inserted in an in-memory AST of the V4 loop.
Uses the previously approved supplementary SL model, not native daily PM.
"""
import os

import ast
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime,timezone
import requests

ROOT=Path(__file__).resolve().parent
RUNTIME=ROOT/'native_runtime'
LOGS=ROOT/'runtime_logs'/('armed' if '--arm-demo' in sys.argv else 'preview')
EXPECTED='9a37325c70925b58d92fcccf6b5820fa27ec306a7c1df931287ae68400a11397'

class StopExecution(BaseException): pass

def instrument(source, logpath):
    tree=ast.parse(source)
    runs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='run']
    if len(runs)!=1: raise RuntimeError('Unexpected V4 run structure')
    run=runs[0]
    loops=[n for n in ast.walk(run) if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='s' and isinstance(n.iter,ast.Name) and n.iter.id=='symbols']
    if len(loops)!=1 or not isinstance(loops[0].body[0],ast.Try): raise RuntimeError('Unexpected symbol loop')
    body=loops[0].body[0].body
    writes=[(i,n) for i,n in enumerate(body) if isinstance(n,ast.With) and any(isinstance(x,ast.Constant) and x.value=='/content/intraday_decisions.jsonl' for x in ast.walk(n))]
    if len(writes)!=1: raise RuntimeError('Unexpected V4 log structure')
    i,node=writes[0]
    for x in ast.walk(node):
        if isinstance(x,ast.Constant) and x.value=='/content/intraday_decisions.jsonl': x.value=str(logpath)
    body.insert(i+1,ast.parse('_v5_record(record)').body[0])
    body.insert(0,ast.parse('_v5_manage(s)').body[0])
    return ast.fix_missing_locations(tree)

def main():
    if os.environ.get('TA_V5_ENABLE_EXTERNAL_RUNTIME') != '1':
        raise RuntimeError('External runtime disabled in this portfolio; offline tests only')
    sys.path.insert(0,str(RUNTIME))
    from symbols_upgrade import SYMBOLS,LOTS
    from position_manager import analyze_position,MODEL
    from sl_validation import validate_sl
    if len(SYMBOLS)!=13 or set(SYMBOLS)!=set(LOTS) or MODEL!='ta-qwen3-cloud:latest': raise RuntimeError('wrong configuration')
    source=ROOT/'intraday_v4.py'; raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EXPECTED: raise RuntimeError('V4 source hash mismatch')
    LOGS.mkdir(parents=True, exist_ok=True)
    token=os.environ['RELAY_TOKEN']; url=os.environ['V5_RELAY_URL'].rstrip('/')
    portfolio_url=os.environ['PORTFOLIO_READ_URL'].rstrip('/')
    if not url.startswith('https://') or not portfolio_url.startswith('https://') or len(token)<32: raise RuntimeError('invalid connection')
    mode='ARMED_DEMO' if '--arm-demo' in sys.argv else 'CHECK_ONLY'
    session=requests.Session(); session.headers['Authorization']='Bearer '+token
    def get(path,base=url,**params):
        r=session.get(base+path,params=params,timeout=25,allow_redirects=False)
        r.raise_for_status(); return r.json()
    def health():
        h=get('/health')
        if h['mode']!=mode or h['worker']['status']!='DEMO_HEDGING_OK': raise StopExecution('Relay/account mode mismatch')
    def positions():
        d=get('/positions',base=portfolio_url)
        if (int(d['account']),d['server'].lower(),d['currency'])!=(int(os.environ["TA_V5_DEMO_ACCOUNT_ID"]),'metaquotes-demo','USD'): raise StopExecution('Wrong snapshot account')
        if not 0<=time.time()-datetime.fromisoformat(d['updated_utc']).timestamp()<=40: raise ValueError('Stale positions')
        return [p for p in d['positions'] if p.get('magic')==260529]
    def log(kind,data):
        row={'time':time.time(),'kind':kind,'mode':mode,**data}
        with (LOGS/'execution_events.jsonl').open('a') as f: f.write(json.dumps(row,allow_nan=False)+'\n')
        print(kind,json.dumps(data,ensure_ascii=False),flush=True)
    def post(path,j):
        # No retries: a lost reply might mean that an order was executed.
        try:
            r=session.post(url+path,json=j,timeout=65,allow_redirects=False)
            if r.status_code==400:
                log('REJECTED',{'path':path,'reason':'invalid or expired request'}); return
            r.raise_for_status(); result=r.json()
            status=result.get('status')
            log('EXECUTION_RESULT',{'path':path,'request':j,'result':result})
            allowed={'DONE','SL_MODIFIED','REJECTED','DUPLICATE'} if mode=='ARMED_DEMO' else {'CHECK_ONLY','REJECTED','CHECK_FAILED'}
            if status not in allowed: raise StopExecution('Execution uncertain; reconcile on Mac before restart')
        except Exception as e:
            raise StopExecution('Execution response unavailable; no retry') from e
    def record(j):
        if j['decision']['action'] in ('BUY','SELL'):
            if 0<=time.time()-j['time']<=30 and 0<=time.time()-(j['bar']+300)<300:
                post('/demo-decision',j)
    seen={}
    ns={'__name__':'v5_runtime','__file__':str(source),'_v5_record':record}
    def manage(s):
        try:
            for p in positions():
                if p['symbol']!=s: continue
                market=get('/market',symbol=s)
                if not ns['fresh'](market,'M5',time.time()): continue
                bar=market['bars']['M5'][-1][0]
                if seen.get(p['ticket'])==bar: continue
                seen[p['ticket']]=bar
                decision=analyze_position(p,market); at=time.time()
                log('POSITION_DECISION',{'ticket':p['ticket'],'symbol':s,'decision':decision})
                if decision['action']=='HOLD': continue
                current=next((x for x in positions() if x['ticket']==p['ticket']),None)
                if current is None or any(current[k]!=p[k] for k in ('symbol','magic','type','volume','sl','tp','price_open')): continue
                latest=get('/market',symbol=s)
                if not ns['fresh'](latest,'M5',time.time()) or any(latest['bars'][tf][-1][0]!=market['bars'][tf][-1][0] for tf in ('M5','M15')): continue
                valid,reason=validate_sl(current,latest,decision)
                if not valid:
                    log('SL_SKIPPED',{'ticket':p['ticket'],'reason':reason}); continue
                if 0<=time.time()-at<=30:
                    post('/modify-sl',{'ticket':p['ticket'],'symbol':s,'old_sl':p['sl'],'sl':decision['sl'],'time':at})
        except Exception as e:
            log('MANAGEMENT_SKIPPED',{'symbol':s,'error_type':type(e).__name__})
    ns['_v5_manage']=manage
    health(); positions()
    tags=requests.get('http://127.0.0.1:11434/api/tags',timeout=10).json()['models']
    if not any(m.get('name')==MODEL and m.get('digest','').startswith('2a2e5dcfd40a') for m in tags): raise RuntimeError('Original Qwen model digest mismatch')
    code=instrument(raw,LOGS/'v5_signals.jsonl')
    exec(compile(code,str(source),'exec'),ns)
    print('V4 HASH OK | 13 SYMBOLS | ONE MODEL | '+mode,flush=True)
    # A single continuous original entry loop keeps its existing seen set.
    ns['run'](url,token,symbols=SYMBOLS,tf='M5',continuous=True)

if __name__=='__main__':
    try: main()
    except StopExecution as e:
        print('V5 STOPPED:',e,flush=True); sys.exit(2)
