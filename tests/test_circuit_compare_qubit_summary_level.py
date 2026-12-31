"""circuit_compare_qubit_summary con level: intervalo de Newcombe por qubit y veredicto."""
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


class CompareQubitSummaryLevelTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        a, b = {"0": 90, "1": 10}, {"0": 85, "1": 15}
        out = api.circuit_compare_qubit_summary(a, b, "0.95")
        row = out["qubits"][0]
        l1, u1 = wilson(10, 100, Z95)
        l2, u2 = wilson(15, 100, Z95)
        self.assertAlmostEqual(row["delta_p_one"], 0.05)
        self.assertAlmostEqual(row["delta_interval"]["low"], 0.05 - sqrt((.15 - l2) ** 2 + (u1 - .1) ** 2))
        self.assertAlmostEqual(row["delta_interval"]["high"], 0.05 + sqrt((u2 - .15) ** 2 + (.1 - l1) ** 2))
        self.assertEqual(row["verdict"], "inconclusive")
        # mismas proporciones con 10x disparos: el intervalo se estrecha y ya difiere
        big = api.circuit_compare_qubit_summary({"0": 900, "1": 100}, {"0": 850, "1": 150}, "0.95")
        self.assertEqual(big["qubits"][0]["verdict"], "differs")
        # extremos 0 y 1 con pocos disparos: Newcombe no da certeza falsa de ancho cero
        ext = api.circuit_compare_qubit_summary({"0": 3}, {"1": 3}, "0.95")["qubits"][0]
        l2, _ = wilson(3, 3, Z95)
        _, u1 = wilson(0, 3, Z95)
        self.assertAlmostEqual(ext["delta_interval"]["high"], 1.0)
        self.assertAlmostEqual(ext["delta_interval"]["low"], 1 - sqrt((1 - l2) ** 2 + u1 ** 2))
        self.assertLess(ext["delta_interval"]["low"], 0.5)
        # dos qubits: cada fila con su propio veredicto
        two = api.circuit_compare_qubit_summary({"00": 100}, {"01": 100}, "0.95")["qubits"]
        self.assertEqual([r["verdict"] for r in two], ["differs", "inconclusive"])
        plain = api.circuit_compare_qubit_summary(a, b)
        self.assertNotIn("verdict", plain["qubits"][0])
        self.assertEqual([{k: v for k, v in r.items() if k not in ("delta_interval", "verdict")}
                          for r in out["qubits"]], plain["qubits"])
        for bad in ("0.5", 0.95, "", 1):
            with self.subTest(level=bad), self.assertRaises(ValueError):
                api.circuit_compare_qubit_summary(a, b, bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareQubitSummaryLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_veredicto_qubits(self):
        args = {"first": {"0": 900, "1": 100}, "second": {"0": 800, "1": 200}, "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_compare_qubit_summary", args))
        self.assertFalse(err, text)
        row = json.loads(text)["qubits"][0]
        self.assertEqual(row["verdict"], "differs")
        self.assertGreater(row["delta_interval"]["low"], 0)
        _, err, _ = asyncio.run(_call("circuit_compare_qubit_summary", {**args, "level": "0.5"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
