import ast
import hashlib
import importlib
import json
import math
import os
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch, Mock
from datetime import datetime, timezone

import intraday_v4 as strategy
import v5_single_runner as runner
import sl_validation
import native_sl_bridge
import position_manager
import position_schema
import symbols_upgrade
import execution_guard
import broker_clock
import old_outcomes

ROOT = Path(__file__).resolve().parents[1]
NOW = 36000

def market():
    bars = {tf: [[NOW - sec * (30-i),100,103,99,101,20] for i in range(30)]
            for tf,sec in (("M5",300),("M15",900))}
    return {"bid":100.0,"ask":100.2,"point":0.1,"stops_level":2,
            "observed":NOW,"tick_time":NOW,"bars":bars}

def decision(action,sl,tp):
    return dict(action=action,sl=sl,tp=tp,reason="synthetic fixture")

def sl(action="MODIFY_SL", price=95):
    return {"action":action,"sl":price,"reason":"fixture"}

class StrategyTests(unittest.TestCase):
    def test_hold(self): self.assertEqual(strategy.convert_levels(decision("HOLD",None,None),market())["action"],"HOLD")
    def test_buy_levels(self):
        result=strategy.convert_levels(decision("BUY",2,4),market())
        self.assertLess(result["sl"],market()["bid"])
        self.assertGreater(result["tp"],market()["ask"])
    def test_sell_levels(self):
        result=strategy.convert_levels(decision("SELL",2,4),market())
        self.assertGreater(result["sl"],market()["ask"])
        self.assertLess(result["tp"],market()["bid"])
    def test_atr(self): self.assertEqual(strategy.calculate_atr(market()),4)
    def test_atr_missing(self):
        m=market();m["bars"]["M5"]=[]
        with self.assertRaises(ValueError):strategy.calculate_atr(m)
    def test_sl_atr_cap(self):
        with self.assertRaisesRegex(ValueError,"ATR limit"):strategy.convert_levels(decision("BUY",13,4),market())
    def test_tp_atr_cap(self):
        with self.assertRaisesRegex(ValueError,"ATR limit"):strategy.convert_levels(decision("SELL",2,25),market())
    def test_nan(self):
        with self.assertRaises(ValueError):strategy.convert_levels(decision("BUY",math.nan,4),market())
    def test_bool(self):
        with self.assertRaises(ValueError):strategy.convert_levels(decision("BUY",True,4),market())
    def test_spread(self):
        with self.assertRaises(ValueError):strategy.convert_levels(decision("BUY",0.1,4),market())
    def test_wrong_action(self):
        with self.assertRaises(ValueError):strategy.convert_levels(decision("WAIT",2,4),market())
    def test_hold_invalid_levels(self):
        with self.assertRaises(ValueError):strategy.convert_levels(decision("HOLD",1,None),market())
    def test_fresh_data(self):self.assertTrue(strategy.fresh(market(),"M5",NOW))
    def test_stale_market(self):
        m=market();m["observed"]=NOW-41
        self.assertFalse(strategy.fresh(m,"M5",NOW))
    def test_stale_tick(self):
        m=market();m["tick_time"]=NOW-91
        self.assertFalse(strategy.fresh(m,"M5",NOW))
    def test_future_candle(self):
        m=market();m["bars"]["M5"][-1][0]=NOW
        self.assertFalse(strategy.fresh(m,"M5",NOW))
    def test_insufficient_candles(self):
        m=market();m["bars"]["M15"]=m["bars"]["M15"][-10:]
        self.assertFalse(strategy.fresh(m,"M5",NOW))
    def test_crossed_quotes(self):
        m=market();m["bid"]=102
        self.assertFalse(strategy.fresh(m,"M5",NOW))

