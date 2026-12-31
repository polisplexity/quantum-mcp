"""circuit_concat: une dos circuitos del mismo ancho, local."""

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
class ConcatMcpTests(unittest.TestCase):
    def test_mcp_une_dos_circuitos_uso_circuit_concat(self):
        a, b = _req(("x", [0])), _req(("cx", [0, 1]))
        tools, err, text = asyncio.run(_call("circuit_concat", {"first": a, "second": b}))
        self.assertIn("circuit_concat", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_names(out["request"]), [("x", [0]), ("cx", [0, 1])])
        self.assertEqual(out["gates"], 2)
        # por separado dejan 01 y 00; unidos x y despues cx dejan 11 (indice 3)
        self.assertEqual((_basis_after(a), _basis_after(b), _basis_after(out["request"])),
                         (1, 0, 3))

    def test_mcp_rechaza_anchos_distintos(self):
        _, err, _ = asyncio.run(_call("circuit_concat", {
            "first": _req(("x", [0])), "second": _req(("x", [0]), qubits=3)}))
        self.assertTrue(err)


class ConcatUnitTests(unittest.TestCase):
    def test_conserva_los_ajustes_del_primero(self):
        out = api.circuit_concat(_req(("h", [0]), seed=7), _req(("x", [1]), seed=99))
        self.assertEqual(out["request"]["seed"], 7)

    def test_con_un_circuito_vacio_devuelve_el_otro(self):
        a = _req(("h", [0]), ("cx", [0, 1]))
        self.assertEqual(_names(api.circuit_concat(a, _req())["request"]), _names(a))
        self.assertEqual(_names(api.circuit_concat(_req(), a)["request"]), _names(a))

    def test_no_modifica_las_entradas(self):
        a, b = _req(("x", [0])), _req(("x", [1]))
        api.circuit_concat(a, b)
        self.assertEqual((_names(a), _names(b)), ([("x", [0])], [("x", [1])]))

    def test_respeta_el_limite_de_puertas(self):
        half = _req(*([("x", [0])] * 65))
        with self.assertRaises(ValueError):
            api.circuit_concat(half, half)

    def test_rechaza_entradas_invalidas(self):
        ok = _req(("x", [0]))
        for bad in (None, {"qubits": 2}, "x"):
            with self.assertRaises(Exception):
                api.circuit_concat(ok, bad)


if __name__ == "__main__":
    unittest.main()
