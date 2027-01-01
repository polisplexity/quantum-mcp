"""Single-excitation interference around a lossless diamond."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import cos, inf, nan, nextafter, pi, sin, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "qutip_path_interference"
READY = engine._installed() == engine.SDK


def request(**updates):
    return {"schema_version": 1, "link_rad_per_us": 1, "phase_rad": pi,
            "times_us": [0, pi/4, pi/2, pi/sqrt(2)], **updates}


def solve(**updates):
    d = request(**updates)
    return api.check_result(engine.prepare_path_interference(d), engine.path_interference(d))


class PathContractTests(unittest.TestCase):
    def test_discovery_and_metadata(self):
        caps = api.qutip_capabilities()
        self.assertIn(TOOL, caps["operations"])
        self.assertEqual(caps["path_interference"]["example"], request())
        data = request()
        meta = engine.prepare_path_interference(data)
        self.assertEqual(meta["paths"], ["A-B-D", "A-C-D"])
        self.assertEqual(meta["control_path"], "A-B-D")
        data["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        other = engine.prepare_path_interference(request(phase_rad=-pi))
        self.assertNotEqual(meta["input_sha256"], other["input_sha256"])
        with patch.object(api.runtime, "execute_sync", return_value=42) as run:
            self.assertEqual(api.qutip_path_interference(request()), 42)
            run.assert_called_once_with(TOOL, request())

    def test_reject_before_solver(self):
        bad = [None, [], {}, request(reset=True), request(schema_version=1.)]
        for k in ("phase_rad", "link_rad_per_us"):
            for value in (True, False, None, 11, nan, inf, -inf, 10**300, "1", [], {}):
                bad.append(request(**{k: value}))
            partial = request()
            del partial[k]
            bad.append(partial)
        bad.extend(request(phase_rad=v) for v in (nextafter(-pi, -inf), nextafter(pi, inf)))
        bad.extend(request(link_rad_per_us=v) for v in (-1, 0, 1e-10))
        for times in ([0], [1, 2], [0, 0], [0, 1e-7], [0, 11], [0, nan], [0, True],
                      [0, 2, 1], [0, "1"], list(range(102)), (0, 1)):
            bad.append(request(times_us=times))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for d in bad:
                with self.assertRaises(ValueError):
                    engine.path_interference(d)

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.path_interference(request())


@unittest.skipUnless(READY, "requires QuTiP")
class PathDynamicsTests(unittest.TestCase):
    def test_constructive_transfer_and_return(self):
        times = [0, pi/4, pi/2, pi, 1.3, 2.1]
        out = solve(phase_rad=0, times_us=sorted(times))
        self.assertFalse(out["dark_for_all_times"])
        self.assertAlmostEqual(out["max_sampled_probability"], 1)
        for i, t in enumerate(sorted(times)):
            a, b = cos(t)**2, sin(t)**2
            for key, val in zip("abcd", (a*a, a*b, a*b, b*b), strict=True):
                self.assertAlmostEqual(out["series"]["site_"+key][i], val, places=12)
            self.assertAlmostEqual(out["series"]["amplitude_d_real"][i], -b, places=12)

    def test_dark_site_and_open_arm(self):
        times = [0, .1, .3, 1, pi/sqrt(2), 4, 10]
        for phase in (pi, -pi):
            out = solve(phase_rad=phase, times_us=times)
            self.assertTrue(out["dark_for_all_times"])
            self.assertEqual(out["max_sampled_probability"], 0)
            self.assertEqual(out["one_arm_first_peak_us"], times[4])
            s = out["series"]
            for key in ("site_d", "amplitude_d_real", "amplitude_d_imag"):
                self.assertEqual(s[key], [0]*len(times))
            for i, t in enumerate(times):
                self.assertAlmostEqual(s["site_a"][i], cos(sqrt(2)*t)**2, places=12)
                self.assertAlmostEqual(s["one_arm_d"][i], sin(t/sqrt(2))**4, places=12)
                self.assertEqual(s["arrival_difference"][i], -s["one_arm_d"][i])
            self.assertAlmostEqual(s["arrival_difference"][4], -1)

    def test_reversing_phase_conjugates_arrival(self):
        a = solve(phase_rad=pi/2)["series"]
        b = solve(phase_rad=-pi/2)["series"]
        for k in a:
            sign = -1 if k == "amplitude_d_imag" else 1
            for u, v in zip(a[k], b[k], strict=True):
                self.assertAlmostEqual(u, sign*v, places=12)
        self.assertLess(a["amplitude_d_imag"][1], -.1)
        self.assertAlmostEqual(a["amplitude_d_imag"][1], a["amplitude_d_real"][1])

    def test_darkness_is_an_exact_phase_condition(self):
        for phi in (nextafter(pi, 0), nextafter(-pi, 0), 0):
            out = solve(phase_rad=phi, times_us=[0, pi])
            self.assertLess(out["max_sampled_probability"], 1e-25)
            self.assertFalse(out["dark_for_all_times"])
        near = solve(phase_rad=pi-1e-7)
        self.assertGreater(near["max_sampled_probability"], 0)

    def test_dimensionless_scaling(self):
        a = solve(phase_rad=-.8)
        b = solve(phase_rad=-.8, link_rad_per_us=3, times_us=[t/3 for t in a["times_us"]])
        for k in a["series"]:
            for u, v in zip(a["series"][k], b["series"][k], strict=True):
                self.assertAlmostEqual(u, v, places=12)
        self.assertAlmostEqual(a["one_arm_first_peak_us"], 3*b["one_arm_first_peak_us"])

    def test_conservation_at_limits(self):
        for g, phi in ((1e-9, pi), (10, -pi), (10, .1), (10, 0)):
            times = [0, 1e-6] + [i/10 for i in range(2, 101)]
            s = solve(link_rad_per_us=g, phase_rad=phi, times_us=times)["series"]
            for i, t in enumerate(times):
                probs = [s["site_"+k][i] for k in "abcd"]
                self.assertTrue(all(0 <= p <= 1 for p in probs))
                self.assertAlmostEqual(sum(probs), 1, places=12)
                self.assertAlmostEqual(probs[1], probs[2], places=12)
                self.assertAlmostEqual(probs[3]-s["one_arm_d"][i], s["arrival_difference"][i])
                self.assertAlmostEqual(s["one_arm_d"][i], sin(t*g/sqrt(2))**4, places=12)

    def test_reject_invalid_result(self):
        raw = engine.path_interference(request())
        meta = engine.prepare_path_interference(request())
        for key in raw["series"]:
            for value in (True, nan, 2., .123):
                changed = deepcopy(raw)
                changed["series"][key][1] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
        for field, val in (("versions", {}), ("loss", True), ("dark_for_all_times", True)):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, field: val})
        for key, val in (("one_arm_d", -1e-14), ("site_b", -1e-14), ("site_d", 1e-14)):
            changed = deepcopy(raw)
            changed["series"][key][0] = val
            with self.assertRaises(RuntimeError):
                api.check_result(meta, changed)

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_interferencia_caminos(self):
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
                args = {"request": caps["path_interference"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"] or out["intermediate_measurements"])
                self.assertTrue(out["dark_for_all_times"])
                self.assertEqual(out["series"]["site_d"], [0]*4)
                self.assertAlmostEqual(out["series"]["arrival_difference"][-1], -1)
                for v in (True, "1", -4, 4):
                    bad = {"request": request(phase_rad=v)}
                    self.assertTrue((await client.call_tool(TOOL, bad)).isError)
                self.assertEqual(out, await call(TOOL, args))
                bright = await call(TOOL, {"request": request(phase_rad=0)})
                self.assertAlmostEqual(bright["series"]["site_d"][2], 1)
                chain = await call("qutip_excitation_transfer", {"request": {
                    "schema_version": 1, "left_rad_per_us": 1, "right_rad_per_us": 1,
                    "times_us": out["times_us"]}})
                for u, v in zip(chain["series"]["site_3"], out["series"]["one_arm_d"], strict=True):
                    self.assertAlmostEqual(u, v, places=12)

        asyncio.run(exercise())
