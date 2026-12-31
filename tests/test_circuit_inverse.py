"""circuit_inverse: circuito inverso (orden inverso, s/t a su dagger), local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class InverseMcpTests(unittest.TestCase):
    def test_mcp_invierte_y_certifica_uso_inverse_uncompute(self):
        circuit = _req(("h", [0]), ("t", [0]), ("cx", [0, 1]), ("s", [1]))
        tools, err, text = asyncio.run(_call("circuit_inverse", {
            "request": circuit, "verify": True}))
        self.assertIn("circuit_inverse", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: no habia forma de obtener el circuito de deshacer; ahora llega por MCP
        self.assertEqual(
            [(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
            [("sdg", [1]), ("cx", [0, 1]), ("tdg", [0]), ("h", [0])])
        self.assertTrue(out["verified"]["identity"])
        # control negativo: el mismo circuito NO es su propia inversa
        same = api.circuit_equivalent(
            {**circuit, "gates": circuit["gates"] + circuit["gates"]},
            {**circuit, "gates": []})
        self.assertFalse(same["equivalent"])

    def test_mcp_rechaza_verify_no_booleano(self):
        _, err, _ = asyncio.run(_call("circuit_inverse", {
            "request": _req(("x", [0])), "verify": "si"}))
        self.assertTrue(err)


class InverseUnitTests(unittest.TestCase):
    def test_involutivas_solo_invierten_orden(self):
        circuit = _req(("x", [0]), ("cz", [0, 1]), ("swap", [0, 1]), ("h", [1]))
        out = api.circuit_inverse(circuit, verify=True)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]],
                         ["h", "swap", "cz", "x"])
        self.assertTrue(out["verified"]["identity"])

    def test_dagger_de_s_y_t_y_ccx(self):
        circuit = _req(("s", [0]), ("sdg", [1]), ("t", [2]), ("tdg", [0]),
                       ("ccx", [0, 1, 2]), qubits=3)
        out = api.circuit_inverse(circuit, verify=True)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]],
                         ["ccx", "t", "tdg", "s", "sdg"])
        self.assertTrue(out["verified"]["identity"])
        self.assertEqual(out["gate_count"], 5)

    def test_doble_inversion_recupera_el_original(self):
        circuit = _req(("h", [0]), ("t", [0]), ("cx", [0, 1]))
        twice = api.circuit_inverse(api.circuit_inverse(circuit)["request"])["request"]
        self.assertEqual(twice["gates"], circuit["gates"])

    def test_conserva_ajustes_y_circuito_vacio(self):
        out = api.circuit_inverse(_req())
        self.assertEqual(out["request"]["gates"], [])
        self.assertEqual(out["request"]["seed"], api.circuit_example()["seed"])

    def test_rechaza_verify_no_booleano_y_circuito_invalido(self):
        with self.assertRaises(ValueError):
            api.circuit_inverse(_req(("x", [0])), verify="si")
        with self.assertRaises(ValueError):
            api.circuit_inverse(_req(("cx", [0, 0])))

    def test_verify_mas_de_seis_qubits_no_comprueba(self):
        out = api.circuit_inverse(_req(*[("h", [q]) for q in range(7)], qubits=7), verify=True)
        self.assertIsNone(out["verified"]["identity"])
        self.assertIn("skipped", out["verified"])

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_inverse", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
