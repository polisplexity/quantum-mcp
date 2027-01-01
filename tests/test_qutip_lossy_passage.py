"""Dissipative transfer, cumulative loss and end-to-end MCP checks."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, pi, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "qutip_lossy_passage"
ORDERS = ("receiver_first", "sender_first")


def request(**updates):
    return {"schema_version": 1, "peak_rad_per_us": 2, "duration_us": 8, "middle_decay_per_us": .5,
            "times_us": [0, 2, 4, 6, 8], **updates}


def solve(**updates):
    d = request(**updates)
    return api.check_result(engine.prepare_lossy_passage(d), engine.lossy_passage(d))


class LossyPassageContract(unittest.TestCase):
    def test_discovery(self):
        cap = api.qutip_capabilities()
        self.assertIn(TOOL, cap["operations"])
        entry = cap["lossy_passage"]
        self.assertEqual(entry["example"], request())
        self.assertEqual(entry["orders"], list(ORDERS))
        self.assertEqual(len(set(entry["series"])), 8)
        with patch.object(api.runtime, "execute_sync", return_value=42) as run:
            self.assertEqual(api.qutip_lossy_passage(request()), 42)
            run.assert_called_once_with(TOOL, request())

    def test_metadata(self):
        d = request(middle_decay_per_us=3)
        m = engine.prepare_lossy_passage(d)
        d["times_us"].clear()
        self.assertEqual(m["times_us"], request()["times_us"])
        self.assertEqual(m["basis"], ["|100>", "|010>", "|001>", "|000>"])
        self.assertEqual(m["links_12_23_over_peak"]["receiver_first"], ["sin(theta)", "cos(theta)"])
        self.assertNotEqual(m["input_sha256"], engine.prepare_lossy_passage(request())["input_sha256"])

    def test_strict_contract_before_sdk(self):
        bad = [None, [], {}, request(reset=True), request(middle_decay_per_us=5.01), request(schema_version=1.0), request(duration_us=0)]
        for key in ("peak_rad_per_us", "duration_us", "middle_decay_per_us"):
            partial = request()
            del partial[key]
            bad.append(partial)
            for value in (True, False, None, "1", -1, 1e-10, 11, nan, inf, -inf, 10**300, [], {}):
                bad.append(request(**{key: value}))
        for times in ([0], [1, 8], [0, 0, 8], [0, 1e-7, 8], [0, 8.1], [0, 7.9], [0, nan, 8],
                      [0, True, 8], [0, 2, 1, 8], [0, "8"], [8*k/101 for k in range(102)], (0, 8)):
            bad.append(request(times_us=times))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for d in bad:
                with self.assertRaises(ValueError):
                    engine.lossy_passage(d)

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.lossy_passage(request())


@unittest.skipUnless(engine._installed() == engine.SDK, "requires QuTiP")
class LossyPassageDynamics(unittest.TestCase):
    def test_integrated_middle_population(self):
        # Composite Simpson quadrature of gamma * P2 from the returned site data.
        result = solve(peak_rad_per_us=1, duration_us=2, times_us=[i/50 for i in range(101)])
        for order in ORDERS:
            middle = result["series"][order+"_2"]
            integral = (middle[0]+middle[-1]+4*sum(middle[1::2])+2*sum(middle[2:-1:2]))/150
            self.assertAlmostEqual(result[order]["final_loss"], .5*integral, delta=1e-7)

    def test_unconditional_arrival_and_loss_between_samples(self):
        out = solve(times_us=[0, 8])
        for order, arrival, lost in (("receiver_first", .93769663706, .04532406214),
                                     ("sender_first", .12835720259, .85621766106)):
            data = out[order]
            self.assertAlmostEqual(data["final_arrival"], arrival, places=9)
            self.assertAlmostEqual(data["final_loss"], lost, places=9)
            self.assertAlmostEqual(data["final_on_sites_1_and_2"], 1-arrival-lost)
            self.assertLess(data["final_arrival"], data["ideal_final_arrival"])
        self.assertGreater(out["sender_first"]["final_loss"], .85)
        self.assertLess(max(out["series"]["sender_first_2"]), .016)

    def test_no_decay_recovers_ideal_pulses(self):
        out = solve(middle_decay_per_us=0)
        d = request()
        del d["middle_decay_per_us"]
        ideal = engine.adiabatic_passage(d)
        self.assertFalse(out["loss"])
        for order in ORDERS:
            self.assertEqual(out["series"][order+"_lost"], [0.]*5)
        for key, values in ideal["series"].items():
            for x, y in zip(values, out["series"][key], strict=True):
                self.assertAlmostEqual(x, y, places=9)

    def test_no_exchange(self):
        out = solve(peak_rad_per_us=0, middle_decay_per_us=5)
        for order in ORDERS:
            self.assertEqual(out["series"][order+"_1"], [1.]*5)
            self.assertEqual(out[order]["final_arrival"], 0)
            self.assertEqual(out[order]["final_loss"], 0)

    def test_conservation_and_monotone_loss_at_extremes(self):
        for g, t, r in ((1e-9, 1e-6, 1e-9), (10, 1e-6, 5), (10, 10, 5), (10, 10, 1e-9)):
            times = [0, t] if t < .1 else [i/10 for i in range(101)]
            out = solve(peak_rad_per_us=g, duration_us=t, middle_decay_per_us=r, times_us=times)
            self.assertLess(out["max_abs_error"], 1e-9)
            for order in ORDERS:
                columns = [out["series"][order+"_"+k] for k in ("1", "2", "3", "lost")]
                self.assertEqual(columns[-1], sorted(columns[-1]))
                for row in zip(*columns, strict=True):
                    self.assertAlmostEqual(sum(row), 1, places=12)

    def test_reject_forged_worker_response(self):
        meta = engine.prepare_lossy_passage(request())
        raw = engine.lossy_passage(request())
        for key in raw["series"]:
            for val in (True, nan, 1.1, .123):
                changed = deepcopy(raw)
                changed["series"][key][1] = val
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
        for k, v in (("versions", {}), ("duration_us", 4), ("peak_rad_per_us", 1),
                     ("middle_decay_per_us", 0)):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, k: v})
        raw["series"]["sender_first_2"][0] = -1e-14
        with self.assertRaises(RuntimeError):
            api.check_result(meta, raw)

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_perdida_traslado(self):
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
                args = {"request": caps["lossy_passage"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"])
                self.assertAlmostEqual(out["receiver_first"]["final_arrival"], .93769663706)
                self.assertAlmostEqual(out["receiver_first"]["final_loss"], .04532406214)
                self.assertAlmostEqual(out["sender_first"]["final_loss"], .85621766106)
                for v in (-1, True, "1", 5.1):
                    bad = {"request": request(middle_decay_per_us=v)}
                    self.assertTrue((await client.call_tool(TOOL, bad)).isError)
                self.assertEqual(out, await call(TOOL, args))
                ideal = await call("qutip_adiabatic_passage",
                                   {"request": caps["adiabatic_passage"]["example"]})
                for order in ORDERS:
                    self.assertAlmostEqual(out[order]["ideal_final_arrival"], ideal[order]["final_arrival"])
                pair = {"request": {"schema_version": 1, "left_rad_per_us": 1,
                                    "right_rad_per_us": 1, "times_us": [0, pi/sqrt(2)]}}
                qubit = await call("qutip_qubit_transfer", pair)
                self.assertAlmostEqual(qubit["series"]["mean_corrected"][1], 1)

        asyncio.run(exercise())
