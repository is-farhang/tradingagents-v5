"""V5 demo-only adapter. Does not overwrite any original modules."""

# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import sys
import json

# Wine-side entry point: reuse the existing SL worker, checking demo identity
# again in the same MT5 session before each call to prepare_sl.
if __name__ == '__main__' and len(sys.argv)>1 and sys.argv[1]=='--sl-worker':
    import sl_execution_worker as sw
    from demo_worker import account
    import time
    original_prepare = sw.prepare_sl
    request = json.loads(sys.argv[3])
    def checked_prepare(j):
        account()
        if not 0 <= time.time()-j['time'] <= 30:
            raise ValueError('expired SL proposal')
        req = original_prepare(j)
        account()
        return req
    sw.prepare_sl = checked_prepare
    sys.argv = [sys.argv[0], sys.argv[2], json.dumps(request)]
    try:
        print('RESULT '+json.dumps(sw.main()), flush=True)
    except Exception as e:
        print('RESULT '+json.dumps({'status':'UNCERTAIN' if sys.argv[1]=='send' else 'REJECTED','error':str(e)}),flush=True)
    sys.exit(0)

import hashlib
import math
import socket
import sqlite3
import subprocess
import threading
import time
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
import demo_relay as base
from execution_guard import check_pending

SERIAL = threading.Lock()

def old_relay_off():
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(('127.0.0.1',8771)) != 0

def verify_old_journal():
    archive = base.ROOT.parent / 'archive'
    old = archive / 'v4_execution.sqlite'
    saved = archive / 'execution.sqlite'
    with sqlite3.connect(old.as_uri()+'?mode=ro',uri=True) as db:
        rows = db.execute('SELECT id,record,result FROM journal').fetchall()
    with sqlite3.connect(saved.as_uri()+'?mode=ro',uri=True) as db:
        current = {r[0]:r[1:] for r in db.execute('SELECT id,record,result FROM journal')}
    if any(r[2] is None or json.loads(r[2]).get('status')=='UNCERTAIN' or current.get(r[0])!=r[1:] for r in rows):
        raise RuntimeError('Archived V4 journal mismatch')


def sl_worker(mode,j):
    script = "Z:" + str(Path(__file__).resolve()).replace("/", "\\")
    bootstrap = "import sys,os,runpy; script=sys.argv[1]; sys.path.insert(0,os.path.dirname(script)); sys.argv=sys.argv[1:]; runpy.run_path(script,run_name='__main__')"
    cmd=[base.WINE,str(base.PYTHON),'-B','-c',bootstrap,script,'--sl-worker',mode,json.dumps(j,allow_nan=False)]
    p=subprocess.run(cmd,env=base.ENV,cwd=base.ROOT,capture_output=True,text=True,timeout=45)
    rows=[x[7:] for x in p.stdout.splitlines() if x.startswith('RESULT ')]
    if p.returncode or len(rows)!=1: raise RuntimeError('SL worker result unavailable')
    r=json.loads(rows[0])
    if not isinstance(r,dict) or r.get('status') not in ('CHECK_ONLY','REJECTED','UNCERTAIN','SL_MODIFIED'):
        raise RuntimeError('Unexpected SL result')
    if r in (
        {'status':'UNCERTAIN','retcode':10016},
        {'status':'UNCERTAIN','error':'Invalid BUY SL'},
        {'status':'UNCERTAIN','error':'Invalid SELL SL'},
        {'status':'UNCERTAIN','error':'Position already closed verified'}
    ):
        r = dict(r, status='REJECTED')
    return r

