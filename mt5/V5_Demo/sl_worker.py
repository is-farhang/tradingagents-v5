
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import math
import time
import MetaTrader5 as mt5
BROKER_OFFSET = 7200

def broker_utc(timestamp):
    return int(timestamp) - BROKER_OFFSET

from decimal import Decimal

MAGIC = 260529


def confirmed_closed(j):
    try:
        a = mt5.account_info()

        if not a or (
            a.login != int(os.environ["TA_V5_DEMO_ACCOUNT_ID"])
            or a.server.lower() != "metaquotes-demo"
            or a.currency != "USD"
            or a.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO
            or a.margin_mode != mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING
        ):
            return False

        ticket = int(j["ticket"])
        symbol = "US30" if j["symbol"] == "Wall Street 30" else j["symbol"]

        positions = mt5.positions_get(symbol=symbol)

        if positions is None:
            return False

        if any(
            p.ticket == ticket or p.identifier == ticket
            for p in positions
        ):
            return False

        deals = mt5.history_deals_get(position=ticket)

        if not deals:
            return False

        trades = [
            d for d in deals
            if d.type in (0, 1)
        ]

        if not trades or any(
            d.position_id != ticket
            or d.symbol != symbol
            or d.entry not in (0, 1, 3)
            for d in trades
        ):
            return False

        entries = [d for d in trades if d.entry == 0]
        exits = [d for d in trades if d.entry in (1, 3)]

        if not entries or not exits:
            return False

        if not any(
            d.order == ticket for d in entries
        ):
            return False

        if any(d.magic != MAGIC for d in entries):
            return False

        vin = sum(Decimal(str(d.volume)) for d in entries)
        vout = sum(Decimal(str(d.volume)) for d in exits)

        if not (vin > 0 and vin == vout):
            return False

        current = mt5.positions_get(symbol=symbol)

        return current is not None and not any(
            p.ticket == ticket or p.identifier == ticket
            for p in current
        )

    except Exception:
        return False

def prepare_sl(j):
    a = mt5.account_info()

    if not a or (
        a.login != int(os.environ["TA_V5_DEMO_ACCOUNT_ID"])
        or a.server.lower() != "metaquotes-demo"
        or a.currency != "USD"
        or a.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO
        or a.margin_mode != mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING
    ):
        raise ValueError("Wrong account")

    if not 0 <= time.time() - j["time"] <= 30:
        raise ValueError("Expired decision")

    positions = mt5.positions_get(ticket=int(j["ticket"]))

    if positions is not None and len(positions) == 0:
        if confirmed_closed(j):
            raise ValueError("Position already closed verified")

    if positions is None or len(positions) != 1:
        raise ValueError("Position unavailable")

    p = positions[0]

    if p.magic != MAGIC or p.symbol != ("US30" if j["symbol"] == "Wall Street 30" else j["symbol"]):
        raise ValueError("Wrong position")

    if p.sl != j["old_sl"]:
        raise ValueError("Position SL changed")

    i = mt5.symbol_info(p.symbol)
    t = mt5.symbol_info_tick(p.symbol)

    if not i or not t:
        raise ValueError("Market unavailable")

    if not 0 <= time.time() - broker_utc(t.time) <= 90:
        raise ValueError("Stale quote")

    sl = float(j["sl"])

    if not math.isfinite(sl) or sl <= 0:
        raise ValueError("Invalid SL")

    step = Decimal(str(i.trade_tick_size))

    if step <= 0 or Decimal(str(sl)) % step:
        raise ValueError("Invalid tick grid")

    gap = i.point * max(
        1,
        i.trade_stops_level,
        i.trade_freeze_level
    )

    if p.type == mt5.POSITION_TYPE_BUY:
        if sl > t.bid - gap or (p.sl > 0 and sl <= p.sl):
            raise ValueError("Invalid BUY SL")

    elif p.type == mt5.POSITION_TYPE_SELL:
        if sl < t.ask + gap or (p.sl > 0 and sl >= p.sl):
            raise ValueError("Invalid SELL SL")

    else:
        raise ValueError("Invalid position side")

    return {
        "action": mt5.TRADE_ACTION_SLTP,
        "position": p.ticket,
        "symbol": p.symbol,
        "sl": sl,
        "tp": p.tp,
        "magic": MAGIC
    }
