"""circuit_swap_gates: intercambia dos puertas por indice, local."""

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
class SwapMcpTests(unittest.TestCase):
    def test_mcp_intercambia_dos_puertas_uso_circuit_swap_gates(self):
        tools, err, text = asyncio.run(_call("circuit_swap_gates", {
            "request": _req(*HZX), "first": 2, "second": 3}))
        self.assertIn("circuit_swap_gates", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "z", "cx", "x"])
        self.assertEqual(out["request"]["gates"][2]["qubits"], [0, 1])
        self.assertEqual(out["gates"], 4)

    def test_mcp_rechaza_indices_invalidos(self):
        malos = [(0, 0), (0, 4), (-1, 1), (True, 1), ("0", 1), (0, 1.0)]
        for first, second in malos:
            _, err, _ = asyncio.run(_call("circuit_swap_gates", {
                "request": _req(*HZX), "first": first, "second": second}))
            self.assertTrue(err, (first, second))


class SwapUnitTests(unittest.TestCase):
    def test_intercambiar_dos_veces_devuelve_el_original(self):
        a = _req(*HZX)
        once = api.circuit_swap_gates(a, 0, 3)["request"]
        self.assertNotEqual(once["gates"], a["gates"])
        self.assertEqual(api.circuit_swap_gates(once, 3, 0)["request"]["gates"], a["gates"])

    def test_conserva_ajustes_y_no_muta_la_entrada(self):
        a = _req(*HZX, shots=77, seed=5)
        before = json.dumps(a)
        out = api.circuit_swap_gates(a, 1, 2)
        self.assertEqual((out["request"]["shots"], out["request"]["seed"]), (77, 5))
        self.assertEqual(json.dumps(a), before)

    def test_circuito_vacio_o_un_indice_fuera_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_swap_gates(_req(), 0, 1)
        with self.assertRaises(ValueError):
            api.circuit_swap_gates(_req(*HZX), 0, 9)

    def test_puertas_que_no_conmutan_dan_otro_circuito(self):
        a = _req(("h", [0]), ("cx", [0, 1]))
        b = api.circuit_swap_gates(a, 0, 1)["request"]
        self.assertFalse(api.circuit_equivalent(a, b)["equivalent"])

    def test_anunciada_en_capabilities(self):
        self.assertIn("circuit_swap_gates", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
