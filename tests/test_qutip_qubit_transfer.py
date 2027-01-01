"""Local transfer of a qubit encoded across the vacuum and excitation sectors."""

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
TOOL = "qutip_qubit_transfer"
T = pi/sqrt(2)
PROBES = ("X+", "X-", "Y+", "Y-", "Z+", "Z-")


def request(**updates):
    return {"schema_version": 1, "left_rad_per_us": 1, "right_rad_per_us": 1,
            "times_us": [0, T/2, T, 2*T], **updates}


def solve(**updates):
    d = request(**updates)
    return api.check_result(engine.prepare_qubit_transfer(d), engine.qubit_transfer(d))


class QubitTransferContract(unittest.TestCase):
    def test_discovery(self):
        cap = api.qutip_capabilities()
        self.assertIn(TOOL, cap["operations"])
        entry = cap["qubit_transfer"]
        self.assertEqual(entry["example"], request())
        self.assertEqual(entry["input_order"], list(PROBES))
        self.assertEqual(len(set(entry["series"])), 15)
        with patch.object(api.runtime, "execute_sync", return_value=42) as run:
            self.assertEqual(api.qutip_qubit_transfer(request()), 42)
            run.assert_called_once_with(TOOL, request())

    def test_vacuum_and_links(self):
        d = request(right_rad_per_us=2)
        m = engine.prepare_qubit_transfer(d)
        d["times_us"].clear()
        self.assertEqual(m["times_us"], request()["times_us"])
        self.assertEqual(m["basis"], ["|000>", "|100>", "|010>", "|001>"])
        self.assertEqual(m["hamiltonian_over_hbar"],
                         [[0, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 2], [0, 0, 2, 0]])
        self.assertNotEqual(m["input_sha256"], engine.prepare_qubit_transfer(request())["input_sha256"])

    def test_strict_contract_before_sdk(self):
        bad = [None, [], {}, request(reset=True), request(schema_version=1.0)]
        for k in ("left_rad_per_us", "right_rad_per_us"):
            partial = request()
            del partial[k]
            bad.append(partial)
            for value in (True, False, None, "1", -1, 1e-10, 11, nan, inf, -inf, 10**300, [], {}):
                bad.append(request(**{k: value}))
        for times in ([0], [1, 2], [0, 0], [0, 1e-7], [0, 11], [0, nan], [0, True],
                      [0, 2, 1], [0, "1"], [k/20 for k in range(102)], (0, 1)):
            bad.append(request(times_us=times))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for d in bad:
                with self.assertRaises(ValueError):
                    engine.qubit_transfer(d)

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.qubit_transfer(request())


