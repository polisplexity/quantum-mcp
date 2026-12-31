"""End-pair entanglement after an ideal Bell measurement on two noisy links."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
from itertools import product
import json
from math import inf, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_entanglement_swap"
LABELS = ("Phi+", "Phi-", "Psi+", "Psi-")


def request(**changes):
    return {"schema_version": 1, "left_weights": [9, 1, 0, 0], "right_weights": [8, 0, 2, 0], **changes}


def pure(i):
    return [int(i == j) for j in range(4)]


def simulate(req):
    return api.check_result(engine.prepare_entanglement_swap(req), engine.entanglement_swap(req))


class SwapTests(unittest.TestCase):
    def test_contract_and_copies(self):
        req = request()
        meta = engine.prepare_entanglement_swap(req)
        req["left_weights"].clear()
        req["right_weights"].clear()
        self.assertEqual({k: meta[k] for k in request()}, request())
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["outcome_order"], list(LABELS))
        self.assertEqual(meta["correction_on_d"], ["I", "Z", "X", "XZ"])
        caps = api.qutip_capabilities()["entanglement_swap"]
        self.assertEqual(caps["example"], request())
        self.assertEqual(caps["bell_order"], list(LABELS))

    def test_bad_input_precedes_solver(self):
        bad = [None, [], {}, request(shots=4), request(postselect=0), request(schema_version=1.),
               request(schema_version=True), request(schema_version=0)]
        bad.extend({k: v for k, v in request().items() if k != omit} for omit in request())
        for key in ("left_weights", "right_weights"):
            for v in (None, "1000", {}, 1, (1, 0, 0, 0), [], [0]*4, [1]*3, [1]*5):
                bad.append(request(**{key: v}))
            for v in (True, False, None, 1., [], "4", -1, 1000001, 10**500, nan, inf, .5):
                bad.append(request(**{key: [1, 0, v, 0]}))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.entanglement_swap(req)
            sdk.assert_not_called()

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_entanglement_swap(request())
            invoke.assert_not_called()

    def test_forged_branches_rejected(self):
        meta = engine.prepare_entanglement_swap(request())
        valid = {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": engine.SDK},
                 "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, valid)["negativity"], .22)
        for change in ({"correction_on_d": ["I"]*4}, {"outcome_order": list(reversed(LABELS))},
                       {"input_sha256": ""}, {"left_weights": pure(0)}, {"versions": {}}, {"sampling": True}):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, dict(valid, **change))
        for key in valid["series"]:
            for values in ([], [nan]*4, [True]*4, [1]*4, [1.5]*4, [0, .5, 0]):
                forged = deepcopy(valid)
                forged["series"][key] = values
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, forged)
        # Disturb each of the four terms by less than the tolerance but
        # push their sum outside the allowed probability normalization.
        for keys in (["probability"], ["corrected_" + key for key in LABELS]):
            forged = deepcopy(valid)
            for key in keys:
                forged["series"][key] = [v + .6e-9 for v in valid["series"][key]]
            with self.assertRaisesRegex(RuntimeError, "Unnormalized"):
                api.check_result(meta, forged)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_all_pure_inputs_and_branches(self):
        for i, j in product(range(4), repeat=2):
            out = simulate(request(left_weights=pure(i), right_weights=pure(j)))
            self.assertTrue(out["entangled"])
            self.assertEqual(out["negativity"], .5)
            self.assertEqual(out["phi_plus_fidelity"], float(i == j))
            for k in range(4):
                self.assertAlmostEqual(out["series"]["probability"][k], .25, delta=1e-12)
                self.assertAlmostEqual(out["series"]["raw_phi_plus"][k], int(k == i ^ j), delta=1e-12)
                for n, label in enumerate(LABELS):
                    self.assertAlmostEqual(out["series"]["corrected_" + label][k], int(n == i ^ j), delta=1e-12)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_noise_can_destroy_entanglement(self):
        for weights, fidelity, negativity in (([6, 2, 1, 1], .42, 0), ([7, 1, 1, 1], .52, .02),
                                              ([1]*4, .25, 0)):
            out = simulate(request(left_weights=weights, right_weights=weights))
            self.assertEqual(out["phi_plus_fidelity"], fidelity)
            self.assertEqual(out["negativity"], negativity)
            self.assertEqual(out["entangled"], negativity > 0)
            self.assertEqual(out["discarded_outcome"], {"phi_plus_fidelity": .25, "negativity": 0.,
                                                        "entangled": False})

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_threshold_is_not_rounded(self):
        a = [500001, 499999, 0, 0]
        for b, expected in ((a, 2e-12), ([1, 1, 0, 0], 0), ([499999, 500001, 1, 0], 0)):
            out = simulate(request(left_weights=a, right_weights=b))
            self.assertEqual(out["negativity"], expected)
            self.assertEqual(out["entangled"], expected > 0)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_link_exchange_and_rescaling(self):
        for req in (request(), request(left_weights=[8, 0, 2, 0], right_weights=[9, 1, 0, 0]),
                    request(left_weights=[900000, 100000, 0, 0], right_weights=[1000000, 0, 250000, 0])):
            out = simulate(req)
            self.assertEqual(out["corrected_bell_probabilities"], dict(zip(LABELS, [.72, .08, .18, .02])))
            self.assertEqual(out["negativity"], .22)
            self.assertLess(out["max_abs_error"], 1e-12)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reject_missing_outcomes(self):
        import qutip as qt

        with patch.object(qt.Qobj, "ptrace", return_value=0*qt.bell_state().proj()):
            with self.assertRaisesRegex(RuntimeError, "probability"):
                engine.entanglement_swap(request())

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_intercambio_entrelazamiento(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"])
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                catalog = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(catalog[TOOL].annotations.readOnlyHint)

                async def call(tool, args):
                    reply = await client.call_tool(tool, args)
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(catalog))
                args = {"request": caps["entanglement_swap"]["example"]}
                first = await call(TOOL, args)
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertTrue(first["entangled"])
                self.assertEqual(first["phi_plus_fidelity"], .72)
                self.assertEqual(first["negativity"], .22)
                self.assertEqual(first["discarded_outcome"]["phi_plus_fidelity"], .25)
                for label, weights, expected in (("perfect", pure(0), 1.), ("mixed", [1]*4, .25),
                                                 ("other", pure(1), 0.)):
                    req = request(left_weights=pure(0), right_weights=weights)
                    out = await call(TOOL, {"request": req})
                    self.assertEqual(out["phi_plus_fidelity"], expected)
                    self.assertEqual(out["entangled"], label != "mixed")
                for bad in (request(left_weights=[0]*4), request(right_weights=[True, 0, 0, 1]),
                            request(left_weights=[1., 0, 0, 0]), request(efficiency=.5),
                            caps["bell_witness"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), first)
                old = await call("qutip_coherence_budget", {"request": caps["coherence_budget"]["example"]})
                self.assertEqual(old["pure_dephasing_range_per_us"], [0, 1/6])

        asyncio.run(exercise())
