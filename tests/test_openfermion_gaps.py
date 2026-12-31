"""Resolve charge and spin by occupation sectors, including degenerate limits."""
import asyncio
import importlib.util
import json
from math import sqrt
from pathlib import Path
import sys
import unittest

from quantum_mcp import openfermion_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "openfermion_gaps"


def request(t, u):
    return dict(api.openfermion_example(), hopping=t, interaction=u)


class HubbardGapTests(unittest.TestCase):
    def test_attraction_switches_the_lower_gap(self):
        for u, lower in ((-4, "charge"), (4, "spin")):
            out = api.openfermion_gaps(request(1, u))
            self.assertAlmostEqual(out["spin_gap"], 2*sqrt(2)-u/2, places=12)
            self.assertAlmostEqual(out["charge_gap"], 4*sqrt(2)-2, places=12)
            self.assertEqual(out["lower_gap"], lower)
            self.assertEqual(out["n2_ground_degeneracy"], 1)
            self.assertEqual(out["n2_triplet_energy"], 0)
        # With attraction the first excited state in M_s=0 is a singlet.
        sector, _, _ = api.reference(1, -4)
        self.assertAlmostEqual(sector[1]-sector[0], 0.82842712474619)
        self.assertGreater(api.openfermion_gaps(request(1, -4))["spin_gap"], 4)

    def test_free_bonding_and_antibonding(self):
        for t in (0, 1, 2):
            result = api.openfermion_gaps(request(t, 0))
            self.assertEqual(result["ground_energies"], {"N1": -t, "N2": -2*t, "N3": -t})
            self.assertEqual(result["spin_gap"], 2*t)
            self.assertEqual(result["charge_gap"], 2*t)
            self.assertEqual(result["lower_gap"], "equal")

    def test_disconnected_sites(self):
        for u, count, spin, charge in ((-4, 2, 4, 4), (0, 6, 0, 0), (4, 4, 0, 4)):
            result = api.openfermion_gaps(request(0, u))
            self.assertEqual(result["n2_ground_degeneracy"], count)
            self.assertEqual((result["spin_gap"], result["charge_gap"]), (spin, charge))

    def test_strict_input_without_mutation(self):
        for invalid in (None, {}, dict(request(1, 4), extra=1), request(True, 4), request(1, "4"),
                        request(1.0, 4), request(3, 0), request(1, 1), dict(request(1, 0), particles=[2, 0])):
            with self.subTest(bad=invalid), self.assertRaises(ValueError):
                api.openfermion_gaps(invalid)
        original = request(1, 4)
        result = api.openfermion_gaps(original)
        result["request"]["particles"][0] = 2
        self.assertEqual(original, request(1, 4))

    @unittest.skipUnless(importlib.util.find_spec("openfermion"), "needs the OpenFermion extra")
    def test_direct_fixed_particle_spectra(self):
        import numpy as np
        from openfermion import fermi_hubbard, get_sparse_operator
        for t in (0, 1, 2):
            for u in (-4, -2, 0, 2, 4, 8):
                out = api.openfermion_gaps(request(t, u))
                h = get_sparse_operator(fermi_hubbard(2, 1, t, u, periodic=False), n_qubits=4).toarray()
                def sector(rows):
                    return np.linalg.eigvalsh(h[np.ix_(rows, rows)])
                blocks = [sector([n for n in range(16) if n.bit_count() == k]) for k in (1, 2, 3)]
                one, two, three = (block[0] for block in blocks)
                aligned = sector([5, 10])
                for k, energy in zip(("N1", "N2", "N3"), (one, two, three)):
                    self.assertAlmostEqual(out["ground_energies"][k], energy, places=11)
                self.assertAlmostEqual(out["charge_gap"], three+one-2*two, places=11)
                self.assertAlmostEqual(out["spin_gap"], aligned[0]-two, places=11)
                self.assertEqual(out["n2_ground_degeneracy"], int(sum(abs(blocks[1]-two) < 1e-10)))

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "needs the MCP extra")
    def test_mcp_uso_brechas_hubbard(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "openfermion-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("openfermion_capabilities", {})
                self.assertEqual(set(json.loads(caps.content[0].text)["operations"]), set(tools))

                async def gaps(t, u):
                    res = await client.call_tool(TOOL, {"request":request(t, u)})
                    self.assertFalse(res.isError)
                    return json.loads(res.content[0].text)

                first = await gaps(1, 4)
                self.assertFalse(first["sampling"] or first["physical_device"])
                self.assertEqual(first["energy_unit"], "model")
                self.assertAlmostEqual(first["spin_gap"], 0.82842712474619, places=11)
                self.assertAlmostEqual(first["charge_gap"], 3.65685424949238, places=11)
                self.assertEqual(first["lower_gap"], "spin")
                for bad in (request(True, 4), request(1, 4.0), request(1, "4"), request(4, 0),
                            dict(request(1, 4), energy_unit="eV"), dict(request(1, 4), particles=[1, True])):
                    res = await client.call_tool(TOOL, {"request":bad})
                    self.assertTrue(res.isError)
                self.assertEqual((await gaps(1, -4))["lower_gap"], "charge")
                self.assertEqual((await gaps(0, 0))["n2_ground_degeneracy"], 6)
                self.assertEqual(await gaps(1, 4), first)

        asyncio.run(exercise())
