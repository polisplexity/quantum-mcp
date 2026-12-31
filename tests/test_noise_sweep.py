"""circuit_noise_sweep: barrido de error de lectura (simulacion local Aer CPU, sin hardware).

Oraculo independiente: X(0) en 2 qubits da siempre "01"; con error de lectura simetrico e en cada
qubit, la masa que sigue en "01" es (1-e)^2, asi que la distancia de variacion total es 1-(1-e)^2.
"""

import asyncio
import importlib.util
import json
import unittest

from quantum_mcp import circuit_api
from test_mcp_circuit_stdio import HAVE, session_call, sees_worker

HAVE_QISKIT = bool(importlib.util.find_spec("qiskit"))


def request():
    return {**circuit_api.circuit_example(), "shots": 4096, "seed": 5, "readout_error": 0.0,
            "gates": [{"gate": "x", "qubits": [0]}]}


@unittest.skipUnless(HAVE_QISKIT, "falta qiskit en este interprete")
class NoiseSweepFunctionTests(unittest.TestCase):
    def test_sweep_matches_analytic_oracle_and_is_monotonic(self):
        report = circuit_api.circuit_noise_sweep(request(), [0.05, 0.1, 0.3])
        rows = report["levels"]
        self.assertEqual([r["readout_error"] for r in rows], [0.05, 0.1, 0.3])
        for row in rows:
            expected = 1 - (1 - row["readout_error"]) ** 2
            self.assertAlmostEqual(row["total_variation_distance"], expected, delta=0.04)
        tvd = [r["total_variation_distance"] for r in rows]
        self.assertEqual(tvd, sorted(tvd))
        self.assertGreater(rows[0]["fidelity"], rows[-1]["fidelity"])
        self.assertEqual(report["execution_kind"], "local-simulation")

    def test_sweep_rejects_bad_levels_before_simulating(self):
        bad = ([0.1], [0.1, 0.1], [0.2, 0.1], [0.0, 0.1], [0.1, 0.6], [True, 0.2],
               ["0.1", 0.2], "0.1", [0.01 * k for k in range(1, 10)])
        for levels in bad:
            with self.assertRaises(ValueError, msg=repr(levels)):
                circuit_api.circuit_noise_sweep(request(), levels)

    def test_tolerance_check_oracle_and_regression(self):
        levels = [0.05, 0.1, 0.3]
        report = circuit_api.circuit_noise_sweep(request(), levels, 0.2)
        # Oraculo: 1-(1-e)^2 = 0.0975, 0.19, 0.51 -> el nivel 0.1 aun cabe y 0.3 no.
        self.assertEqual(report["tolerance_check"], {
            "tolerance": 0.2, "highest_level_within": 0.1, "first_level_exceeding": 0.3})
        everything = circuit_api.circuit_noise_sweep(request(), levels, 0.9)["tolerance_check"]
        self.assertEqual((everything["highest_level_within"], everything["first_level_exceeding"]),
                         (0.3, None))
        nothing = circuit_api.circuit_noise_sweep(request(), levels, 0.01)["tolerance_check"]
        self.assertEqual((nothing["highest_level_within"], nothing["first_level_exceeding"]),
                         (None, 0.05))
        self.assertNotIn("tolerance_check", circuit_api.circuit_noise_sweep(request(), levels))

    def test_tolerance_rejects_bad_values(self):
        for bad in (0, 1, -0.1, 1.5, True, "0.2", [0.2]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                circuit_api.circuit_noise_sweep(request(), [0.05, 0.3], bad)

    def test_expected_success_probability_oracle_and_regression(self):
        levels = [0.05, 0.3]
        report = circuit_api.circuit_noise_sweep(request(), levels, None, ["01"])
        # Oraculo: la masa que sigue en "01" es (1-e)^2.
        for row in report["levels"]:
            self.assertAlmostEqual(row["success_probability"],
                                   (1 - row["readout_error"]) ** 2, delta=0.04)
        self.assertEqual(report["expected_states"], ["01"])
        plain = circuit_api.circuit_noise_sweep(request(), levels)
        self.assertNotIn("expected_states", plain)
        self.assertTrue(all("success_probability" not in r for r in plain["levels"]))
        self.assertEqual(report["ideal_success_probability"], 1.0)
        self.assertNotIn("ideal_success_probability", plain)

    def test_expected_rejects_bad_values(self):
        for bad in ([], ["1"], ["0a"], ["01", "01"], "01", [1], ["01"] * 2, [True]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                circuit_api.circuit_noise_sweep(request(), [0.05, 0.3], None, bad)

    def test_min_success_check_oracle_and_negatives(self):
        levels = [0.05, 0.1, 0.3]
        # Oraculo: (1-e)^2 = 0.9025, 0.81, 0.49 -> con minimo 0.8 el nivel 0.1 aun cumple.
        report = circuit_api.circuit_noise_sweep(request(), levels, None, ["01"], 0.8)
        self.assertEqual(report["success_check"], {
            "min_success": 0.8, "highest_level_meeting": 0.1, "first_level_below": 0.3})
        low = circuit_api.circuit_noise_sweep(request(), levels, None, ["01"], 0.99)
        self.assertEqual((low["success_check"]["highest_level_meeting"],
                          low["success_check"]["first_level_below"]), (None, 0.05))
        self.assertNotIn("success_check",
                         circuit_api.circuit_noise_sweep(request(), levels, None, ["01"]))
        for bad in (0, 1.5, -0.1, True, "0.8"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                circuit_api.circuit_noise_sweep(request(), levels, None, ["01"], bad)
        with self.assertRaises(ValueError):  # sin expected no hay probabilidad de exito
            circuit_api.circuit_noise_sweep(request(), levels, None, None, 0.8)

    def test_capabilities_lists_sweep(self):
        self.assertIn("circuit_noise_sweep", circuit_api.circuit_capabilities()["operations"])


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit o el worker aislado")
class NoiseSweepMcpTests(unittest.TestCase):
    def test_barrido_stdio_uso_barrido_ruido(self):
        calls = [("circuit_noise_sweep", {"request": request(), "readout_errors": [0.05, 0.3]}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": [0.3, 0.05]}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": ["0.1", 0.2]})]
        tools, out = asyncio.run(session_call(calls))
        self.assertIn("circuit_noise_sweep", tools)
        self.assertFalse(out[0][0], out[0][1])
        rows = json.loads(out[0][1])["levels"]
        self.assertEqual(len(rows), 2)
        self.assertAlmostEqual(rows[0]["total_variation_distance"], 1 - 0.95 ** 2, delta=0.04)
        self.assertAlmostEqual(rows[1]["total_variation_distance"], 1 - 0.7 ** 2, delta=0.04)
        self.assertTrue(out[1][0])
        self.assertTrue(out[2][0])


    def test_tolerancia_stdio_uso_tolerancia_barrido(self):
        levels = [0.05, 0.3]
        calls = [("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "tolerance": 0.2}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "tolerance": "0.2"}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "tolerance": 1.5})]
        tools, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        check = json.loads(out[0][1])["tolerance_check"]
        self.assertEqual(check["highest_level_within"], 0.05)
        self.assertEqual(check["first_level_exceeding"], 0.3)
        self.assertFalse(out[1][0], out[1][1])
        self.assertNotIn("tolerance_check", json.loads(out[1][1]))
        self.assertTrue(out[2][0])
        self.assertTrue(out[3][0])
    def test_exito_stdio_uso_exito_barrido(self):
        levels = [0.05, 0.3]
        calls = [("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "expected": ["01"]}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "expected": ["011"]}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "expected": "01"})]
        tools, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        rows = json.loads(out[0][1])["levels"]
        self.assertAlmostEqual(rows[0]["success_probability"], 0.95 ** 2, delta=0.04)
        self.assertAlmostEqual(rows[1]["success_probability"], 0.7 ** 2, delta=0.04)
        self.assertFalse(out[1][0], out[1][1])
        self.assertNotIn("success_probability", json.loads(out[1][1])["levels"][0])
        self.assertTrue(out[2][0])
        self.assertTrue(out[3][0])

    def test_minimo_exito_stdio_uso_umbral_exito(self):
        levels = [0.05, 0.3]
        base = {"request": request(), "readout_errors": levels}
        calls = [("circuit_noise_sweep", {**base, "expected": ["01"], "min_success": 0.8}),
                 ("circuit_noise_sweep", {**base, "expected": ["01"]}),
                 ("circuit_noise_sweep", {**base, "min_success": 0.8}),
                 ("circuit_noise_sweep", {**base, "expected": ["01"], "min_success": 1.5})]
        tools, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        check = json.loads(out[0][1])["success_check"]
        self.assertEqual(check["highest_level_meeting"], 0.05)
        self.assertEqual(check["first_level_below"], 0.3)
        self.assertFalse(out[1][0], out[1][1])
        self.assertNotIn("success_check", json.loads(out[1][1]))
        self.assertTrue(out[2][0])
        self.assertTrue(out[3][0])

    def test_base_ideal_stdio_uso_exito_base(self):
        levels = [0.05, 0.3]
        base = {"request": request(), "readout_errors": levels}
        calls = [("circuit_noise_sweep", {**base, "expected": ["01"]}),
                 ("circuit_noise_sweep", {**base, "expected": ["00"]}),
                 ("circuit_noise_sweep", base),
                 ("circuit_noise_sweep", {**base, "expected": ["0"]})]
        tools, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        self.assertEqual(json.loads(out[0][1])["ideal_success_probability"], 1.0)
        self.assertFalse(out[1][0], out[1][1])
        self.assertEqual(json.loads(out[1][1])["ideal_success_probability"], 0.0)
        self.assertFalse(out[2][0], out[2][1])
        self.assertNotIn("ideal_success_probability", json.loads(out[2][1]))
        self.assertTrue(out[3][0])

    def test_perdida_stdio_uso_perdida_exito(self):
        levels = [0.05, 0.3]
        base = {"request": request(), "readout_errors": levels}
        calls = [("circuit_noise_sweep", {**base, "expected": ["01"]}),
                 ("circuit_noise_sweep", base)]
        tools, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        rep = json.loads(out[0][1])
        ideal = rep["ideal_success_probability"]
        self.assertEqual(ideal, 1.0)
        for row in rep["levels"]:
            self.assertAlmostEqual(row["success_drop"], ideal - row["success_probability"],
                                   places=9)
        # More readout error never loses less on this circuit and seed.
        self.assertGreater(rep["levels"][1]["success_drop"], rep["levels"][0]["success_drop"])
        self.assertGreater(rep["levels"][0]["success_drop"], 0)
        self.assertFalse(out[1][0], out[1][1])
        self.assertTrue(all("success_drop" not in r for r in json.loads(out[1][1])["levels"]))

    def test_barrido_por_qubit_stdio_uso_barrido_qubit(self):
        levels = [0.05, 0.3]
        base = {"request": request(), "readout_errors": levels, "expected": ["00", "01"]}
        calls = [("circuit_noise_sweep", {**base, "qubits": [0]}),
                 ("circuit_noise_sweep", {**base, "qubits": [1]}),
                 ("circuit_noise_sweep", {**base, "qubits": [2]}),
                 ("circuit_noise_sweep", {**base, "qubits": [1, 1]}),
                 ("circuit_noise_sweep", {**base, "qubits": []}),
                 ("circuit_noise_sweep", base)]
        tools, out = asyncio.run(session_call(calls))
        # Expected states fix bit 1 at 0: flips on qubit 0 cannot leave them, flips on
        # qubit 1 do (oracle: success is about 1 - level).
        self.assertFalse(out[0][0], out[0][1])
        rep0 = json.loads(out[0][1])
        self.assertEqual(rep0["noisy_qubits"], [0])
        self.assertTrue(all(r["success_probability"] == 1.0 for r in rep0["levels"]))
        self.assertFalse(out[1][0], out[1][1])
        rep1 = json.loads(out[1][1])
        self.assertEqual(rep1["noisy_qubits"], [1])
        for row in rep1["levels"]:
            self.assertAlmostEqual(row["success_probability"], 1 - row["readout_error"],
                                   delta=0.04)
        self.assertGreater(rep1["levels"][1]["success_drop"], rep1["levels"][0]["success_drop"])
        for bad in out[2:5]:
            self.assertTrue(bad[0])
        # Regression: without qubits both bits flip and no noisy_qubits key appears.
        self.assertFalse(out[5][0], out[5][1])
        self.assertNotIn("noisy_qubits", json.loads(out[5][1]))

    def test_ranking_de_qubits_stdio_uso_sensibilidad_qubit(self):
        levels = [0.05, 0.3]
        base = {"request": request(), "readout_errors": levels, "expected": ["00", "01"]}
        calls = [("circuit_noise_sweep", {**base, "rank_qubits": True}),
                 ("circuit_noise_sweep", {**base, "rank_qubits": True, "qubits": [0]}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "rank_qubits": True}),
                 ("circuit_noise_sweep", {**base, "rank_qubits": "si"}),
                 ("circuit_noise_sweep", base)]
        tools, out = asyncio.run(session_call(calls))
        # Oracle: expected states fix bit 1 at 0, so only qubit 1 costs success (~ level);
        # qubit 0 flips stay inside the expected set (drop 0). Qubit 1 must rank first.
        self.assertFalse(out[0][0], out[0][1])
        rank = json.loads(out[0][1])["qubit_ranking"]
        self.assertEqual(rank["readout_error"], 0.3)
        self.assertEqual([r["qubit"] for r in rank["qubits"]], [1, 0])
        self.assertAlmostEqual(rank["qubits"][0]["success_drop"], 0.3, delta=0.04)
        self.assertEqual(rank["qubits"][1]["success_drop"], 0.0)
        # Negatives: combined with qubits, without expected, non-boolean.
        for bad in out[1:4]:
            self.assertTrue(bad[0])
        # Regression: without rank_qubits there is no ranking.
        self.assertFalse(out[4][0], out[4][1])
        self.assertNotIn("qubit_ranking", json.loads(out[4][1]))

    def test_ranking_en_nivel_elegido_stdio_uso_nivel_ranking(self):
        levels = [0.05, 0.3]
        base = {"request": request(), "readout_errors": levels, "expected": ["00", "01"],
                "rank_qubits": True}
        calls = [("circuit_noise_sweep", {**base, "rank_level": 0.05}),
                 ("circuit_noise_sweep", {**base, "rank_level": 0.1}),
                 ("circuit_noise_sweep", {**base, "rank_level": "0.05"}),
                 ("circuit_noise_sweep", {"request": request(), "readout_errors": levels,
                                          "expected": ["00", "01"], "rank_level": 0.05}),
                 ("circuit_noise_sweep", base)]
        tools, out = asyncio.run(session_call(calls))
        # Oracle: only qubit 1 costs success, about the level used (0.05, not 0.3).
        self.assertFalse(out[0][0], out[0][1])
        rank = json.loads(out[0][1])["qubit_ranking"]
        self.assertEqual(rank["readout_error"], 0.05)
        self.assertEqual([r["qubit"] for r in rank["qubits"]], [1, 0])
        self.assertAlmostEqual(rank["qubits"][0]["success_drop"], 0.05, delta=0.03)
        # Negatives: level not in readout_errors, wrong type, rank_level without rank_qubits.
        for bad in out[1:4]:
            self.assertTrue(bad[0])
        # Regression: default still ranks at the highest level.
        self.assertFalse(out[4][0], out[4][1])
        self.assertEqual(json.loads(out[4][1])["qubit_ranking"]["readout_error"], 0.3)


if __name__ == "__main__":
    unittest.main()
