import math
def validate_sl(position,market,decision):
    if decision['action']=='HOLD': return False,'HOLD'
    if decision['action']!='MODIFY_SL': return False,'INVALID ACTION'
    sl=float(decision['sl']); old=float(position['sl']); bid=float(market['bid']); ask=float(market['ask']); point=float(market['point'])
    if not all(math.isfinite(v) for v in (sl,old,bid,ask,point)): return False,'INVALID PRICE'
    if not 0<bid<=ask or point<=0 or sl<=0: return False,'INVALID QUOTE'
    gap=max(point,point*float(market['stops_level']))
    if position['type']==0:
        if sl>bid-gap: return False,'INVALID BUY SL'
        if old>0 and sl<=old: return False,'NO IMPROVEMENT'
    elif position['type']==1:
        if sl<ask+gap: return False,'INVALID SELL SL'
        if old>0 and sl>=old: return False,'NO IMPROVEMENT'
    else: return False,'INVALID SIDE'
    return True,'VALID SL PROPOSAL'
