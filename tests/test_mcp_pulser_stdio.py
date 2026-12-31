"""Cliente MCP stdio real contra el servidor Pulser (pulser_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide pulser_capabilities, pulser_example y pulser_emulate por MCP. El
servidor corre en un subproceso SIN el parche de tests/conftest.py. Oráculo físico propio (a mano, sin llamar a
pulser_api.reference): dos pulsos pi sucesivos, primero en a y luego en b. Durante el primer pulso solo a sube,
así que la probabilidad de doble excitación vale 0 en los primeros duration/100+1 instantes. A 20 um la
separación de bloqueo C6/r^6 es ~0.08 rad/us, despreciable: ambos átomos se excitan y rr final ~ 1. A 6.5 um el
desplazamiento es ~72 rad/us, mucho mayor que la frecuencia de Rabi: bloqueo y rr final ~ 0. Es una simulación
ideal local (Pulser + QuTiP en CPU): sin hardware físico, proveedores ni red.
Se omite solo si faltan mcp, pulser o qutip en este intérprete o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.pulser_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "pulser", "qutip"))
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


def emulate(points, duration=1000):
    request = {"schema_version": 1, "coordinates_um": points, "duration_ns": duration}
    _, out = asyncio.run(session_call([("pulser_emulate", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = emulate([[-3.25, 0], [3.25, 0]])
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/pulser/qutip o el worker aislado no los ve en este interprete")
class McpStdioPulserTests(unittest.TestCase):
    def test_tools_capabilities_and_example(self):
        tools, out = asyncio.run(session_call([("pulser_capabilities", {}), ("pulser_example", {})]))
        self.assertEqual(tools, {"pulser_capabilities", "pulser_example", "pulser_emulate",
                                 "pulser_blockade_sets"})
        caps = json.loads(out[0][1])
        self.assertIs(caps["physical_device"], False)
        self.assertIs(caps["sampling"], False)
        self.assertEqual(caps["execution"], "local-only")
        self.assertEqual(caps["limits"]["pulse_duration_ns"], [800, 1000, 1200])
        self.assertIs(caps["sdk_ready"], True)
        example = json.loads(out[1][1])
        self.assertEqual(example["coordinates_um"], [[-3.25, 0], [3.25, 0]])

    def test_blockade_close_atoms_never_double_excite(self):
        failed, text = emulate([[-3.25, 0], [3.25, 0]])  # 6.5 um
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["execution_kind"], "local-pulser-emulation")
        self.assertIs(got["physical_device"], False)
        values = got["rr_probability"]
        self.assertEqual(got["times_ns"], list(range(0, 2001, 100)))
        self.assertEqual(len(values), len(got["times_ns"]))
        self.assertAlmostEqual(got["distance_um"], 6.5, places=9)
        self.assertLess(max(values[:11]), 1e-12)        # solo a sube durante el primer pulso (rr ~ ruido numérico)
        self.assertLess(values[-1], 0.001)              # bloqueo: rr final ~ 0
        self.assertLess(max(values), 0.01)              # transitorio pequeño (observado ~0.0027)
        self.assertLess(got["max_abs_error"], got["tolerance"])

    def test_far_atoms_both_excite_independently(self):
        for duration in (800, 1000, 1200):
            with self.subTest(duration=duration):
                failed, text = emulate([[-10, 0], [10, 0]], duration)  # 20 um
                self.assertFalse(failed, text)
                got = json.loads(text)
                values = got["rr_probability"]
                n = duration // 100 + 1
                self.assertEqual(len(values), 2 * n - 1)
                self.assertLess(max(values[:n]), 1e-12)  # primer pulso: solo a se excita
                self.assertGreater(values[-1], 0.995)   # dos pulsos pi libres
                self.assertLess(max(values), 1.0 + 1e-9)

    def test_same_distance_any_orientation_gives_same_curve(self):
        # Física: solo importa la distancia, no la posición ni la orientación del par.
        _, base = (False, emulate([[-6, 0], [6, 0]])[1])
        for pts in ([[0, -6], [0, 6]], [[10, 10], [10, 22]], [[-6, 0], [6, 0]]):
            with self.subTest(points=pts):
                failed, text = emulate(pts)
                self.assertFalse(failed, text)
                a, b = json.loads(base), json.loads(text)
                self.assertAlmostEqual(a["distance_um"], b["distance_um"], places=9)
                for x, y in zip(a["rr_probability"], b["rr_probability"]):
                    self.assertAlmostEqual(x, y, places=6)

    def test_rejections_before_execution_without_paths(self):
        bad = [
            ({"schema_version": 1, "coordinates_um": [[0, 0], [6.49, 0]], "duration_ns": 1000}, "separat"),
            ({"schema_version": 1, "coordinates_um": [[0, 0], [20.5, 0]], "duration_ns": 1000}, "separat"),
            ({"schema_version": 1, "coordinates_um": [[0, 0]], "duration_ns": 1000}, "Two"),
            ({"schema_version": 1, "coordinates_um": [[0, 0], [10, 0]], "duration_ns": 999}, "duration"),
            ({"schema_version": 2, "coordinates_um": [[0, 0], [10, 0]], "duration_ns": 1000}, "schema_version"),
            ({"schema_version": 1, "coordinates_um": [[45, 45], [45, 35]], "duration_ns": 1000}, "50"),
            ({"schema_version": 1, "coordinates_um": [[0, 0], [10, 0]], "duration_ns": 1000, "x": 1}, "Expected"),
        ]
        for request, hint in bad:
            with self.subTest(request=request):
                _, out = asyncio.run(session_call([("pulser_emulate", {"request": request})]))
                failed, text = out[0]
                self.assertTrue(failed, text)
                self.assertNotIn("rr_probability", text)
                low = text.lower()
                self.assertFalse(any(s in low for s in SECRETS), text)


if __name__ == "__main__":
    unittest.main()
