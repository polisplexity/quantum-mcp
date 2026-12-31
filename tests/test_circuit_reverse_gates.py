"""circuit_reverse_gates: escribe las puertas en orden inverso, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


HZX = (("h", [0]), ("z", [0]), ("x", [1]), ("cx", [0, 1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ReverseMcpTests(unittest.TestCase):
    def test_mcp_invierte_el_orden_uso_circuit_reverse_gates(self):
        tools, err, text = asyncio.run(_call("circuit_reverse_gates", {"request": _req(*HZX)}))
        self.assertIn("circuit_reverse_gates", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["cx", "x", "z", "h"])
        self.assertEqual(out["request"]["gates"][0]["qubits"], [0, 1])
        self.assertEqual(out["gates"], 4)

    def test_mcp_rechaza_circuito_vacio(self):
        _, err, _ = asyncio.run(_call("circuit_reverse_gates", {"request": _req()}))
        self.assertTrue(err)


class ReverseUnitTests(unittest.TestCase):
    def test_invertir_dos_veces_devuelve_el_original(self):
        a = _req(*HZX)
        once = api.circuit_reverse_gates(a)["request"]
        self.assertNotEqual(once["gates"], a["gates"])
        self.assertEqual(api.circuit_reverse_gates(once)["request"]["gates"], a["gates"])

    def test_con_puertas_autoinversas_es_el_inverso(self):
        a = _req(*HZX)
        rev = api.circuit_reverse_gates(a)["request"]
        self.assertEqual(rev["gates"], api.circuit_inverse(a)["request"]["gates"])
        self.assertTrue(api.circuit_equivalent(rev, api.circuit_inverse(a)["request"])
                        ["equivalent"])

    def test_s_no_se_convierte_en_sdg_y_no_es_el_adjunto(self):
        a = _req(("s", [0]), ("h", [0]))
        rev = api.circuit_reverse_gates(a)["request"]
        self.assertEqual([g["gate"] for g in rev["gates"]], ["h", "s"])

    def test_conserva_ajustes_y_no_muta_la_entrada(self):
        a = _req(*HZX, shots=77, seed=5)
        before = json.dumps(a)
        out = api.circuit_reverse_gates(a)
        self.assertEqual((out["request"]["shots"], out["request"]["seed"]), (77, 5))
        self.assertEqual(json.dumps(a), before)

    def test_circuito_vacio_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_reverse_gates(_req())

    def test_se_anuncia_en_capabilities(self):
        self.assertIn("circuit_reverse_gates", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
