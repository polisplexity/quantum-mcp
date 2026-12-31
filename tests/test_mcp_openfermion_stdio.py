"""Cliente MCP stdio real contra el servidor OpenFermion (openfermion_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide openfermion_capabilities, openfermion_example y openfermion_spectrum.
El servidor corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio a mano, sin importar la
referencia del producto: dímero de Hubbard, sector (1,1) con energías 0, U, (U±sqrt(U²+16t²))/2; con U=0 son
fermiones libres de niveles ±t (espectro completo por conteo de subconjuntos); con t=0 los niveles son 0 y U.
Simulación/álgebra exacta local, sin muestreo, hardware, proveedores ni red.
Se omite solo si faltan mcp u openfermion en este intérprete o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.openfermion_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "openfermion"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
    out = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            for name, args in calls:
                res = await session.call_tool(name, args)
                text = "".join(c.text for c in res.content if getattr(c, "text", None))
                out.append((res.isError, text))
    return tools, out


def spectrum(request):
    _, out = asyncio.run(session_call([("openfermion_spectrum", {"request": request})]))
    return out[0]


def model(t, u, **over):
    return {"schema_version": 1, "model": "hubbard_dimer", "hopping": t, "interaction": u,
            "particles": [1, 1], "energy_unit": "model", **over}


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = spectrum(model(1, 4))
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/openfermion o el worker aislado no los ve en este interprete")
class McpStdioOpenFermionTests(unittest.TestCase):
    def run_model(self, t, u):
        failed, text = spectrum(model(t, u))
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertLessEqual(got["max_abs_error"], got["tolerance"])
        return got

    def assertEnergies(self, got, key, want):
        for obj in (got, *got["mappings"].values()):
            self.assertEqual(len(obj[key]), len(want))
            for have, expected in zip(obj[key], want):
                self.assertAlmostEqual(have, expected, places=9, msg=key)

    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("openfermion_capabilities", {})]))
        self.assertEqual(tools, {"openfermion_capabilities", "openfermion_example",
                                 "openfermion_spectrum", "openfermion_gaps", "openfermion_thermal_occupancy",
                                 "openfermion_pair_transport"})
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertIs(caps["sdk_ready"], True)
        self.assertEqual(caps["mappings"], ["jordan_wigner", "bravyi_kitaev"])
        self.assertEqual(caps["modes"], ["left_up", "left_down", "right_up", "right_down"])
        self.assertEqual(caps["limits"]["hopping"], [0, 1, 2])
        self.assertEqual(caps["limits"]["interaction"], [-4, -2, 0, 2, 4, 8])
        self.assertIs(caps["physical_device"], False)
        self.assertIs(caps["sampling"], False)

    def test_example_matches_hand_solution_t1_u4(self):
        _, out = asyncio.run(session_call([("openfermion_example", {})]))
        example = json.loads(out[0][1])
        self.assertEqual((example["hopping"], example["interaction"]), (1, 4))
        got = self.run_model(example["hopping"], example["interaction"])
        root = 2 * math.sqrt(2)  # sqrt(16 + 16) / 2
        self.assertEnergies(got, "sector_energies", [2 - root, 0.0, 4.0, 2 + root])
        self.assertAlmostEqual(got["double_occupancy"], (1 - 1 / math.sqrt(2)) / 2, places=9)
        self.assertEqual(got["qubits"], 4)
        self.assertEqual(got["sector_indices"], [3, 6, 9, 12])
        self.assertEqual(got["mappings"]["jordan_wigner"]["sector_indices"], [3, 6, 9, 12])
        self.assertEqual(got["mappings"]["bravyi_kitaev"]["sector_indices"], [2, 6, 12, 8])  # a mano

    def test_free_fermions_full_spectrum_by_counting(self):
        got = self.run_model(1, 0)
        self.assertEnergies(got, "sector_energies", [-2.0, 0.0, 0.0, 2.0])
        self.assertEnergies(got, "full_energies",
                            [-2.0] + [-1.0] * 4 + [0.0] * 6 + [1.0] * 4 + [2.0])
        # U=0 y t=1: (1 - 0/4)/2 = 1/2
        self.assertAlmostEqual(got["double_occupancy"], 0.5, places=9)

    def test_no_hopping_levels_are_zero_and_u(self):
        got = self.run_model(0, 4)
        self.assertEnergies(got, "sector_energies", [0.0, 0.0, 4.0, 4.0])
        self.assertAlmostEqual(got["double_occupancy"], 0.0, places=9)  # ground state: sin salto, sin doble ocupacion

    def test_attractive_interaction_favours_double_occupancy(self):
        got = self.run_model(1, -4)
        root = 2 * math.sqrt(2)
        self.assertEnergies(got, "sector_energies", [-2 - root, -4.0, 0.0, -2 + root])
        self.assertAlmostEqual(got["double_occupancy"], (1 + 1 / math.sqrt(2)) / 2, places=9)

    def test_decoupled_zero_zero_has_undefined_double_occupancy(self):
        got = self.run_model(0, 0)
        self.assertIsNone(got["double_occupancy"])
        self.assertEnergies(got, "sector_energies", [0.0, 0.0, 0.0, 0.0])

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        bad = {
            "salto_fuera_de_rango": model(3, 4),
            "interaccion_fuera_de_lista": model(1, 1),
            "salto_booleano": model(True, 4),
            "salto_flotante": model(1.0, 4),
            "interaccion_cadena": model(1, "4"),
            "particulas_2_0": model(1, 4, particles=[2, 0]),
            "particulas_3": model(1, 4, particles=[1, 1, 0]),
            "modelo_otro": model(1, 4, model="hubbard_chain"),
            "unidad_otra": model(1, 4, energy_unit="eV"),
            "schema_2": model(1, 4, schema_version=2),
            "campo_extra": model(1, 4, extra=1),
        }
        for name, request in bad.items():
            with self.subTest(case=name):
                failed, text = spectrum(request)
                self.assertTrue(failed, f"{name} no fue rechazado: {text}")
                low = text.lower()
                for secret in SECRETS:
                    self.assertNotIn(secret, low)
        with self.subTest(case="falta_campo"):
            request = model(1, 4)
            del request["particles"]
            failed, text = spectrum(request)
            self.assertTrue(failed, text)


if __name__ == "__main__":
    unittest.main()
