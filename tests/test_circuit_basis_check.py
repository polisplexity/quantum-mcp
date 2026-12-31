"""circuit_basis_check: ¿el circuito cabe en una base de puertas? (estatico, local)."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class BasisCheckTests(unittest.TestCase):
    def test_base_h_cx_uso_basis_check(self):
        ok = api.circuit_basis_check(_req(("h", [0]), ("cx", [0, 1])), ["h", "cx", "t"])
        self.assertTrue(ok["supported"])
        self.assertEqual(ok["outside"], [])
        self.assertEqual(ok["unused_basis"], ["t"])
        # control negativo: cz, swap y ccx quedan fuera de {h, cx}
        bad = api.circuit_basis_check(
            _req(("h", [0]), ("cz", [0, 1]), ("swap", [1, 2]), ("cz", [1, 2]),
                 ("ccx", [0, 1, 2])), ["h", "cx"])
        self.assertFalse(bad["supported"])
        self.assertEqual([o["index"] for o in bad["outside"]], [1, 2, 3, 4])
        self.assertEqual(bad["outside"][1], {"index": 2, "gate": "swap", "qubits": [1, 2]})
        self.assertEqual(bad["outside_counts"], {"cz": 2, "swap": 1, "ccx": 1})
        # cz y swap se reescriben solo con h y cx; ccx necesita t y tdg
        self.assertEqual(bad["rewritable"], {"cz": True, "swap": True, "ccx": False})
        self.assertEqual(bad["unused_basis"], ["cx"])  # el circuito no escribe ningun cx
        # t fuera de la base no es reescribible: no aparece en rewritable
        t = api.circuit_basis_check(_req(("t", [0])), ["h", "cx"])
        self.assertEqual(t["outside_counts"], {"t": 1})
        self.assertEqual(t["rewritable"], {})

    def test_vacio_rechazos_y_anuncio(self):
        empty = api.circuit_basis_check(_req(), ["h"])
        self.assertTrue(empty["supported"])
        self.assertEqual(empty["gates"], 0)
        for basis in ([], ["h", "h"], ["rz"], "h", [1], None):
            with self.assertRaises(ValueError):
                api.circuit_basis_check(_req(("h", [0])), basis)
        for bad in ({}, {**_req(("h", [0])), "qubits": 9}):
            with self.assertRaises(ValueError):
                api.circuit_basis_check(bad, ["h"])
        self.assertIn("circuit_basis_check", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
