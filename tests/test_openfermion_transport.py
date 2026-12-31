"""Coherent two-electron transport from the left site of a Hubbard dimer."""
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
TOOL = "openfermion_pair_transport"
FIELDS = ("left_pair_probability", "split_probability", "right_pair_probability")


def request(t=1, u=0, times=None):
    return dict(api.openfermion_example(), hopping=t, interaction=u, initial="left_pair",
                times=[0, math.pi/4, math.pi/2] if times is None else times)


def run(t, u, times):
    return api.openfermion_pair_transport(request(t, u, times))["series"]


class PairTransportTests(unittest.TestCase):
    def check_row(self, row, expected):
        self.assertTrue(all(0 <= row[k] <= 1 for k in FIELDS))
        self.assertAlmostEqual(sum(row[k] for k in FIELDS), 1, delta=1e-14)
        for key, value in zip(FIELDS, expected, strict=True):
            self.assertAlmostEqual(row[key], value, delta=1e-10)

    def test_stationary_and_free_transfer(self):
        for u in (-4, -2, 0, 2, 4, 8):
            for row in run(0, u, [0, .4, 1, 1000]):
                self.check_row(row, [1, 0, 0])
            self.check_row(run(2, u, [0])[0], [1, 0, 0])
        for t in (1, 2):
            for row in run(t, 0, [0, .1, math.pi/4, math.pi/2, math.pi, 1000]):
                p = math.sin(t*row["time"])**2
                self.check_row(row, [(1-p)**2, 2*p*(1-p), p*p])

    def test_short_time_transfer_is_resolved(self):
        for t in (1, 2):
            for u in (-4, 0, 8):
                for row in run(t, u, [1e-12, 1e-20]):
                    x = t*row["time"]
                    self.assertTrue(math.isclose(row[FIELDS[1]], 2*x*x, rel_tol=1e-12))
                    self.assertTrue(math.isclose(row[FIELDS[2]], x**4, rel_tol=1e-12))

    def test_sign_symmetry_and_interaction(self):
        for t in (1, 2):
            for u in (2, 4):
                times = [0, .1, math.pi/4, math.pi/2, 5, 1000]
                self.assertEqual(run(t, u, times), run(t, -u, times))
        self.check_row(run(1, 4, [math.pi/2])[0], [.516989159416407, .232277023208602, .250733817374991])

    def test_order_repeats_hash_and_copy(self):
        req = request(2, -4, [1, 0, 1, 1000, .5])
        original = deepcopy(req)
        out = api.openfermion_pair_transport(req)
        self.assertEqual(req, original)
        self.assertEqual([r["time"] for r in out["series"]], req["times"])
        self.assertEqual(out["series"][0], out["series"][2])
        self.assertEqual(out["input_sha256"], api.digest(original))
        req["times"].reverse()
        self.assertNotEqual(out["input_sha256"], api.openfermion_pair_transport(req)["input_sha256"])
        req["particles"][0] = 2
        self.assertEqual(out["request"], original)
        self.assertEqual(len(run(1, 2, list(range(101)))), 101)

    def test_strict_contract(self):
        good = request()
        for key in good:
            with self.subTest(missing=key), self.assertRaises(ValueError):
                api.openfermion_pair_transport({k:v for k,v in good.items() if k != key})
        for obj in (None, [], {}, dict(good, particles=[1, True]), request(1., 4),
                    dict(good, initial="right_pair"), dict(good, shots=1), request(1, False)):
            with self.subTest(bad=obj), self.assertRaises(ValueError):
                api.openfermion_pair_transport(obj)
        for times in ((), None, [], [0]*102, [True], ["1"], [None], {}, 1, [0,-1], [1000.1],
                      [math.inf], [-math.inf], [math.nan], [10**400]):
            with self.subTest(bad=times), self.assertRaises(ValueError):
                api.openfermion_pair_transport(dict(good, times=times))

    @unittest.skipUnless(importlib.util.find_spec("openfermion"), "needs the OpenFermion extra")
    def test_full_fock_evolution(self):
        import numpy as np
        from openfermion import fermi_hubbard, get_sparse_operator
        from scipy.linalg import expm
        # Bit order is left-up, left-down, right-up, right-down. Start at 1100.
        for t in (0, 1, 2):
            for u in (-4, -2, 0, 2, 4, 8):
                h = get_sparse_operator(fermi_hubbard(2, 1, t, u, periodic=False), n_qubits=4).toarray()
                for row in run(t, u, [0, .0001, .0005, .25, math.pi/4, 1, math.pi/2, 3, 1000]):
                    state = expm(-1j*row["time"]*h)[:,12]
                    p = np.abs(state)**2
                    self.check_row(row, [p[12], p[6]+p[9], p[3]])
                    self.assertAlmostEqual(p[12]+p[6]+p[9]+p[3], 1, delta=1e-10)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "needs the MCP extra")
    def test_mcp_uso_transporte_par(self):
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
                example = caps["transport"]["example"]
                self.assertEqual(example, {"request":request()})
                first = await call(TOOL, example)
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["time_unit"], "inverse_model_energy")
                self.check_row(first["series"][0], [1, 0, 0])
                self.check_row(first["series"][1], [.25, .5, .25])
                self.check_row(first["series"][2], [0, 0, 1])
                for bad in (request(True), request(1, 4, [True]), request(1, 4, [-1]),
                            dict(request(), initial="left"), dict(request(), particles=[1,1.0]),
                            api.openfermion_example(), caps["thermal"]["example"]["request"]):
                    result = await client.call_tool(TOOL, {"request":bad})
                    self.assertTrue(result.isError)
                self.assertEqual(first, await call(TOOL, example))
                repulsive = await call(TOOL, {"request":request(1, 4)})
                self.assertAlmostEqual(repulsive["series"][2][FIELDS[2]], .250733817375)
                thermal = await call("openfermion_thermal_occupancy", caps["thermal"]["example"])
                self.assertEqual(thermal["series"][1]["same_site_probability"], .2)

        asyncio.run(exercise())
