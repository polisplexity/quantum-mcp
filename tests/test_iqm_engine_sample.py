"""iqm_engine.sample: simulador ideal de dos cables sin el SDK de IQM (circuito de dobles).

Oraculo escrito a mano. El circuito es Ry_a(2*pi*t) , Ry_b(-pi/2) , CZ , Ry_b(+pi/2) con indice 2a+b:
 - t=0: b queda en (|0>-|1>)/sqrt2, CZ no actua (a=0), la vuelta deja |0> -> p(00)=1.
 - t=1/2 (angle_eighths=4): a pasa a |1>; CZ cambia el signo de |11>, b queda en |1> -> p(11)=1.
   (cos(pi/2)~6e-17 deja p~4e-33 en otros estados; el recorte de 1e-28 debe dejarlos en cero exacto.)
 - t=1/4 (angle_eighths=2): a=(|0>+|1>)/sqrt2, b sigue a -> Bell (|00>+|11>)/sqrt2.
Simulacion ideal local de NumPy: sin hardware ni proveedores.
"""

from types import SimpleNamespace
import unittest

from quantum_mcp import iqm_api
from quantum_mcp.iqm_engine import sample

LABELS = ("00", "01", "10", "11")


def circuit(eighths, gate="cz"):
    spec = iqm_api.expected_circuit({"angle_eighths": eighths, "gate": gate})
    return SimpleNamespace(instructions=[
        SimpleNamespace(name=i["name"], qubits=tuple(i["qubits"]), args=i["args"])
        for i in spec["instructions"]])


class IqmSampleTests(unittest.TestCase):
    def test_zero_rotation_stays_in_00(self):
        probs, counts = sample(circuit(0), 100, 1)
        self.assertEqual(probs, {"00": 1.0, "01": 0.0, "10": 0.0, "11": 0.0})
        self.assertEqual(counts, {"00": 100, "01": 0, "10": 0, "11": 0})

    def test_half_turn_lands_in_11_and_clips_rounding_noise(self):
        probs, counts = sample(circuit(4), 50, 7)
        self.assertEqual(probs, {"00": 0.0, "01": 0.0, "10": 0.0, "11": 1.0})
        self.assertEqual(counts["11"], 50)

    def test_quarter_turn_is_a_bell_state(self):
        probs, counts = sample(circuit(2), 1000, 3)
        self.assertAlmostEqual(probs["00"], .5, places=12)
        self.assertAlmostEqual(probs["11"], .5, places=12)
        self.assertEqual((probs["01"], probs["10"]), (0.0, 0.0))
        self.assertEqual((counts["01"], counts["10"]), (0, 0))
        self.assertEqual(counts["00"] + counts["11"], 1000)
        self.assertEqual(tuple(probs), LABELS)

    def test_seed_makes_counts_reproducible_and_shots_zero_is_empty(self):
        self.assertEqual(sample(circuit(2), 500, 11), sample(circuit(2), 500, 11))
        _, counts = sample(circuit(2), 0, 11)
        self.assertEqual(sum(counts.values()), 0)

    def test_probabilities_sum_to_one_for_every_eighth(self):
        for eighths in range(0, 9):
            with self.subTest(eighths=eighths):
                probs, counts = sample(circuit(eighths), 64, 5)
                self.assertAlmostEqual(sum(probs.values()), 1.0, places=12)
                self.assertEqual(sum(counts.values()), 64)

    def test_unsupported_instructions_are_refused(self):
        for gate in ("move", "cnot"):
            with self.subTest(gate):
                with self.assertRaises(RuntimeError):
                    sample(circuit(2, gate), 10, 1)
        odd = circuit(2)
        odd.instructions[0].args = {"angle_t": .25, "phase_t": 0.}
        with self.assertRaises(RuntimeError):
            sample(odd, 10, 1)


if __name__ == "__main__":
    unittest.main()
