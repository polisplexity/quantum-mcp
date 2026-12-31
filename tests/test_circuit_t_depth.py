"""circuit_t_depth: profundidad T (cadena mas larga de t/tdg), estatica y local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class TDepthApiTests(unittest.TestCase):
    def test_t_en_paralelo_comparten_capa(self):
        out = api.circuit_t_depth(_req(("t", [0]), ("t", [1])))
        self.assertEqual((out["t_count"], out["t_depth"]), (2, 1))
        self.assertEqual(out["t_layers"], [[0, 1]])

    def test_cx_encadena_las_t(self):
        out = api.circuit_t_depth(_req(("t", [0]), ("cx", [0, 1]), ("tdg", [1])))
        self.assertEqual((out["t_count"], out["t_depth"]), (2, 2))
        self.assertEqual(out["t_layers"], [[0], [2]])

    def test_clifford_puro_y_vacio_dan_cero(self):
        out = api.circuit_t_depth(_req(("h", [0]), ("cx", [0, 1]), ("s", [1])))
        self.assertEqual((out["t_count"], out["t_depth"], out["t_layers"]), (0, 0, []))
        self.assertEqual(api.circuit_t_depth(_req())["t_depth"], 0)

    def test_consistente_con_resources_y_no_mayor_que_t_count(self):
        req = _req(("t", [0]), ("h", [1]), ("t", [1]), ("cx", [0, 1]), ("t", [0]))
        out = api.circuit_t_depth(req)
        self.assertEqual(out["t_count"], api.circuit_resources(req)["t_count"])
        self.assertEqual(out["t_depth"], 2)
        self.assertLessEqual(out["t_depth"], out["t_count"])

    def test_entrada_invalida(self):
        with self.assertRaises(ValueError):
            api.circuit_t_depth({"qubits": 2})


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class TDepthMcpTests(unittest.TestCase):
    def test_uso_profundidad_t(self):
        req = _req(("t", [0]), ("cx", [0, 1]), ("tdg", [1]), ("t", [0]))
        out = _ok("circuit_t_depth", {"request": req})
        self.assertEqual((out["t_count"], out["t_depth"]), (3, 2))
        self.assertEqual(out["t_layers"], [[0], [2, 3]])
        par = _ok("circuit_t_depth", {"request": _req(("t", [0]), ("t", [1]))})
        self.assertEqual(par["t_depth"], 1)
        self.assertIn("circuit_t_depth", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_t_depth", {"request": {"qubits": 2}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
