"""Pulse selection under joint constraints and end-to-end MCP checks."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "qutip_passage_plan"
ORDERS = ("receiver_first", "sender_first")


def request(**updates):
    return {"schema_version": 1, "peak_rad_per_us": 2, "middle_decay_per_us": .5,
            "durations_us": [8, 1, 6, 7], "min_arrival": .9, "max_loss": .05, **updates}


def solve(**updates):
    d = request(**updates)
    return api.check_result(engine.prepare_passage_plan(d), engine.passage_plan(d))


class PassagePlanContract(unittest.TestCase):
    def test_discovery(self):
        cap = api.qutip_capabilities()
        self.assertIn(TOOL, cap["operations"])
        entry = cap["passage_plan"]
        self.assertEqual(entry["example"], request())
        self.assertEqual(entry["orders"], list(ORDERS))
        self.assertEqual(len(set(entry["series"])), 8)
        with patch.object(api.runtime, "execute_sync", return_value=42) as run:
            self.assertEqual(api.qutip_passage_plan(request()), 42)
            run.assert_called_once_with(TOOL, request())

    def test_metadata(self):
        d = request(max_loss=.1)
        m = engine.prepare_passage_plan(d)
        d["durations_us"].clear()
        self.assertEqual(m["durations_us"], request()["durations_us"])
        self.assertEqual(m["basis"], ["|100>", "|010>", "|001>", "|000>"])
        self.assertNotIn("times_us", m)
        self.assertNotIn("duration_us", m)
        self.assertNotEqual(m["input_sha256"], engine.prepare_passage_plan(request())["input_sha256"])

    def test_strict_contract_before_sdk(self):
        bad = [None, [], {}, request(reset=True), request(middle_decay_per_us=5.1),
               request(schema_version=1.), request(peak_rad_per_us=1e-10),
               request(middle_decay_per_us=1e-10), request(max_loss=1.01), request(min_arrival=1.01)]
        for key in request():
            partial = request()
            del partial[key]
            bad.append(partial)
            for value in (True, False, None, "1", -1, 11, nan, inf, -inf, 10**300, [], {}):
                bad.append(request(**{key: value}))
        for times in ([0], [0.0000001], [10.01], [1, 1.], [1, nan], [inf], ["2"], [1, False],
                      [2, {}], (1, 2), [k/10 for k in range(1, 18)]):
            bad.append(request(durations_us=times))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for d in bad:
                with self.assertRaises(ValueError):
                    engine.passage_plan(d)

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.passage_plan(request())


@unittest.skipUnless(engine._installed() == engine.SDK, "requires QuTiP")
class PassagePlanDynamics(unittest.TestCase):
    def test_shortest_match_and_single_transfer_equivalence(self):
        out = solve()
        self.assertEqual(out["status"], "feasible")
        self.assertEqual(out["shortest_us"], 7)
        self.assertEqual(out["shortest_orders"], ["receiver_first"])
        self.assertEqual(out["selected"], out["alternatives"][6])
        self.assertAlmostEqual(out["selected"]["final_arrival"], .936724073556, places=9)
        self.assertAlmostEqual(out["selected"]["final_loss"], .049312817964, places=9)
        self.assertEqual(len(out["alternatives"]), 8)
        for i, t in enumerate(request()["durations_us"]):
            trial = dict(schema_version=1, peak_rad_per_us=2, duration_us=t,
                         middle_decay_per_us=.5, times_us=[0, t])
            single = api.check_result(engine.prepare_lossy_passage(trial), engine.lossy_passage(trial))
            for j, order in enumerate(ORDERS):
                row = out["alternatives"][2*i+j]
                self.assertEqual((row["duration_us"], row["order"]), (t, order))
                for k in ("final_arrival", "final_loss", "final_on_sites_1_and_2"):
                    self.assertEqual(row[k], single[order][k])
        self.assertEqual(out["selected"], solve(durations_us=[1, 7, 6, 8])["selected"])
        self.assertEqual(solve(max_loss=.07)["shortest_us"], 6)

    def test_joint_constraints_can_fail_separately(self):
        out = solve(durations_us=[1], min_arrival=.5, max_loss=.1)
        self.assertEqual(out["status"], "no_feasible_candidate")
        self.assertIsNone(out["selected"])
        self.assertIsNone(out["shortest_us"])
        self.assertEqual(out["shortest_orders"], [])
        flags = [(r["meets_arrival"], r["meets_loss"]) for r in out["alternatives"]]
        self.assertEqual(flags, [(False, True), (True, False)])
        self.assertEqual(solve(min_arrival=.5, max_loss=.2)["selected"]["order"], "sender_first")

    def test_nonmonotone_acceptance(self):
        out = solve(durations_us=[3, 4, 5], min_arrival=.87, max_loss=.2)
        self.assertEqual([r["feasible"] for r in out["alternatives"][::2]], [True, False, True])
        self.assertEqual(out["shortest_us"], 3)

    def test_tie_and_zero_decay(self):
        out = solve(middle_decay_per_us=0, min_arrival=0, max_loss=0)
        self.assertEqual(out["shortest_us"], 1)
        self.assertEqual(out["shortest_orders"], list(ORDERS))
        self.assertEqual(out["selected"]["order"], ORDERS[0])
        for r in out["alternatives"]:
            self.assertEqual(r["final_loss"], 0)
            self.assertTrue(r["feasible"] and r["near_boundary"])

    def test_inclusive_limits_without_hidden_slack(self):
        critical = solve()["selected"]
        out = solve(durations_us=[7], min_arrival=critical["final_arrival"],
                    max_loss=critical["final_loss"])
        self.assertTrue(out["selected"]["near_boundary"])
        self.assertIsNone(solve(durations_us=[7], max_loss=critical["final_loss"]-1e-12)["selected"])
        self.assertIsNone(solve(peak_rad_per_us=0, min_arrival=1e-12)["selected"])
        self.assertEqual(solve(peak_rad_per_us=0, min_arrival=0, max_loss=0)["shortest_us"], 1)
        many = solve(peak_rad_per_us=10, middle_decay_per_us=5,
                     durations_us=[1e-6]+[10-i/4 for i in range(15)])
        self.assertEqual(len(many["alternatives"]), 32)

    def test_reject_forged_worker_response(self):
        meta = engine.prepare_passage_plan(request())
        raw = engine.passage_plan(request())
        for key in raw["series"]:
            for val in (True, nan, 1.1, .123):
                changed = deepcopy(raw)
                changed["series"][key][1] = val
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
        for k, v in (("versions", {}), ("durations_us", [7]), ("max_loss", .5),
                     ("selected", {}), ("middle_decay_per_us", 0)):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, k: v})
        # A negative value smaller than the reference tolerance is still unphysical.
        stopped = request(peak_rad_per_us=0)
        quiet = engine.passage_plan(stopped)
        quiet["series"]["receiver_first_lost"][0] = -1e-14
        with self.assertRaises(RuntimeError):
            api.check_result(engine.prepare_passage_plan(stopped), quiet)

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_seleccion_pulso(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"])
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)

                async def call(name, args):
                    ans = await client.call_tool(name, args)
                    self.assertFalse(ans.isError, ans.content[0].text)
                    return json.loads(ans.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(tools), set(caps["operations"]))
                args = {"request": caps["passage_plan"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"])
                self.assertEqual(out["shortest_us"], 7)
                self.assertEqual(out["selected"]["order"], "receiver_first")
                self.assertEqual(len(out["alternatives"]), 8)
                for d in (request(durations_us=[1, 1.]), request(max_loss=True),
                          request(min_arrival=-1), request(durations_us=[])):
                    self.assertTrue((await client.call_tool(TOOL, {"request": d})).isError)
                self.assertEqual(out, await call(TOOL, args))
                no = await call(TOOL, {"request": request(min_arrival=.95)})
                self.assertIsNone(no["selected"])
                single = {"schema_version": 1, "peak_rad_per_us": 2, "middle_decay_per_us": .5,
                          "duration_us": 7, "times_us": [0, 7]}
                check = await call("qutip_lossy_passage", {"request": single})
                for k in ("final_arrival", "final_loss"):
                    self.assertEqual(out["selected"][k], check["receiver_first"][k])

        asyncio.run(exercise())
