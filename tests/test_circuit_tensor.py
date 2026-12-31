"""circuit_tensor: dos circuitos lado a lado en un registro mas ancho. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 7,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class TensorMcpTests(unittest.TestCase):
    def test_mcp_dos_bloques_en_qubits_disjuntos_uso_tensor_blocks(self):
        # Oraculo a mano: A = X(q0) en 1 qubit; B (2 qubits) se desplaza 1, asi que su
        # X(q1) cae en q2. Bits activos 0 y 2 -> "101" (q0 es el bit de la derecha).
        a = _req(("x", [0]), qubits=1)
        b = _req(("x", [1]), qubits=2)
        out = _ok("circuit_tensor", {"request": a, "other": b})
        self.assertEqual((out["qubits"], out["offset"], out["gate_count"]), (3, 1, 2))
        self.assertEqual([g["qubits"] for g in out["request"]["gates"]], [[0], [2]])
        ran = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(ran["counts"], {"101": 64})

    def test_mcp_rechaza_mas_de_8_qubits(self):
        _, err, _ = asyncio.run(_call("circuit_tensor", {
            "request": _req(("x", [0]), qubits=5), "other": _req(("x", [0]), qubits=4)}))
        self.assertTrue(err)


class TensorUnitTests(unittest.TestCase):
    def test_anunciada_y_dos_qubits_en_cx_se_desplazan(self):
        self.assertIn("circuit_tensor", api.circuit_capabilities()["operations"])
        out = api.circuit_tensor(_req(("h", [0]), qubits=2), _req(("cx", [0, 1]), qubits=2))
        self.assertEqual([g["qubits"] for g in out["request"]["gates"]], [[0], [2, 3]])
        self.assertEqual(out["request"]["qubits"], 4)

    def test_excede_limite_de_puertas(self):
        with self.assertRaises(ValueError):
            api.circuit_tensor(_req(*([("x", [0])] * 100), qubits=1),
                               _req(*([("x", [0])] * 29), qubits=1))

    def test_ocho_qubits_exactos_valido(self):
        out = api.circuit_tensor(_req(qubits=4), _req(qubits=4))
        self.assertEqual(out["qubits"], 8)


if __name__ == "__main__":
    unittest.main()
