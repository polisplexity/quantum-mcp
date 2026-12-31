"""circuit_canonical: orden canonico de puertas, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api, circuits
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# mismo circuito escrito en dos ordenes: h2 y h0 son independientes
A = _req(("h", [2]), ("h", [0]), ("cx", [0, 1]))
B = _req(("h", [0]), ("h", [2]), ("cx", [0, 1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CanonicalMcpTests(unittest.TestCase):
    def test_mcp_dos_ordenes_dan_la_misma_forma_uso_canonical_order(self):
        tools, err, text_a = asyncio.run(_call("circuit_canonical", {"request": A}))
        self.assertIn("circuit_canonical", tools)
        self.assertFalse(err, text_a)
        _, err, text_b = asyncio.run(_call("circuit_canonical", {"request": B}))
        self.assertFalse(err, text_b)
        out_a, out_b = json.loads(text_a), json.loads(text_b)
        # antes: A y B eran distintos como texto aunque sean el mismo circuito
        self.assertNotEqual(A["gates"], B["gates"])
        self.assertEqual(out_a["request"]["gates"], out_b["request"]["gates"])
        self.assertEqual(out_a["request"]["gates"][0], {"gate": "h", "qubits": [0]})
        self.assertTrue(out_a["changed"])
        self.assertFalse(out_b["changed"])

    def test_mcp_rechaza_puerta_fuera_de_rango(self):
        _, err, _ = asyncio.run(_call("circuit_canonical", {"request": _req(("h", [9]))}))
        self.assertTrue(err)


class CanonicalUnitTests(unittest.TestCase):
    def test_unitaria_conservada(self):
        out = api.circuit_canonical(A)["request"]
        self.assertTrue(api.circuit_equivalent(A, out)["equivalent"])

    def test_puertas_que_comparten_qubit_no_se_reordenan(self):
        chain = _req(("h", [0]), ("cx", [0, 1]), ("h", [0]), ("h", [2]))
        out = api.circuit_canonical(chain)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "h", "cx", "h"])
        # h0 -> cx -> h0 mantienen su orden relativo
        self.assertEqual(out["order"], [0, 3, 1, 2])
        self.assertTrue(api.circuit_equivalent(chain, out["request"])["equivalent"])

    def test_idempotente_y_conserva_ajustes(self):
        req = _req(("h", [2]), ("h", [0]), shots=77, seed=5)
        once = api.circuit_canonical(req)
        twice = api.circuit_canonical(once["request"])
        self.assertEqual(once["request"], twice["request"])
        self.assertFalse(twice["changed"])
        self.assertEqual((once["request"]["shots"], once["request"]["seed"]), (77, 5))

    def test_circuito_sin_puertas(self):
        out = api.circuit_canonical(_req())
        self.assertEqual((out["order"], out["changed"], out["depth"]), ([], False, 0))

    def test_entradas_invalidas(self):
        for bad in ({"qubits": 2}, "x", _req(("h", [9]))):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_canonical(bad)

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_canonical", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
