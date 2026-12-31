"""Ruido de lectura por qubit (readout_error_by_qubit) en circuit_simulate. Simulacion local."""

import unittest

from quantum_mcp import circuit_api, circuits

X01 = [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]


def _req(**extra):
    return {"schema_version": 1, "qubits": 2, "gates": X01, "shots": 4000, "seed": 7,
            "readout_error": 0.0, **extra}


class ReadoutByQubitTests(unittest.TestCase):
    def test_uso_ruido_lectura_por_qubit(self):
        # Oraculo a mano: |11> con solo el qubit 0 ruidoso (p=0.2) -> P(10)=0.2, P(11)=0.8.
        expected = circuits._readout([0.0, 0.0, 0.0, 1.0], 2, 0.0, None, {"0": 0.2})
        # indice = valor binario; bit 0 (derecha) flipa: estados 10 (=2) y 11 (=3)
        self.assertAlmostEqual(expected[2], 0.2)
        self.assertAlmostEqual(expected[3], 0.8)
        self.assertAlmostEqual(expected[0] + expected[1], 0.0)
        # camino real por el simulador local (worker), mismo oraculo estadistico
        out = circuit_api.circuit_simulate(_req(readout_error_by_qubit={"0": 0.2}))
        counts = out["counts"]
        self.assertEqual(set(counts) - {"10", "11"}, set())      # el qubit 1 nunca falla
        self.assertAlmostEqual(counts["10"] / 4000, 0.2, delta=0.04)
        self.assertEqual(out["readout_error_by_qubit"], {"0": 0.2})
        self.assertEqual(out["execution_kind"], "noisy-simulation")
        # sin ruido por qubit el mismo circuito es determinista
        ideal = circuit_api.circuit_simulate(_req())
        self.assertEqual(ideal["counts"], {"11": 4000})

    def test_por_qubit_reemplaza_el_global_solo_en_su_qubit(self):
        r = circuits._readout([0.0, 0.0, 0.0, 1.0], 2, 0.1, None, {"1": 0.0})
        # qubit 1 sin error; qubit 0 con 0.1 global
        self.assertAlmostEqual(r[3], 0.9)
        self.assertAlmostEqual(r[2], 0.1)

    def test_validacion_rechaza_entradas_invalidas(self):
        for bad in ({"2": 0.1}, {"-1": 0.1}, {"01": 0.1}, {"a": 0.1}, {0: 0.1},
                    {"0": 0.51}, {"0": -0.1}, {"0": True}, {"0": "0.1"}, {}, [0.1, 0.1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                circuits.prepare(_req(readout_error_by_qubit=bad))
        with self.assertRaises(ValueError):
            circuits.prepare(_req(readout_error_by_qubit={"0": 0.1}, readout_error_one=0.1))

    def test_regresion_sin_campo_no_cambia_metadatos(self):
        meta = circuits.prepare(_req(readout_error_one=0.2))
        self.assertNotIn("readout_error_by_qubit", meta)
        self.assertEqual(meta["readout_error_one"], 0.2)

    def test_capacidades_anuncian_el_campo(self):
        self.assertIn("readout_error_by_qubit", circuit_api.circuit_capabilities()["noise"])


if __name__ == "__main__":
    unittest.main()
