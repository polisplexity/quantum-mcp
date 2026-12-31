"""circuit_sparsity: dispersion del unitario (cuantos resultados alcanza cada entrada)."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class SparsityTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_dispersion_unitario(self):
        # por MCP stdio: CX es monomial; H(0) ramifica 2 en las 2 entradas con q0 y todas
        cx = _ok("circuit_sparsity", {"request": _req(("cx", [0, 1]), qubits=2)})
        self.assertTrue(cx["monomial"])
        self.assertEqual(cx["max_branching"], 1)
        self.assertEqual(cx["nonzero_entries"], 4)
        h = _ok("circuit_sparsity", {"request": _req(("h", [0]), qubits=2)})
        self.assertFalse(h["monomial"])
        self.assertEqual(h["max_branching"], 2)
        self.assertEqual(h["branching_inputs"], ["00", "01", "10", "11"])
        self.assertEqual(h["density"], 0.5)
        # mas de 4 qubits declarados se rechaza
        _, err, _ = asyncio.run(_call("circuit_sparsity", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_dispersion_regresion(self):
        f = lambda n, *g: api.circuit_sparsity(_req(*g, qubits=n))
        # identidad: diagonal, monomial
        ident = f(2)
        self.assertTrue(ident["monomial"])
        self.assertEqual(ident["nonzero_entries"], 4)
        # H,H vuelve a la identidad: la cancelacion se ve en la unitaria, no en las puertas
        self.assertTrue(f(1, ("h", [0]), ("h", [0]))["monomial"])
        # T,S,Z son fases: siguen monomiales
        self.assertTrue(f(1, ("t", [0]), ("s", [0]), ("z", [0]))["monomial"])
        # H en el qubit 1 (derecha): solo ramifican nada mas las 4 entradas, 2 salidas cada una
        h1 = f(2, ("h", [1]))
        self.assertEqual(h1["nonzero_entries"], 8)
        # H en las dos: todo denso
        hh = f(2, ("h", [0]), ("h", [1]))
        self.assertEqual(hh["density"], 1.0)
        self.assertEqual(hh["max_branching"], 4)
        with self.assertRaises(ValueError):
            api.circuit_sparsity(_req(qubits=5))
        self.assertIn("circuit_sparsity", api.circuit_capabilities()["operations"])

    def test_orden_de_bits_ramificacion(self):
        # H controlada (control = qubit c, objetivo = t) con la descomposicion estandar:
        # solo ramifican las entradas con el control a 1; el qubit 0 es el bit DERECHO.
        def ch(c, t):
            return [("s", [t]), ("h", [t]), ("t", [t]), ("cx", [c, t]),
                    ("tdg", [t]), ("h", [t]), ("sdg", [t])]
        r0 = api.circuit_sparsity(_req(*ch(0, 1), qubits=2))
        self.assertEqual(r0["branching_inputs"], ["01", "11"])
        r1 = api.circuit_sparsity(_req(*ch(1, 0), qubits=2))
        self.assertEqual(r1["branching_inputs"], ["10", "11"])
        for r in (r0, r1):
            self.assertIn("rightmost", r["note"])
            self.assertNotIn("leftmost", r["note"])
        self.assertIn("rightmost", api.circuit_flatness(_req(qubits=2))["note"])


if __name__ == "__main__":
    unittest.main()
