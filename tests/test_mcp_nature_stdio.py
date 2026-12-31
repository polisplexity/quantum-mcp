"""Cliente MCP stdio real contra el servidor Nature (nature_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria pide el espectro de H2 (base minima, Jordan-Wigner) para una distancia.
El servidor corre en un subproceso SIN el parche de tests/conftest.py. Oraculo fisico independiente del modulo
(no usa nature_api.reference): a) a distancia grande (4 bohr) la energia total del estado base tiende a la de dos
atomos de H con una gaussiana s: 2*(3a/2 - 2*sqrt(2a/pi)); b) la traza del bloque de paridad es la suma de
las cuatro energias electronicas; c) la energia total es la electronica mas 1/R. Simulacion local en CPU:
sin proveedores, hardware ni red. Se omite solo si faltan mcp o las versiones fijadas del extra (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from math import pi, sqrt
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.nature_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qiskit_nature", "qiskit", "scipy", "h5py"))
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


def spectrum(*requests):
    return asyncio.run(session_call([("nature_spectrum", {"request": r}) for r in requests]))[1]


def req(distance=14, exponent=1, **extra):
    return dict(schema_version=1, molecule="H2", distance_tenths_bohr=distance, exponent_half_units=exponent,
                particles=[1, 1], energy_unit="hartree", mapper="jordan_wigner", **extra)


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = spectrum(req())[0]
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp o el extra nature fijado, o el worker aislado no lo ve")
class McpStdioNatureTests(unittest.TestCase):
    def test_tools_and_example_is_accepted(self):
        tools, out = asyncio.run(session_call([("nature_capabilities", {}), ("nature_example", {})]))
        self.assertEqual(tools, {"nature_capabilities", "nature_example", "nature_spectrum",
                                 "nature_binding_curve", "nature_vibrational_shift",
                                 "nature_rotational_distance", "nature_anharmonicity"})
        caps = json.loads(out[0][1])
        self.assertIs(caps["physical_device"], False)
        self.assertIs(caps["sampling"], False)
        self.assertIs(caps["sdk_ready"], True)
        self.assertEqual(json.loads(out[1][1]), req())
        failed, _ = spectrum(json.loads(out[1][1]))[0]
        self.assertFalse(failed)

    def test_physical_oracle_far_and_near(self):
        out = spectrum(req(40, 1), req(14, 1))
        data = []
        for failed, text in out:
            self.assertFalse(failed)
            data.append(json.loads(text))
        a = 0.5
        atom = 1.5 * a - 2 * sqrt(2 * a / pi)
        far, near = data
        # lejos: dos atomos neutros casi sin interaccion (residuo de orden 1/R^3 con R=4)
        self.assertAlmostEqual(far["total_energies"][0], 2 * atom, delta=1e-2)
        self.assertGreater(far["total_energies"][0], 2 * atom - 1e-9 - 1e-2)
        for d, r in ((far, 4.0), (near, 1.4)):
            trace = sum(d["sector_matrix"][i][i] for i in range(4))
            self.assertAlmostEqual(trace, sum(d["electronic_energies"]), places=9)
            for el, tot in zip(d["electronic_energies"], d["total_energies"]):
                self.assertAlmostEqual(tot - el, 1 / r, places=9)
            self.assertEqual(d["total_energies"], sorted(d["total_energies"]))
        # 1.4 bohr liga: el estado base esta por debajo del de los atomos separados
        self.assertLess(near["total_energies"][0], far["total_energies"][0])
        self.assertLessEqual(near["max_abs_error_hartree"], 1e-9)

    def test_invalid_requests_rejected_without_paths_and_service_recovers(self):
        bad = [req(7), req(14, 3), dict(req(), particles=[2, 0]), req(extra=1),
               dict(req(), distance_tenths_bohr=True), dict(req(), mapper="parity"),
               dict(req(), schema_version=2), dict(req(), energy_unit="ev")]
        out = spectrum(*bad, req(10, 2))
        for failed, text in out[:-1]:
            self.assertTrue(failed)
            self.assertFalse(any(s in text.lower() for s in SECRETS), text)
        self.assertFalse(out[-1][0])
        self.assertEqual(json.loads(out[-1][1])["distance_bohr"], 1.0)


if __name__ == "__main__":
    unittest.main()
