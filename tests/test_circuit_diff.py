"""circuit_diff: diferencia puerta a puerta entre dos circuitos, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


A = _req(("h", [0]), ("cx", [0, 1]), ("t", [1]))
B = _req(("h", [0]), ("cz", [0, 1]), ("t", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DiffMcpTests(unittest.TestCase):
    def test_mcp_localiza_la_puerta_cambiada_uso_circuit_diff(self):
        tools, err, text = asyncio.run(_call("circuit_diff", {"first": A, "second": B}))
        self.assertIn("circuit_diff", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: dos circuitos casi iguales solo se podian comparar a ojo
        self.assertFalse(out["identical"])
        self.assertEqual((out["common_prefix"], out["common_suffix"], out["first_difference"]),
                         (1, 1, 1))
        self.assertEqual(out["changed"]["first"], [{"index": 1, "gate": "cx", "qubits": [0, 1]}])
        self.assertEqual(out["changed"]["second"], [{"index": 1, "gate": "cz", "qubits": [0, 1]}])
        self.assertEqual(out["count_delta"], {"cx": -1, "cz": 1})

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(_call("circuit_diff", {"first": A, "second": _req(("t", [9]))}))
        self.assertTrue(err)


class DiffUnitTests(unittest.TestCase):
    def test_identicos(self):
        out = api.circuit_diff(A, A)
        self.assertTrue(out["identical"])
        self.assertIsNone(out["first_difference"])
        self.assertEqual((out["common_prefix"], out["common_suffix"], out["count_delta"]),
                         (3, 0, {}))
        self.assertEqual(out["changed"], {"first": [], "second": []})

    def test_puerta_extra_al_final(self):
        out = api.circuit_diff(A, _req(*[(g["gate"], g["qubits"]) for g in A["gates"]],
                                       ("s", [2])))
        self.assertEqual((out["first_difference"], out["common_prefix"], out["common_suffix"]),
                         (3, 3, 0))
        self.assertEqual(out["changed"]["second"], [{"index": 3, "gate": "s", "qubits": [2]}])
        self.assertEqual(out["count_delta"], {"s": 1})

    def test_mismas_puertas_distinto_orden_no_es_identico(self):
        x = _req(("h", [0]), ("x", [1]))
        y = _req(("x", [1]), ("h", [0]))
        out = api.circuit_diff(x, y)
        self.assertFalse(out["identical"])
        self.assertEqual(out["count_delta"], {})
        self.assertEqual(out["first_difference"], 0)

    def test_distinto_numero_de_qubits_no_es_identico(self):
        out = api.circuit_diff(_req(("h", [0]), qubits=2), _req(("h", [0]), qubits=3))
        self.assertFalse(out["identical"])
        self.assertFalse(out["same_qubits"])
        self.assertIsNone(out["first_difference"])

    def test_prefijo_y_sufijo_no_se_solapan(self):
        out = api.circuit_diff(_req(("x", [0]), ("x", [0])), _req(("x", [0])))
        self.assertEqual(out["common_prefix"] + out["common_suffix"], 1)

    def test_entradas_invalidas(self):
        for bad in ({"qubits": 2}, "x", _req(("t", [9]))):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_diff(A, bad)

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_diff", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
