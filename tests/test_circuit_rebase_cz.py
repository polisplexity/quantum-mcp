"""circuit_rebase_cz: cx reescrito como h cz h (local, sin simulador)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RebaseCzMcpTests(unittest.TestCase):
    def test_ghz_a_base_cz_uso_rebase_cz(self):
        circuit = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), qubits=3)
        tools, err, text = asyncio.run(_call("circuit_rebase_cz", {
            "request": circuit, "verify": True}))
        self.assertIn("circuit_rebase_cz", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["rebased"], 2)
        self.assertEqual(out["gate_count"], {"before": 3, "after": 7})
        self.assertEqual(out["two_qubit_gates"], {"before": 2, "after": 2})
        self.assertNotIn("cx", {g["gate"] for g in out["request"]["gates"]})
        self.assertTrue(out["verified"]["equivalent"])

    def test_mcp_rechaza_verify_no_booleano(self):
        _, err, _ = asyncio.run(_call("circuit_rebase_cz", {
            "request": _req(("cx", [0, 1])), "verify": "si"}))
        self.assertTrue(err)


class RebaseCzUnitTests(unittest.TestCase):
    def test_equivale_con_control_en_cualquier_orden(self):
        for wires in ([0, 1], [1, 0]):
            out = api.circuit_rebase_cz(_req(("cx", wires)), verify=True)
            self.assertTrue(out["verified"]["equivalent"], wires)

    def test_control_negativo_h_en_el_control_no_vale(self):
        wrong = _req(("h", [0]), ("cz", [0, 1]), ("h", [0]))
        self.assertFalse(api.circuit_equivalent(_req(("cx", [0, 1])), wrong)["equivalent"])

    def test_ida_y_vuelta_con_decompose(self):
        original = _req(("h", [0]), ("cx", [0, 1]))
        back = api.circuit_decompose(api.circuit_rebase_cz(original)["request"])["request"]
        self.assertTrue(api.circuit_equivalent(original, back)["equivalent"])

    def test_sin_cx_no_cambia_y_limites(self):
        plain = _req(("h", [0]), ("cz", [0, 1]))
        out = api.circuit_rebase_cz(plain)
        self.assertEqual(out["request"]["gates"], plain["gates"])
        self.assertEqual(out["rebased"], 0)
        with self.assertRaises(ValueError):
            api.circuit_rebase_cz(plain, verify="si")
        with self.assertRaises(ValueError):  # 50 cx -> 150 puertas > 128
            api.circuit_rebase_cz(_req(*[("cx", [0, 1])] * 50))

    def test_capabilities_lo_anuncia(self):
        self.assertIn("circuit_rebase_cz", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
