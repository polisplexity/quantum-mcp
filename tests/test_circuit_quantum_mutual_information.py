"""circuit_quantum_mutual_information: informacion mutua cuantica exacta entre dos qubits."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

GHZ = (("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]))
BELL = (("h", [0]), ("cx", [0, 1]))


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _mi(gates, a, b, qubits=3):
    return api.circuit_quantum_mutual_information(_req(*gates, qubits=qubits), a, b)


class MutualInformationApiTests(unittest.TestCase):
    def test_bell_da_dos_bits(self):
        out = _mi(BELL, 0, 1, qubits=2)
        self.assertEqual(out["mutual_information_bits"], 2.0)
        self.assertTrue(out["correlated"])

    def test_ghz_solo_correlacion_clasica(self):
        for a, b in ((0, 1), (0, 2), (1, 2)):
            self.assertEqual(_mi(GHZ, a, b)["mutual_information_bits"], 1.0, (a, b))

    def test_producto_da_cero(self):
        out = _mi((("h", [0]), ("x", [2])), 0, 2)
        self.assertEqual(out["mutual_information_bits"], 0.0)
        self.assertFalse(out["correlated"])

    def test_simetrica(self):
        self.assertEqual(_mi(GHZ, 0, 2)["mutual_information_bits"],
                         _mi(GHZ, 2, 0)["mutual_information_bits"])

    def test_bell_dentro_de_tres_qubits(self):
        # q0-q1 en Bell y q2 libre: q2 no se correlaciona con nadie
        self.assertEqual(_mi(BELL, 0, 1)["mutual_information_bits"], 2.0)
        self.assertEqual(_mi(BELL, 1, 2)["mutual_information_bits"], 0.0)

    def test_entradas_invalidas(self):
        req = _req(*GHZ)
        for a, b in ((0, 0), (-1, 1), (0, 3), (True, 1), ("0", 1), (0.0, 1)):
            with self.assertRaises(ValueError, msg=repr((a, b))):
                api.circuit_quantum_mutual_information(req, a, b)

    def test_anunciada(self):
        self.assertIn("circuit_quantum_mutual_information", json.dumps(api.circuit_capabilities()))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MutualInformationMcpTests(unittest.TestCase):
    def test_uso_informacion_mutua_cuantica(self):
        tool = "circuit_quantum_mutual_information"
        bell = _ok(tool, {"request": _req(*BELL), "qubit_a": 0, "qubit_b": 1})
        self.assertEqual(bell["mutual_information_bits"], 2.0)
        ghz = _ok(tool, {"request": _req(*GHZ), "qubit_a": 0, "qubit_b": 2})
        self.assertEqual(ghz["mutual_information_bits"], 1.0)
        # Control: el par GHZ no esta entrelazado por si solo (entropia conjunta 1 = clasica).
        self.assertEqual(ghz["entropy_ab_bits"], 1.0)
        # Entrada invalida rechazada por el servidor.
        _, err, _ = asyncio.run(_call(tool, {"request": _req(*GHZ), "qubit_a": 1,
                                             "qubit_b": 1}))
        self.assertTrue(err)
