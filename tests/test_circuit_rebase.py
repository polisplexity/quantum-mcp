"""circuit_rebase: reescribe un circuito a una base de puertas dada (estatico, local)."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(result):
    return [g["gate"] for g in result["request"]["gates"]]


class RebaseTests(unittest.TestCase):
    def test_base_h_cx_uso_rebase_circuit(self):
        req = _req(("h", [0]), ("cz", [0, 1]), ("swap", [1, 2]))
        out = api.circuit_rebase(req, ["h", "cx"], verify=True)
        self.assertEqual(set(_names(out)), {"h", "cx"})
        self.assertEqual([r["gate"] for r in out["rebased"]], ["cz", "swap"])
        self.assertEqual(out["gate_count"], {"before": 3, "after": 7})
        self.assertTrue(out["verified"]["equivalent"])
        # el resultado ya cabe en la base segun basis_check
        self.assertTrue(api.circuit_basis_check(out["request"], ["h", "cx"])["supported"])
        # la direccion inversa: cx -> h cz h para un dispositivo cz
        cz = api.circuit_rebase(_req(("cx", [0, 1])), ["h", "cz"], verify=True)
        self.assertEqual(_names(cz), ["h", "cz", "h"])
        self.assertTrue(cz["verified"]["equivalent"])
        # ccx con t y tdg en la base
        tof = api.circuit_rebase(_req(("ccx", [0, 1, 2])), ["h", "cx", "t", "tdg"], verify=True)
        self.assertEqual(tof["gate_count"]["after"], 15)
        self.assertTrue(tof["verified"]["equivalent"])

    def test_profundidad_uso_rebase_depth(self):
        # h0 | cz01 | swap12: 3 capas; tras la base h,cx: h1, cx01, h1, 3 cx de swap = 6 capas
        req = _req(("h", [0]), ("cz", [0, 1]), ("swap", [1, 2]))
        out = api.circuit_rebase(req, ["h", "cx"])
        self.assertEqual(out["depth"], {"before": 3, "after": 6})
        self.assertEqual(out["depth"]["after"], api.circuit_layers(out["request"])["depth"])
        # sin reescritura la profundidad no cambia
        same = api.circuit_rebase(_req(("h", [0]), ("cx", [0, 1])), ["h", "cx"])
        self.assertEqual(same["depth"], {"before": 2, "after": 2})

    def test_swap_en_base_cz_uso_rebase_encadenado(self):
        # swap -> cx cx cx -> (h cz h) x3: antes fallaba porque cx no estaba en la base h,cz
        out = api.circuit_rebase(_req(("h", [0]), ("swap", [0, 1])), ["h", "cz"], verify=True)
        self.assertEqual(set(_names(out)), {"h", "cz"})
        self.assertEqual(out["gate_count"], {"before": 2, "after": 10})
        self.assertEqual(out["rebased"], [{"index": 1, "gate": "swap", "became": 9}])
        self.assertTrue(out["verified"]["equivalent"])
        # ccx sigue sin regla si falta t/tdg aunque cx ya se pueda reescribir
        with self.assertRaisesRegex(ValueError, "ccx at index 0"):
            api.circuit_rebase(_req(("ccx", [0, 1, 2])), ["h", "cz"])
        # sin cz ni cx en la base, swap no cabe
        with self.assertRaisesRegex(ValueError, "swap at index 0"):
            api.circuit_rebase(_req(("swap", [0, 1])), ["h"])

    def test_negativos_y_sin_cambios(self):
        # ccx sin t/tdg en la base: no hay regla aplicable, no se devuelve nada parcial
        with self.assertRaisesRegex(ValueError, "ccx at index 1"):
            api.circuit_rebase(_req(("h", [0]), ("ccx", [0, 1, 2])), ["h", "cx"])
        # puerta sin regla (t fuera de la base)
        with self.assertRaises(ValueError):
            api.circuit_rebase(_req(("t", [0])), ["h", "cx"])
        # ya en la base: igual, nada reescrito
        same = api.circuit_rebase(_req(("h", [0]), ("cx", [0, 1])), ["h", "cx"])
        self.assertEqual(same["rebased"], [])
        self.assertEqual(same["request"]["gates"], _req(("h", [0]), ("cx", [0, 1]))["gates"])
        for basis in ([], ["h", "h"], ["rz"], "h", None):
            with self.assertRaises(ValueError):
                api.circuit_rebase(_req(("h", [0])), basis)
        with self.assertRaises(ValueError):
            api.circuit_rebase(_req(("h", [0])), ["h"], verify="yes")
        self.assertIn("circuit_rebase", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
