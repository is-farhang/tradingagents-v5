
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os


import json
import sqlite3
import copy
import importlib.util
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT.parent / "archive"
RATE = 3.6725

spec = importlib.util.spec_from_file_location(
    "legacy_outcomes", ROOT / "old_outcomes.py"
)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)

legacy.SNAP = ARCHIVE / "live_history.json"

snapshot = json.loads(legacy.SNAP.read_text())
assert snapshot["account"] == int(os.environ["TA_V5_LEGACY_DEMO_ACCOUNT_ID"])
assert snapshot["currency"] == "AED"

cutoff = int(
    (ARCHIVE / "TA_V5_MEMORY_RESET.txt").read_text().strip()
)

observed = datetime.fromisoformat(
    snapshot["updated_utc"]
).timestamp()

original = legacy.outcomes

def preserved(snap, evidence, symbol, now=None):
    eligible = {
        d["position_id"]
        for d in snap["deals"]
        if d["entry"] == 0
        and d["time_msc"] >= cutoff
    }
    filtered = dict(snap)
    filtered["deals"] = [
        d for d in snap["deals"]
        if d["position_id"] in eligible
    ]
    return original(filtered, evidence, symbol, observed)

legacy.outcomes = preserved

def evidence(path):
    result = set()

    with sqlite3.connect(
        path.as_uri() + "?mode=ro", uri=True
    ) as db:
        for (raw,) in db.execute(
            "SELECT result FROM journal WHERE result IS NOT NULL"
        ):
            r = json.loads(raw)

            if r.get("status") == "DONE":
                result.add((
                    r["order"],
                    r["symbol"].upper(),
                    r["action"]
                ))

    return result

old_evidence = evidence(ARCHIVE / "execution.sqlite")
old_snap = copy.deepcopy(snapshot)

for d in old_snap["deals"]:
    if d["magic"] == 260529:
        d["magic"] = 260115

def historical(symbol):
    prev = legacy.read_outcomes(symbol)
    new = legacy.outcomes(old_snap, old_evidence, symbol)

    for r in new:
        r["provenance"] = (
            "Independent demo execution journal + MT5 position history; "
            "signal reasoning not verified"
        )

    return sorted(
        {r["position_id"]: r for r in prev + new}.values(),
        key=lambda r: r["position_id"]
    )[-20:]

source = (ROOT / "old_outcomes.py").read_text()

identity = '(int(os.environ["TA_V5_LEGACY_DEMO_ACCOUNT_ID"]),\'deriv-demo\',\'AED\')'
assert source.count(identity) == 1

source = source.replace(
    identity,
    '(int(os.environ["TA_V5_DEMO_ACCOUNT_ID"]),\'metaquotes-demo\',\'USD\')'
)

before = "pnl=round(sum(d[k] for d in ds for k in ('profit','commission','swap','fee')),2)"
after = "pnl=round(sum(d[k] for d in ds for k in ('profit','commission','swap','fee'))*3.6725,2)"

assert source.count(before) == 1

source = source.replace(before, after)

ns = {"__file__": str(ROOT / "old_outcomes.py")}
exec(compile(source, "memory_currency_adapter", "exec"), ns)

def memory(symbol):
    snap = json.loads(
        (ROOT.parent / "live_history.json").read_text()
    )

    ev = evidence(ROOT / "execution.sqlite")

    owned = {
        d["position_id"]
        for d in snap["deals"]
        if d["entry"] == 0 and d["magic"] == 260529
    }

    snap["deals"] = [
        d for d in snap["deals"]
        if d["position_id"] in owned
    ]

    for d in snap["deals"]:
        if d["magic"] == 260529:
            d["magic"] = 260115

    current = ns["outcomes"](snap, ev, symbol)

    for r in current:
        r["provenance"] = (
            "Independent demo execution journal + MT5 position history; "
            "signal reasoning not verified; USD P/L converted to AED"
        )

    return (historical(symbol) + current)[-20:]
