
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import MetaTrader5 as mt5
import json
import time
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "live_history.json"

while True:
    try:
        if not mt5.initialize(
            path=r"C:\Program Files\MetaTrader 5\terminal64.exe",
            timeout=15000
        ):
            raise RuntimeError(mt5.last_error())

        try:
            a = mt5.account_info()

            if (
                a is None
                or a.login != int(os.environ["TA_V5_DEMO_ACCOUNT_ID"])
                or a.server.lower() != "metaquotes-demo"
                or a.currency != "USD"
                or a.margin_mode != mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING
                or a.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO
            ):
                raise SystemExit("STOP: WRONG ACCOUNT")

            now = datetime.now(timezone.utc)

            deals = mt5.history_deals_get(
                now - timedelta(days=90), now
            )

            positions = mt5.positions_get()

            if deals is None or positions is None:
                raise RuntimeError(mt5.last_error())

            data = {
                "updated_utc": now.isoformat(),
                "account": a.login,
                "server": a.server,
                "currency": a.currency,
                "deals": [dict(d._asdict(), symbol=("Wall Street 30" if d.symbol == "US30" else d.symbol)) for d in deals],
                "positions": [dict(p._asdict(), symbol=("Wall Street 30" if p.symbol == "US30" else p.symbol)) for p in positions]
            }

            tmp = OUTPUT.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, indent=2),
                encoding="utf-8"
            )
            os.replace(tmp, OUTPUT)

            print(
                "LIVE UPDATE:",
                now.isoformat(),
                "| DEALS:", len(deals),
                "| OPEN:", len(positions),
                flush=True
            )

        finally:
            mt5.shutdown()

    except Exception as e:
        print("RETRY:", str(e), flush=True)

    time.sleep(15)