@unittest.skipUnless(engine._installed() == engine.SDK, "requires QuTiP")
class QubitTransferDynamics(unittest.TestCase):
    def test_phase_flip_and_return(self):
        out = solve()
        self.assertEqual(out["receiver_correction"], "Z")
        self.assertEqual(out["receiver_site"], 3)
        self.assertEqual(out["abs_tolerance"], 1e-12)
        s = out["series"]
        self.assertEqual(set(s), set(api.qutip_capabilities()["qubit_transfer"]["series"]))
        for name in PROBES:
            self.assertAlmostEqual(s["raw_"+name][2], int(name[0] == "Z"), places=12)
            self.assertAlmostEqual(s["corrected_"+name][2], 1, places=12)
        for key, values in (("coherence_factor", [0, -.5, -1, 0]),
                            ("mean_raw", [.5, 3/8, 1/3, .5]),
                            ("mean_corrected", [.5, 17/24, 1, .5])):
            for got, expected in zip(s[key], values, strict=True):
                self.assertAlmostEqual(got, expected, places=12)

    def test_unequal_links_do_not_recover_population(self):
        for u, v in ((1, 2), (2, 1)):
            s = solve(left_rad_per_us=u, right_rad_per_us=v, times_us=[0, pi/sqrt(5)])["series"]
            self.assertAlmostEqual(s["coherence_factor"][1], -.8)
            for prefix, score in (("raw_", .1), ("corrected_", .9)):
                self.assertAlmostEqual(s[prefix+"Z+"][1], 1)
                self.assertAlmostEqual(s[prefix+"Z-"][1], .64)
                for name in PROBES[:4]:
                    self.assertAlmostEqual(s[prefix+name][1], score)
            self.assertAlmostEqual(s["mean_raw"][1], 17/50)
            self.assertAlmostEqual(s["mean_corrected"][1], 131/150)

    def test_broken_link_leaves_ground_state(self):
        for u, v in ((1, 0), (0, 1), (0, 0)):
            s = solve(left_rad_per_us=u, right_rad_per_us=v)["series"]
            for label in ("raw_", "corrected_"):
                for key in PROBES:
                    target = {"Z+": 1, "Z-": 0}.get(key, .5)
                    for got in s[label+key]:
                        self.assertAlmostEqual(got, target, places=12)

    def test_grid_misses_peak(self):
        out = solve(times_us=[0, T/2])
        self.assertAlmostEqual(out["max_sampled_corrected_fidelity"], 17/24)
        self.assertFalse(out["loss"] or out["intermediate_measurements"])

    def test_extremes_and_signed_amplitude(self):
        for u, v in ((1e-9, 10), (10, 1e-9), (10, 10)):
            d = request(left_rad_per_us=u, right_rad_per_us=v, times_us=[0, 1e-6, 1, 10])
            s = solve(**d)["series"]
            chain = engine.excitation_transfer(d)["series"]
            for i, c in enumerate(chain["amplitude_3_real"]):
                self.assertAlmostEqual(s["coherence_factor"][i], c, places=12)
                self.assertAlmostEqual(s["raw_Z-"][i], chain["site_3"][i], places=12)
                for prefix in ("raw", "corrected"):
                    mean = sum(s[prefix+"_"+name][i] for name in PROBES)/6
                    self.assertAlmostEqual(s["mean_"+prefix][i], mean, places=12)

    def test_reject_forged_worker_response(self):
        meta = engine.prepare_qubit_transfer(request())
        raw = engine.qubit_transfer(request())
        for key in raw["series"]:
            for val in (True, nan, 1.1, .123):
                changed = deepcopy(raw)
                changed["series"][key][1] = val
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
        for k, v in (("versions", {}), ("receiver_correction", "I"), ("vacuum_phase_rad", pi)):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, k: v})
        for v in (-1e-14, 2e-12):
            changed = deepcopy(raw)
            changed["series"]["raw_Z-"][0] = v
            with self.assertRaises(RuntimeError):
                api.check_result(meta, changed)

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_fidelidad_transferencia(self):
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
                args = {"request": caps["qubit_transfer"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"])
                s = out["series"]
                self.assertAlmostEqual(s["mean_raw"][2], 1/3)
                self.assertAlmostEqual(s["mean_corrected"][2], 1)
                self.assertAlmostEqual(s["raw_Y-"][2], 0)
                for v in (True, "1", -1, 1e-10):
                    bad = {"request": request(right_rad_per_us=v)}
                    self.assertTrue((await client.call_tool(TOOL, bad)).isError)
                self.assertEqual(out, await call(TOOL, args))
                cut = await call(TOOL, {"request": request(left_rad_per_us=0)})
                self.assertAlmostEqual(cut["series"]["mean_corrected"][2], .5)
                chain = await call("qutip_excitation_transfer", args)
                paths = await call("qutip_path_interference", {"request": {
                    "schema_version": 1, "link_rad_per_us": 1, "phase_rad": pi,
                    "times_us": out["times_us"]}})
                self.assertTrue(paths["dark_for_all_times"])
                for i, p in enumerate(s["raw_Z-"]):
                    self.assertAlmostEqual(chain["series"]["site_3"][i], p, places=12)
                    self.assertAlmostEqual(paths["series"]["one_arm_d"][i], p, places=12)

        asyncio.run(exercise())
