import re, math
def extract_native_stop(state):
    matches=re.findall(r"(?im)^[ \t]*(?:-[ \t]*)?\*\*Stop Loss\*\*:[ \t]*\$?([0-9,]+(?:\.[0-9]+)?)[ \t]*$",state.get('trader_investment_plan',''))
    stop=float(matches[0].replace(',','')) if len(matches)==1 else None
    if stop is not None and (not math.isfinite(stop) or stop<=0): stop=None
    return {'rating':str(state.get('final_rating','')),'proposed_sl':stop,'source':'Original TradingAgents Trader','execution_enabled':False}
