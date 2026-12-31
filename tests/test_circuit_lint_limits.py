"""circuit_lint con limits: tamano del original y del saneado frente a tus limites, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# x(0) x(0) se cancelan; el saneado es h(0), cx(1,0) en 2 qubits.
GATES = (("x", [0]), ("x", [0]), ("h", [2]), ("cx", [3, 2]))


class LintLimitsUnit(unittest.TestCase):
    def test_sin_limits_no_hay_hallazgo_ni_campo(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), fix=True)
        self.assertNotIn("over_limits", {f["code"] for f in out["findings"]})
        self.assertNotIn("fixed_remaining", out)

    def test_original_excede_y_saneado_cabe(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), fix=True,
                               limits={"gates": 3, "qubits": 3})
        over = next(f for f in out["findings"] if f["code"] == "over_limits")
        self.assertEqual(over["violations"], ["gates", "qubits"])
        rest = out["fixed_remaining"]["limits"]
        self.assertTrue(rest["fits"])
        self.assertEqual([c["value"] for c in rest["checks"]], [2, 2])

    def test_saneado_tambien_excede(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), fix=True, limits={"gates": 1})
        rest = out["fixed_remaining"]["limits"]
        self.assertFalse(rest["fits"])
        self.assertEqual(rest["checks"][0]["excess"], 1)

    def test_dentro_de_limites_no_hay_hallazgo(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), limits={"gates": 4, "depth": 2})
        self.assertNotIn("over_limits", {f["code"] for f in out["findings"]})

    def test_sin_fix_no_hay_remanente(self):
        out = api.circuit_lint(_req(*GATES, qubits=4), limits={"gates": 1})
        self.assertNotIn("fixed_remaining", out)

    def test_limits_invalidos_rechazados(self):
        for bad in ({}, {"ancho": 3}, {"gates": True}, {"gates": -1}, {"qubits": 0},
                    {"gates": 1.0}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.circuit_lint(_req(*GATES, qubits=4), limits=bad)


TGATES = (("t", [0]), ("tdg", [0]), ("t", [1]), ("h", [1]))  # t y tdg se cancelan: 3 T -> 1 T


class LintTCountUnit(unittest.TestCase):
    def test_t_count_original_excede_y_saneado_cabe(self):
        out = api.circuit_lint(_req(*TGATES, qubits=2), fix=True, limits={"t_count": 2})
        over = next(f for f in out["findings"] if f["code"] == "over_limits")
        self.assertEqual(over["violations"], ["t_count"])
        self.assertEqual(over["checks"][0]["value"], 3)
        rest = out["fixed_remaining"]["limits"]
        self.assertTrue(rest["fits"])
        self.assertEqual(rest["checks"][0]["value"], 1)

    def test_t_count_dentro_no_hay_hallazgo_e_invalidos(self):
        out = api.circuit_lint(_req(*TGATES, qubits=2), limits={"t_count": 3})
        self.assertNotIn("over_limits", {f["code"] for f in out["findings"]})
        for bad in ({"t_count": True}, {"t_count": -1}, {"t_count": 1.5}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.circuit_lint(_req(*TGATES, qubits=2), limits=bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LintLimitsMcp(unittest.TestCase):
    def test_mcp_presupuesto_t_uso_lint_t_count(self):
        req = _req(*TGATES, qubits=2)
        _, err, text = asyncio.run(_call("circuit_lint", {
            "request": req, "fix": True, "limits": {"t_count": 2}}))
        self.assertFalse(err, text)
        out = json.loads(text)
        over = next(f for f in out["findings"] if f["code"] == "over_limits")
        self.assertEqual(over["violations"], ["t_count"])
        self.assertEqual(out["fixed_remaining"]["limits"]["checks"][0]["value"], 1)
        self.assertTrue(out["fixed_remaining"]["limits"]["fits"])
        _, err2, _ = asyncio.run(_call("circuit_lint", {
            "request": req, "limits": {"t_count": True}}))
        self.assertTrue(err2)


    def test_mcp_limites_tras_fix_uso_lint_limites(self):
        req = _req(*GATES, qubits=4)
        _, err, text = asyncio.run(_call("circuit_lint", {
            "request": req, "fix": True, "limits": {"gates": 3, "qubits": 3}}))
        self.assertFalse(err, text)
        out = json.loads(text)
        over = next(f for f in out["findings"] if f["code"] == "over_limits")
        self.assertEqual(over["violations"], ["gates", "qubits"])
        fixed_check = out["fixed_remaining"]["limits"]
        self.assertTrue(fixed_check["fits"])
        # el saneado, comprobado aparte con circuit_check_limits, da lo mismo
        _, err2, text2 = asyncio.run(_call("circuit_check_limits", {
            "request": out["fixed"], "max_gates": 3, "max_qubits": 3}))
        self.assertFalse(err2, text2)
        self.assertEqual(json.loads(text2)["checks"], fixed_check["checks"])
        for bad in ({"gates": True}, {"ancho": 1}):
            _, err3, _ = asyncio.run(_call("circuit_lint", {"request": req, "limits": bad}))
            self.assertTrue(err3, bad)


if __name__ == "__main__":
    unittest.main()
