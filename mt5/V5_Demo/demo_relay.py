
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import json,time,threading,subprocess,sqlite3,hashlib,hmac,os,sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
import old_outcomes as old
ROOT=Path(__file__).resolve().parent
HOME=Path.home(); MARKET=ROOT/'market.json'
TOKEN=os.environ["RELAY_TOKEN"]
WINE='/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine'
PYTHON=HOME/'Downloads/TA_MT5_Live_ReadOnly/python.exe'
ENV=dict(os.environ,WINEPREFIX=str(HOME/'Library/Application Support/net.metaquotes.wine.metatrader5'))
ARM='--arm-demo' in sys.argv
LOCK=threading.Lock(); DB=sqlite3.connect(ROOT/'execution.sqlite',check_same_thread=False)
DB.execute('create table if not exists journal(id text primary key, record text, result text)'); DB.commit()
SYMBOLS={'TSLA', 'USDCAD', 'GBPUSD', 'AUDUSD', 'EURUSD', 'Wall Street 30', 'AAPL', 'EURJPY', 'XAUUSD', 'USDJPY', 'XAGUSD', 'NVDA', 'GBPJPY'}
def worker(mode,j=None):
 cmd=[WINE,str(PYTHON),'-B',str(ROOT/'demo_worker.py'),mode]
 if j is not None: cmd.append(json.dumps(j,allow_nan=False))
 p=subprocess.run(cmd,env=ENV,cwd=ROOT,capture_output=True,text=True,timeout=45)
 lines=[x[7:] for x in p.stdout.splitlines() if x.startswith('RESULT ')]
 if len(lines)!=1: raise RuntimeError('worker result unavailable')
 return json.loads(lines[0])
def memory(s):
 from memory_metaquotes import memory as read_memory
 return read_memory(s)
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args): pass
 def reply(self,n,obj):
  b=json.dumps(obj,allow_nan=False).encode(); self.send_response(n); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
 def auth(self): return hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+TOKEN)
 def do_GET(self):
  if not self.auth(): return self.reply(403,{'error':'forbidden'})
  p=urlsplit(self.path); s=parse_qs(p.query).get('symbol',[''])[0]
  try:
   if p.path=='/health': return self.reply(200,{'mode':'ARMED_DEMO' if ARM else 'CHECK_ONLY','worker':worker('check')})
   if p.path=='/positions':
    import datetime
    snap=json.loads(old.SNAP.read_text())
    updated=datetime.datetime.fromisoformat(snap['updated_utc'])
    age=time.time()-updated.timestamp()
    if not 0<=age<=40:
     return self.reply(503,{'error':'stale position data'})
    positions=[x for x in snap['positions'] if x.get('magic')==260529]
    return self.reply(200,{'observed':updated.timestamp(),'positions':positions})
   if s not in SYMBOLS: return self.reply(400,{'error':'symbol'})
   if p.path=='/market':
    m=json.loads(MARKET.read_text()); assert m['account']==int(os.environ["TA_V5_DEMO_ACCOUNT_ID"]) and 0<=time.time()-m['observed']<=40
    return self.reply(200,{'observed':m['observed'],'symbol':s,**m['markets'][s]})
   if p.path=='/memory':
    with LOCK: r=memory(s)
    return self.reply(200,{'outcomes':r})
   return self.reply(404,{'error':'path'})
  except Exception as e: return self.reply(503,{'error':str(e)})
 def do_POST(self):
  if not self.auth(): return self.reply(403,{'error':'forbidden'})
  if self.path!='/demo-decision': return self.reply(404,{'error':'path'})
  try:
   n=int(self.headers.get('Content-Length','0')); assert 0<n<=16384
   j=json.loads(self.rfile.read(n)); s=j['symbol']; tf=j['timeframe']; bar=j['bar']; d=j['decision']
   assert s in SYMBOLS and tf=='M5' and type(bar)==int and j['mode']=='DRY RUN' and d['action'] in ('BUY','SELL')
   assert 0<=time.time()-j['time']<=30 and 0<=time.time()-(bar+300)<300
   j['id']='v4'+hashlib.sha256(f'{s}:{tf}:{bar}'.encode()).hexdigest()[:24]
  except Exception: return self.reply(400,{'error':'invalid or expired decision'})
  with LOCK:
   if ARM and DB.execute('select 1 from journal where result is null or result like ?',('%"status": "UNCERTAIN"%',)).fetchone(): return self.reply(409,{'error':'unresolved order; manual reconciliation required'})
   if ARM:
    try: DB.execute('insert into journal values(?,?,null)',(j['id'],json.dumps(j))); DB.commit()
    except sqlite3.IntegrityError: return self.reply(200,{'status':'DUPLICATE'})
   try: r=worker('send' if ARM else 'preview',j)
   except Exception: r={'status':'UNCERTAIN' if ARM else 'CHECK_FAILED'}
   if ARM: DB.execute('update journal set result=? where id=?',(json.dumps(r),j['id'])); DB.commit()
   print(j['id'],s,r,flush=True)
  return self.reply(200,r)
if __name__=='__main__':
 assert len(TOKEN)>=32
 print(worker('check'),flush=True)
 print('DEMO RELAY', 'ARMED' if ARM else 'CHECK ONLY', '127.0.0.1:8773',flush=True)
 ThreadingHTTPServer(('127.0.0.1',8773),Handler).serve_forever()