class Handler(base.Handler):
    def execution_status(self, parsed):
        import re

        if not self.auth():
            return self.reply(403, {"error":"forbidden"})

        q = base.parse_qs(parsed.query)
        kind = q.get("kind", [""])[0]
        rid = q.get("id", [""])[0]

        if kind == "entry" and re.fullmatch(r"v4[0-9a-f]{24}", rid):
            filename, table = "execution.sqlite", "journal"
        elif kind == "sl" and re.fullmatch(r"[0-9a-f]{64}", rid):
            filename, table = "sl_execution.sqlite", "sl_journal"
        else:
            return self.reply(400, {"error":"invalid identifier"})

        with SERIAL:
            try:
                with sqlite3.connect(
                    (base.ROOT / filename).as_uri()+"?mode=ro",
                    uri=True
                ) as db:
                    row = db.execute(
                        f"SELECT result FROM {table} WHERE id=?",
                        (rid,)
                    ).fetchone()

                result = json.loads(row[0]) if row and row[0] else None

                try:
                    guard_ok = bool(
                        base.ARM and old_relay_off() and check_pending()
                    )
                except Exception:
                    guard_ok = False

                response = {
                    "found": row is not None,
                    "result": result,
                    "guard_ok": guard_ok,
                    "server_time": time.time()
                }

            except Exception:
                return self.reply(503, {"error":"status unavailable"})

        return self.reply(200, response)

    def do_GET(self):
        parsed = base.urlsplit(self.path)

        if parsed.path == "/execution-status":
            return self.execution_status(parsed)
        if self.path!='/positions': return super().do_GET()
        if not self.auth(): return self.reply(403,{'error':'forbidden'})
        try:
            snap=json.loads(base.old.SNAP.read_text())
            if (int(snap['account']),snap['server'].lower(),snap['currency'])!=(int(os.environ["TA_V5_DEMO_ACCOUNT_ID"]),'metaquotes-demo','USD'):
                raise ValueError('wrong snapshot account')
            observed=datetime.fromisoformat(snap['updated_utc']).timestamp()
            if not 0<=time.time()-observed<=40: raise ValueError('stale snapshot')
            return self.reply(200,{'observed':observed,'positions':[p for p in snap['positions'] if p.get('magic')==260529]})
        except Exception:
            return self.reply(503,{'error':'invalid or stale position snapshot'})

    def do_POST(self):
        if not self.auth(): return self.reply(403,{'error':'forbidden'})
        if self.path not in ('/demo-decision','/modify-sl'): return self.reply(404,{'error':'path'})
        with SERIAL:
            if base.ARM:
                try:
                    if not old_relay_off(): raise RuntimeError('V4 relay still listening')
                    check_pending()
                except Exception as e:
                    return self.reply(409,{'error':str(e)})
            if self.path=='/demo-decision': return super().do_POST()
            return self.modify_sl()

    def modify_sl(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=16384: raise ValueError('length')
            j=json.loads(self.rfile.read(n))
            if j['symbol'] not in base.SYMBOLS or type(j['ticket']) is not int or j['ticket']<=0: raise ValueError('ticket/symbol')
            for key in ('time','old_sl','sl'):
                if type(j[key]) not in (int,float) or not math.isfinite(j[key]): raise ValueError(key)
            if not 0<=time.time()-j['time']<=30 or j['old_sl']<0 or j['sl']<=0: raise ValueError('expired or invalid stop')
            raw=json.dumps(j,sort_keys=True,allow_nan=False)
            rid=hashlib.sha256(json.dumps([j['symbol'],j['ticket'],j['old_sl'],j['sl']]).encode()).hexdigest()
        except Exception:
            return self.reply(400,{'error':'invalid SL decision'})
        with base.LOCK, sqlite3.connect(base.ROOT/'sl_execution.sqlite') as db:
            if base.ARM:
                if db.execute('SELECT 1 FROM sl_journal WHERE result IS NULL OR result LIKE ?',('%UNCERTAIN%',)).fetchone():
                    return self.reply(409,{'error':'unresolved SL request'})
                try:
                    db.execute('INSERT INTO sl_journal VALUES (?,?,?,?,NULL)',(rid,j['ticket'],time.time(),raw)); db.commit()
                except sqlite3.IntegrityError:
                    return self.reply(200,{'status':'DUPLICATE'})
            try:
                result=sl_worker('send' if base.ARM else 'preview',j)
            except Exception:
                result={'status':'UNCERTAIN' if base.ARM else 'CHECK_FAILED'}
            if base.ARM:
                if result.get('status') not in ('SL_MODIFIED','REJECTED','UNCERTAIN'):
                    result={'status':'UNCERTAIN','worker_result':result}
                db.execute('UPDATE sl_journal SET result=? WHERE id=?',(json.dumps(result),rid)); db.commit()
            print('SL',result,flush=True)
            return self.reply(200,result)

if __name__=='__main__':
    if len(base.TOKEN)<32: raise RuntimeError('invalid token')
    if base.ARM:
        if not old_relay_off(): raise RuntimeError('Stop V4 relay on 8771 first')
        check_pending(); verify_old_journal()
    if base.worker('check').get('status')!='DEMO_HEDGING_OK': raise RuntimeError('wrong demo account')
    with ThreadingHTTPServer(('127.0.0.1',8773),Handler) as server:
        print('V5 FINAL', 'ARMED_DEMO' if base.ARM else 'CHECK_ONLY', 'PORT 8773',flush=True)
        server.serve_forever()
