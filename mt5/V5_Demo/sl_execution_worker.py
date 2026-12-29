
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import json
import sys
import MetaTrader5 as mt5
from sl_worker import prepare_sl

def main():
    mode = sys.argv[1]
    if mode not in ("preview", "send"):
        raise ValueError("Invalid mode")

    j = json.loads(sys.argv[2])

    if not mt5.initialize(
        r"C:\Program Files\MetaTrader 5\terminal64.exe"
    ):
        raise RuntimeError("MT5 connection failed")

    try:
        req = prepare_sl(j)

        check = mt5.order_check(req)

        if check is None or check.retcode != 0:
            return {
                "status": "REJECTED",
                "reason": str(check)
            }

        if mode == "preview":
            return {
                "status": "CHECK_ONLY",
                "request": req
            }

        latest = prepare_sl(j)

        if latest != req:
            raise ValueError("Position changed")

        try:
            result = mt5.order_send(latest)

            if result is None:
                return {"status": "UNCERTAIN"}

            if (result.retcode == 10018
                and result.deal == 0
                and result.order == 0
                and result.volume == 0):
                return {"status": "REJECTED", "retcode": 10018}
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                return {
                    "status": "UNCERTAIN",
                    "retcode": result.retcode
                }

            positions = mt5.positions_get(
                ticket=req["position"]
            )

            if not positions or len(positions) != 1:
                return {"status": "UNCERTAIN"}

            p = positions[0]

            if p.sl != req["sl"] or p.tp != req["tp"]:
                return {"status": "UNCERTAIN"}

            return {
                "status": "SL_MODIFIED",
                "ticket": p.ticket,
                "symbol": "Wall Street 30" if p.symbol == "US30" else p.symbol,
                "sl": p.sl,
                "tp": p.tp
            }

        except Exception:
            return {"status": "UNCERTAIN"}

    finally:
        mt5.shutdown()

if __name__ == "__main__":
    try:
        print("RESULT " + json.dumps(main()), flush=True)
    except Exception as e:
        print("RESULT " + json.dumps({
            "status": "REJECTED",
            "error": str(e)
        }), flush=True)
