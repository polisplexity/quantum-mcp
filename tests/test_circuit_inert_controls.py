"""circuit_inert_controls: puertas controladas con control aun en |0>, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class InertControlsMcpTests(unittest.TestCase):
    def test_via_mcp_uso_controles_inertes(self):
        # h0; cx(1,0) con q1 aun en |0>: inerte; cx(0,1) tiene control vivo: se conserva.
        gates = (("h", [0]), ("cx", [1, 0]), ("cx", [0, 1]))
        tools, err, text = asyncio.run(
            _call("circuit_inert_controls", {"request": _req(*gates)}))
        self.assertIn("circuit_inert_controls", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["inert"], [{"index": 1, "gate": "cx", "wire": 1}])
        self.assertTrue(out["verified"])
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "cx"])

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(
            _call("circuit_inert_controls", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)


class InertControlsUnitTests(unittest.TestCase):
    def test_control_vivo_se_conserva(self):
        out = api.circuit_inert_controls(_req(("x", [1]), ("cx", [1, 0])))
        self.assertEqual(out["inert"], [])
        probs = api.circuit_exact_probabilities(out["request"])["probabilities"]
        self.assertAlmostEqual(probs["11"], 1.0)

    def test_ccx_y_cz(self):
        out = api.circuit_inert_controls(
            _req(("x", [0]), ("ccx", [0, 1, 2]), ("h", [2]), ("cz", [1, 2]), qubits=3))
        self.assertEqual([r["gate"] for r in out["inert"]], ["ccx", "cz"])
        self.assertEqual([r["wire"] for r in out["inert"]], [1, 1])
        self.assertTrue(out["verified"])
        # con ambos controles vivos el ccx se conserva
        out = api.circuit_inert_controls(
            _req(("x", [0]), ("x", [1]), ("ccx", [0, 1, 2]), qubits=3))
        self.assertEqual(out["inert"], [])

    def test_swap_traslada_el_cero(self):
        # x0, swap(0,1): ahora q0 esta en |0> y q1 en |1>.
        base = (("x", [0]), ("swap", [0, 1]))
        out = api.circuit_inert_controls(_req(*base, ("cx", [0, 1])))
        self.assertEqual([r["wire"] for r in out["inert"]], [0])
        out = api.circuit_inert_controls(_req(*base, ("cx", [1, 0])))
        self.assertEqual(out["inert"], [])
        self.assertTrue(out["verified"])

    def test_objetivo_saca_del_cero_y_entrada_intacta(self):
        a = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 0]))
        before = json.dumps(a)
        out = api.circuit_inert_controls(a)
        self.assertEqual(out["inert"], [])
        self.assertEqual(json.dumps(a), before)
        self.assertEqual(api.circuit_inert_controls(_req())["inert"], [])

    def test_anunciada_en_capacidades(self):
        self.assertIn("circuit_inert_controls", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
