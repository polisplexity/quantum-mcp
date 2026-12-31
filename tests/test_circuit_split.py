"""circuit_split: un request listo para ejecutar por cada grupo independiente de qubits."""

import unittest

from quantum_mcp import circuit_api as api
from quantum_mcp import circuits


def _req(*gates, qubits=4, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _gates(part):
    return [(g["gate"], g["qubits"]) for g in part["request"]["gates"]]


class SplitTests(unittest.TestCase):
    def test_dos_bells_en_qubits_2_y_3_uso_circuit_split(self):
        # Bell en (0,1) y Bell en (2,3); cada parte se renumera desde 0
        out = api.circuit_split(_req(("h", [0]), ("cx", [0, 1]), ("h", [3]), ("cx", [3, 2])))
        self.assertEqual(out["part_count"], 2)
        self.assertEqual([p["qubits"] for p in out["parts"]], [[0, 1], [2, 3]])
        self.assertEqual(_gates(out["parts"][0]), [("h", [0]), ("cx", [0, 1])])
        self.assertEqual(_gates(out["parts"][1]), [("h", [1]), ("cx", [1, 0])])
        for part in out["parts"]:
            self.assertEqual(part["request"]["qubits"], 2)
            self.assertEqual(part["request"]["shots"], api.circuit_example()["shots"])
            circuits._plan(part["request"])  # cada parte es un request valido
        # control negativo: cx(0,1) y cx(1,2) forman un solo grupo [0,1,2], mas [3]
        joined = api.circuit_split(_req(("cx", [0, 1]), ("cx", [1, 2]), ("x", [3])))
        self.assertEqual(joined["part_count"], 2)
        self.assertEqual(joined["parts"][0]["qubits"], [0, 1, 2])

    def test_ociosos_y_errores_por_qubit_siguen_a_su_grupo(self):
        req = _req(("x", [4]), ("cx", [1, 2]), qubits=5,
                   readout_error_by_qubit={"1": 0.1, "2": 0.2, "4": 0.3, "0": 0.4})
        out = api.circuit_split(req)
        self.assertEqual(out["idle"], [0, 3])
        self.assertEqual([p["qubits"] for p in out["parts"]], [[1, 2], [4]])
        self.assertEqual(out["parts"][0]["request"]["readout_error_by_qubit"],
                         {"0": 0.1, "1": 0.2})
        self.assertEqual(out["parts"][1]["request"]["readout_error_by_qubit"], {"0": 0.3})
        self.assertEqual(sum(p["gate_count"] for p in out["parts"]), 2)

    def test_sin_puertas_y_rechazos(self):
        self.assertEqual(api.circuit_split(_req(qubits=3))["parts"], [])
        for bad in ({}, {**_req(("h", [0])), "qubits": 9}, _req(("h", [7]))):
            with self.assertRaises(ValueError):
                api.circuit_split(bad)

    def test_recorrido_de_las_partes_uso_split_verify(self):
        # x(0) + Bell en (2,3), qubit 1 ocioso: el producto de las partes = circuito completo
        req = _req(("x", [0]), ("h", [2]), ("cx", [2, 3]))
        out = api.circuit_split_verify(req)
        self.assertTrue(out["consistent"])
        self.assertEqual(out["part_count"], 2)
        self.assertEqual(out["idle"], [1])
        self.assertEqual(out["parts"][0]["probabilities"], {"1": 1.0})
        self.assertEqual(sorted(out["probabilities"]), ["0001", "1101"])
        for p in out["probabilities"].values():
            self.assertAlmostEqual(p, 0.5)
        self.assertLess(out["max_difference"], 1e-9)
        # control negativo: un circuito entrelazado (un solo grupo) tambien es consistente
        joined = api.circuit_split_verify(_req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2])))
        self.assertEqual(joined["part_count"], 1)
        self.assertTrue(joined["consistent"])
        self.assertEqual(sorted(joined["probabilities"]), ["0000", "0111"])
        # rechazos como en circuit_split
        with self.assertRaises(ValueError):
            api.circuit_split_verify({})
        self.assertIn("circuit_split_verify", api.circuit_capabilities()["operations"])

    def test_anunciada(self):
        self.assertIn("circuit_split", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
