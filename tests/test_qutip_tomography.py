"""Reconstruct a qubit from finite Pauli counts through the local MCP."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, log, nan, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_tomography"


def request(**updates):
    return {"schema_version": 1, "x_counts": [80, 20], "y_counts": [90, 10],
            "z_counts": [50, 50], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_tomography(req), engine.tomography(req))


class TomographyTests(unittest.TestCase):
    def test_copy_and_convention(self):
        req = request()
        meta = engine.prepare_tomography(req)
        req["x_counts"].clear()
        req["z_counts"][0] = -1
        self.assertEqual(meta["x_counts"], [80, 20])
        self.assertEqual(meta["z_counts"], [50, 50])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["count_order"], ["+1", "-1"])
        self.assertEqual(api.qutip_capabilities()["tomography"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(schema_version=2)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("x_counts", "y_counts", "z_counts"):
            for pair in (None, {}, (1, 1), [], [1], [1, 2, 3], [0, 0], [1, 1_000_000]):
                bad.append(request(**{key: pair}))
            for v in (False, None, "1", 1., 10**500, inf, nan, -1, [], {}):
                bad.extend((request(**{key: [1, v]}), request(**{key: [v, 1]})))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.tomography(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_tomography(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_tomography(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["status"], "pure")
        for change in ({"versions": {}}, {"solver": "other"}, {"x_counts": [8, 2]},
                       {"count_order": ["-1", "+1"]}, {"purity": 1}, {"density_matrix": None}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key, original in raw["series"].items():
            for values in ([], [nan]*len(original), [True]*len(original), [-1]*len(original), original+[1]):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_y_sign_and_phase(self):
        for pair, sign in (([90, 10], 1), ([10, 90], -1)):
            out = solve(y_counts=pair)
            self.assertEqual(out["status"], "pure")
            self.assertEqual(out["purity"], 1)
            self.assertEqual(out["linear_bloch"], {"x": .6, "y": .8*sign, "z": 0})
            self.assertEqual(out["density_matrix"]["real"], [[.5, .3], [.3, .5]])
            self.assertEqual(out["density_matrix"]["imag"], [[0, -.4*sign], [.4*sign, 0]])
            self.assertEqual(out["linear_min_eigenvalue"], 0)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_mixed_and_eigenstates(self):
        balanced = {k: [1, 1] for k in ("x_counts", "y_counts", "z_counts")}
        center = solve(**balanced)
        self.assertEqual(center["status"], "mixed")
        self.assertEqual(center["purity"], .5)
        self.assertEqual(center["density_matrix"]["real"], [[.5, 0], [0, .5]])
        self.assertEqual(solve(x_counts=[65, 35], y_counts=[70, 30])["purity"], .625)
        for axis in "xyz":
            for s, pair in ((1, [1, 0]), (-1, [0, 1])):
                out = solve(**{**balanced, axis+"_counts": pair})
                self.assertEqual(out["linear_bloch"][axis], s)
                self.assertEqual(out["status"], "pure")
                self.assertTrue(out["intervals_allow_state"])
        self.assertEqual(solve(x_counts=[2, 1], y_counts=[5, 1], z_counts=[10, 2])["status"], "pure")

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_outside_and_finite_shots(self):
        for n, possible in ((10, True), (10000, False)):
            out = solve(x_counts=[n, 0], y_counts=[n, 0], z_counts=[n, 0])
            self.assertEqual(out["status"], "outside_bloch_ball")
            self.assertIsNone(out["density_matrix"])
            self.assertIsNone(out["purity"])
            self.assertEqual(out["intervals_allow_state"], possible)
            self.assertAlmostEqual(out["linear_min_eigenvalue"], (1 - sqrt(3))/2)
        out = solve(x_counts=[8, 2], y_counts=[18, 2], z_counts=[500, 500])
        self.assertEqual(out["shots"], {"x": 10, "y": 20, "z": 1000})
        self.assertAlmostEqual(out["simultaneous_95_intervals"]["z"][1], sqrt(2*log(120)/1000))
        self.assertEqual(out["simultaneous_95_intervals"]["x"][1], 1)
        tiny = solve(x_counts=[1_000_000, 0], y_counts=[500000, 499999])
        self.assertLess(tiny["linear_min_eigenvalue"], 0)
        self.assertGreater(tiny["linear_min_eigenvalue"], -1e-9)
        self.assertIsNone(tiny["density_matrix"])

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_tomografia_qubit(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("qutip_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(data["operations"]), set(tools))

                async def simulate(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await simulate(data["tomography"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["status"], "pure")
                self.assertEqual(first["density_matrix"]["imag"][0][1], -.4)
                mixed = await simulate(request(x_counts=[65, 35], y_counts=[70, 30]))
                self.assertEqual(mixed["purity"], .625)
                for pair in ([0, 0], [True, 1], [1.0, 3], ["3", 1], [1000000, 1]):
                    reply = await client.call_tool(TOOL, {"request": request(x_counts=pair)})
                    self.assertTrue(reply.isError, pair)
                outside = await simulate(request(z_counts=[51, 49]))
                self.assertIsNone(outside["density_matrix"])
                self.assertTrue(outside["intervals_allow_state"])
                reply = await client.call_tool("qutip_simulate", {"request": api.qutip_example()})
                self.assertFalse(reply.isError)
                prior = json.loads(reply.content[0].text)["series"]
                plus = await simulate(request(x_counts=[10, 0], y_counts=[5, 5]))
                for axis in "xyz":
                    self.assertAlmostEqual(plus["linear_bloch"][axis], prior[axis][0], delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
