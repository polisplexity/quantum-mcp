"""circuit_fold_known_controls: controles con bit clasico conocido, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(out):
    return [(g["gate"], g["qubits"]) for g in out["request"]["gates"]]


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FoldKnownControlsMcpTests(unittest.TestCase):
    def test_via_mcp_uso_plegar_controles(self):
        # x0; cx(0,1): el control vale 1, el cx es un x sobre q1.
        tools, err, text = asyncio.run(_call(
            "circuit_fold_known_controls",
            {"request": _req(("x", [0]), ("cx", [0, 1]))}))
        self.assertIn("circuit_fold_known_controls", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["folded"], [
            {"index": 1, "gate": "cx", "becomes": "x", "wires": [0, 1]}])
        self.assertTrue(out["verified"])
        self.assertEqual(_names(out), [("x", [0]), ("x", [1])])

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(
            _call("circuit_fold_known_controls", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)


class FoldKnownControlsUnitTests(unittest.TestCase):
    def test_control_desconocido_se_conserva(self):
        out = api.circuit_fold_known_controls(_req(("h", [0]), ("cx", [0, 1])))
        self.assertEqual(out["folded"], [])
        self.assertEqual(_names(out), [("h", [0]), ("cx", [0, 1])])

    def test_control_en_cero_elimina(self):
        out = api.circuit_fold_known_controls(_req(("cx", [0, 1]), ("x", [1])))
        self.assertEqual(out["folded"][0]["becomes"], None)
        self.assertEqual(_names(out), [("x", [1])])

    def test_ccx_con_un_control_en_uno(self):
        out = api.circuit_fold_known_controls(
            _req(("x", [0]), ("h", [1]), ("ccx", [0, 1, 2]), qubits=3))
        self.assertEqual(out["folded"][0]["becomes"], "cx")
        self.assertEqual(_names(out)[-1], ("cx", [1, 2]))
        self.assertTrue(out["verified"])

    def test_ccx_con_dos_controles_en_uno(self):
        out = api.circuit_fold_known_controls(
            _req(("x", [0]), ("x", [1]), ("ccx", [0, 1, 2]), qubits=3))
        self.assertEqual(_names(out)[-1], ("x", [2]))
        probs = api.circuit_exact_probabilities(out["request"])["probabilities"]
        self.assertAlmostEqual(probs["111"], 1.0)

    def test_cz_con_un_cable_en_uno(self):
        out = api.circuit_fold_known_controls(_req(("x", [0]), ("h", [1]), ("cz", [0, 1])))
        self.assertEqual(_names(out)[-1], ("z", [1]))
        self.assertTrue(out["verified"])

    def test_el_bit_conocido_se_propaga(self):
        # x0; cx(0,1) -> q1=1; cx(1,2) tambien se pliega; x0 baja q0 a 0: el cx(0,1) final sobra.
        out = api.circuit_fold_known_controls(_req(
            ("x", [0]), ("cx", [0, 1]), ("cx", [1, 2]), ("x", [0]),
            ("cx", [0, 1]), qubits=3))
        self.assertEqual([r["becomes"] for r in out["folded"]], ["x", "x", None])
        self.assertTrue(out["verified"])
        # un swap con un cable desconocido deja ambos cables sin plegar
        out = api.circuit_fold_known_controls(_req(
            ("h", [0]), ("swap", [0, 1]), ("cx", [1, 0])))
        self.assertEqual(out["folded"], [])
        out = api.circuit_fold_known_controls(_req(
            ("x", [0]), ("swap", [0, 1]), ("cx", [0, 1]), ("cx", [1, 0])))
        self.assertEqual([r["becomes"] for r in out["folded"]], [None, "x"])

    def test_objetivo_con_control_vivo_pierde_su_valor(self):
        out = api.circuit_fold_known_controls(_req(
            ("h", [0]), ("cx", [0, 1]), ("cx", [1, 0])))
        self.assertEqual(out["folded"], [])

    def test_entrada_intacta_y_capacidades(self):
        a = _req(("x", [0]), ("cx", [0, 1]))
        before = json.dumps(a)
        api.circuit_fold_known_controls(a)
        self.assertEqual(json.dumps(a), before)
        self.assertIn("circuit_fold_known_controls",
                      api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
