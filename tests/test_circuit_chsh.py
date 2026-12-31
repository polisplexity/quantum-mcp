"""circuit_chsh: CHSH value from four measured histograms (local, no circuit run)."""

import asyncio
import json
import unittest
from math import sqrt
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
POS = {"00": 50, "11": 35, "01": 7, "10": 8}   # E = (85 - 15) / 100 = 0.7
NEG = {"01": 50, "10": 35, "00": 7, "11": 8}   # E = -0.7


class ChshTests(unittest.TestCase):
    def test_hand_oracles(self):
        r = api.circuit_chsh(POS, NEG, POS, POS)
        self.assertAlmostEqual(r["s"], 2.8)
        self.assertAlmostEqual(r["standard_error"], sqrt(4 * 0.51 / 100))
        self.assertTrue(r["exceeds_classical_bound"])
        self.assertAlmostEqual(r["standard_errors_beyond_bound"], 0.8 / sqrt(0.0204))
        self.assertAlmostEqual(r["tsirelson_bound"], 2.8284271247461903)
        # Sign of the ab' term: swapping it with ab flips S to a classical-looking value.
        r = api.circuit_chsh(NEG, POS, POS, POS)
        self.assertAlmostEqual(r["s"], -0.7 - 0.7 + 0.7 + 0.7)
        self.assertFalse(r["exceeds_classical_bound"])

    def test_interval_and_significance_direct(self):
        r = api.circuit_chsh(POS, NEG, POS, POS, level="0.90")
        z = 1.6448536269514722
        self.assertAlmostEqual(r["confidence_interval"][0], 2.8 - z * r["standard_error"])
        self.assertTrue(r["violation_significant"])
        # Zero variance with S = 4: interval collapses, significant.
        perfect, anti = {"00": 50, "11": 50}, {"01": 50, "10": 50}
        r = api.circuit_chsh(perfect, anti, perfect, perfect)
        self.assertEqual(r["confidence_interval"], [4.0, 4.0])
        self.assertTrue(r["violation_significant"])
        # Negative S beyond -2 is a violation too (|S| is used).
        r = api.circuit_chsh(NEG, POS, NEG, NEG)
        self.assertAlmostEqual(r["s"], -2.8)
        self.assertTrue(r["violation_significant"])
        with self.assertRaises(ValueError):
            api.circuit_chsh(POS, NEG, POS, POS, level="0.5")

    def test_product_state_is_not_violating(self):
        uniform = {"00": 25, "01": 25, "10": 25, "11": 25}
        r = api.circuit_chsh(uniform, uniform, uniform, uniform)
        self.assertEqual((r["s"], r["exceeds_classical_bound"]), (0.0, False))

    def test_qubit_choice_and_wider_register(self):
        # Qubits 0 and 2 of a 3-qubit register; qubit 1 is ignored.
        wide = {"000": 85, "010": 15}
        other = {"001": 85, "011": 15}  # qubits 0 and 2 differ in every shot
        r = api.circuit_chsh(wide, other, wide, wide, qubit_a=0, qubit_b=2)
        self.assertAlmostEqual(r["s"], 4.0)
        self.assertAlmostEqual(r["standard_error"], 0.0)
        self.assertIsNone(r["standard_errors_beyond_bound"])

    def test_negatives(self):
        for args in [({"00": 1}, {"00": 1}, {"00": 1}, {"000": 1}),
                     ({"00": 1}, {"00": 1}, {"00": 1}, {}),
                     ({"00": 1}, {"00": 1.0}, {"00": 1}, {"00": 1}),
                     ({"00": "1"}, {"00": 1}, {"00": 1}, {"00": 1}),
                     ({"00": -1, "11": 2}, {"00": 1}, {"00": 1}, {"00": 1})]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                api.circuit_chsh(*args)
        h = {"00": 1}
        for kw in ({"qubit_a": 0, "qubit_b": 0}, {"qubit_a": 0, "qubit_b": 2},
                   {"qubit_a": -1}, {"qubit_a": True}, {"qubit_b": 1.0}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                api.circuit_chsh(h, h, h, h, **kw)


SMALL = {"00": 25, "11": 17, "01": 4, "10": 4}   # 50 shots, E = 0.68
BIG = {"00": 250, "11": 170, "01": 40, "10": 40}   # 500 shots, E = 0.68


class ChshTotalsTests(unittest.TestCase):
    def test_equal_totals_are_comparable(self):
        t = api.circuit_chsh(POS, NEG, POS, POS)["totals"]
        self.assertEqual((t["smallest"], t["largest"], t["ratio"], t["comparable"]),
                         (100, 100, 1.0, True))

    def test_exactly_double_is_still_comparable(self):
        doubled = {k: 2 * v for k, v in POS.items()}
        t = api.circuit_chsh(POS, doubled, POS, POS)["totals"]
        self.assertEqual((t["ratio"], t["comparable"]), (2.0, True))

    def test_tenfold_gap_is_flagged_but_s_is_unchanged(self):
        r = api.circuit_chsh(SMALL, BIG, SMALL, SMALL)
        self.assertEqual((r["totals"]["smallest"], r["totals"]["largest"]), (50, 500))
        self.assertEqual((r["totals"]["ratio"], r["totals"]["comparable"]), (10.0, False))
        self.assertAlmostEqual(r["s"], 0.68 - 0.68 + 0.68 + 0.68)  # same correlators, any size

    def test_totals_check_keeps_rejections(self):
        with self.assertRaises(ValueError):
            api.circuit_chsh(POS, {}, POS, POS)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ChshMcpTests(unittest.TestCase):
    def test_por_mcp_uso_chsh_totales_comparables(self):
        tools, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": SMALL, "ab_prime": BIG, "a_prime_b": SMALL,
                             "a_prime_b_prime": SMALL}))
        self.assertFalse(err, text)
        totals = json.loads(text)["totals"]
        self.assertEqual((totals["smallest"], totals["largest"], totals["comparable"]),
                         (50, 500, False))
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": POS, "ab_prime": NEG, "a_prime_b": POS,
                             "a_prime_b_prime": POS}))
        self.assertFalse(err, text)
        self.assertTrue(json.loads(text)["totals"]["comparable"])

    def test_por_mcp_uso_chsh_cota_tsirelson(self):
        wide = {"00": 85, "01": 15}
        other = {"01": 85, "00": 15}   # E = -0.7 (invalid last histogram below)
        # Perfect correlations with E(ab') = -1 give S = 1 + 1 + 1 + 1 = 4 > 2*sqrt(2).
        perfect = {"00": 50, "11": 50}
        anti = {"01": 50, "10": 50}
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": perfect, "ab_prime": anti, "a_prime_b": perfect,
                             "a_prime_b_prime": perfect}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["s"], 4.0)
        self.assertTrue(out["exceeds_tsirelson_bound"])
        self.assertIsNone(out["standard_errors_beyond_tsirelson"])  # zero variance
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": POS, "ab_prime": NEG, "a_prime_b": POS,
                             "a_prime_b_prime": POS}))
        self.assertFalse(err, text)
        out = json.loads(text)   # S = 2.8 < 2*sqrt(2) = 2.828...
        self.assertFalse(out["exceeds_tsirelson_bound"])
        self.assertAlmostEqual(out["standard_errors_beyond_tsirelson"],
                               (2.8 - 2 * sqrt(2)) / sqrt(0.0204))
        self.assertLess(out["standard_errors_beyond_tsirelson"], 0)
        _, err, _ = asyncio.run(_call(
            "circuit_chsh", {"ab": wide, "ab_prime": other, "a_prime_b": wide,
                             "a_prime_b_prime": {"00": "3"}}))
        self.assertTrue(err)

    def test_por_mcp_uso_intervalo_chsh(self):
        tiny = {"00": 4, "11": 4, "01": 1, "10": 1}       # 10 shots, E = 0.6
        tiny_neg = {"01": 4, "10": 4, "00": 1, "11": 1}   # E = -0.6 -> S = 2.4, SE = 0.5060
        se = sqrt(4 * 0.64 / 10)
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": tiny, "ab_prime": tiny_neg, "a_prime_b": tiny,
                             "a_prime_b_prime": tiny}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["exceeds_classical_bound"])      # S > 2 ...
        self.assertFalse(out["violation_significant"])       # ... but not beyond noise
        self.assertEqual(out["level"], "0.95")
        lo, hi = out["confidence_interval"]
        self.assertAlmostEqual(lo, 2.4 - 1.959963984540054 * se)
        self.assertAlmostEqual(hi, 2.4 + 1.959963984540054 * se)
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": POS, "ab_prime": NEG, "a_prime_b": POS,
                             "a_prime_b_prime": POS, "level": "0.99"}))
        self.assertFalse(err, text)
        out = json.loads(text)                               # 2.8 - 2.576*0.1428 = 2.43 > 2
        self.assertTrue(out["violation_significant"])
        self.assertEqual(out["level"], "0.99")
        for bad in ("0.5", 0.95, ""):
            with self.subTest(level=bad):
                _, err, text = asyncio.run(_call(
                    "circuit_chsh", {"ab": POS, "ab_prime": NEG, "a_prime_b": POS,
                                     "a_prime_b_prime": POS, "level": bad}))
                self.assertTrue(err)

    def test_por_mcp_uso_disparos_chsh(self):
        tiny = {"00": 4, "11": 4, "01": 1, "10": 1}
        tiny_neg = {"01": 4, "10": 4, "00": 1, "11": 1}
        # Hand oracle: n > z^2 * sum(1-E^2) / (|S|-2)^2 ; 10 shots/setting, S=2.4 -> 62.
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": tiny, "ab_prime": tiny_neg, "a_prime_b": tiny,
                             "a_prime_b_prime": tiny}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["shots_per_setting_for_significance"], 62)
        self.assertFalse(out["violation_significant"])
        # Boundary: 62 shots give a significant interval, 61 do not (same correlators, scaled).
        for n, expected in ((61, False), (62, True)):
            with self.subTest(n=n):
                se = sqrt(4 * 0.64 / n)
                self.assertEqual(2.4 - 1.959963984540054 * se > 2.0, expected)
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": POS, "ab_prime": NEG, "a_prime_b": POS,
                             "a_prime_b_prime": POS}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["shots_per_setting_for_significance"], 13)
        # Negative: no violation -> nothing to project.
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": NEG, "ab_prime": POS, "a_prime_b": POS,
                             "a_prime_b_prime": POS}))
        self.assertFalse(err, text)
        self.assertIsNone(json.loads(text)["shots_per_setting_for_significance"])

    def test_chsh_por_mcp_uso_disparos_faltantes(self):
        tiny = {"00": 4, "11": 4, "01": 1, "10": 1}          # 10 shots, E = 0.6
        tiny_neg = {"01": 4, "10": 4, "00": 1, "11": 1}
        big = {"00": 40, "11": 40, "01": 10, "10": 10}       # 100 shots, E = 0.6
        # Hand oracle: 62 needed per setting; settings with 10 shots lack 52, with 100 lack 0.
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": tiny, "ab_prime": tiny_neg, "a_prime_b": big,
                             "a_prime_b_prime": tiny}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["additional_shots_per_setting"],
                         {"ab": 52, "ab_prime": 52, "a_prime_b": 0, "a_prime_b_prime": 52})
        # Negative: no violation -> nothing is missing to report.
        _, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": NEG, "ab_prime": POS, "a_prime_b": POS,
                             "a_prime_b_prime": POS}))
        self.assertFalse(err, text)
        self.assertIsNone(json.loads(text)["additional_shots_per_setting"])
        # Regression: enough shots everywhere gives zeros and the needed count is unchanged.
        out = api.circuit_chsh(POS, NEG, POS, POS)
        self.assertEqual(out["shots_per_setting_for_significance"], 13)
        self.assertEqual(set(out["additional_shots_per_setting"].values()), {0})

    def test_por_mcp_uso_chsh_cuatro_histogramas(self):
        tools, err, text = asyncio.run(_call(
            "circuit_chsh", {"ab": POS, "ab_prime": NEG, "a_prime_b": POS,
                             "a_prime_b_prime": POS}))
        self.assertIn("circuit_chsh", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertAlmostEqual(out["s"], 2.8)
        self.assertTrue(out["exceeds_classical_bound"])
        for bad in ({"ab": POS, "ab_prime": NEG, "a_prime_b": POS, "a_prime_b_prime": {"00": "3"}},
                    {"ab": POS, "ab_prime": NEG, "a_prime_b": POS, "a_prime_b_prime": POS,
                     "qubit_b": 5},
                    {"ab": POS, "ab_prime": NEG, "a_prime_b": POS, "a_prime_b_prime": POS,
                     "qubit_a": True}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_chsh", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


def _numpy_correlator(request):
    """Independent oracle: exact statevector of the request's gates, E = P(equal) - P(differ)."""
    import numpy as np
    r = 1 / sqrt(2)
    one = {"h": np.array([[1, 1], [1, -1]]) * r, "s": np.diag([1, 1j]),
           "t": np.diag([1, np.exp(1j * np.pi / 4)])}
    cx = np.array([[1, 0, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0], [0, 1, 0, 0]])  # index = 2*q1 + q0
    state = np.array([1, 0, 0, 0], dtype=complex)
    for row in request["gates"]:
        if row["gate"] == "cx":
            state = cx @ state
            continue
        gate = one[row["gate"]]
        q = row["qubits"][0]
        op = np.kron(gate, np.eye(2)) if q == 1 else np.kron(np.eye(2), gate)
        state = op @ state
    p = np.abs(state) ** 2
    return float(p[0] + p[3] - p[1] - p[2])


class ChshCircuitsTests(unittest.TestCase):
    def test_exact_oracle_reaches_tsirelson(self):
        out = api.circuit_chsh_circuits()
        self.assertEqual(list(out["settings"]),
                         ["ab", "ab_prime", "a_prime_b", "a_prime_b_prime"])
        e = [_numpy_correlator(out["settings"][k]) for k in out["settings"]]
        # E(ab) = E(a'b) = E(a'b') = 1/sqrt(2), E(ab') = -1/sqrt(2).
        for got, want in zip(e, (r := 1 / sqrt(2), -r, r, r)):
            self.assertAlmostEqual(got, want)
        self.assertAlmostEqual(e[0] - e[1] + e[2] + e[3], 2 * sqrt(2))
        self.assertIn("circuit_chsh_circuits", api.circuit_capabilities()["operations"])

    def test_requests_are_valid_and_seeded(self):
        out = api.circuit_chsh_circuits(shots=64, seed=10)
        self.assertEqual([r["seed"] for r in out["settings"].values()], [10, 11, 12, 13])
        for request in out["settings"].values():
            self.assertEqual(request["shots"], 64)
            self.assertTrue(api.circuit_validate(request)["valid"])
        for bad in ({"shots": 0}, {"shots": 4097}, {"shots": True}, {"shots": 1.0},
                    {"seed": -1}, {"seed": 2**32 - 4}, {"seed": "1"}):
            with self.subTest(args=bad), self.assertRaises(ValueError):
                api.circuit_chsh_circuits(**bad)

    def test_simulated_counts_feed_chsh(self):
        import importlib.util
        if not importlib.util.find_spec("qiskit_aer"):
            self.skipTest("falta qiskit_aer en este intérprete")
        out = api.circuit_chsh_circuits(shots=4096, seed=7)
        counts = {k: api.circuit_simulate(v)["counts"] for k, v in out["settings"].items()}
        r = api.circuit_chsh(**counts)
        self.assertTrue(r["violation_significant"], r["s"])
        self.assertAlmostEqual(r["s"], 2 * sqrt(2), delta=0.2)
        self.assertFalse(r["exceeds_tsirelson_bound"])

    def test_chsh_regression_unchanged(self):
        self.assertAlmostEqual(api.circuit_chsh(POS, NEG, POS, POS)["s"], 2.8)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este intérprete")
class ChshCircuitsMcpTests(unittest.TestCase):
    def test_por_mcp_uso_chsh_circuitos(self):
        tools, err, text = asyncio.run(_call("circuit_chsh_circuits", {"shots": 32, "seed": 5}))
        self.assertIn("circuit_chsh_circuits", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["settings"]["ab"]["shots"], 32)
        self.assertEqual(out["settings"]["a_prime_b_prime"]["seed"], 8)
        self.assertAlmostEqual(out["ideal_s"], 2 * sqrt(2))
        self.assertAlmostEqual(
            sum(sign * _numpy_correlator(out["settings"][k]) for sign, k in
                ((1, "ab"), (-1, "ab_prime"), (1, "a_prime_b"), (1, "a_prime_b_prime"))),
            2 * sqrt(2))
        for bad in ({"shots": 0}, {"shots": "9"}, {"seed": True}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_chsh_circuits", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


def _have_aer():
    import importlib.util
    return importlib.util.find_spec("qiskit_aer") is not None


class ChshNoiseTests(unittest.TestCase):
    def test_negatives_before_simulating(self):
        for bad in ({"readout_error": 0}, {"readout_error": -0.1}, {"readout_error": 0.6},
                    {"readout_error": True}, {"readout_error": "0.1"},
                    {"readout_error": 0.1, "shots": 0}, {"readout_error": 0.1, "seed": -1},
                    {"readout_error": 0.1, "level": "0.5"}):
            with self.subTest(args=bad), self.assertRaises(ValueError):
                api.circuit_chsh_noise(**bad)

    def test_report_from_known_counts_matches_hand_oracle(self):
        # Hand counts: all four correlators +-1 (ideal) and +-0.5 (noisy); S = 4 and 2.
        def hist(e, n=100):
            same = int(n * (1 + e) / 2)
            return {"00": same, "01": n - same}
        ideal = {"ab": hist(1), "ab_prime": hist(-1), "a_prime_b": hist(1),
                 "a_prime_b_prime": hist(1)}
        noisy = {"ab": hist(.5), "ab_prime": hist(-.5), "a_prime_b": hist(.5),
                 "a_prime_b_prime": hist(.5)}
        out = api._chsh_noise_report(ideal, noisy, 0.1, "0.95")
        self.assertAlmostEqual(out["ideal"]["s"], 4.0)
        self.assertAlmostEqual(out["noisy"]["s"], 2.0)
        self.assertAlmostEqual(out["s_change"], -2.0)
        self.assertAlmostEqual(out["expected_noisy_s"], 2 * sqrt(2) * 0.64)

    def test_ideal_vs_noisy_against_analytic_attenuation(self):
        if not _have_aer():
            self.skipTest("falta qiskit_aer en este intérprete")
        out = api.circuit_chsh_noise(0.05, shots=4096, seed=3)
        self.assertAlmostEqual(out["expected_noisy_s"], 2 * sqrt(2) * 0.81)
        self.assertAlmostEqual(out["ideal"]["s"], 2 * sqrt(2), delta=0.2)
        self.assertAlmostEqual(out["noisy"]["s"], 2 * sqrt(2) * 0.81, delta=0.2)
        self.assertLess(out["noisy"]["s"], out["ideal"]["s"])
        self.assertTrue(out["noisy"]["exceeds_classical_bound"])
        # Strong noise: S must fall below the classical bound.
        strong = api.circuit_chsh_noise(0.3, shots=4096, seed=3)
        self.assertFalse(strong["noisy"]["exceeds_classical_bound"], strong["noisy"]["s"])
        self.assertAlmostEqual(strong["noisy"]["s"], 2 * sqrt(2) * 0.16, delta=0.2)

    def test_asymmetric_negatives_before_simulating(self):
        for bad in (-0.1, 0.6, True, "0.1"):
            with self.subTest(one=bad), self.assertRaises(ValueError):
                api.circuit_chsh_noise(0.1, readout_error_one=bad)

    def test_asymmetric_reference_by_hand_and_symmetric_regression(self):
        # a = 1-p-q = 0.68, d = q-p = 0.28: 2*sqrt(2)*0.4624 + 2*0.0784.
        ideal = {k: {"00": 1} for k in ("ab", "ab_prime", "a_prime_b", "a_prime_b_prime")}
        out = api._chsh_noise_report(ideal, ideal, 0.02, "0.95", 0.3)
        self.assertAlmostEqual(out["expected_noisy_s"], 2 * sqrt(2) * 0.4624 + 0.1568)
        self.assertAlmostEqual(out["correlator_attenuation"], 0.4624)
        self.assertEqual(out["readout_error_one"], 0.3)
        # q == p gives back the symmetric reference; omitted key leaves the report as before.
        same = api._chsh_noise_report(ideal, ideal, 0.1, "0.95", 0.1)
        self.assertAlmostEqual(same["expected_noisy_s"], 2 * sqrt(2) * 0.64)
        self.assertNotIn("readout_error_one",
                         api._chsh_noise_report(ideal, ideal, 0.1, "0.95"))


class ChshCorrectionTests(unittest.TestCase):
    """Hand oracle: symmetric flip p=0.1 shrinks every correlator by 0.64."""

    POS = {"00": 3300, "11": 3300, "01": 1700, "10": 1700}  # noisy E = +0.32 -> true +0.5
    NEG = {"00": 1700, "11": 1700, "01": 3300, "10": 3300}  # noisy E = -0.32 -> true -0.5

    def test_correccion_exacta_a_mano(self):
        noisy = {"ab": self.POS, "ab_prime": self.NEG, "a_prime_b": self.POS,
                 "a_prime_b_prime": self.POS}
        report = {}
        api._chsh_corrected(noisy, 0.1, None, report)
        c = report["corrected"]
        self.assertAlmostEqual(c["correlators"]["ab"], 0.5)
        self.assertAlmostEqual(c["correlators"]["ab_prime"], -0.5)
        self.assertAlmostEqual(c["s"], 2.0)
        self.assertAlmostEqual(c["s_error_vs_ideal"], 2.0 - 2 * sqrt(2))

    def test_correccion_asimetrica_a_mano(self):
        # p=0.0, q=0.2 on a state that is always 11 (E=+1): P(read 1)=0.8 per qubit.
        noisy = {"11": 6400, "10": 1600, "01": 1600, "00": 400}
        fixed = {"ab": noisy, "ab_prime": noisy, "a_prime_b": noisy, "a_prime_b_prime": noisy}
        report = {}
        api._chsh_corrected(fixed, 0.0, 0.2, report)
        self.assertAlmostEqual(report["corrected"]["correlators"]["ab"], 1.0)
        self.assertAlmostEqual(report["corrected"]["s"], 2.0)

    def test_correccion_validacion_y_regresion(self):
        for bad in ("yes", 1, None):
            with self.subTest(flag=bad), self.assertRaises(ValueError):
                api.circuit_chsh_noise(0.1, correct_readout=bad)
        with self.assertRaises(ValueError):
            api.circuit_chsh_noise(0.5, correct_readout=True)
        with self.assertRaises(ValueError):
            api.circuit_chsh_noise(0.1, readout_error_one=0.5, correct_readout=True)
        plain = api.circuit_chsh_noise(0.1, shots=64, seed=1)
        self.assertNotIn("corrected", plain)
        self.assertEqual(plain, api.circuit_chsh_noise(0.1, shots=64, seed=1,
                                                       correct_readout=False))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este intérprete")
class ChshNoiseMcpTests(unittest.TestCase):
    def test_por_mcp_uso_chsh_ruido_corregido(self):
        args = {"readout_error": 0.1, "readout_error_one": 0.2, "shots": 4096, "seed": 9,
                "correct_readout": True}
        _, err, text = asyncio.run(_call("circuit_chsh_noise", args))
        self.assertFalse(err, text)
        out = json.loads(text)
        # Noise alone drags S far below 2*sqrt(2); the correction brings it back.
        self.assertLess(out["noisy"]["s"], 1.8)
        self.assertAlmostEqual(out["corrected"]["s"], 2 * sqrt(2), delta=0.3)
        self.assertLess(abs(out["corrected"]["s_error_vs_ideal"]),
                        abs(out["noisy"]["s"] - 2 * sqrt(2)))
        for bad in ({"correct_readout": "true"}, {"readout_error": 0.5, "correct_readout": True}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(
                    _call("circuit_chsh_noise", {"readout_error": 0.1, **bad}))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


    def test_por_mcp_uso_chsh_ruido_asimetrico(self):
        args = {"readout_error": 0.02, "readout_error_one": 0.3, "shots": 4096, "seed": 9}
        tools, err, text = asyncio.run(_call("circuit_chsh_noise", args))
        self.assertFalse(err, text)
        out = json.loads(text)
        expected = 2 * sqrt(2) * 0.4624 + 0.1568
        self.assertAlmostEqual(out["expected_noisy_s"], expected)
        self.assertAlmostEqual(out["noisy"]["s"], expected, delta=0.25)
        # The symmetric reference with the same readout_error alone would be about 2.6.
        self.assertGreater(abs(out["noisy"]["s"] - 2 * sqrt(2) * 0.9216), 0.5)
        for bad in ({"readout_error_one": 0.6}, {"readout_error_one": "0.1"},
                    {"readout_error_one": True}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(
                    _call("circuit_chsh_noise", {"readout_error": 0.1, **bad}))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)

    def test_por_mcp_uso_chsh_ruido(self):
        tools, err, text = asyncio.run(
            _call("circuit_chsh_noise", {"readout_error": 0.1, "shots": 4096, "seed": 9}))
        self.assertIn("circuit_chsh_noise", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertAlmostEqual(out["expected_noisy_s"], 2 * sqrt(2) * 0.64)
        self.assertAlmostEqual(out["ideal"]["s"], 2 * sqrt(2), delta=0.2)
        self.assertAlmostEqual(out["noisy"]["s"], 2 * sqrt(2) * 0.64, delta=0.2)
        self.assertAlmostEqual(out["s_change"], out["noisy"]["s"] - out["ideal"]["s"])
        self.assertTrue(out["ideal"]["violation_significant"])
        for bad in ({"readout_error": 0}, {"readout_error": 0.1, "shots": 0},
                    {"readout_error": 0.1, "level": "x"}, {"readout_error": "0.1"}):
            with self.subTest(args=bad):
                _, err, text = asyncio.run(_call("circuit_chsh_noise", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
