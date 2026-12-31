"""Cliente MCP stdio real contra el servidor AHS de Braket (ahs_api.serve) y su worker aislado.

Via de uso real: la persona usuaria muestrea localmente un registro de 2 o 3 atomos de Rydberg (SIMULACION clasica
en CPU, sin dispositivo ni proveedor). Oraculo a mano, independiente de ahs_api.reference: con arrastre global
Omega=2pi rad/us y atomos lejanos (40 um, interaccion ~1e-3 rad/us) P(r)=sin^2(Omega t/2): 0.5 a 250 y 750 ns,
1 a 500 ns, 0 a 1000 ns; con bloqueo (6.5 um, V~72 rad/us >> Omega) la excitacion unica sigue
sin^2(sqrt2 Omega t/2) y rr casi no aparece. El orden de los caracteres sigue el de los sitios de entrada.
Se omite solo si faltan mcp o el extra ahs-local fijado en el entorno de pruebas (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from math import pi, sin, sqrt
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.ahs_api import serve; serve()"
HAVE = importlib.util.find_spec("mcp") is not None
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
FAR = [[0, 0], [40, 0]]
SHOTS = 4096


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


def emulate(*requests):
    calls = [("ahs_emulate", {"request": r}) for r in requests]
    return asyncio.run(session_call(calls))[1]


def req(coords, duration=500, seed=812):
    return dict(schema_version=1, coordinates_um=coords, duration_ns=duration, seed=seed, shots=SHOTS)


def freq(result, pattern):
    """Frecuencia observada de las palabras que cumplen el patron (un caracter g/r/. por sitio)."""
    total = sum(n for w, n in result["counts"].items() if all(p in ".." or p == c for p, c in zip(pattern, w)))
    return total / SHOTS


def sees_worker():
    if not HAVE:
        return False
    try:
        (failed, _), = emulate(req(FAR))
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "falta mcp o el extra ahs-local fijado, o el worker aislado no lo ve")
class McpStdioAhsTests(unittest.TestCase):
    def test_tools_and_capabilities_declare_local_simulation(self):
        tools, out = asyncio.run(session_call([("ahs_capabilities", {}), ("ahs_example", {})]))
        self.assertEqual(tools, {"ahs_capabilities", "ahs_example", "ahs_emulate"})
        caps = json.loads(out[0][1])
        self.assertEqual(caps["execution"], "local-only")
        self.assertIs(caps["physical_device"], False)
        self.assertIs(caps["sdk_ready"], True)
        self.assertEqual(caps["limits"]["atoms"], [2, 3])
        self.assertEqual(json.loads(out[1][1])["coordinates_um"], [[0, 0], [10, 0]])

    def test_far_atoms_follow_rabi_oscillation_from_hand_oracle(self):
        durations = (250, 500, 750, 1000)
        out = emulate(*[req(FAR, d) for d in durations])
        for d, (failed, text) in zip(durations, out):
            self.assertFalse(failed, text)
            res = json.loads(text)
            p = sin(2 * pi * d / 1000 / 2) ** 2  # sin^2(Omega t / 2), Omega = 2 pi rad/us
            self.assertEqual(sum(res["counts"].values()), SHOTS)
            self.assertEqual(set(res["counts"]), {"gg", "gr", "rg", "rr"})
            self.assertAlmostEqual(freq(res, "r."), p, delta=0.04, msg=d)
            self.assertAlmostEqual(freq(res, ".r"), p, delta=0.04, msg=d)
            self.assertAlmostEqual(freq(res, "rr"), p * p, delta=0.04, msg=d)
            self.assertIs(res["physical_device"], False)
            self.assertIs(res["sampling"], True)
            self.assertEqual(res["execution_kind"], "local-braket-ahs")
            self.assertLessEqual(res["max_abs_error"], res["tolerance"])

    def test_blockade_and_site_order_follow_input(self):
        coords = [[0, 0], [6.5, 0], [40, 40]]  # 0 y 1 bloqueados, 2 libre y en pi-pulso a 500 ns
        a, b = (json.loads(t) for f, t in emulate(req(coords), req(coords[::-1])) if not f)
        single = sin(sqrt(2) * 2 * pi * 0.5 / 2) ** 2  # excitacion unica compartida entre los dos bloqueados
        self.assertAlmostEqual(freq(a, "..r"), 1.0, delta=0.02)
        self.assertAlmostEqual(freq(b, "r.."), 1.0, delta=0.02)
        self.assertLess(freq(a, "rr."), 0.01)
        self.assertAlmostEqual(freq(a, "gr.") + freq(a, "rg."), single, delta=0.05)
        # invertir el orden de los sitios invierte cada palabra, sin cambiar la fisica
        for word, n in a["counts"].items():
            self.assertAlmostEqual(n / SHOTS, b["counts"][word[::-1]] / SHOTS, delta=0.05)

    def test_same_seed_repeats_and_rejections_leave_no_paths(self):
        one, two = (json.loads(t) for f, t in emulate(req(FAR, 250, 7), req(FAR, 250, 7)) if not f)
        self.assertEqual(one["counts"], two["counts"])
        bad = [dict(req(FAR), shots=1000), dict(req(FAR), duration_ns=999), dict(req(FAR), seed=True),
               dict(req(FAR), seed=65536), req([[0, 0], [6.4, 0]]), req([[0, 0]]),
               req([[0, 0], [41, 0]]), dict(req(FAR), extra=1), req([[0, 0], [10, 0], [10, 0]])]
        for failed, text in emulate(*bad):
            self.assertTrue(failed, text)
            self.assertFalse(any(s in text.lower() for s in SECRETS), text)
        self.assertFalse(emulate(req(FAR))[0][0])  # el servicio sigue vivo tras los rechazos


if __name__ == "__main__":
    unittest.main()
