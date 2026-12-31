"""A single ideal bilateral parity check on two iid Bell mixtures."""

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
TOOL = "qutip_bell_purification"
LABELS = ("Phi+", "Phi-", "Psi+", "Psi-")


def request(**changes):
    return {"schema_version": 1, "bell_weights": [8, 0, 2, 0], **changes}


def simulate(weights):
    req = request(bell_weights=weights)
    return api.check_result(engine.prepare_bell_purification(req), engine.bell_purification(req))


class PurificationTests(unittest.TestCase):
    def test_contract(self):
        req = request()
        meta = engine.prepare_bell_purification(req)
        req["bell_weights"].clear()
        self.assertEqual(meta["bell_weights"], [8, 0, 2, 0])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["bell_order"], list(LABELS))
        self.assertEqual(meta["keep_outcomes"], ["00", "11"])
        self.assertEqual(meta["outcome_order"], ["00", "01", "10", "11"])
        self.assertEqual(api.qutip_capabilities()["bell_purification"]["example"], request())

    def test_bad_input_precedes_solver(self):
        bad = [None, [], {}, {"schema_version": 1}, {"bell_weights": [1]*4},
               request(shots=4), request(schema_version=True), request(schema_version=1.),
               request(schema_version=0), request(postselect=0)]
        for w in (None, "1000", {}, 1, (1, 0, 0, 0), [], [0]*4, [1]*3, [1]*5):
            bad.append(request(bell_weights=w))
        for v in (True, False, None, 1., [], "4", -1, 1000001, 10**500, nan, inf, .5):
            bad.append(request(bell_weights=[1, 0, v, 0]))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.bell_purification(req)
            sdk.assert_not_called()

    def test_both_bell_models_validate_weights_before_digest(self):
        with patch.object(engine, "digest") as digest:
            for bad in (b"1000", [1, set(), 0, 0], [1, 0, 0, 1j]):
                with self.assertRaises(ValueError):
                    engine.prepare_bell_purification(request(bell_weights=bad))
                for name in ("left_weights", "right_weights"):
                    swap = dict(schema_version=1, left_weights=[1]*4, right_weights=[1]*4)
                    swap[name] = bad
                    with self.assertRaises(ValueError):
                        engine.prepare_entanglement_swap(swap)
            digest.assert_not_called()

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_bell_purification(request())
            invoke.assert_not_called()

    def test_forged_branches_rejected(self):
        meta = engine.prepare_bell_purification(request())
        valid = {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": engine.SDK},
                 "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, valid)["phi_plus_if_kept"], 16/17)
        for change in ({"keep_outcomes": ["01"]}, {"outcome_order": []}, {"input_sha256": ""},
                       {"bell_weights": [1]*4}, {"versions": {}}, {"sampling": True}):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, dict(valid, **change))
        for key in valid["series"]:
            for values in ([], [nan]*4, [True]*4, [1]*4, [1.5]*4, [0, .5, 0]):
                forged = deepcopy(valid)
                forged["series"][key] = values
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, forged)
        for keys in (["probability"], ["joint_" + key for key in LABELS]):
            forged = deepcopy(valid)
            for key in keys:
                forged["series"][key] = [v + .6e-9 for v in valid["series"][key]]
            with self.assertRaisesRegex(RuntimeError, "Unnormalized"):
                api.check_result(meta, forged)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_bit_vs_phase(self):
        bit = simulate([8, 0, 2, 0])
        phase = simulate([8, 2, 0, 0])
        self.assertEqual(bit["phi_plus_before"], phase["phi_plus_before"])
        self.assertEqual(bit["success_probability"], .68)
        self.assertEqual(bit["yield_per_input_pair"], .34)
        self.assertEqual(bit["phi_plus_if_kept"], 16/17)
        self.assertAlmostEqual(bit["fidelity_change"], 16/17 - .8)
        self.assertEqual(bit["effect"], "improved")
        self.assertEqual(phase["success_probability"], 1.)
        self.assertEqual(phase["phi_plus_if_kept"], .68)
        self.assertEqual(phase["fidelity_change"], -.12)
        self.assertEqual(phase["effect"], "worse")

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_pure_and_mixed(self):
        for i in range(4):
            out = simulate([int(i == j) for j in range(4)])
            self.assertEqual(out["yield_per_input_pair"], .5)
            self.assertEqual(out["phi_plus_if_kept"], float(i < 2))
            self.assertEqual(out["reference"]["probability"], [.5, 0, 0, .5])
        mixed = simulate([1]*4)
        self.assertEqual(mixed["kept_bell_probabilities"], dict.fromkeys(LABELS, .25))
        self.assertEqual(mixed["yield_per_input_pair"], .25)
        self.assertEqual(mixed["effect"], "unchanged")

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_all_small_mixtures(self):
        for w in product(range(3), repeat=4):
            if not any(w):
                continue
            out = simulate(list(w))
            self.assertLess(out["max_abs_error"], 1e-12)
            self.assertAlmostEqual(sum(out["kept_bell_probabilities"].values()), 1.)
            self.assertTrue(.25 <= out["yield_per_input_pair"] <= .5)
            for i, p in enumerate(out["series"]["probability"]):
                joint = sum(out["series"]["joint_" + label][i] for label in LABELS)
                self.assertAlmostEqual(joint, p, delta=1e-12)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_scaling_and_small_probabilities(self):
        self.assertEqual(simulate([8, 0, 2, 0])["reference"], simulate([800000, 0, 200000, 0])["reference"])
        out = simulate([1000000, 0, 0, 1])
        self.assertEqual(out["kept_bell_probabilities"]["Psi+"], 1/1000000000001)
        self.assertEqual(simulate([1, 1, 0, 0])["effect"], "unchanged")
        self.assertEqual(simulate([500001, 0, 499999, 0])["effect"], "improved")
        self.assertEqual(simulate([499999, 0, 500001, 0])["effect"], "worse")

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reject_missing_outcomes(self):
        import qutip as qt

        with patch.object(qt.Qobj, "ptrace", return_value=0*qt.bell_state().proj()):
            with self.assertRaisesRegex(RuntimeError, "probability"):
                engine.bell_purification(request())

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_purificacion_bilateral(self):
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
                args = {"request": caps["bell_purification"]["example"]}
                first = await call(TOOL, args)
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["phi_plus_if_kept"], 16/17)
                self.assertEqual(first["yield_per_input_pair"], .34)
                phase = await call(TOOL, {"request": request(bell_weights=[8, 2, 0, 0])})
                self.assertEqual(phase["effect"], "worse")
                self.assertEqual(phase["success_probability"], 1.)
                swap_req = caps["entanglement_swap"]["example"]
                for bad in (request(bell_weights=[0]*4), request(bell_weights=[True, 0, 0, 1]),
                            request(bell_weights=[1., 0, 0, 0]), request(efficiency=.5), swap_req):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), first)
                swap = await call("qutip_entanglement_swap", {"request": swap_req})
                weights = [round(100 * swap["corrected_bell_probabilities"][k]) for k in LABELS]
                self.assertEqual(weights, [72, 8, 18, 2])
                pair = await call(TOOL, {"request": request(bell_weights=weights)})
                self.assertEqual(pair["phi_plus_before"], swap["phi_plus_fidelity"])
                self.assertEqual(pair["phi_plus_if_kept"], 5248/6800)
                self.assertEqual(pair["success_probability"], .68)

        asyncio.run(exercise())
