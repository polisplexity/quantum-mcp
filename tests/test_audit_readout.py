# test_audit_readout.py
# Pruebas de la herramienta auxiliar de lectura (origen: revisión quantum-76).
# Corrección de las dos aserciones sintéticas rechazadas en quantum-76: con
# los dos qubits seleccionados la proyección es una permutación de etiquetas,
# así que ninguna masa se combina. La masa del índice 3 (11) queda en su
# propia etiqueta y las otras tres se verifican una a una, sin sumar.
import os, sys, unittest, math

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
from audit_readout import project, audit

H2 = {"0": 0.1, "1": 0.4, "2": 0.3, "3": 0.2}

class TestProject(unittest.TestCase):
    def test_index1_readout_01(self):
        # Orden [0,1]: el índice j se presenta con su binario natural.
        # j=1 (q0=1,q1=0) -> "01"; j=2 -> "10"; j=3 -> "11".
        result = project(H2, 2, [0, 1])
        self.assertEqual(set(result), {"00", "01", "10", "11"})
        self.assertEqual(result["00"], H2["0"])
        self.assertEqual(result["01"], H2["1"])
        self.assertEqual(result["10"], H2["2"])
        self.assertEqual(result["11"], H2["3"])
        self.assertAlmostEqual(sum(result.values()), 1.0, places=15)

    def test_index1_readout_10(self):
        # Orden [1,0]: j=1 (q1=0,q0=1) -> "10"; j=2 (q1=1,q0=0) -> "01";
        # j=3 conserva su masa en "11" y j=0 en "00".
        result = project(H2, 2, [1, 0])
        self.assertEqual(set(result), {"00", "01", "10", "11"})
        self.assertEqual(result["10"], H2["1"])
        self.assertEqual(result["00"], H2["0"])
        self.assertEqual(result["01"], H2["2"])
        self.assertEqual(result["11"], H2["3"])
        self.assertAlmostEqual(sum(result.values()), 1.0, places=15)

    def test_width_single_qubit(self):
        result = project(H2, 2, [0])
        self.assertIn("0", result)
        self.assertIn("1", result)
        self.assertEqual(len(result), 2)
        self.assertAlmostEqual(result["0"], H2["0"] + H2["2"], places=15)
        self.assertAlmostEqual(result["1"], H2["1"] + H2["3"], places=15)

    def test_accumulation_zero_states_preserved(self):
        h = {"0": 0.5, "1": 0.5, "2": 0.0, "3": 0.0}
        result = project(h, 2, [0, 1])
        self.assertIn("10", result)
        self.assertEqual(result["10"], 0.0)
        self.assertEqual(result["11"], 0.0)

    def test_no_mutation(self):
        import copy
        h = copy.deepcopy(H2)
        project(h, 2, [0, 1])
        self.assertEqual(h, H2)

    def test_duplicate_readout_raises(self):
        with self.assertRaises(ValueError):
            project(H2, 2, [0, 0])

    def test_missing_key_raises(self):
        h = {"0": 0.5, "1": 0.5, "2": 0.0}
        with self.assertRaises(ValueError):
            project(h, 2, [0, 1])

    def test_bool_value_raises(self):
        h = {"0": True, "1": 0.5, "2": 0.25, "3": 0.25}
        with self.assertRaises(TypeError):
            project(h, 2, [0, 1])

    def test_bool_qubits_raises(self):
        with self.assertRaises(TypeError):
            project(H2, True, [0])

    def test_qubits_out_of_range(self):
        with self.assertRaises(ValueError):
            project(H2, 4, [0])

    def test_sum_not_one_raises(self):
        h = {"0": 0.5, "1": 0.5, "2": 0.5, "3": 0.0}
        with self.assertRaises(ValueError):
            project(h, 2, [0, 1])

class TestAudit(unittest.TestCase):
    def _make_doc(self, h, qubits, readout, ref, probs, name="c1"):
        return {"cases": [{"name": name, "request": {"qubits": qubits, "readout": readout},
                           "histogram": h, "probabilities": probs, "reference": ref}]}

    def test_valid_case(self):
        from audit_readout import project as p
        ref = p(H2, 2, [0, 1])
        doc = self._make_doc(H2, 2, [0, 1], ref, dict(ref))
        out = audit(doc)
        self.assertEqual(len(out["cases"]), 1)
        self.assertAlmostEqual(out["max_abs_error"], 0.0, places=15)

    def test_duplicate_name_raises(self):
        from audit_readout import project as p
        ref = p(H2, 2, [0, 1])
        doc = {"cases": [
            {"name": "x", "request": {"qubits": 2, "readout": [0, 1]},
             "histogram": H2, "probabilities": dict(ref), "reference": dict(ref)},
            {"name": "x", "request": {"qubits": 2, "readout": [0, 1]},
             "histogram": H2, "probabilities": dict(ref), "reference": dict(ref)},
        ]}
        with self.assertRaises(ValueError):
            audit(doc)

    def test_incompatible_reference_raises(self):
        from audit_readout import project as p
        ref = p(H2, 2, [0, 1])
        bad_ref = dict(ref)
        bad_ref["00"] = bad_ref["00"] + 0.1
        doc = self._make_doc(H2, 2, [0, 1], bad_ref, dict(ref))
        with self.assertRaises(ValueError):
            audit(doc)

    def test_incompatible_probabilities_raises(self):
        from audit_readout import project as p
        ref = p(H2, 2, [0, 1])
        bad_probs = dict(ref)
        bad_probs["01"] = bad_probs["01"] + 0.1
        doc = self._make_doc(H2, 2, [0, 1], dict(ref), bad_probs)
        with self.assertRaises(ValueError):
            audit(doc)

    def test_states_and_global_fields(self):
        from audit_readout import project as p
        ref = p(H2, 2, [0])
        doc = self._make_doc(H2, 2, [0], dict(ref), dict(ref))
        out = audit(doc)
        self.assertIn("states", out)
        self.assertIn("max_abs_error", out)
        self.assertEqual(out["states"], sorted(ref.keys()))

if __name__ == "__main__":
    unittest.main(verbosity=0)
