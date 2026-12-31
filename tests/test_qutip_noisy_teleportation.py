"""State-resolved teleportation with a shared Bell-diagonal resource."""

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
TOOL = "qutip_noisy_teleportation"
INPUTS = ["X+", "X-", "Y+", "Y-", "Z+", "Z-"]


def request(**updates):
    return {"schema_version": 1, "resource_weights": [8, 0, 2, 0], **updates}


def simulate(weights):
    req = request(resource_weights=weights)
    return api.check_result(engine.prepare_noisy_teleportation(req), engine.noisy_teleportation(req))


class TeleportationTests(unittest.TestCase):
    def test_contract(self):
        req = request()
        meta = engine.prepare_noisy_teleportation(req)
        req["resource_weights"].clear()
        self.assertEqual(meta["resource_weights"], [8, 0, 2, 0])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["bell_order"], ["Phi+", "Phi-", "Psi+", "Psi-"])
        self.assertEqual(meta["correction_on_b"], ["I", "Z", "X", "XZ"])
        self.assertEqual(meta["input_order"], INPUTS)
        self.assertEqual(api.qutip_capabilities()["noisy_teleportation"]["example"], request())

    def test_invalid_resource_before_sdk_or_digest(self):
        bad = [None, [], {}, {"schema_version": 1}, {"resource_weights": [1]*4}, request(shots=4),
               request(state="plus"), request(corrections="none"), request(bell_weights=[1]*4),
               request(schema_version=True), request(schema_version=1.), request(schema_version=0)]
        for w in (None, "1000", {}, 1, (1, 0, 0, 0), [], [0]*4, [1]*3, [1]*5):
            bad.append(request(resource_weights=w))
        for v in (True, False, None, 1., [], "4", -1, 1000001, 10**500, nan, inf, .5, 1j, set()):
            bad.append(request(resource_weights=[1, 0, v, 0]))
        with patch.object(engine, "require_sdk") as sdk, patch.object(engine, "digest") as digest:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.noisy_teleportation(req)
            digest.assert_not_called()
            sdk.assert_not_called()

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_noisy_teleportation(request())
            invoke.assert_not_called()

    def test_worker_provenance_and_branches(self):
        meta = engine.prepare_noisy_teleportation(request())
        valid = {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": engine.SDK},
                 "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, valid)["mean_fidelity"], 13/15)
        for change in ({"input_order": []}, {"correction_on_b": ["I"]}, {"input_sha256": ""},
                       {"resource_weights": [1]*4}, {"versions": {}}, {"sampling": True}):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, dict(valid, **change))
        for key in valid["series"]:
            for values in ([], [nan]*4, [True]*4, [2]*4, [0]*3):
                altered = deepcopy(valid)
                altered["series"][key] = values
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for key in ("raw_Y-", "probability_Z+", "corrected_X+"):
            altered = deepcopy(valid)
            altered["series"][key][0] /= 2
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    def test_check_outcome_normalization(self):
        meta = engine.prepare_noisy_teleportation(request())
        series = api._reference(meta)
        series["probability_X-"] = [.25 + .75e-9]*4
        with self.assertRaisesRegex(RuntimeError, "Inconsistent"):
            api.check_result(meta, {**meta, "execution_kind": "local-dynamics",
                                    "versions": {"qutip": engine.SDK}, "series": series})

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_pure_pair_all_four_readouts(self):
        out = simulate([1, 0, 0, 0])
        self.assertEqual(out["minimum_fidelity"], 1.)
        self.assertEqual(out["worst_inputs"], INPUTS)
        for name in INPUTS:
            expected = {"X": [1, 0, 1, 0], "Y": [1, 0, 0, 1], "Z": [1, 1, 0, 0]}[name[0]]
            for j in range(4):
                self.assertAlmostEqual(out["series"]["probability_" + name][j], .25)
                self.assertAlmostEqual(out["series"]["raw_" + name][j], expected[j])
                self.assertAlmostEqual(out["series"]["corrected_" + name][j], 1.)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_other_pure_pairs_and_maximally_mixed(self):
        for i, axis in enumerate("ZXY", 1):
            out = simulate([int(j == i) for j in range(4)])
            self.assertEqual(out["mean_fidelity"], 1/3)
            self.assertEqual(out["minimum_fidelity"], 0.)
            self.assertEqual(out["best_inputs"], [axis + "+", axis + "-"])
            self.assertEqual(len(out["worst_inputs"]), 4)
        mixed = simulate([1]*4)
        self.assertEqual(mixed["fidelity_by_input"], dict.fromkeys(INPUTS, .5))
        self.assertEqual(mixed["worst_inputs"], mixed["best_inputs"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_all_small_mixtures(self):
        for weights in product(range(3), repeat=4):
            if not any(weights):
                continue
            out = simulate(list(weights))
            self.assertLess(out["max_abs_error"], 1e-12)
            for name in INPUTS:
                p = out["series"]["probability_" + name]
                for key in ("raw_", "corrected_"):
                    values = out["series"][key + name]
                    observed = sum(x*y for x, y in zip(p, values, strict=True))
                    expected = .5 if key == "raw_" else out["fidelity_by_input"][name]
                    self.assertAlmostEqual(observed, expected, delta=1e-12)
            scores = list(out["fidelity_by_input"].values())
            self.assertAlmostEqual(out["mean_fidelity"], sum(scores)/6)
            self.assertEqual(out["minimum_fidelity"], min(scores))

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_extreme_and_tied_weights(self):
        out = simulate([1000000, 1, 2, 1])
        self.assertEqual(out["best_inputs"], ["X+", "X-"])
        self.assertEqual(out["worst_inputs"], ["Y+", "Y-", "Z+", "Z-"])
        self.assertEqual(out["minimum_fidelity"], 1000001/1000004)
        self.assertEqual(simulate([8, 0, 2, 0])["reference"], simulate([800000, 0, 200000, 0])["reference"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_missing_measurement(self):
        import qutip as qt

        with patch.object(qt.Qobj, "ptrace", return_value=0*qt.qeye(2)):
            with self.assertRaisesRegex(RuntimeError, "probability"):
                engine.noisy_teleportation(request())

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_teleportacion_ruidosa(self):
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
                args = {"request": caps["noisy_teleportation"]["example"]}
                bit = await call(TOOL, args)
                self.assertFalse(bit["physical_device"] or bit["sampling"])
                self.assertEqual(bit["fidelity_by_input"], dict(zip(INPUTS, [1, 1, .8, .8, .8, .8])))
                phase = await call(TOOL, {"request": request(resource_weights=[8, 2, 0, 0])})
                self.assertEqual(phase["fidelity_by_input"], dict(zip(INPUTS, [.8, .8, .8, .8, 1, 1])))
                self.assertEqual(bit["mean_fidelity"], phase["mean_fidelity"])
                self.assertEqual(bit["mean_fidelity"], 13/15)
                self.assertEqual(phase["ignored_outcome_fidelity"], .5)
                old = caps["bell_purification"]["example"]
                for bad in (request(resource_weights=[0]*4), request(resource_weights=[True, 0, 1, 0]),
                            request(resource_weights=[1., 0, 0, 0]), request(state="x"), old):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), bit)
                kept = await call("qutip_bell_purification", {"request": old})
                weights = [round(17 * kept["kept_bell_probabilities"][k]) for k in kept["bell_order"]]
                self.assertEqual(weights, [16, 0, 1, 0])
                improved = await call(TOOL, {"request": request(resource_weights=weights)})
                self.assertEqual(improved["minimum_fidelity"], 16/17)
                self.assertEqual(improved["mean_fidelity"], 49/51)
                self.assertEqual(kept["yield_per_input_pair"], .34)

        asyncio.run(exercise())
