import json
import math
import requests
MODEL = "ta-qwen3-cloud:latest"
SYSTEM = """
Analyze the existing open trading position using
the supplied broker prices, closed M5 and M15
candles, current stop loss, take profit, and
market structure.

Decide whether the existing stop loss should
remain unchanged or be adjusted.

Do not invent a new entry trade.
Do not force a stop loss modification.
Do not remove an existing stop loss.

Return JSON only:
action: HOLD or MODIFY_SL
sl: absolute broker price or null
reason: explanation

For HOLD return null for sl.
"""
def analyze_position(position, market):
    response=requests.post('http://127.0.0.1:11434/api/chat',json={'model':MODEL,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps({'position':position,'market':market})}],'stream':False,'format':'json','options':{'temperature':0,'num_predict':512}},timeout=90)
    response.raise_for_status()
    decision=json.loads(response.json()['message']['content'])
    if decision.get('action') not in ('HOLD','MODIFY_SL'): raise ValueError('Invalid action')
    if decision['action']=='HOLD':
        if decision.get('sl') is not None: raise ValueError('Invalid HOLD')
    else:
        sl=decision.get('sl')
        if type(sl) not in (int,float) or not math.isfinite(sl) or sl<=0: raise ValueError('Invalid SL')
    return decision
