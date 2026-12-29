
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import sys
import runpy
import hashlib
from pathlib import Path

root = Path(__file__).resolve().parent
runtime = root / "native_runtime"

runner = Path(sys.argv[1])

expected = {
    root / "intraday_v4.py":
        "9a37325c70925b58d92fcccf6b5820fa27ec306a7c1df931287ae68400a11397",
    runner:
        "9cff2c855485fe5f943b32a804b221cf3f73663100d8430c38504f8b459f0558",
    runtime / "position_manager.py":
        "09891bc9327316bd84dd969dd9b37b8e9184bcf2074984058f52bd6eeb66c7d3",
    runtime / "sl_validation.py":
        "a7a4aaa965b1757e4125cb7f8e7f486a400e7f62088319d3dcc84a8c4aa74449"
}

for path, digest in expected.items():
    assert hashlib.sha256(
        path.read_bytes()
    ).hexdigest() == digest, f"HASH MISMATCH: {path}"

sys.path.insert(0, str(runtime))

import position_manager

position_manager.SYSTEM = """
You are managing an existing open trading position.

Use the supplied closed M5 and M15 candles,
current broker quotes, market structure,
volatility, entry price, existing SL and TP.

MT5 position direction:
type 0 = BUY.
type 1 = SELL.

For BUY use bid as the current exit price.
For SELL use ask as the current exit price.

Compare current price with price_open
to determine favorable or adverse movement.

Actively evaluate whether the existing stop
can be tightened to reduce risk or protect
unrealized profit using current market structure.

When justified by price action and volatility,
consider moving the stop toward break-even
or into profitable territory.

A confirmed trend reversal is NOT required
to tighten a stop and protect profit.

For BUY:
The new SL must be higher than the existing SL
and below the current bid by the required
broker minimum distance.

For SELL:
The new SL must be lower than the existing SL
and above the current ask by the required
broker minimum distance.

Respect broker stop distances and volatility.
Avoid premature stops inside ordinary market noise.

Prefer MODIFY_SL when a valid structural stop
offers improved protection.

Use HOLD when there is no justified and valid
improvement to the existing stop.

Never widen risk.
Never remove the stop loss.
Never change take profit.
Never open or close a position.
Never invent market data or force modification.

Return JSON only:
action: HOLD or MODIFY_SL
sl: absolute broker price or null
reason: explanation

For HOLD return null for sl.
"""

print("ORIGINAL FILES VERIFIED", flush=True)
print("POSITION MANAGEMENT UPGRADED", flush=True)
print("ENTRY STRATEGY UNCHANGED", flush=True)

if "--check-only" in sys.argv:
    print("CHECK COMPLETE - NO ORDERS SENT")
    sys.exit(0)

assert ("--arm-demo" in sys.argv) != ("--preview-demo" in sys.argv)

sys.argv = [str(runner)] + sys.argv[2:]

runpy.run_path(str(runner), run_name="__main__")
