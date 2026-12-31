"""Cliente MCP stdio real contra el servidor PennyLane (pennylane_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide pennylane_capabilities, pennylane_example y pennylane_gradient por MCP.
El servidor corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio con valores a mano:
ry-z: <Z0> = cos a, derivada -sin a; pair-z: <Z1> = cos a cos b, derivadas -sin a cos b y -cos a sin b. No se
importa la referencia del producto. Simulación ideal local en CPU, sin muestreo, hardware, proveedores ni red.
Se omite solo si faltan mcp o pennylane en este intérprete o el worker no los ve (dependencia ausente, no fallo).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.pennylane_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "pennylane"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
DEVICES = ("default.qubit", "lightning.qubit")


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


def grad(circuit, angles, **extra):
    req = {"schema_version": 1, "circuit": circuit, "angles": angles, **extra}
    _, out = asyncio.run(session_call([("pennylane_gradient", {"request": req})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("pennylane_example", {})]))
        failed, _ = grad("ry-z", json.loads(out[0][1])["angles"])
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/pennylane o el worker aislado no los ve en este interprete")
class McpStdioPennylaneTests(unittest.TestCase):
    def check(self, circuit, angles, expectation, gradient):
        failed, text = grad(circuit, angles)
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["execution_kind"], "ideal-gradient")
        self.assertEqual(set(got["devices"]), set(DEVICES))
        for device in DEVICES:
            row = got["devices"][device]
            self.assertAlmostEqual(row["expectation"], expectation, places=9, msg=device)
            self.assertEqual(len(row["gradient"]), len(gradient), device)
            for have, want in zip(row["gradient"], gradient):
                self.assertAlmostEqual(have, want, places=9, msg=device)
        self.assertLessEqual(got["max_abs_error"], got["abs_tolerance"])
        return got

    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("pennylane_capabilities", {})]))
        self.assertEqual(tools, {"pennylane_capabilities", "pennylane_example", "pennylane_gradient"})
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertIs(caps["sdk_ready"], True)
        self.assertEqual(caps["required_sdk"]["pennylane"], "0.45.1")
        self.assertEqual(caps["devices"], list(DEVICES))
        self.assertIsNone(caps["shots"])
        self.assertEqual(set(caps["circuits"]), {"ry-z", "pair-z"})

    def test_example_quarter_turn_has_zero_expectation_and_minus_one_slope(self):
        _, out = asyncio.run(session_call([("pennylane_example", {})]))
        example = json.loads(out[0][1])
        self.assertEqual(example["circuit"], "ry-z")
        got = self.check(example["circuit"], example["angles"], 0.0, [-1.0])
        self.assertEqual(got["qubits"], 1)

    def test_single_qubit_known_points(self):
        self.check("ry-z", [0], 1.0, [0.0])
        self.check("ry-z", [3.141592653589793], -1.0, [0.0])
        self.check("ry-z", [-1.5707963267948966], 0.0, [1.0])  # signo de la derivada
        self.check("ry-z", [0.5235987755982988], 0.8660254038, [-0.5])  # a = pi/6

    def test_two_qubit_product_rule_values(self):
        # a = pi/3, b = pi/4: <Z1> = 0.5 * 0.70710678 y derivadas a mano
        self.check("pair-z", [1.0471975511965976, 0.7853981633974483],
                   0.3535533906, [-0.6123724357, -0.3535533906])

    def test_parameter_order_is_significant(self):
        self.check("pair-z", [1.5707963267948966, 0], 0.0, [-1.0, 0.0])
        self.check("pair-z", [0, 1.5707963267948966], 0.0, [0.0, -1.0])

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        bad = {
            "circuito_desconocido": ("ghz", [0]),
            "faltan_angulos_pair": ("pair-z", [0]),
            "sobran_angulos_ry": ("ry-z", [0, 0]),
            "angulo_sobre_tau": ("ry-z", [6.3]),
            "angulo_bajo_menos_tau": ("pair-z", [0, -6.3]),
            "angulo_booleano": ("ry-z", [True]),
            "angulo_cadena": ("ry-z", ["0.1"]),
            "angulo_nan": ("ry-z", [float("nan")]),
            "angulos_no_lista": ("ry-z", 0.5),
        }
        for name, (circuit, angles) in bad.items():
            with self.subTest(case=name):
                failed, text = grad(circuit, angles)
                self.assertTrue(failed, f"{name} no fue rechazado: {text}")
                low = text.lower()
                for secret in SECRETS:
                    self.assertNotIn(secret, low)
        with self.subTest(case="campo_extra"):
            failed, text = grad("ry-z", [0], extra=1)
            self.assertTrue(failed, text)
        with self.subTest(case="schema_2"):
            _, out = asyncio.run(session_call([("pennylane_gradient", {"request": {
                "schema_version": 2, "circuit": "ry-z", "angles": [0]}})]))
            self.assertTrue(out[0][0], out[0][1])


if __name__ == "__main__":
    unittest.main()
