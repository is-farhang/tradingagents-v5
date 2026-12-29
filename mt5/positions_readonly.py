
# Portfolio safety gate: external runtime is not part of offline verification.
import os
if os.environ.get("TA_V5_ENABLE_EXTERNAL_RUNTIME") != "1":
    raise RuntimeError("External runtime disabled in this portfolio; offline tests only")

import os

import json
import hmac
import time

from pathlib import Path
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = Path.home()

SOURCE = Path(__file__).resolve().parent / "live_history.json"

TOKEN = os.environ["RELAY_TOKEN"]

assert TOKEN

CONTRACTS = {'USDCAD': 100000, 'GBPUSD': 100000, 'AUDUSD': 100000, 'EURUSD': 100000, 'EURJPY': 100000, 'USDJPY': 100000, 'GBPJPY': 100000, 'XAUUSD': 100, 'XAGUSD': 5000, 'Wall Street 30': 1, 'NVDA': 1, 'TSLA': 1, 'AAPL': 1}

class Handler(BaseHTTPRequestHandler):

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):

        supplied = self.headers.get("Authorization", "")

        if not hmac.compare_digest(supplied, "Bearer " + TOKEN):
            return self.reply(401, {"error": "Unauthorized"})

        if self.path != "/positions":
            return self.reply(404, {"error": "Not found"})

        try:
            d = json.loads(SOURCE.read_text())

            if (
                int(d["account"]) != int(os.environ["TA_V5_DEMO_ACCOUNT_ID"])
                or d["server"] != "MetaQuotes-Demo"
                or d["currency"] != "USD"
            ):
                raise ValueError("Wrong account")

            updated = datetime.fromisoformat(d["updated_utc"])
            age = time.time() - updated.timestamp()

            if not 0 <= age <= 40:
                raise ValueError("Stale data")

            self.reply(200, {
                "updated_utc": d["updated_utc"],
                "account": d["account"],
                "server": d["server"],
                "currency": d["currency"],
                "contract_sizes": CONTRACTS,
                "positions": [
                    p for p in d["positions"]
                    if p.get("magic") == 260529
                ]
            })

        except Exception:
            self.reply(503, {"error": "Invalid or stale snapshot"})

print("READ ONLY PORTFOLIO SERVER READY", flush=True)
print("PORT: 8772", flush=True)

ThreadingHTTPServer(
    ("127.0.0.1", 8772), Handler
).serve_forever()
