"""circuit_simplify con resources: recursos antes/despues/ahorro, por MCP stdio (sin worker).

Oraculo a mano: h(0) cx(0,1) cx(0,1) t(0) tdg(0) x(1) -> h(0) x(1).
Antes: 6 puertas, 2 de dos qubits, t_count 2, profundidad 5. Despues: 2, 0, 0, 1.
"""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates):
    return {**api.circuit_example(), "qubits": 2, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


_CIRCUIT = _req(("h", [0]), ("cx", [0, 1]), ("cx", [0, 1]), ("t", [0]),
                ("tdg", [0]), ("x", [1]))


class SimplifyResourcesDirect(unittest.TestCase):
    def test_hand_oracle(self):
        r = api.circuit_simplify(_CIRCUIT, resources=True)["resources"]
        self.assertEqual(r["before"], {"gates": 6, "two_qubit": 2, "t_count": 2, "depth": 5})
        self.assertEqual(r["after"], {"gates": 2, "two_qubit": 0, "t_count": 0, "depth": 1})
        self.assertEqual(r["saved"], {"gates": 4, "two_qubit": 2, "t_count": 2, "depth": 4})

    def test_regresion_sin_resources_no_hay_bloque(self):
        self.assertNotIn("resources", api.circuit_simplify(_CIRCUIT))

    def test_sin_cambios_ahorro_cero(self):
        r = api.circuit_simplify(_req(("h", [0]), ("cx", [0, 1])), resources=True)["resources"]
        self.assertEqual(r["saved"], {"gates": 0, "two_qubit": 0, "t_count": 0, "depth": 0})

    def test_resources_no_booleano_se_rechaza(self):
        with self.assertRaises(Exception):
            api.circuit_simplify(_CIRCUIT, resources="yes")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SimplifyResourcesMcp(unittest.TestCase):
    def test_por_mcp_uso_simplify_resources(self):
        _, err, text = asyncio.run(_call("circuit_simplify",
                                         {"request": _CIRCUIT, "resources": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["resources"]["saved"],
                         {"gates": 4, "two_qubit": 2, "t_count": 2, "depth": 4})
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "x"])

    def test_negativo_resources_texto_rechazado_por_mcp(self):
        _, err, text = asyncio.run(_call("circuit_simplify",
                                         {"request": _CIRCUIT, "resources": "yes"}))
        self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
