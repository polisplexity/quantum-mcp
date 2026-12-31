"""circuit_readout_estimate -> simulate_with -> circuit_compare_noise. Simulacion local."""

import unittest

from quantum_mcp import circuit_api as api

ZEROS = {"00": 80, "01": 10, "10": 6, "11": 4}   # q0 lee 1: 0.14, q1: 0.10
ONES = {"11": 70, "10": 15, "01": 9, "00": 6}    # q0 lee 0: 0.21, q1: 0.15
X01 = [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]


class EstimateByQubitTests(unittest.TestCase):
    def test_uso_ruido_medido_por_qubit(self):
        est = api.circuit_readout_estimate(ZEROS, ONES)
        sim = est["simulate_with"]["readout_error_by_qubit"]
        # Oraculo a mano: q0 (0.14+0.21)/2=0.175, q1 (0.10+0.15)/2=0.125
        self.assertAlmostEqual(sim["0"], 0.175)
        self.assertAlmostEqual(sim["1"], 0.125)
        req = {"schema_version": 1, "qubits": 2, "gates": X01, "shots": 4000, "seed": 3,
               "readout_error": 0.0}
        out = api.circuit_compare_noise(req, 0.01, readout_error_by_qubit=sim)  # global sin efecto: ambos qubits cubiertos
        self.assertEqual(out["ideal"]["counts"], {"11": 4000})
        n = out["noisy"]["counts"]
        # P(11)=0.825*0.875=0.7219, P(10)=0.175*0.875=0.1531 (q0 se equivoca)
        self.assertAlmostEqual(n.get("11", 0) / 4000, 0.7219, delta=0.03)
        self.assertAlmostEqual(n.get("10", 0) / 4000, 0.1531, delta=0.03)

    def test_sin_ruido_aprovechable_es_nulo(self):
        bad = api.circuit_readout_estimate({"0": 2, "1": 8}, {"1": 3, "0": 7})
        self.assertIsNone(bad["simulate_with"])   # 0.8 y 0.7 -> media 0.75 >= 0.5

    def test_lectura_perfecta_da_ceros(self):
        r = api.circuit_readout_estimate({"00": 10}, {"11": 10})
        self.assertEqual(r["simulate_with"]["readout_error_by_qubit"], {"0": 0.0, "1": 0.0})


if __name__ == "__main__":
    unittest.main()
