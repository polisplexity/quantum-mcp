"""circuit_best_cut: mejor particion de qubits en dos grupos (menos puertas cruzadas)."""

import asyncio
import itertools
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


CHAIN = _req(("cx", [0, 1]), ("cx", [1, 2]), ("h", [3]))


class BestCutApiTests(unittest.TestCase):
    def test_a_mano_con_grupos_de_dos(self):
        # {0,1}|{2,3} cruza cx(1,2); {0,3}|{1,2} cruza cx(0,1); {0,2}|{1,3} cruza las dos.
        out = api.circuit_best_cut(CHAIN, 2)
        self.assertEqual((out["side"], out["other"], out["count"]), ([0, 1], [2, 3], 1))
        self.assertEqual(out["crossing"][0]["qubits"], [1, 2])
        self.assertEqual((out["candidates"], out["zero_cut"]), (3, False))

    def test_con_minimo_uno_aisla_el_qubit_suelto(self):
        out = api.circuit_best_cut(CHAIN)
        self.assertEqual((out["side"], out["other"], out["count"]), ([0, 1, 2], [3], 0))
        self.assertTrue(out["zero_cut"])
        self.assertEqual((out["ebit_bound"], out["candidates"]), (0, 7))

    def test_coincide_con_fuerza_bruta_independiente(self):
        req = _req(("cx", [0, 1]), ("cx", [2, 3]), ("cx", [1, 2]), ("cx", [3, 4]),
                   ("swap", [0, 4]), qubits=5)
        gates = [g["qubits"] for g in req["gates"]]
        best = min(sum(1 for w in gates if any(q in a for q in w) and any(q not in a for q in w))
                   for k in (1, 2) for a in map(set, itertools.combinations(range(5), k)))
        out = api.circuit_best_cut(req)
        self.assertEqual(out["count"], best)
        self.assertEqual(out["count"],
                         api.circuit_cut_gates(req, out["side"])["count"])

    def test_rechazos(self):
        for bad in (0, 3, True, "1", 1.0):
            with self.assertRaises(ValueError, msg=str(bad)):
                api.circuit_best_cut(CHAIN, bad)
        with self.assertRaises(ValueError):
            api.circuit_best_cut(_req(("h", [0]), qubits=1))
        with self.assertRaises(ValueError):
            api.circuit_best_cut(_req(("h", [0]), qubits=13))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class BestCutMcpTests(unittest.TestCase):
    def test_uso_mejor_corte(self):
        tools, err, text = asyncio.run(_call("circuit_best_cut",
                                             {"request": CHAIN, "min_group": 2}))
        self.assertFalse(err, text)
        self.assertIn("circuit_best_cut", tools)
        out = json.loads(text)
        self.assertEqual((out["side"], out["count"]), ([0, 1], 1))
        _, err, _ = asyncio.run(_call("circuit_best_cut", {"request": CHAIN, "min_group": 3}))
        self.assertTrue(err)
