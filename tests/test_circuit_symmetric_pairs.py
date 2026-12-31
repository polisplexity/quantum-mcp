"""circuit_symmetric_pairs: pares de qubits intercambiables y sus grupos."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


FAN = _req(("cx", [0, 1]), ("cx", [0, 2]))


class SymmetricPairsApiTests(unittest.TestCase):
    def test_abanico_solo_simetrico_en_los_objetivos(self):
        out = api.circuit_symmetric_pairs(FAN)
        self.assertEqual((out["pairs"], out["groups"], out["checked"]), ([[1, 2]], [[1, 2]], 3))

    def test_hadamard_en_todos_forma_un_grupo(self):
        out = api.circuit_symmetric_pairs(_req(("h", [0]), ("h", [1]), ("h", [2])))
        self.assertEqual(out["pairs"], [[0, 1], [0, 2], [1, 2]])
        self.assertEqual(out["groups"], [[0, 1, 2]])

    def test_sin_simetria(self):
        out = api.circuit_symmetric_pairs(_req(("cx", [0, 1])))
        self.assertEqual((out["pairs"], out["groups"]), ([], []))

    def test_dos_grupos_y_qubits_ociosos(self):
        req = _req(("h", [0]), ("h", [1]), ("x", [2]), ("x", [3]), ("t", [4]), qubits=6)
        out = api.circuit_symmetric_pairs(req)
        self.assertEqual(out["groups"], [[0, 1], [2, 3]])
        self.assertNotIn(5, [q for g in out["groups"] for q in g])

    def test_coincide_con_comprobacion_par_a_par(self):
        for req in (FAN, _req(("h", [0]), ("cz", [1, 2]))):
            expected = [[a, b] for a in range(3) for b in range(a + 1, 3)
                        if api.circuit_is_symmetric(req, a, b)["symmetric"]]
            self.assertEqual(api.circuit_symmetric_pairs(req)["pairs"], expected)

    def test_demasiados_qubits_tocados_se_rechaza(self):
        req = _req(*[("h", [q]) for q in range(7)], qubits=7)
        with self.assertRaises(ValueError):
            api.circuit_symmetric_pairs(req)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SymmetricPairsMcpTests(unittest.TestCase):
    def test_uso_pares_simetricos(self):
        tools, err, text = asyncio.run(_call("circuit_symmetric_pairs", {"request": FAN}))
        self.assertFalse(err, text)
        self.assertIn("circuit_symmetric_pairs", tools)
        out = json.loads(text)
        self.assertEqual((out["pairs"], out["groups"]), ([[1, 2]], [[1, 2]]))
        _, err, _ = asyncio.run(_call("circuit_symmetric_pairs", {"request": {"qubits": 0}}))
        self.assertTrue(err)
