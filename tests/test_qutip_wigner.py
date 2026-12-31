"""Origin parity of one oscillator with incomplete readout."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, log, nan, pi
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_wigner_origin"


def request(e=100, o=900, n=1000):
    return {"schema_version": 1, "even": e, "odd": o, "trials": n}


def solve(*args, **kwargs):
    req = request(*args, **kwargs)
    return api.check_result(engine.prepare_wigner_origin(req), engine.wigner_origin(req))


class WignerOriginTests(unittest.TestCase):
    def test_exact_endpoints(self):
        self.assertEqual(api.qutip_capabilities()["wigner_origin"]["example"], request())
        req = request()
        meta = engine.prepare_wigner_origin(req)
        req["odd"] = 1
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["odd"], 900)
        for n in (1, 2, 5, 6, 100, 1000000):
            once = engine.prepare_wigner_origin(request(0, n, n))
            self.assertEqual(once["lower_wigner"], -1/pi)
            self.assertAlmostEqual(once["upper_wigner"], (1-2*exp(-log(40)/n))/pi, delta=1e-14)
            self.assertEqual(once["status"], "negative" if n >= 6 else "inconclusive")

    def test_reject_before_sdk(self):
        bad = [None, [], {}, dict(request(), postselect=True), dict(request(), alpha=1),
               request(101), request(0, 0, 0), request(0, 0, 1000001)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
            for val in (True, False, 1., "1", nan, float("inf"), 10**500, -1, None, [], {}, 1000001):
                bad.append(dict(request(), **{key: val}))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.wigner_origin(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_wigner_origin(request())
            invoke.assert_not_called()

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_wigner_origin(request())
        raw = engine.wigner_origin(request())
        self.assertEqual(api.check_result(meta, raw)["status"], "negative")
        for change in ({"parity": .1}, {"odd": 5}, {"confidence": .99}, {"status": "positive"},
                       {"versions": {}}, {"unclassified": 1}, {"upper_wigner": 0}, {"wigner_origin": None}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for value in (True, nan, .1, 1., 2.01):
                modified = deepcopy(raw)
                modified["series"][key][0] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, modified)
            modified = deepcopy(raw)
            modified["series"][key].pop()
            with self.assertRaises(RuntimeError):
                api.check_result(meta, modified)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_even_odd_and_balanced(self):
        for e, o, sign, status in [(1000, 0, 1, "positive"), (0, 1000, -1, "negative"),
                                   (500, 500, 0, "inconclusive")]:
            data = solve(e, o)
            self.assertEqual(data["status"], status)
            self.assertEqual(data["parity"], sign)
            self.assertAlmostEqual(data["wigner_origin"], sign/pi)
            for key in ("fock_01", "fock_23"):
                for origin in data["series"][key]:
                    self.assertAlmostEqual(origin, sign/pi)
            for flag in ("sampling", "physical_device", "state_reconstructed", "calibration_verified",
                         "loss_corrected"):
                self.assertIs(data[flag], False)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_unclassified_envelope(self):
        out = solve(100, 800)
        self.assertEqual(out["unclassified"], 100)
        self.assertEqual(out["status"], "negative")
        self.assertEqual(out["parity_range"], [-.8, -.6])
        self.assertIsNone(out["parity"])
        self.assertIsNone(out["wigner_origin"])
        self.assertEqual(out["lower_wigner"], solve()["lower_wigner"])
        self.assertEqual(out["upper_wigner"], solve(200, 800)["upper_wigner"])
        for values in out["series"].values():
            for v, p in zip(values, out["parity_range"], strict=True):
                self.assertAlmostEqual(v, p/pi)
        self.assertEqual(solve(100, 500)["status"], "inconclusive")
        lost = solve(0, 0)
        self.assertEqual(lost["status"], "inconclusive")
        self.assertEqual([lost["lower_wigner"], lost["upper_wigner"]], [-1/pi, 1/pi])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reversal_and_statistics(self):
        a, b, c = solve(), solve(900, 100), solve(1, 9, 10)
        self.assertEqual(a["status"], "negative")
        self.assertEqual(b["status"], "positive")
        self.assertEqual(c["status"], "inconclusive")
        self.assertEqual(a["wigner_origin"], c["wigner_origin"])
        self.assertAlmostEqual(a["lower_wigner"], -b["upper_wigner"])
        self.assertAlmostEqual(a["upper_wigner"], -b["lower_wigner"])
        self.assertLess(a["upper_wigner"], 0)
        self.assertGreater(c["upper_wigner"], 0)
        self.assertEqual(solve(49, 51, 100)["status"], "inconclusive")
        self.assertEqual(solve(490000, 510000, 1000000)["status"], "negative")

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_wigner_origen(self):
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

                first = await simulate(data["wigner_origin"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertEqual(first["status"], "negative")
                self.assertAlmostEqual(first["wigner_origin"], -.8/pi)
                self.assertAlmostEqual(first["lower_wigner"], -.2697971213)
                self.assertAlmostEqual(first["upper_wigner"], -.2370007152)
                for bad in (request(-1), request(101), request(True), data["sideband"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                small = await simulate(request(1, 9, 10))
                self.assertEqual(small["status"], "inconclusive")
                missing = await simulate(request(100, 800))
                self.assertEqual(missing["status"], "negative")
                self.assertIsNone(missing["wigner_origin"])
                self.assertEqual(await simulate(request()), first)

        asyncio.run(asyncio.wait_for(exercise(), timeout=60))