class SLTests(unittest.TestCase):
    def test_buy_tighten(self):self.assertTrue(sl_validation.validate_sl({"type":0,"sl":90},market(),sl())[0])
    def test_sell_tighten(self):self.assertTrue(sl_validation.validate_sl({"type":1,"sl":110},market(),sl(price=105))[0])
    def test_buy_widen(self):self.assertFalse(sl_validation.validate_sl({"type":0,"sl":96},market(),sl())[0])
    def test_sell_widen(self):self.assertFalse(sl_validation.validate_sl({"type":1,"sl":104},market(),sl(price=105))[0])
    def test_buy_min_gap(self):self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},market(),sl(price=99.95))[0])
    def test_sell_min_gap(self):self.assertFalse(sl_validation.validate_sl({"type":1,"sl":110},market(),sl(price=100.25))[0])
    def test_hold(self):self.assertEqual(sl_validation.validate_sl({"type":0,"sl":90},market(),sl("HOLD",None)),(False,"HOLD"))
    def test_wrong_action(self):self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},market(),sl("CLOSE"))[0])
    def test_bad_side(self):self.assertFalse(sl_validation.validate_sl({"type":7,"sl":90},market(),sl())[0])
    def test_invalid_price(self):self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},market(),sl(price=math.inf))[0])
    def test_bad_quotes(self):
        m=market();m["bid"]=105
        self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},m,sl())[0])
    def test_malformed_input(self):
        for pos,quote,proposal in ((None,market(),sl()), ({},market(),sl()),
                                  ({"type":0,"sl":90},None,sl()),
                                  ({"type":0,"sl":90},market(),None),
                                  ({"type":0,"sl":90},market(),{})):
            with self.subTest(pos=pos,quote=quote,proposal=proposal):
                self.assertFalse(sl_validation.validate_sl(pos,quote,proposal)[0])
    def test_invalid_stop_distance(self):
        for value in (-1, math.nan, math.inf, -math.inf, None, True, "bad"):
            m=market();m["stops_level"]=value
            with self.subTest(value=value):
                self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},m,sl())[0])
    def test_missing_stop_distance(self):
        m=market();del m["stops_level"]
        self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},m,sl())[0])
    def test_invalid_proposed_stop(self):
        for value in (None, "", True, False, math.nan, -1, 0):
            with self.subTest(value=value):
                self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},market(),sl(price=value))[0])
    def test_invalid_existing_stop(self):
        for value in (None, True, "bad", -1, math.nan):
            with self.subTest(value=value):
                self.assertFalse(sl_validation.validate_sl({"type":0,"sl":value},market(),sl())[0])
    def test_boolean_side(self):
        for value in (True, False):
            self.assertFalse(sl_validation.validate_sl({"type":value,"sl":90},market(),sl())[0])
    def test_overflowing_gap(self):
        m=market();m["point"]=1e308;m["stops_level"]=1e308
        self.assertFalse(sl_validation.validate_sl({"type":0,"sl":90},m,sl())[0])
    def test_zero_distance_valid(self):
        m=market();m["stops_level"]=0
        self.assertTrue(sl_validation.validate_sl({"type":0,"sl":90},m,sl())[0])
    def test_native_extract(self):
        d=native_sl_bridge.extract_native_stop({"trader_investment_plan":"**Stop Loss**: $1,250.50","final_rating":"BUY"})
        self.assertEqual(d["proposed_sl"],1250.5);self.assertFalse(d["execution_enabled"])
    def test_native_ambiguous(self):
        d=native_sl_bridge.extract_native_stop({"trader_investment_plan":"**Stop Loss**: 90\n**Stop Loss**: 91"})
        self.assertIsNone(d["proposed_sl"])

class ModelTests(unittest.TestCase):
    def response(self,d):
        res=Mock();res.json.return_value={"message":{"content":json.dumps(d)}}
        return res
    def test_hold_response(self):
        with patch.object(position_manager.requests,"post",return_value=self.response(sl("HOLD",None))) as post:
            self.assertEqual(position_manager.analyze_position({"type":0},market())["action"],"HOLD")
            self.assertEqual(post.call_args.kwargs["json"]["model"],"ta-qwen3-cloud:latest")
    def test_modify_response(self):
        with patch.object(position_manager.requests,"post",return_value=self.response(sl())):
            self.assertEqual(position_manager.analyze_position({},market())["sl"],95)
    def test_invalid_model_action(self):
        with patch.object(position_manager.requests,"post",return_value=self.response(sl("CLOSE"))):
            with self.assertRaises(ValueError):position_manager.analyze_position({},market())
    def test_invalid_hold(self):
        with patch.object(position_manager.requests,"post",return_value=self.response(sl("HOLD",95))):
            with self.assertRaises(ValueError):position_manager.analyze_position({},market())
    def test_invalid_sl(self):
        with patch.object(position_manager.requests,"post",return_value=self.response(sl(price=-1))):
            with self.assertRaises(ValueError):position_manager.analyze_position({},market())

