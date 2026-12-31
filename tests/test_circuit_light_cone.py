"""circuit_light_cone: recorta las puertas que no influyen en los qubits medidos, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api, circuits
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _p_one(request, qubit):
    """Oraculo independiente: P(qubit=1) con el vector de estado exacto desde |0...0>."""
    n, instructions = circuits._plan(request)[0]["qubits"], circuits._plan(request)[1]
    vec = api._unitary(instructions, n)[0]
    return sum(abs(a) ** 2 for i, a in enumerate(vec) if i >> qubit & 1)


CIRCUIT = _req(("h", [0]), ("cx", [0, 1]), ("h", [2]), ("t", [2]), ("x", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LightConeMcpTests(unittest.TestCase):
    def test_mcp_recorta_puertas_ajenas_uso_light_cone_trim(self):
        tools, err, text = asyncio.run(_call("circuit_light_cone", {
            "request": CIRCUIT, "qubits": [1]}))
        self.assertIn("circuit_light_cone", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: no habia forma de quitar las puertas de h(2), t(2) que no afectan al qubit 1
        self.assertEqual(out["kept"], [0, 1, 4])
        self.assertEqual(out["dropped"], [2, 3])
        self.assertEqual(out["cone_qubits"], [0, 1])
        # control negativo: el qubit 2 no estaba en el cono
        self.assertNotIn(2, out["cone_qubits"])
        self.assertNotEqual(out["gate_count"], len(CIRCUIT["gates"]))

    def test_mcp_rechaza_qubit_fuera_de_rango(self):
        _, err, _ = asyncio.run(_call("circuit_light_cone", {
            "request": CIRCUIT, "qubits": [3]}))
        self.assertTrue(err)


class LightConeUnitTests(unittest.TestCase):
    def test_marginal_preservada_frente_al_oraculo(self):
        for qubit in (0, 1, 2):
            out = api.circuit_light_cone(CIRCUIT, [qubit])
            self.assertAlmostEqual(_p_one(out["request"], qubit), _p_one(CIRCUIT, qubit))

    def test_cono_crece_por_puertas_de_dos_qubits(self):
        circuit = _req(("cx", [0, 1]), ("cx", [1, 2]), ("h", [0]))
        out = api.circuit_light_cone(circuit, [2])
        self.assertEqual(out["kept"], [0, 1])  # h(0) viene despues y no cuenta
        self.assertEqual(out["cone_qubits"], [0, 1, 2])

    def test_puerta_posterior_a_la_medida_se_descarta(self):
        out = api.circuit_light_cone(_req(("h", [0]), ("x", [1])), [0])
        self.assertEqual((out["kept"], out["dropped"]), ([0], [1]))

    def test_entradas_invalidas(self):
        for bad in ([], [True], [1, 1], [-1], [3], "0", [1.0]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_light_cone(CIRCUIT, bad)

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_light_cone", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
