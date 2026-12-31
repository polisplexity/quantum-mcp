"""circuit_components: grupos de qubits que nunca interactuan."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=4, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class ComponentsTests(unittest.TestCase):
    def test_dos_bells_independientes_uso_circuit_components(self):
        # Bell en (0,1) y Bell en (2,3): dos componentes; ningun cx los une
        out = api.circuit_components(_req(("h", [0]), ("cx", [0, 1]), ("h", [2]),
                                          ("cx", [2, 3])))
        self.assertEqual([c["qubits"] for c in out["components"]], [[0, 1], [2, 3]])
        self.assertEqual([c["gates"] for c in out["components"]], [[0, 1], [2, 3]])
        self.assertEqual(out["component_count"], 2)
        self.assertTrue(out["separable"])
        self.assertEqual(out["idle"], [])
        # control negativo: un cx(1,2) los une en una sola componente
        joined = api.circuit_components(_req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]),
                                             ("cx", [2, 3])))
        self.assertEqual(joined["component_count"], 1)
        self.assertFalse(joined["separable"])
        self.assertEqual(joined["components"][0]["qubits"], [0, 1, 2, 3])

    def test_ociosos_y_puertas_de_un_qubit(self):
        out = api.circuit_components(_req(("x", [3]), ("h", [1]), ("h", [1]), qubits=5))
        self.assertEqual(out["idle"], [0, 2, 4])
        self.assertEqual([c["qubits"] for c in out["components"]], [[1], [3]])
        self.assertEqual([c["gate_count"] for c in out["components"]], [2, 1])

    def test_ccx_une_tres_y_orden_estable(self):
        out = api.circuit_components(_req(("x", [0]), ("ccx", [3, 1, 2]), qubits=4))
        self.assertEqual([c["qubits"] for c in out["components"]], [[0], [1, 2, 3]])
        self.assertEqual(out["components"][1]["gates"], [1])

    def test_sin_puertas_y_rechazos(self):
        out = api.circuit_components(_req(qubits=3))
        self.assertEqual(out["components"], [])
        self.assertEqual(out["idle"], [0, 1, 2])
        self.assertFalse(out["separable"])
        for bad in ({"qubits": 2}, _req(("cx", [0, 0])), _req(("cx", [0, 9])),
                    _req(("foo", [0]))):
            with self.assertRaises(ValueError):
                api.circuit_components(bad)

    def test_anunciada(self):
        self.assertIn("circuit_components", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