class RecoveryTests(unittest.TestCase):
    def test_source_integrity(self):
        self.assertEqual(hashlib.sha256((ROOT/"v5/intraday_v4.py").read_bytes()).hexdigest(),runner.EXPECTED)
    def test_position_manager_integrity(self):
        self.assertEqual(hashlib.sha256((ROOT/"v5/native_runtime/position_manager.py").read_bytes()).hexdigest(),"09891bc9327316bd84dd969dd9b37b8e9184bcf2074984058f52bd6eeb66c7d3")
    def test_sl_integrity(self):
        self.assertEqual(hashlib.sha256((ROOT/"v5/native_runtime/sl_validation.py").read_bytes()).hexdigest(),"a7a4aaa965b1757e4125cb7f8e7f486a400e7f62088319d3dcc84a8c4aa74449")
    def test_final_symbols(self):
        self.assertEqual(set(symbols_upgrade.SYMBOLS),{"XAUUSD","EURUSD","GBPUSD","Wall Street 30","XAGUSD","USDJPY","GBPJPY","EURJPY","AUDUSD","USDCAD","NVDA","TSLA","AAPL"})
    def test_worker_same_symbols(self):
        tree=ast.parse((ROOT/"mt5/V5_Demo/demo_worker.py").read_text())
        lots=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="LOTS" for t in n.targets))
        self.assertEqual(lots,symbols_upgrade.LOTS)
    def test_ast_instrumentation(self):
        tree=runner.instrument((ROOT/"v5/intraday_v4.py").read_bytes(),"synthetic.jsonl")
        compile(tree,"fixture","exec")
        calls=[n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
        self.assertEqual(calls.count("_v5_record"),1);self.assertEqual(calls.count("_v5_manage"),1)
    def test_instrument_wrong_source(self):
        with self.assertRaises(RuntimeError):runner.instrument("pass","synthetic.jsonl")
    def test_external_runner_disabled(self):
        with self.assertRaisesRegex(RuntimeError,"External runtime disabled"):runner.main()
    def test_python_syntax(self):
        for path in (*ROOT.glob("v5/**/*.py"),*ROOT.glob("mt5/**/*.py")):
            ast.parse(path.read_text(),filename=str(path))
    def test_vendor_license(self):
        with zipfile.ZipFile(ROOT/"vendor/TA_Native_Original.zip") as z:
            self.assertEqual(z.read("LICENSE"),(ROOT/"vendor/LICENSE").read_bytes())
    def test_manager_runner_hash(self):
        self.assertIn(hashlib.sha256((ROOT/"v5/v5_single_runner.py").read_bytes()).hexdigest(),(ROOT/"v5/management_upgrade.py").read_text())
    def test_broker_clock(self):self.assertEqual(broker_clock.broker_utc(10000),2800)
    def test_memory_identity_patch(self):
        tree=ast.parse((ROOT/"mt5/V5_Demo/memory_metaquotes.py").read_text())
        identity=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="identity" for t in n.targets))
        self.assertEqual((ROOT/"mt5/V5_Demo/old_outcomes.py").read_text().count(identity),1)

class JournalTests(unittest.TestCase):
    def check(self,value):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            for name,table in (("execution.sqlite","journal"),("sl_execution.sqlite","sl_journal")):
                with sqlite3.connect(p/name) as db:
                    db.execute(f"CREATE TABLE {table}(result TEXT)")
                    db.execute(f"INSERT INTO {table} VALUES (?)",(value,))
            with patch.object(execution_guard,"ROOT",p):return execution_guard.check_pending()
    def test_completed(self):self.assertTrue(self.check('{"status":"DONE"}'))
    def test_pending(self):
        with self.assertRaisesRegex(RuntimeError,"Pending"):self.check(None)
    def test_uncertain(self):
        with self.assertRaisesRegex(RuntimeError,"Uncertain"):self.check('{"status":"UNCERTAIN"}')
    def test_position_hold(self):
        d={"action":"HOLD","tickets":[],"reason":"fixture"}
        self.assertEqual(position_schema.validate_position_decision(d,[]),d)
    def test_position_unknown(self):
        with self.assertRaises(ValueError):position_schema.validate_position_decision({"action":"CLOSE","tickets":[77],"reason":"fixture"},[])
    def test_legacy_wrong_identity(self):
        with patch.dict(os.environ,{"TA_V5_LEGACY_DEMO_ACCOUNT_ID":"100"}):
            with self.assertRaisesRegex(ValueError,"wrong demo account"):
                old_outcomes.outcomes({"account":101,"server":"deriv-demo","currency":"AED"},set(),"XAUUSD",NOW)
    def test_legacy_empty_snapshot(self):
        with patch.dict(os.environ,{"TA_V5_LEGACY_DEMO_ACCOUNT_ID":"100"}):
            self.assertEqual(old_outcomes.outcomes({"account":100,"server":"deriv-demo","currency":"AED","updated_utc":datetime.fromtimestamp(NOW,timezone.utc).isoformat(),"deals":[],"positions":[]},set(),"XAUUSD",NOW),[])
