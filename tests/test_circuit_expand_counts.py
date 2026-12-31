"""circuit_expand_counts: devuelve los bits de qubits ociosos a un histograma compactado."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client
from test_circuit_compact import CIRCUIT


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ExpandCountsMcpTests(unittest.TestCase):
    def test_mcp_recorrido_compactar_simular_expandir_uso_expandir_conteos(self):
        compact = json.loads(asyncio.run(_call("circuit_compact", {"request": CIRCUIT}))[2])
        _, err, text = asyncio.run(_call("circuit_simulate", {"request": compact["request"]}))
        self.assertFalse(err, text)
        counts = json.loads(text)["counts"]
        tools, err, text = asyncio.run(_call("circuit_expand_counts", {
            "counts": counts, "active": compact["active"], "qubits": CIRCUIT["qubits"]}))
        self.assertIn("circuit_expand_counts", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: el histograma compacto tenia 2 bits y no se podia comparar con el de 4 qubits
        self.assertEqual({len(k) for k in counts}, {2})
        self.assertEqual({len(k) for k in out["counts"]}, {4})
        # h(0), cx(0,2): solo 0000 y 0101 (qubits 0 y 2 a 1); qubits 1 y 3 leen 0
        self.assertEqual(set(out["counts"]), {"0000", "0101"})
        self.assertEqual(sum(out["counts"].values()), sum(counts.values()))
        self.assertEqual(out["idle"], [1, 3])

    def test_mcp_rechaza_activos_inconsistentes_y_conteos_no_enteros(self):
        _, err, _ = asyncio.run(_call("circuit_expand_counts", {
            "counts": {"00": 5, "11": 5}, "active": [2, 0], "qubits": 4}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_expand_counts", {
            "counts": {"00": "5"}, "active": [0, 2], "qubits": 4}))
        self.assertTrue(err)


class ExpandCountsUnitTests(unittest.TestCase):
    def test_orden_de_bits_oraculo_manual(self):
        # qubit compacto 0 -> original 1; compacto 1 -> original 3, 4 qubits
        out = api.circuit_expand_counts({"01": 3, "10": 7}, [1, 3], 4)
        self.assertEqual(out["counts"], {"0010": 3, "1000": 7})

    def test_sin_ociosos_no_cambia_nada(self):
        counts = {"00": 4, "11": 6}
        self.assertEqual(api.circuit_expand_counts(counts, [0, 1], 2)["counts"], counts)

    def test_entradas_invalidas(self):
        good = {"00": 1, "11": 1}
        for counts, active, n in ((good, [0], 4), (good, [0, 0], 4), (good, [1, 0], 4),
                                  (good, [0, 4], 4), (good, [0, True], 4), (good, [0, 1], 9),
                                  (good, [0, 1], True), ({}, [0, 1], 4), (good, "01", 4),
                                  ({"00": 1.0}, [0, 1], 4), ({"0": 1, "11": 1}, [0, 1], 4)):
            with self.assertRaises(ValueError, msg=repr((counts, active, n))):
                api.circuit_expand_counts(counts, active, n)

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_expand_counts", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
