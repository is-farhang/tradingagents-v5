"""Validate supplementary stop-loss proposals without executing trades."""
import math
from collections.abc import Mapping


def validate_sl(position, market, decision):
    if not isinstance(decision, Mapping):
        return False, 'INVALID ACTION'
    action = decision.get('action')
    if action == 'HOLD':
        return False, 'HOLD'
    if action != 'MODIFY_SL':
        return False, 'INVALID ACTION'
    if not isinstance(position, Mapping) or not isinstance(market, Mapping):
        return False, 'INVALID PRICE'
    side = position.get('type')
    if isinstance(side, bool) or side not in (0, 1):
        return False, 'INVALID SIDE'
    try:
        raw = (decision['sl'], position['sl'], market['bid'], market['ask'],
               market['point'], market['stops_level'])
        if any(isinstance(v, bool) for v in raw):
            return False, 'INVALID PRICE'
        sl, old, bid, ask, point, stops_level = map(float, raw)
    except (KeyError, TypeError, ValueError, OverflowError):
        return False, 'INVALID PRICE'
    if not all(math.isfinite(v) for v in (sl, old, bid, ask, point, stops_level)):
        return False, 'INVALID PRICE'
    if not 0 < bid <= ask or point <= 0 or sl <= 0 or old < 0 or stops_level < 0:
        return False, 'INVALID QUOTE'
    gap = max(point, point * stops_level)
    if not math.isfinite(gap) or not math.isfinite(ask + gap):
        return False, 'INVALID QUOTE'
    if side == 0:
        if sl > bid - gap:
            return False, 'INVALID BUY SL'
        if old > 0 and sl <= old:
            return False, 'NO IMPROVEMENT'
    else:
        if sl < ask + gap:
            return False, 'INVALID SELL SL'
        if old > 0 and sl >= old:
            return False, 'NO IMPROVEMENT'
    return True, 'VALID SL PROPOSAL'
