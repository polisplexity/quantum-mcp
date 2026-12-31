"""Test measured Bell-state correlations through the local MCP."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, log, nan, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_bell_witness"


def request(**updates):
    return {"schema_version": 1, "xx_counts": {"00": 50, "11": 50},
            "yy_counts": {"01": 50, "10": 50}, "zz_counts": {"00": 50, "11": 50}, **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_bell_witness(req), engine.bell_witness(req))


class BellWitnessTests(unittest.TestCase):
    def test_histograms_are_copied(self):
        req = request()
        meta = engine.prepare_bell_witness(req)
        req["xx_counts"].clear()
        self.assertEqual(meta["xx_counts"], request()["xx_counts"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(api.qutip_capabilities()["bell_witness"]["example"], request())

    def test_malformed_counts_rejected_before_sdk(self):
        invalid = [None, [], {}, request(shots=100), request(schema_version=True),
                   request(schema_version=1.), request(schema_version=2)]
        for key in request():
            invalid.append({k: v for k, v in request().items() if k != key})
            if key == "schema_version":
                continue
            for value in (None, [], False, {}, {0: 1}, {"00": 1, "2": 0}, {"00": 700000, "01": 300001}):
                invalid.append(request(**{key: value}))
            for n in (False, None, "1", 1., inf, nan, 0, -1, 1000001):
                invalid.append(request(**{key: {"01": n}}))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for req in invalid:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.bell_witness(req)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_projectors_and_target_specificity(self):
        even, odd = {"00": 50, "11": 50}, {"01": 50, "10": 50}
        for i, (x, y, z) in enumerate(((even, odd, even), (odd, even, even),
                                        (even, even, odd), (odd, odd, odd))):
            out = solve(xx_counts=x, yy_counts=y, zz_counts=z)
            self.assertEqual(out["bell_order"], ["Phi+", "Phi-", "Psi+", "Psi-"])
            self.assertEqual(out["reference"]["bell_overlaps"], [float(j == i) for j in range(4)])
            self.assertLess(out["max_abs_error"], 1e-12)
            self.assertEqual(out["status"], "inconclusive" if i else "entanglement_detected")

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_classical_mixture_same_zz(self):
        flat = {"00": 25, "01": 25, "10": 25, "11": 25}
        out = solve(xx_counts=flat, yy_counts=flat)
        self.assertEqual(out["zz_counts"], solve()["zz_counts"])
        self.assertEqual(out["fidelity_estimate"], .5)
        self.assertLess(out["lower_bound"], .5)
        self.assertEqual(out["status"], "inconclusive")

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_fixed_samples_and_unequal_sizes(self):
        for n in (1, 7, 8, 1000000):
            out = solve(xx_counts={"11": n}, yy_counts={"10": n}, zz_counts={"00": n})
            self.assertEqual(out["status"], "entanglement_detected" if n >= 8 else "inconclusive")
            self.assertEqual(out["upper_bound"], 1.)
            self.assertAlmostEqual(out["lower_bound"], max(0, 1-sqrt(3*log(160)/(8*n))))
        out = solve(xx_counts={"00": 20, "11": 0}, yy_counts={"10": 30}, zz_counts={"11": 40})
        self.assertEqual(out["shots"], [20, 30, 40])
        self.assertAlmostEqual(out["radius"], sqrt(13*log(160)/960))
        self.assertEqual(out["status"], "entanglement_detected")

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_inconsistent_and_noisy_correlations(self):
        out = solve(yy_counts={"00": 100})
        self.assertEqual(out["reference"]["bell_overlaps"], [.5, .5, .5, -.5])
        self.assertEqual(out["status"], "incompatible_counts")
        self.assertIsNone(out["lower_bound"])
        self.assertIsNone(out["upper_bound"])
        # A small negative raw overlap is allowed if the intervals admit a state.
        out = solve(yy_counts={"00": 10, "01": 90})
        self.assertAlmostEqual(min(out["reference"]["bell_overlaps"]), -.05)
        self.assertEqual(out["status"], "entanglement_detected")

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_reject_worker_tampering(self):
        meta = engine.prepare_bell_witness(request())
        result = engine.bell_witness(request())
        for key, value in (("correlations", [1, 1, 1]), ("bell_overlaps", [0, 1, 0, 0]),
                           ("correlations", [1, nan, 1]), ("bell_overlaps", [1, 0, 0])):
            forged = deepcopy(result)
            forged["series"][key] = value
            with self.assertRaises(RuntimeError):
                api.check_result(meta, forged)
        for change in ({"xx_counts": {"00": 100}}, {"target": "Psi+"}, {"status": "inconclusive"}):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**result, **change})

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_testigo_entrelazamiento(self):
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

                first = await simulate(data["bell_witness"]["example"])
                self.assertEqual(first["status"], "entanglement_detected")
                self.assertAlmostEqual(first["lower_bound"], .8620438409960365)
                self.assertFalse(first["physical_device"] or first["sampling"])
                for bad in ({"00": True}, {"0": 50}, {"00": 0}, {"00": 1.1}):
                    reply = await client.call_tool(TOOL, {"request": request(xx_counts=bad)})
                    self.assertTrue(reply.isError)
                flat = {"00": 25, "01": 25, "10": 25, "11": 25}
                mixture = await simulate(request(xx_counts=flat, yy_counts=flat))
                self.assertEqual(mixture["status"], "inconclusive")
                self.assertEqual((await simulate(request(yy_counts={"00": 100})))["status"],
                                 "incompatible_counts")
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
