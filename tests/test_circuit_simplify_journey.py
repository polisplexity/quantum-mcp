"""Recorrido simplify + verify + simulate por MCP stdio con Aer local, 8 qubits declarados."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, *gates):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SimplifyJourneyTests(unittest.TestCase):
    def test_recorrido_uso_simplify_verify_ocho_declarados(self):
        # 8 qubits declarados, solo 0, 1 y 5 tocados: verify cabe y es exacto.
        circuit = _req(8, ("x", [1]), ("h", [5]), ("h", [5]), ("cx", [1, 0]))
        base = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(base["counts"], {"00000011": 81})
        out = _ok("circuit_simplify", {"request": circuit, "verify": True})
        self.assertEqual(out["removed"],
                         [{"gates": [1, 2], "gate": "h", "qubits": [5]}])
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["x", "cx"])
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])

    def test_recorrido_con_siete_activos_no_verifica_pero_simplifica(self):
        # Negativo: 7 qubits tocados superan el limite de verify; se entrega sin comparar.
        todas = [("h", [q]) for q in range(2, 7)]
        circuit = _req(8, ("x", [1]), ("cx", [1, 0]), *todas, ("h", [7]), ("h", [7]))
        out = _ok("circuit_simplify", {"request": circuit, "verify": True})
        self.assertIsNone(out["verified"]["equivalent"])
        self.assertIn("at most 6", out["verified"]["skipped"])
        self.assertEqual(len(out["request"]["gates"]), len(circuit["gates"]) - 2)


if __name__ == "__main__":
    unittest.main()
