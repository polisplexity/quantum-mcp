"""circuit_repeat: repite la lista de puertas de un circuito, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from quantum_mcp import circuits
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(request):
    return [(g["gate"], g["qubits"]) for g in request["gates"]]


def _basis_after(request):
    """Indice del estado base al que lleva |0..0> (oraculo exacto, sin simulador)."""
    meta, ins = circuits._plan(request)
    column = api._unitary(ins, meta["qubits"])[0]
    return max(range(len(column)), key=lambda k: abs(column[k]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RepeatMcpTests(unittest.TestCase):
    def test_mcp_repite_el_tramo_uso_circuit_repeat(self):
        # x(0) una vez deja 01 (indice 1); tres veces tambien (impar); dos veces vuelve a 00
        one = _req(("x", [0]))
        tools, err, text = asyncio.run(_call("circuit_repeat", {"request": one, "times": 3}))
        self.assertIn("circuit_repeat", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_names(out["request"]), [("x", [0])] * 3)
        self.assertEqual((out["gates"], out["gates_each"], out["times"]), (3, 1, 3))
        self.assertEqual(_basis_after(out["request"]), 1)
        _, err2, text2 = asyncio.run(_call("circuit_repeat", {"request": one, "times": 2}))
        self.assertFalse(err2, text2)
        self.assertEqual(_basis_after(json.loads(text2)["request"]), 0)

    def test_mcp_rechaza_repeticiones_invalidas(self):
        for times in (0, 129, True, "2"):
            _, err, _ = asyncio.run(_call("circuit_repeat", {
                "request": _req(("x", [0])), "times": times}))
            self.assertTrue(err, times)


class RepeatUnitTests(unittest.TestCase):
    def test_una_vez_es_identidad(self):
        a = _req(("h", [0]), ("cx", [0, 1]), seed=5)
        self.assertEqual(api.circuit_repeat(a, 1)["request"], a)

    def test_conserva_ajustes_y_orden(self):
        out = api.circuit_repeat(_req(("h", [0]), ("cx", [0, 1]), seed=7), 2)
        self.assertEqual(out["request"]["seed"], 7)
        self.assertEqual(_names(out["request"]), [("h", [0]), ("cx", [0, 1])] * 2)

    def test_circuito_vacio_sigue_vacio(self):
        out = api.circuit_repeat(_req(), 50)
        self.assertEqual((out["request"]["gates"], out["gates"]), ([], 0))

    def test_no_modifica_la_entrada(self):
        a = _req(("x", [0]))
        api.circuit_repeat(a, 4)
        self.assertEqual(_names(a), [("x", [0])])

    def test_respeta_el_limite_de_puertas(self):
        api.circuit_repeat(_req(("x", [0]), ("x", [1])), 64)  # 128 exactas: valido
        with self.assertRaises(ValueError):
            api.circuit_repeat(_req(("x", [0]), ("x", [1])), 65)

    def test_rechaza_veces_y_entradas_invalidas(self):
        ok = _req(("x", [0]))
        for bad in (0, -1, 129, True, 2.0, "2", None):
            with self.assertRaises(ValueError):
                api.circuit_repeat(ok, bad)
        for bad in (None, {"qubits": 2}, "x"):
            with self.assertRaises(Exception):
                api.circuit_repeat(bad, 2)


if __name__ == "__main__":
    unittest.main()
