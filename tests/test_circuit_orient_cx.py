"""circuit_orient_cx: orienta los cx a un mapa de acoplamiento dirigido (estatico, local)."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _seq(result):
    return [(g["gate"], g["qubits"]) for g in result["request"]["gates"]]


class OrientCxTests(unittest.TestCase):
    def test_cx_invertido_uso_orient_cx(self):
        # el dispositivo solo admite control 1 -> objetivo 0; el circuito pide cx(0,1)
        out = api.circuit_orient_cx(_req(("h", [0]), ("cx", [0, 1]), qubits=2), [[1, 0]],
                                    verify=True)
        self.assertEqual(_seq(out), [("h", [0]), ("h", [0]), ("h", [1]), ("cx", [1, 0]),
                                     ("h", [0]), ("h", [1])])
        self.assertEqual(out["flipped"], [{"index": 1, "control": 0, "target": 1,
                                           "allowed": [1, 0]}])
        self.assertTrue(out["verified"]["equivalent"])
        # el estado de Bell sigue dando lo mismo: probabilidades exactas identicas
        before = api.circuit_exact_probabilities(_req(("h", [0]), ("cx", [0, 1]), qubits=2))
        after = api.circuit_exact_probabilities(out["request"])
        self.assertEqual(set(before["probabilities"]), set(after["probabilities"]))
        for state, p in before["probabilities"].items():
            self.assertAlmostEqual(p, after["probabilities"][state], places=12)

    def test_direccion_correcta_no_cambia_y_simetricas(self):
        req = _req(("cx", [0, 1]), ("cz", [2, 1]), ("swap", [0, 1]))
        out = api.circuit_orient_cx(req, [[0, 1], [1, 2]], verify=True)
        self.assertEqual(out["flipped"], [])
        self.assertEqual(out["request"]["gates"], req["gates"])
        self.assertTrue(out["verified"]["equivalent"])

    def test_negativos(self):
        # pareja ausente del mapa: no hay resultado parcial
        with self.assertRaisesRegex(ValueError, "cx at index 1"):
            api.circuit_orient_cx(_req(("cx", [0, 1]), ("cx", [0, 2])), [[0, 1]])
        with self.assertRaisesRegex(ValueError, "cz at index 0"):
            api.circuit_orient_cx(_req(("cz", [0, 2])), [[0, 1]])
        with self.assertRaisesRegex(ValueError, "ccx at index 0"):
            api.circuit_orient_cx(_req(("ccx", [0, 1, 2])), [[0, 1], [1, 2]])
        for bad in ([], None, "01", [[0, 0]], [[0, 5]], [[0]], [[0, 1.0]], [[0, True]]):
            with self.assertRaises(ValueError):
                api.circuit_orient_cx(_req(("h", [0])), bad)
        with self.assertRaises(ValueError):
            api.circuit_orient_cx(_req(("h", [0])), [[0, 1]], verify="yes")
        self.assertIn("circuit_orient_cx", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
