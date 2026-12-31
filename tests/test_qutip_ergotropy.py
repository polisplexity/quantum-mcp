"""One-qubit work extraction with a fixed energy basis and synthetic inputs."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import cos, hypot, inf, isclose, nan, nextafter, pi, sin
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_ergotropy"
H_GHZ = 6.62607015e-25


def request(x=0, y=0, z=0, gap=4):
    return {"schema_version": 1, "gap_ghz": gap, "bloch": {"x": x, "y": y, "z": z}}


def solve(*args):
    req = request(*args)
    return api.check_result(engine.prepare_ergotropy(req), engine.ergotropy(req))


class ErgotropyContractTests(unittest.TestCase):
    def test_contract_and_digest(self):
        caps = api.qutip_capabilities()
        self.assertIn(TOOL, caps["operations"])
        self.assertEqual(caps["ergotropy"]["example"], request(1))
        meta = engine.prepare_ergotropy(request(1))
        self.assertEqual(meta["states"], ["initial", "passive"])
        self.assertNotEqual(meta["input_sha256"], engine.prepare_ergotropy(request(-1))["input_sha256"])
        with patch.object(api.runtime, "execute_sync", return_value=123) as run:
            self.assertEqual(api.qutip_ergotropy(request()), 123)
            run.assert_called_once_with(TOOL, request())

    def test_reject_malformed_inputs(self):
        good = request()
        bad = [None, [], {}, dict(good, shots=100), dict(good, schema_version=True),
               dict(good, schema_version=1.), dict(good, bloch=[0, 0, 0]),
               dict(good, bloch={"x": 0, "y": 0}), dict(good, bloch=dict(good["bloch"], w=0)),
               request(gap=.099), request(gap=20.01), request(1e-101)]
        for v in (True, None, "0", [], {}, nan, inf, -inf, 10**200):
            bad.extend([request(v), request(0, v), request(0, 0, v), request(gap=v)])
        for req in bad:
            with self.assertRaises(ValueError):
                engine.prepare_ergotropy(req)

    def test_exact_boundary_and_missing_sdk(self):
        engine.prepare_ergotropy(request(.6, .8))
        engine.prepare_ergotropy(request(nextafter(.6, 0), .8))
        for req in (request(1, 1e-100), request(.6, nextafter(.8, 1)),
                    request(.6, .8, 1e-12), request(-.8, -.8)):
            with self.assertRaises(ValueError):
                engine.prepare_ergotropy(req)
        with patch.object(engine, "_installed", return_value=None):
            with self.assertRaises(RuntimeError):
                engine.ergotropy(request())


@unittest.skipUnless(READY, "requires QuTiP")
class ErgotropyTests(unittest.TestCase):
    def test_equal_energy_different_work(self):
        pure, mixed = solve(1), solve()
        self.assertEqual(pure["initial_energy_j"], mixed["initial_energy_j"])
        self.assertEqual(pure["ergotropy_j"], 1.32521403e-24)
        self.assertEqual(pure["passive_energy_j"], 0)
        self.assertEqual(mixed["ergotropy_j"], 0)
        self.assertEqual(mixed["passive_energy_j"], pure["ergotropy_j"])
        self.assertTrue(mixed["is_passive"])
        self.assertFalse(pure["is_passive"])

    def test_population_inversion_and_ground(self):
        for z in (1, .4, 0, -.4, -1):
            out = solve(0, 0, z)
            self.assertEqual(out["is_passive"], z >= 0)
            self.assertEqual(out["rotation_angle_rad"], 0 if z >= 0 else pi)
            self.assertTrue(isclose(out["ergotropy_j"], max(-z, 0)*4*H_GHZ, rel_tol=1e-15))
            self.assertAlmostEqual(out["passive_excited_probability"], (1-abs(z))/2)

    def test_coherence_at_fixed_populations(self):
        passive, coherent = solve(0, 0, .4), solve(.3, 0, .4)
        self.assertEqual(passive["initial_energy_j"], coherent["initial_energy_j"])
        self.assertEqual(passive["ergotropy_j"], 0)
        self.assertEqual(coherent["ergotropy_j"], 1.32521403e-25)
        self.assertEqual(coherent["passive_excited_probability"], .25)
        self.assertEqual(coherent["rotation_axis"], [0, -1, 0])

    def test_rotation_attains_minimum(self):
        for x, y, z in ((0, -1, 0), (.6, 0, -.8), (-.2, .3, .5), (0, 0, -1)):
            out = solve(x, y, z)
            a, b, c = out["rotation_axis"]
            theta = out["rotation_angle_rad"]
            self.assertAlmostEqual(hypot(a, b, c), 1)
            self.assertAlmostEqual(a*x+b*y+c*z, 0)
            rotated_z = z*cos(theta) + (a*y-b*x)*sin(theta)
            self.assertAlmostEqual(rotated_z, hypot(x, y, z))
            self.assertAlmostEqual(out["series"]["z"][1], rotated_z)
            self.assertAlmostEqual(out["series"]["excited"][1], out["series"]["min_eigenvalue"][0])
            self.assertLess(out["max_abs_error"], 1e-12)

    def test_small_work_survives_energy_rounding(self):
        for x in (1e-10, 1e-100):
            out = solve(x, 0, .5)
            self.assertEqual(out["initial_energy_j"], out["passive_energy_j"])
            self.assertFalse(out["is_passive"])
            self.assertTrue(isclose(out["ergotropy_j"], 2*H_GHZ*x*x, rel_tol=1e-15))
        self.assertGreater(solve(nextafter(.6, 0), .8)["passive_energy_j"], 0)
        self.assertEqual(solve(.6, .8)["passive_energy_j"], 0)

    def test_gap_scaling(self):
        lo, hi = solve(0, 0, -1, .1), solve(0, 0, -1, 20)
        self.assertEqual(lo["series"], hi["series"])
        self.assertAlmostEqual(hi["ergotropy_j"]/lo["ergotropy_j"], 200)
        self.assertEqual(hi["ergotropy_j"], 1.32521403e-23)

    def test_inconsistent_worker(self):
        req = request(.3, 0, .4)
        meta, result = engine.prepare_ergotropy(req), engine.ergotropy(req)
        for name, value in (("z", .50000000002), ("excited", .35), ("trace", nan),
                            ("x", False), ("min_eigenvalue", -.1), ("y", 1)):
            bad = deepcopy(result)
            bad["series"][name][1] = value
            with self.assertRaises(RuntimeError):
                api.check_result(meta, bad)
        for key, value in (("rotation_angle_rad", 0), ("ergotropy_j", 0), ("versions", {})):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**result, key: value})

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_ergotropia_qubit(self):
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
                    result = await client.call_tool(tool, args)
                    self.assertFalse(result.isError, result.content[0].text)
                    return json.loads(result.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(catalog))
                args = {"request": caps["ergotropy"]["example"]}
                pure = await call(TOOL, args)
                mixed = await call(TOOL, {"request": request()})
                self.assertEqual(pure["initial_energy_j"], mixed["initial_energy_j"])
                self.assertEqual(pure["ergotropy_j"], 1.32521403e-24)
                self.assertEqual(mixed["ergotropy_j"], 0)
                self.assertFalse(pure["physical_device"] or pure["sampling"])
                for bad in (request(.6, .8, 1e-9), request(1, 1e-100), request(gap=True),
                            caps["otto_cycle"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), pure)
                tomo = await call("qutip_tomography", {"request": caps["tomography"]["example"]})
                self.assertEqual(tomo["status"], "pure")
                state = dict(request(), bloch=tomo["linear_bloch"])
                self.assertEqual((await call(TOOL, {"request": state}))["ergotropy_j"], pure["ergotropy_j"])
                otto = await call("qutip_otto_cycle", {"request": caps["otto_cycle"]["example"]})
                self.assertEqual(otto["efficiency"], 1/3)

        asyncio.run(exercise())
