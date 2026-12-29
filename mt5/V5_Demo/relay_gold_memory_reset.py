
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")


import sys
import json
import sqlite3
import runpy
from pathlib import Path

import demo_relay

root = Path(__file__).resolve().parent

cutoff = float(
    (root / "gold_memory_cutoff.txt").read_text()
)

original_memory = demo_relay.memory

def gold_memory(symbol):
    rows = original_memory(symbol)

    if symbol.upper() != "XAUUSD":
        return rows

    eligible = set()

    with sqlite3.connect(
        (root / "execution.sqlite").as_uri()+"?mode=ro",
        uri=True
    ) as db:
        for raw,result in db.execute(
            "SELECT record,result FROM journal"
        ):
            j = json.loads(raw)
            r = json.loads(result) if result else {}

            if (
                j.get("symbol") == "XAUUSD"
                and j.get("time",0) >= cutoff
                and r.get("status") == "DONE"
                and r.get("order")
            ):
                eligible.add(int(r["order"]))

    return [
        row for row in rows
        if int(row.get("entry_order") or 0) in eligible
    ]

demo_relay.memory = gold_memory

if "--check-memory" in sys.argv:
    for symbol in sorted(demo_relay.SYMBOLS):
        rows = gold_memory(symbol)

        if symbol != "XAUUSD":
            assert rows == original_memory(symbol)

        print(symbol, "MEMORY:", len(rows))

    print("MEMORY CHECK COMPLETE")
    sys.exit(0)

assert "--arm-demo" in sys.argv

print("GOLD MEMORY CUTOFF ACTIVE")
print("NO NEW MEMORY RESET")

runpy.run_path(
    str(root / "relay_v5_slfix.py"),
    run_name="__main__"
)
