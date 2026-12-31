"""verify=true con mas de 6 qubits: las herramientas de reescritura entregan el circuito
reescrito con verified.equivalent null y verified.skipped, en vez de abortar (local)."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class VerifyGrandeTests(unittest.TestCase):
    def _assert_skipped(self, out):
        self.assertIsNone(out["verified"]["equivalent"])
        self.assertIn("at most 6", out["verified"]["skipped"])

    def test_reescrituras_uso_verify_circuito_grande(self):
        todas = [("h", [q]) for q in range(3, 8)]  # 8 qubits activos: no cabe la comparacion
        big = _req(("h", [0]), ("cz", [0, 2]), ("swap", [1, 2]), ("h", [7]), ("h", [7]),
                   *todas, qubits=8)
        casos = {
            "simplify": lambda: api.circuit_simplify(big, verify=True),
            "decompose": lambda: api.circuit_decompose(big, verify=True),
            "rebase_cz": lambda: api.circuit_rebase_cz(
                _req(("h", [0]), ("cx", [0, 2]), *todas, qubits=8), verify=True),
            "rebase": lambda: api.circuit_rebase(big, ["h", "cx", "t", "tdg", "s", "sdg",
                                                       "x", "z", "swap", "cz"], verify=True),
            "orient_cx": lambda: api.circuit_orient_cx(
                _req(("h", [0]), ("cx", [1, 0]), *todas, qubits=8), [[0, 1]], verify=True),
            "route": lambda: api.circuit_route(
                _req(("h", [0]), ("cx", [0, 2]), *todas, qubits=8),
                coupling_map=[[0, 1], [1, 2]], verify=True),
        }
        for nombre, llamada in casos.items():
            with self.subTest(nombre):
                out = llamada()
                self.assertTrue(out["request"]["gates"])  # el circuito reescrito se entrega
                self._assert_skipped(out)

    def test_sin_verify_y_regresion_pequena(self):
        big = _req(("h", [7]), ("h", [7]), qubits=8)
        self.assertNotIn("verified", api.circuit_simplify(big))
        small = api.circuit_simplify(_req(("h", [0]), ("h", [0]), qubits=2), verify=True)
        self.assertIs(small["verified"]["equivalent"], True)
        self.assertNotIn("skipped", small["verified"])

    def test_inverso_uso_verify_inverse_grande(self):
        big = _req(("h", [0]), ("s", [1]), ("cx", [0, 7]),
                   *[("h", [q]) for q in range(2, 7)], qubits=8)
        out = api.circuit_inverse(big, verify=True)
        self.assertEqual(out["request"]["gates"][-1], {"gate": "h", "qubits": [0]})
        self.assertEqual([g["gate"] for g in out["request"]["gates"]],
                         ["h"] * 5 + ["cx", "sdg", "h"])
        self.assertIsNone(out["verified"]["identity"])
        self.assertIn("at most 6", out["verified"]["skipped"])
        # regresion: con 2 qubits sigue verificando exacto; sin verify no hay bloque
        small = api.circuit_inverse(_req(("h", [0]), ("t", [1]), qubits=2), verify=True)
        self.assertIs(small["verified"]["identity"], True)
        self.assertNotIn("verified", api.circuit_inverse(big))
        with self.assertRaises(ValueError):
            api.circuit_inverse(big, verify="si")

    def test_verify_qubits_inactivos_uso_verify_qubits_activos(self):
        # 8 qubits declarados pero solo 3 tocados: antes se omitia la verificacion
        req = _req(("h", [0]), ("x", [7]), ("x", [7]), ("cx", [0, 5]), qubits=8)
        out = api.circuit_simplify(req, verify=True)
        self.assertIs(out["verified"]["equivalent"], True)
        self.assertEqual(out["gate_count"], 2)
        inv = api.circuit_inverse(req, verify=True)
        self.assertIs(inv["verified"]["identity"], True)
        comp = api.circuit_compile_for_device(_req(("h", [0]), ("cx", [0, 3]), qubits=8),
                                              [[0, 1], [1, 2], [2, 3]], verify=True)
        self.assertIs(comp["verified"]["equivalent"], True)
        # el veredicto es real: una reescritura falsa se detecta sobre los qubits activos
        from quantum_mcp.circuit_api import _compare_on_active
        igual = _req(("h", [0]), ("cx", [0, 5]), qubits=8)
        self.assertIs(_compare_on_active(req, igual)["equivalent"], True)
        distinto = _req(("h", [0]), ("cx", [5, 0]), qubits=8)
        self.assertIs(_compare_on_active(req, distinto)["equivalent"], False)
        # negativo: siete qubits activos siguen sin verificarse
        siete = _req(*[("h", [q]) for q in range(7)], qubits=8)
        self.assertIsNone(api.circuit_inverse(siete, verify=True)["verified"]["identity"])

    def test_equivalent_8_qubits_uso_equivalent_qubits_activos(self):
        a = _req(("h", [0]), ("cx", [0, 5]), ("x", [7]), ("x", [7]), qubits=8)
        b = _req(("h", [0]), ("cx", [0, 5]), qubits=8)
        out = api.circuit_equivalent(a, b)
        self.assertIs(out["equivalent"], True)
        self.assertEqual(out["qubits"], 8)
        self.assertEqual(out["gate_counts"], {"first": 4, "second": 2})
        # negativo: un cx invertido no es equivalente
        c = _req(("h", [0]), ("cx", [5, 0]), qubits=8)
        self.assertIs(api.circuit_equivalent(b, c)["equivalent"], False)
        # negativo: siete qubits tocados siguen rechazados; anchos distintos tambien
        siete = _req(*[("h", [q]) for q in range(7)], qubits=8)
        with self.assertRaises(ValueError):
            api.circuit_equivalent(siete, siete)
        with self.assertRaises(ValueError):
            api.circuit_equivalent(b, _req(("h", [0]), qubits=7))
        # regresion: 3 qubits como siempre
        p = _req(("h", [0]), ("h", [0]), qubits=3)
        self.assertIs(api.circuit_equivalent(p, _req(qubits=3))["equivalent"], True)

    def test_descripciones_dicen_qubits_tocados(self):
        # la descripcion que ve el cliente MCP debe reflejar el limite real: 6 TOCADOS
        for fn in (api.circuit_rebase_cz, api.circuit_route,
                   api.circuit_inverse, api.circuit_decompose, api.circuit_orient_cx,
                   api.circuit_compile_for_device):
            doc = " ".join((fn.__doc__ or "").split())
            self.assertIn("6 qubits touched by gates", doc, fn.__name__)
            self.assertNotIn("at most 6 qubits)", doc, fn.__name__)

    def test_verify_no_booleano_sigue_rechazado(self):
        big = _req(("h", [7]), qubits=8)
        with self.assertRaises(ValueError):
            api.circuit_simplify(big, verify="si")


if __name__ == "__main__":
    unittest.main()
