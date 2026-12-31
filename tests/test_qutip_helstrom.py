"""Distinguish two qubit preparations through the local MCP."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_helstrom"


def rho(d, re=0, im=0):
    return {"real": [[d, re], [re, 1-d]], "imag": [[0, im], [-im, 0]]}


def request(**updates):
    return {"schema_version": 1, "state_a": rho(1), "state_b": rho(.5, .5), "prior_a": .5, **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_helstrom(req), engine.helstrom(req))


class HelstromTests(unittest.TestCase):
    def test_copy_and_convention(self):
        req = request()
        meta = engine.prepare_helstrom(req)
        req["state_a"]["real"][0].clear()
        req["state_b"]["imag"][0][1] = .1
        self.assertEqual(meta["state_a"], rho(1))
        self.assertEqual(meta["state_b"], rho(.5, .5))
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(api.qutip_capabilities()["helstrom"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(schema_version=2)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for v in (False, None, "1", 10**500, inf, nan, -1, 1.001, [], {}):
            bad.append(request(prior_a=v))
        for key in ("state_a", "state_b"):
            for d in (None, [], {}, dict(rho(.5), real=[[1, 0], [0, .01]]),
                      dict(rho(.5), imag=[[0, 1], [1, 0]]), dict(rho(.5), real=[[.5, .1], [0, .5]]),
                      dict(rho(.5), imag=[[.1, 0], [0, 0]]), rho(.5, .5, .000001),
                      rho(.5, nan), rho(.5, inf), rho(.5, True), rho(.5, 10**500), rho(-.1)):
                bad.append(request(**{key: d}))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.helstrom(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_helstrom(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_helstrom(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["decision"], "measure")
        for change in ({"versions": {}}, {"solver": "other"}, {"prior_a": .25},
                       {"state_a": rho(0)}, {"axis": None}, {"success_probability": 1}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key, original in raw["series"].items():
            for values in ([], [nan]*len(original), [True]*len(original), [-1]*len(original), original+[1]):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_oriented_axes(self):
        for axis, a, b in (("x", rho(.5, .5), rho(.5, -.5)),
                           ("y", rho(.5, 0, -.5), rho(.5, 0, .5)), ("z", rho(1), rho(0))):
            for sign, left, right in ((1, a, b), (-1, b, a)):
                out = solve(state_a=left, state_b=right, prior_a=.7)
                self.assertEqual(out["axis"][axis], sign)
                self.assertEqual(out["outcomes"], {"+1": "a", "-1": "b"})
                self.assertEqual(out["success_probability"], 1.)
                self.assertEqual(out["guess_a_given_a"], 1.)
                self.assertEqual(out["guess_a_given_b"], 0.)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_prior_and_ties(self):
        for p in (0., .1, .4, .6, .9, 1.):
            out = solve(state_a=rho(.6), state_b=rho(.4), prior_a=p)
            self.assertEqual(out["decision"], "always_a" if p >= .5 else "always_b")
            self.assertIsNone(out["axis"])
            self.assertIsNone(out["outcomes"])
            self.assertEqual(out["measurement_gain"], 0)
            self.assertEqual(out["success_probability"], max(p, 1-p))
        self.assertEqual(solve(state_b=rho(1))["decision"], "always_a")
        self.assertAlmostEqual(solve(state_a=rho(.6), state_b=rho(.4), prior_a=.59)["measurement_gain"], .01)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_unequal_priors_and_small_differences(self):
        out = solve(prior_a=.8)
        self.assertAlmostEqual(out["error_probability"], (1-sqrt(1-2*.8*.2))/2)
        self.assertAlmostEqual(out["measurement_gain"], .2-out["error_probability"])
        close = solve(state_a=rho(.500000001, 1e-9), state_b=rho(.5))
        self.assertAlmostEqual(close["axis"]["x"], 1/sqrt(2))
        self.assertAlmostEqual(close["axis"]["z"], 1/sqrt(2))
        for d, decision in ((2e-13, "always_a"), (2.01e-13, "measure")):
            self.assertEqual(solve(state_a=rho(.5, d), state_b=rho(.5))["decision"], decision)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_discriminacion_qubit(self):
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

                first = await simulate(data["helstrom"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertAlmostEqual(first["success_probability"], (1+1/sqrt(2))/2)
                self.assertAlmostEqual(first["axis"]["x"], -1/sqrt(2))
                self.assertAlmostEqual(first["axis"]["z"], 1/sqrt(2))
                for req in (request(prior_a=-.1), request(state_a=rho(.5, .6)), request(state_b=None)):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertTrue(reply.isError, req)
                reply = await client.call_tool("qutip_tomography", {"request": data["tomography"]["example"]})
                self.assertFalse(reply.isError)
                state = json.loads(reply.content[0].text)["density_matrix"]
                cross = await simulate(request(state_a=state, state_b=rho(.5)))
                self.assertAlmostEqual(cross["success_probability"], .75)
                self.assertAlmostEqual(cross["axis"]["y"], .8)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
