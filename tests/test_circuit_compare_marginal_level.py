"""circuit_compare_marginal con level: intervalo de Newcombe por estado y veredicto."""
import asyncio
import json
import unittest
from math import sqrt

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

Z95 = 1.959963984540054


def wilson(k, n, z):
    """Oraculo independiente: formula cerrada del intervalo de Wilson."""
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def newcombe(k1, n1, k2, n2, z):
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1, z)
    l2, u2 = wilson(k2, n2, z)
    return ((p2 - p1) - sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2),
            (p2 - p1) + sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2))


class CompareMarginalLevelTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        # marginal del qubit 1 (bit izquierdo): "1" pasa de 10/100 a 15/100
        a, b = {"00": 60, "01": 30, "10": 6, "11": 4}, {"00": 50, "01": 35, "10": 9, "11": 6}
        out = api.circuit_compare_marginal(a, b, [1], "0.95")
        rows = {r["state"]: r for r in out["changes"]}
        lo, hi = newcombe(10, 100, 15, 100, Z95)
        self.assertAlmostEqual(rows["1"]["delta_interval"]["low"], lo)
        self.assertAlmostEqual(rows["1"]["delta_interval"]["high"], hi)
        self.assertEqual(rows["1"]["verdict"], "inconclusive")
        # el estado "0" es el complemento: mismo ancho, intervalo simetrico
        self.assertAlmostEqual(rows["0"]["delta_interval"]["low"], -hi)
        # mismas proporciones con 10x disparos: ya difiere
        big = api.circuit_compare_marginal({"00": 600, "01": 300, "10": 60, "11": 40},
                                           {"00": 500, "01": 350, "10": 90, "11": 60}, [1], "0.95")
        self.assertEqual({r["state"]: r["verdict"] for r in big["changes"]},
                         {"0": "differs", "1": "differs"})
        # estado ausente en una muestra: 0/3 frente a 3/3 sin certeza falsa
        ext = api.circuit_compare_marginal({"0": 3}, {"1": 3}, [0], "0.95")["changes"]
        self.assertTrue(all("delta_interval" in r for r in ext))
        self.assertLess(ext[1]["delta_interval"]["low"], 0.5)
        # regresion: sin level la salida no cambia
        plain = api.circuit_compare_marginal(a, b, [1])
        self.assertNotIn("verdict", plain["changes"][0])
        self.assertEqual([{k: v for k, v in r.items() if k not in ("delta_interval", "verdict")}
                          for r in out["changes"]], plain["changes"])
        for bad in ("0.5", 0.95, "", 1):
            with self.subTest(level=bad), self.assertRaises(ValueError):
                api.circuit_compare_marginal(a, b, [1], bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareMarginalLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_veredicto_marginal(self):
        args = {"first": {"00": 600, "01": 300, "10": 60, "11": 40},
                "second": {"00": 500, "01": 350, "10": 90, "11": 60},
                "qubits": [1], "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_compare_marginal", args))
        self.assertFalse(err, text)
        rows = {r["state"]: r for r in json.loads(text)["changes"]}
        self.assertEqual(rows["1"]["verdict"], "differs")
        self.assertGreater(rows["1"]["delta_interval"]["low"], 0)
        _, err, _ = asyncio.run(_call("circuit_compare_marginal", {**args, "level": "0.5"}))
        self.assertTrue(err)


class CompareConditionalLevelTests(unittest.TestCase):
    def test_oraculo_con_remaining_distintos(self):
        # condicion: qubit 1 == 1 -> restantes 60 y 30
        a = {"00": 30, "01": 10, "10": 40, "11": 20}
        b = {"00": 90, "01": 30, "10": 10, "11": 20}
        out = api.circuit_compare_conditional(a, b, 1, 1, [0], "0.95")
        self.assertEqual((out["first_remaining"], out["second_remaining"]), (60, 30))
        rows = {r["state"]: r for r in out["changes"]}
        # q1==1 -> "10" y "11": P(q0=1) = 20/60 en a, 20/30 en b
        k1, n1 = 20, out["first_remaining"]
        k2, n2 = round(rows["1"]["second"] * out["second_remaining"]), out["second_remaining"]
        lo, hi = newcombe(k1, n1, k2, n2, Z95)
        self.assertAlmostEqual(rows["1"]["delta_interval"]["low"], lo)
        self.assertAlmostEqual(rows["1"]["delta_interval"]["high"], hi)
        self.assertEqual(rows["1"]["verdict"], "differs" if lo > 0 or hi < 0 else "inconclusive")

    def test_negativos_y_regresion(self):
        a = {"00": 30, "01": 10, "10": 40, "11": 20}
        b = {"00": 90, "01": 30, "10": 10, "11": 20}
        plain = api.circuit_compare_conditional(a, b, 1, 1, [0])
        out = api.circuit_compare_conditional(a, b, 1, 1, [0], "0.95")
        self.assertNotIn("verdict", plain["changes"][0])
        self.assertEqual([{k: v for k, v in r.items() if k not in ("delta_interval", "verdict")}
                          for r in out["changes"]], plain["changes"])
        for bad in ("0.5", 0.95, "", 1):
            with self.subTest(level=bad), self.assertRaises(ValueError):
                api.circuit_compare_conditional(a, b, 1, 1, [0], bad)
        with self.assertRaises(ValueError):  # evento vacio sigue rechazado con level
            api.circuit_compare_conditional({"00": 5}, b, 1, 1, [0], "0.95")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareConditionalLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_veredicto_condicional(self):
        args = {"first": {"00": 600, "01": 400, "10": 500, "11": 500},
                "second": {"00": 600, "01": 400, "10": 300, "11": 700},
                "given_qubit": 1, "given_value": 1, "qubits": [0], "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_compare_conditional", args))
        self.assertFalse(err, text)
        rows = {r["state"]: r for r in json.loads(text)["changes"]}
        self.assertEqual(rows["1"]["verdict"], "differs")
        self.assertGreater(rows["1"]["delta_interval"]["low"], 0)
        small = {**args, "first": {"10": 5, "11": 5}, "second": {"10": 3, "11": 7}}
        _, err, text = asyncio.run(_call("circuit_compare_conditional", small))
        self.assertFalse(err, text)
        self.assertEqual({r["verdict"] for r in json.loads(text)["changes"]}, {"inconclusive"})
        _, err, _ = asyncio.run(_call("circuit_compare_conditional", {**args, "level": "0.5"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
