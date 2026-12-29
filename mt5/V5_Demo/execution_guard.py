import sqlite3
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def check_pending():
    for filename, table in (
        ("execution.sqlite", "journal"),
        ("sl_execution.sqlite", "sl_journal")
    ):
        with sqlite3.connect(
            (ROOT / filename).as_uri() + "?mode=ro",
            uri=True
        ) as db:
            for (raw,) in db.execute(
                f"SELECT result FROM {table}"
            ):
                if raw is None:
                    raise RuntimeError("Pending request")

                if json.loads(raw).get("status") == "UNCERTAIN":
                    raise RuntimeError("Uncertain execution")

    return True

if __name__ == "__main__":
    check_pending()
    print("EXECUTION GUARD OK")
