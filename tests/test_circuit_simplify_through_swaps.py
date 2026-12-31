"""circuit_simplify(through_swaps): g(a) swap(a,b) g^-1(b) deja solo el swap."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(out):
    return [(g["gate"], g["qubits"]) for g in out["request"]["gates"]]


class SimplifyThroughSwapsTests(unittest.TestCase):
    def test_z_swap_z_uso_gate_a_traves_de_swap(self):
        request = _req(("h", [0]), ("z", [0]), ("swap", [0, 1]), ("z", [1]), ("h", [1]))
        out = api.circuit_simplify(request, through_swaps=True, verify=True)
        # z cruza el swap y se cancela; luego h(0) swap h(1) tambien (h es su propia inversa)
        self.assertEqual(_names(out), [("swap", [0, 1])])
        self.assertEqual(out["swapped_gates"], 2)
        self.assertTrue(out["verified"]["equivalent"], out["verified"])

    def test_s_sdg_y_orden_inverso(self):
        out = api.circuit_simplify(_req(("s", [1]), ("swap", [0, 1]), ("sdg", [0])),
                                   through_swaps=True, verify=True)
        self.assertEqual(_names(out), [("swap", [0, 1])])
        self.assertTrue(out["verified"]["equivalent"])

    def test_negativos(self):
        # por defecto no se aplica
        base = _req(("z", [0]), ("swap", [0, 1]), ("z", [1]))
        self.assertEqual(api.circuit_simplify(base)["gate_count"], 3)
        # misma puerta en la misma rama (z swap z sobre q0 y q0) no es la regla
        same = _req(("z", [0]), ("swap", [0, 1]), ("z", [0]))
        self.assertEqual(api.circuit_simplify(same, through_swaps=True)["gate_count"], 3)
        # t y t no son inversas; y otra puerta en medio rompe la adyacencia
        tt = _req(("t", [0]), ("swap", [0, 1]), ("t", [1]))
        self.assertEqual(api.circuit_simplify(tt, through_swaps=True)["gate_count"], 3)
        gap = _req(("x", [0]), ("cx", [1, 0]), ("swap", [0, 1]), ("x", [1]))
        out = api.circuit_simplify(gap, through_swaps=True, verify=True)
        self.assertEqual(out["gate_count"], 4)
        self.assertTrue(out["verified"]["equivalent"])
        with self.assertRaises(ValueError):
            api.circuit_simplify(base, through_swaps="si")


if __name__ == "__main__":
    unittest.main()
