"""Run portfolio tests with no third-party installation or network access."""
import os
import socket
import sys
import types
import unittest
from pathlib import Path

os.environ.pop("TA_V5_ENABLE_EXTERNAL_RUNTIME", None)
sys.dont_write_bytecode = True

def blocked(*args, **kwargs):
    raise AssertionError("Network access is disabled during offline verification")

socket.socket.connect = blocked
socket.socket.connect_ex = blocked
socket.getaddrinfo = blocked
# The supplied APIs import requests. Only the one model method under test is mocked.
requests = types.ModuleType("requests")
requests.get = requests.post = requests.Session = blocked
sys.modules["requests"] = requests

root = Path(__file__).resolve().parent
sys.path[:0] = [str(root / "v5"), str(root / "v5/native_runtime"), str(root / "mt5/V5_Demo")]
suite = unittest.defaultTestLoader.discover(str(root / "tests"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
