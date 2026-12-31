"""circuit_simplify: elimina pares de puertas inversas exactas, sin simular (local)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SimplifyMcpTests(unittest.TestCase):
    def test_uso_conmutar_cancelaciones(self):
        # cx(0,1) y cx(0,2) comparten control: el segundo cx(0,1) cancela al primero;
        # z(0) conmuta con el control de cx(0,1): z z se anulan a traves de el
        request = _req(("h", [0]), ("z", [0]), ("cx", [0, 1]), ("cx", [0, 2]),
                       ("cx", [0, 1]), ("z", [0]), qubits=3)
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": request}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["original_gate_count"], 6)
        self.assertEqual(out["request"]["gates"], [{"gate": "h", "qubits": [0]},
                                                   {"gate": "cx", "qubits": [0, 2]}])
        self.assertEqual(out["removed_gates"], 4)
        # oraculo independiente: mismo histograma antes y despues
        _, e1, t1 = asyncio.run(_call("circuit_simulate", {"request": request}))
        _, e2, t2 = asyncio.run(_call("circuit_simulate", {"request": out["request"]}))
        self.assertFalse(e1 or e2)
        self.assertEqual(json.loads(t1)["counts"], json.loads(t2)["counts"])
        # control negativo: h entre dos cx no conmuta y se conserva todo
        blocked = _req(("cx", [0, 1]), ("h", [0]), ("cx", [0, 1]))
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": blocked}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["gate_count"], 3)

    def test_uso_simplificar_circuito(self):
        # h x x h cancela en cascada; el CNOT de Bell se conserva
        request = _req(("h", [0]), ("x", [1]), ("x", [1]), ("h", [0]),
                       ("h", [0]), ("cx", [0, 1]))
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": request}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["original_gate_count"], 6)
        self.assertEqual(out["gate_count"], 2)
        self.assertEqual(out["request"]["gates"], [{"gate": "h", "qubits": [0]},
                                                   {"gate": "cx", "qubits": [0, 1]}])
        self.assertEqual(out["removed_gates"], 4)
        # oraculo independiente: original y simplificado dan el mismo histograma
        _, e1, t1 = asyncio.run(_call("circuit_simulate", {"request": request}))
        _, e2, t2 = asyncio.run(_call("circuit_simulate", {"request": out["request"]}))
        self.assertFalse(e1 or e2)
        self.assertEqual(json.loads(t1)["counts"], json.loads(t2)["counts"])
        # entrada invalida rechazada en el limite MCP
        _, err, _ = asyncio.run(_call("circuit_simplify",
                                      {"request": {**request, "qubits": 99}}))
        self.assertTrue(err)


class SimplifyUnitTests(unittest.TestCase):
    def test_rules_and_negatives(self):
        # no cancelan: puerta intermedia en el mismo qubit, cx con orden invertido, h con t
        keep = _req(("h", [0]), ("t", [0]), ("h", [0]),
                    ("cx", [0, 1]), ("cx", [1, 0]))
        out = api.circuit_simplify(keep)
        self.assertEqual(out["removed"], [])
        self.assertEqual(out["request"]["gates"], keep["gates"])
        # cz y swap son simetricos; s/sdg y t/tdg cancelan en cualquier orden
        pairs = _req(("cz", [0, 1]), ("cz", [1, 0]), ("swap", [0, 1]), ("swap", [1, 0]),
                     ("s", [0]), ("sdg", [0]), ("tdg", [1]), ("t", [1]))
        out = api.circuit_simplify(pairs)
        self.assertEqual(out["gate_count"], 0)
        self.assertEqual(len(out["removed"]), 4)
        # una puerta que no conmuta bloquea: cx(0,1) h(1) cx(0,1) y cx(0,1) cx(1,2) cx(0,1)
        self.assertEqual(api.circuit_simplify(
            _req(("cx", [0, 1]), ("h", [1]), ("cx", [0, 1])))["gate_count"], 3)
        self.assertEqual(api.circuit_simplify(
            _req(("cx", [0, 1]), ("cx", [1, 2]), ("cx", [0, 1]), qubits=3))["gate_count"], 3)
        # x en el objetivo de un cx si conmuta: cx(0,1) x(1) cx(0,1) -> x(1)
        out = api.circuit_simplify(_req(("cx", [0, 1]), ("x", [1]), ("cx", [0, 1])))
        self.assertEqual(out["request"]["gates"], [{"gate": "x", "qubits": [1]}])
        # ccx dos veces cancela; el original no se modifica
        original = _req(("ccx", [0, 1, 2]), ("ccx", [0, 1, 2]), qubits=3)
        before = json.dumps(original)
        self.assertEqual(api.circuit_simplify(original)["gate_count"], 0)
        self.assertEqual(json.dumps(original), before)
        with self.assertRaises(ValueError):
            api.circuit_simplify({"qubits": 2})

    def test_listed_in_capabilities(self):
        self.assertIn("circuit_simplify", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
