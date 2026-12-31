"""circuit_readout_correct con level: error estandar e intervalo por estado corregido."""
import asyncio
import json
import unittest
from math import sqrt

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

Z95 = 1.959963984540054


def kron(a, b):
    return [[x * y for x in ra for y in rb] for ra in a for rb in b]


def oracle(counts, p, width):
    """Oraculo independiente: A = kron de inversas, Var = A (diag(p)-pp^T) A^T / N."""
    scale = 1 / (1 - 2 * p)
    inv = [[scale * (1 - p), -scale * p], [-scale * p, scale * (1 - p)]]
    a = [[1.0]]
    for _ in range(width):
        a = kron(a, inv)
    n = sum(counts.values())
    size = 1 << width
    pv = [counts.get(format(i, f"0{width}b"), 0) / n for i in range(size)]
    out = {}
    for i in range(size):
        mean = sum(a[i][s] * pv[s] for s in range(size))
        var = sum(a[i][s] * a[i][t] * ((pv[s] if s == t else 0) - pv[s] * pv[t])
                  for s in range(size) for t in range(size)) / n
        out[format(i, f"0{width}b")] = (mean, sqrt(max(var, 0)))
    return out


class ReadoutCorrectLevelTests(unittest.TestCase):
    def test_un_qubit_formula_cerrada(self):
        r = api.circuit_readout_correct({"0": 700, "1": 300}, 0.1, level="0.95")
        rows = r["uncertainty"]["states"]
        se1 = sqrt(0.3 * 0.7 / 1000) / 0.8
        self.assertAlmostEqual(rows["1"]["standard_error"], se1, places=12)
        self.assertAlmostEqual(rows["1"]["low"], 0.25 - Z95 * se1, places=12)
        self.assertAlmostEqual(rows["0"]["standard_error"], se1, places=12)

    def test_dos_qubits_contra_oraculo_matricial(self):
        counts = {"00": 500, "01": 120, "10": 90, "11": 290}
        r = api.circuit_readout_correct(counts, 0.08, level="0.99")
        want = oracle(counts, 0.08, 2)
        for state, (mean, se) in want.items():
            row = r["uncertainty"]["states"][state]
            self.assertAlmostEqual(r["corrected"][state], mean, places=10)
            self.assertAlmostEqual(row["standard_error"], se, places=10)

    def test_sin_level_la_salida_no_cambia(self):
        base = api.circuit_readout_correct({"0": 70, "1": 30}, 0.1)
        self.assertNotIn("uncertainty", base)
        con = api.circuit_readout_correct({"0": 70, "1": 30}, 0.1, level="0.90")
        con.pop("uncertainty")
        self.assertEqual(base, con)

    def test_level_invalido_rechazado(self):
        for bad in ("0.5", 0.95, "", 1):
            with self.assertRaises(ValueError):
                api.circuit_readout_correct({"0": 70, "1": 30}, 0.1, level=bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ReadoutCorrectLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_incertidumbre_correccion(self):
        args = {"counts": {"0": 700, "1": 300}, "readout_error": 0.1, "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_readout_correct", args))
        self.assertFalse(err, text)
        row = json.loads(text)["uncertainty"]["states"]["1"]
        se = sqrt(0.3 * 0.7 / 1000) / 0.8
        self.assertAlmostEqual(row["standard_error"], se, places=9)
        self.assertLess(row["low"], 0.25)
        self.assertGreater(row["high"], 0.25)
        _, err, _ = asyncio.run(_call("circuit_readout_correct", {**args, "level": "0.5"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
