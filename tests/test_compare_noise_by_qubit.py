"""circuit_compare_noise con readout_error_by_qubit. Simulacion local, sin hardware."""

import unittest

from quantum_mcp import circuit_api

X01 = [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]


def _req(**extra):
    return {"schema_version": 1, "qubits": 2, "gates": X01, "shots": 4000, "seed": 7,
            "readout_error": 0.0, **extra}


class CompareNoiseByQubitTests(unittest.TestCase):
    def test_uso_comparar_ruido_por_qubit(self):
        # Oraculo a mano: |11>, global 0.05 pero qubit 0 con 0.2 -> P(10)=0.2*0.95=0.19,
        # P(11)=0.8*0.95=0.76, P(00)=0.2*0.05=0.01, P(01)=0.8*0.05=0.04. Ideal: 11 siempre.
        out = circuit_api.circuit_compare_noise(
            _req(), 0.05, readout_error_by_qubit={"0": 0.2})
        self.assertEqual(out["ideal"]["counts"], {"11": 4000})
        self.assertEqual(out["noisy"]["readout_error_by_qubit"], {"0": 0.2})
        n = out["noisy"]["counts"]
        self.assertAlmostEqual(n.get("11", 0) / 4000, 0.76, delta=0.04)
        self.assertAlmostEqual(n.get("10", 0) / 4000, 0.19, delta=0.04)
        # sin el campo: q0 usa el global 0.05 -> P(11)=0.9025, distinto del caso por qubit
        base = circuit_api.circuit_compare_noise(_req(), 0.05)
        self.assertNotIn("readout_error_by_qubit", base["noisy"])
        self.assertGreater(base["noisy"]["counts"]["11"], n["11"])

    def test_el_campo_en_la_solicitud_no_ensucia_el_lado_ideal(self):
        out = circuit_api.circuit_compare_noise(
            _req(readout_error_by_qubit={"0": 0.5}), 0.05)
        self.assertEqual(out["ideal"]["counts"], {"11": 4000})
        self.assertNotIn("readout_error_by_qubit", out["noisy"])

    def test_negativos(self):
        for kwargs in ({"readout_error_by_qubit": {"2": 0.1}},
                       {"readout_error_by_qubit": {"0": 0.6}},
                       {"readout_error_by_qubit": {}},
                       {"readout_error_by_qubit": {"0": 0.1}, "readout_error_one": 0.1},
                       {"readout_error_by_qubit": {"0": 0.5}, "correct_readout": True}):  # corregir con 0.1 ya vale desde quantum-269
            with self.assertRaises(ValueError, msg=str(kwargs)):
                circuit_api.circuit_compare_noise(_req(), 0.05, **kwargs)


if __name__ == "__main__":
    unittest.main()
