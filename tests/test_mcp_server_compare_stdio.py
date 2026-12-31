"""`compare` del servidor principal por cliente MCP stdio real (muestreo Aer ideal local, sin hardware ni proveedores).

Clasificación: cobertura adicional por la vía de uso real (la prueba de las otras seis herramientas está en
test_mcp_server_stdio.py). Oráculo a mano, ejemplo «greedy-trap» (AB=5, AC=5, BC=6, óptimo BC=6, voraz AB=5):
- pares uniformes: 3 estados, todos válidos, tasa óptima 1/3, puntuación media 16/3, brecha media 2/3.
- cadenas de 3 bits: 8 estados, válidas las de peso 2 (3/8), óptima 1/8, mismas medias (5.333 y 0.667).
- cada muestra: la suma de cuentas es shots; las cadenas válidas son las de peso 2 y su suma es `valid`;
  q0 es el bit de la derecha ('011' = A y B); probabilidades ideales suman 1.
Misma entrada, misma salida salvo los tiempos medidos.
"""

import asyncio
import json
import unittest

from test_mcp_server_stdio import HAVE, session_call, example


def run_compare(request):
    failed, text = asyncio.run(session_call([("compare", {"request": request})]))[1][0]
    return failed, text


def strip_timing(value):
    if isinstance(value, dict):
        return {k: strip_timing(v) for k, v in value.items() if not k.endswith("_s")}
    if isinstance(value, list):
        return [strip_timing(v) for v in value]
    return value


@unittest.skipUnless(HAVE, "falta el paquete mcp (dependencia ausente)")
class McpCompareStdioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = example()
        failed, text = run_compare(cls.request)
        assert not failed, text
        cls.text = text
        cls.got = json.loads(text)

    def test_classical_part_matches_hand_oracle(self):
        got = self.got
        self.assertEqual((got["optimum"], got["exact"]), (6, [["B", "C"]]))
        self.assertEqual(got["greedy"], {"sites": ["A", "B"], "coverage": 5, "gap": 1})
        pairs, bits = got["uniform_pairs"], got["uniform_bitstrings"]
        self.assertEqual((pairs["states"], pairs["valid_rate"]), (3, 1.0))
        self.assertAlmostEqual(pairs["optimal_rate"], 1 / 3)
        self.assertAlmostEqual(pairs["mean_valid_score"], 16 / 3)
        self.assertAlmostEqual(pairs["mean_valid_gap"], 2 / 3)
        self.assertEqual((bits["states"], bits["valid_rate"], bits["optimal_rate"]), (8, 0.375, 0.125))
        self.assertAlmostEqual(bits["mean_valid_score"], 16 / 3)
        self.assertAlmostEqual(bits["mean_valid_gap"], 2 / 3)

    def test_samples_are_consistent_with_counts_and_bit_order(self):
        sim = self.got["simulation"]
        self.assertEqual(sim["execution_kind"], "local-ideal-aer-statevector")
        self.assertEqual((sim["qubits"], sim["sites_by_bit"]), (3, ["A", "B", "C"]))
        self.assertAlmostEqual(sum(sim["ideal_probabilities"]), 1.0, places=9)
        self.assertTrue(sim["samples"])
        weight2 = {"011": ["A", "B"], "101": ["A", "C"], "110": ["B", "C"]}
        for sample in sim["samples"]:
            with self.subTest(seed=sample["seed"]):
                counts = sample["counts"]
                self.assertEqual(sum(counts.values()), sample["shots"])
                valid = sum(n for key, n in counts.items() if key in weight2)
                self.assertEqual((sample["valid"], sample["invalid"]), (valid, sample["shots"] - valid))
                for mode in sample["valid_modes"]:
                    key = next(k for k, sites in weight2.items() if sites == mode["sites"])
                    self.assertEqual(mode["count"], counts[key])
                self.assertFalse(sample["diagnostic"]["warning"])
                self.assertLessEqual(sample["diagnostic"]["max_abs_error"], sample["diagnostic"]["limit"])

    def test_same_request_repeats_except_timings(self):
        failed, again = run_compare(self.request)
        self.assertFalse(failed, again)
        self.assertEqual(strip_timing(json.loads(again)), strip_timing(self.got))

    def test_invalid_requests_are_rejected_without_paths_and_service_survives(self):
        from test_mcp_server_stdio import ROOT
        bad = [{**self.request, "schema_version": 2}, {**self.request, "extra": 1},
               {"schema_version": 1}, {**self.request, "threshold_m": -1}]
        for request in bad:
            with self.subTest(request=str(request)[:60]):
                failed, text = run_compare(request)
                self.assertTrue(failed)
                self.assertNotIn("Traceback", text)
                self.assertNotIn(ROOT, text)


if __name__ == "__main__":
    unittest.main()
