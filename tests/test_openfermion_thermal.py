"""Canonical thermal occupancy at fixed particle number, with all spin projections."""
import asyncio
from copy import deepcopy
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest

from quantum_mcp import openfermion_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "openfermion_thermal_occupancy"


def request(t=0, u=4, betas=None):
    return dict(schema_version=1, model="hubbard_dimer", hopping=t, interaction=u, electron_count=2,
                energy_unit="model", betas=[0, math.log(2)/4, 1] if betas is None else betas)


def rows(*args):
    return api.openfermion_thermal_occupancy(request(*args))["series"]


class ThermalOccupancyTests(unittest.TestCase):
    def test_six_states_and_disconnected_sites(self):
        for t in (0, 1, 2):
            for u in (-4, -2, 0, 2, 4, 8):
                hot = rows(t, u, [0])[0]
                self.assertEqual(hot["same_site_probability"], 1/3)
                self.assertEqual(hot["separate_sites_probability"], 2/3)
        for u in (-4, -2, 0, 2, 4, 8):
            for r in rows(0, u, [0, .5, 1, 3]):
                # Count four separated and two doubly occupied configurations.
                expected = 1/(1 + 2*math.exp(r["beta"]*u))
                self.assertAlmostEqual(r["same_site_probability"], expected, places=14)
        self.assertAlmostEqual(rows()[1]["same_site_probability"], .2)
        self.assertAlmostEqual(rows(0, -4)[1]["same_site_probability"], .5)

    def test_cold_limit_and_rare_event(self):
        for u, expected in ((-4, 1), (0, 1/3), (4, 0)):
            cold = rows(0, u, [1000])[0]
            self.assertEqual(cold["same_site_probability"], expected)
        # Subtraction from one loses this positive probability in binary64.
        apart = rows(0, -4, [50])[0]["separate_sites_probability"]
        self.assertTrue(math.isclose(apart, 2*math.exp(-200), rel_tol=1e-14, abs_tol=0))
        for u in (-4, 4):
            p = rows(1, u, [1000])[0]["same_site_probability"]
            self.assertAlmostEqual(p, (1-u/math.sqrt(32))/2, places=14)

    def test_cooling_can_reverse_the_trend(self):
        values = rows(1, 4, [0, 1, 10])
        same = [r["same_site_probability"] for r in values]
        self.assertGreater(same[0], same[1])
        self.assertLess(same[1], same[2])
        self.assertAlmostEqual(same[1], .06780704146876135, places=13)
        self.assertAlmostEqual(same[2], .14633577911165047, places=13)

    def test_order_limits_and_fresh_output(self):
        req = request(2, 8, [1000, 0, .25, .25] + list(range(97)))
        snapshot = deepcopy(req)
        out = api.openfermion_thermal_occupancy(req)
        self.assertEqual([r["beta"] for r in out["series"]], req["betas"])
        self.assertEqual(out["series"][2], out["series"][3])
        out["series"][2].clear()
        self.assertEqual(out["series"][3]["beta"], .25)
        out["request"]["betas"].clear()
        self.assertEqual(req, snapshot)
        self.assertEqual(api.openfermion_capabilities()["thermal"]["example"], {"request": request()})

    def test_strict_request_and_recovery(self):
        for bad in (None, {}, [], api.openfermion_example(), request(True), request(1.), request(3),
                    request(0, False), request(1, "4"), request(1, 1), dict(request(), electron_count=2.),
                    dict(request(), electron_count=1), dict(request(), schema_version=True),
                    dict(request(), particles=[1,1]), dict(request(), model="chain"),
                    dict(request(), energy_unit="K")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.openfermion_thermal_occupancy(bad)
        for invalid in ((), None, [], [0]*102, [True], ["1"], [None], {}, 1, [0, -1], [1001],
                        [math.inf], [-math.inf], [math.nan], [10**400]):
            with self.subTest(bad=invalid), self.assertRaises(ValueError):
                api.openfermion_thermal_occupancy(dict(request(), betas=invalid))
        self.assertEqual(rows()[1]["same_site_probability"], .2)

    @unittest.skipUnless(importlib.util.find_spec("openfermion"), "needs the OpenFermion extra")
    def test_six_state_density_matrix(self):
        import numpy as np
        from openfermion import fermi_hubbard, get_sparse_operator
        from scipy.linalg import expm
        indices = [3, 5, 6, 9, 10, 12]
        for t in (0, 1, 2):
            for u in (-4, -2, 0, 2, 4, 8):
                full = get_sparse_operator(fermi_hubbard(2, 1, t, u, periodic=False), n_qubits=4).toarray()
                block = full[np.ix_(indices, indices)]
                h = block - np.linalg.eigvalsh(block)[0]*np.eye(6)
                for row in rows(t, u, [0, .1, 1, 4, 1000]):
                    raw = expm(-row["beta"]*h)
                    diag = np.diag(raw / np.trace(raw)).real
                    self.assertAlmostEqual(row["same_site_probability"], diag[0]+diag[5], delta=1e-10)
                    self.assertAlmostEqual(row["separate_sites_probability"], sum(diag[1:5]), delta=1e-10)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "needs the MCP extra")
    def test_mcp_uso_ocupacion_termica(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                            args=["-B", "-m", "quantum_mcp", "openfermion-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)

                async def call(name, args):
                    result = await client.call_tool(name, args)
                    self.assertFalse(result.isError)
                    return json.loads(result.content[0].text)

                caps = await call("openfermion_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(tools))
                example = caps["thermal"]["example"]
                first = await call(TOOL, example)
                self.assertEqual(first["state_count"], 6)
                self.assertEqual(first["spin_projection"], "unrestricted")
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["series"][0]["same_site_probability"], 1/3)
                self.assertAlmostEqual(first["series"][1]["same_site_probability"], .2)
                for bad in (request(True), request(1, 4, [True]), request(1, 4, [-1]),
                            dict(request(), particles=[1,1]), api.openfermion_example()):
                    result = await client.call_tool(TOOL, {"request":bad})
                    self.assertTrue(result.isError)
                cold = await call(TOOL, {"request":request(1, 4, [1000])})
                self.assertAlmostEqual(cold["series"][0]["same_site_probability"], .1464466094)
                self.assertEqual(first, await call(TOOL, example))
                gaps = await call("openfermion_gaps", {"request":api.openfermion_example()})
                self.assertAlmostEqual(gaps["spin_gap"], .82842712474619)

        asyncio.run(exercise())
