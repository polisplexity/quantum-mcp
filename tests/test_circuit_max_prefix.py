"""circuit_max_prefix: ¿cuantas puertas iniciales caben en los limites de la persona? Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: h(0) capa 1, cx(0,1) capa 2, x(1) capa 3, cx(0,1) capa 4.
_FOUR = (("h", [0]), ("cx", [0, 1]), ("x", [1]), ("cx", [0, 1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MaxPrefixMcpTests(unittest.TestCase):
    def test_mcp_prefijo_que_cabe_uso_max_prefix(self):
        args = {"request": _req(*_FOUR), "max_two_qubit": 1}
        tools, err, text = asyncio.run(_call("circuit_max_prefix", args))
        self.assertIn("circuit_max_prefix", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["prefix_gates"], out["first_excess"], out["limit"]),
                         (3, 3, "two_qubit"))
        self.assertFalse(out["fits_whole"])
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "cx", "x"])

    def test_mcp_rechaza_limites_invalidos(self):
        for bad in ({"max_depth": True}, {"max_gates": 2.0}, {"max_gates": -1}, {}):
            _, err, _ = asyncio.run(_call("circuit_max_prefix",
                                          {"request": _req(*_FOUR), **bad}))
            self.assertTrue(err, bad)


# Oraculo a mano: t, h, tdg, t -> T acumuladas 1,1,2,3.
_TS = (("t", [0]), ("h", [1]), ("tdg", [0]), ("t", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MaxPrefixTMcpTests(unittest.TestCase):
    def test_mcp_prefijo_con_tope_de_t_uso_prefix_t_count(self):
        tools, err, text = asyncio.run(_call("circuit_max_prefix",
                                             {"request": _req(*_TS), "max_t_count": 2}))
        self.assertIn("circuit_max_prefix", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["prefix_gates"], out["first_excess"], out["limit"]),
                         (3, 3, "t_count"))
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["t", "h", "tdg"])

    def test_mcp_rechaza_tope_t_invalido(self):
        for bad in (True, 1.5, -1):
            _, err, _ = asyncio.run(_call("circuit_max_prefix",
                                          {"request": _req(*_TS), "max_t_count": bad}))
            self.assertTrue(err, bad)


class MaxPrefixTUnitTests(unittest.TestCase):
    def test_tope_cero_corta_en_la_primera_t(self):
        out = api.circuit_max_prefix(_req(*_TS), max_t_count=0)
        self.assertEqual((out["prefix_gates"], out["limit"]), (0, "t_count"))

    def test_todo_cabe_con_tope_amplio_y_el_prefijo_cumple_check_limits(self):
        self.assertTrue(api.circuit_max_prefix(_req(*_TS), max_t_count=3)["fits_whole"])
        out = api.circuit_max_prefix(_req(*_TS), max_t_count=2, max_gates=5)
        self.assertTrue(api.circuit_check_limits(out["request"], max_t_count=2)["fits"])

    def test_sin_t_regresion_otros_limites_intactos(self):
        out = api.circuit_max_prefix(_req(*_FOUR), max_t_count=0, max_two_qubit=1)
        self.assertEqual((out["prefix_gates"], out["limit"]), (3, "two_qubit"))


class MaxPrefixUnitTests(unittest.TestCase):
    def test_limite_de_profundidad(self):
        out = api.circuit_max_prefix(_req(*_FOUR), max_depth=2)
        self.assertEqual((out["prefix_gates"], out["limit"]), (2, "depth"))

    def test_todo_cabe(self):
        out = api.circuit_max_prefix(_req(*_FOUR), max_gates=4, max_depth=4)
        self.assertTrue(out["fits_whole"])
        self.assertEqual((out["prefix_gates"], out["first_excess"], out["limit"]),
                         (4, None, None))

    def test_cero_puertas_si_ni_la_primera_cabe(self):
        out = api.circuit_max_prefix(_req(*_FOUR), max_gates=0)
        self.assertEqual((out["prefix_gates"], out["request"]["gates"]), (0, []))

    def test_el_prefijo_cumple_circuit_check_limits(self):
        out = api.circuit_max_prefix(_req(*_FOUR), max_depth=3, max_two_qubit=1)
        check = api.circuit_check_limits(out["request"], max_depth=3, max_two_qubit=1)
        self.assertTrue(check["fits"])

    def test_sin_limites_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_max_prefix(_req(*_FOUR))

    def test_anunciada(self):
        self.assertIn("circuit_max_prefix", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
