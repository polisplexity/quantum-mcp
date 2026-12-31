"""Ideal frente a lectura con ruido del mismo circuito (circuit_compare_noise), simulación local.

Oráculo independiente: Bell con error de lectura e por bit -> P(01)+P(10) = 2e(1-e) en teoría.
Con e=0.25: 0.375; con 4096 disparos la tolerancia es de 5 desviaciones típicas.
"""

import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api

try:
    import qiskit_aer  # noqa: F401
    HAVE_AER = True
except ImportError:
    HAVE_AER = False


def bell(shots=4096, seed=77):
    return {**api.circuit_example(), "shots": shots, "seed": seed}


class CompareNoiseValidationTests(unittest.TestCase):
    def test_invalid_inputs_never_simulate(self):
        with patch.object(api, "circuit_simulate") as run:
            for bad in (0, 0.0, -0.1, 0.51, True, "0.1", None, float("nan")):
                with self.subTest(error=bad), self.assertRaises(ValueError):
                    api.circuit_compare_noise(bell(), bad)
            with self.assertRaises(ValueError):
                api.circuit_compare_noise("no", 0.1)
            with self.assertRaises(ValueError):
                api.circuit_compare_noise({**bell(), "qubits": 99}, 0.1)
            run.assert_not_called()

    def test_capabilities_announce_operation(self):
        self.assertIn("circuit_compare_noise", api.circuit_capabilities()["operations"])

    def test_report_with_stubbed_simulation_uses_same_seed_and_does_not_mutate(self):
        request = bell(shots=100)
        before = dict(request)
        seen = []

        def fake(req):
            seen.append(req)
            return {"counts": {"00": 50, "11": 50} if req["readout_error"] == 0
                    else {"00": 40, "01": 10, "10": 10, "11": 40}}
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_compare_noise(request, 0.25, top=2)
        self.assertEqual(request, before)
        self.assertEqual([s["readout_error"] for s in seen], [0.0, 0.25])
        self.assertEqual({s["seed"] for s in seen}, {77})
        self.assertEqual(r["comparison"]["total_variation_distance"], 0.2)
        self.assertEqual(len(r["comparison"]["largest_changes"]), 2)
        self.assertEqual(r["execution_kind"], "local simulation")


class CompareNoiseSignificanceTests(unittest.TestCase):
    def _report(self, ideal, noisy, shots=100):
        def fake(req):
            return {"counts": ideal if req["readout_error"] == 0 else noisy}
        with patch.object(api, "circuit_simulate", side_effect=fake) as run:
            report = api.circuit_compare_noise(bell(shots=shots), 0.1)
        self.assertEqual(run.call_count, 2)
        return report

    def test_large_difference_is_significant(self):
        # Oráculo a mano: 50/50 frente a 150/50 da chi-cuadrado 18.75.
        r = self._report({"00": 50, "11": 50}, {"00": 150, "11": 50})
        s = r["significance"]
        self.assertTrue(s["significant"])
        self.assertAlmostEqual(s["statistic"], 18.75, places=9)
        self.assertEqual(s["totals"], {"first": 100, "second": 200})

    def test_minimal_noise_few_shots_is_not_significant(self):
        r = self._report({"00": 5, "11": 5}, {"00": 4, "01": 1, "11": 5}, shots=10)
        s = r["significance"]
        self.assertFalse(s["significant"])
        self.assertFalse(s["approximation_reliable"])

    def test_identical_samples_give_p_one_and_matches_direct_call(self):
        counts = {"00": 50, "11": 50}
        r = self._report(counts, dict(counts))
        self.assertEqual(r["significance"]["p_value"], 1.0)
        self.assertEqual(r["significance"], api.circuit_significance(counts, counts))


@unittest.skipUnless(HAVE_AER, "qiskit_aer no instalado en este entorno (dependencia ausente)")
class CompareNoiseSimulationTests(unittest.TestCase):
    def test_real_noise_is_significant_and_deterministic(self):
        r = api.circuit_compare_noise(bell(shots=1024), 0.1)
        self.assertTrue(r["significance"]["significant"])
        self.assertEqual(r["significance"], api.circuit_compare_noise(bell(shots=1024), 0.1)
                         ["significance"])

    def test_bell_matches_theory(self):
        e = 0.25
        r = api.circuit_compare_noise(bell(), e)
        ideal, noisy = r["ideal"]["counts"], r["noisy"]["counts"]
        self.assertFalse(set(ideal) - {"00", "11"})
        wrong = (noisy.get("01", 0) + noisy.get("10", 0)) / 4096
        theory = 2 * e * (1 - e)
        sigma = (theory * (1 - theory) / 4096) ** 0.5
        self.assertLess(abs(wrong - theory), 5 * sigma)
        self.assertGreater(r["comparison"]["total_variation_distance"], 0.25)
        self.assertEqual(r, api.circuit_compare_noise(bell(), e))

    def test_single_shot_keeps_totals(self):
        r = api.circuit_compare_noise(bell(shots=1), 0.5)
        self.assertEqual(sum(r["ideal"]["counts"].values()), 1)


if __name__ == "__main__":
    unittest.main()
