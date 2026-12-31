"""circuit_depth_blame: que puerta suelta, de quitarse, baja la profundidad."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# h(0), x(0), cx(0,1): cadena unica de profundidad 3 en q0.
CHAIN = _req(("h", [0]), ("x", [0]), ("cx", [0, 1]))
# h(0) y h(1) en paralelo: quitar una no baja la profundidad (1).
PARALLEL = _req(("h", [0]), ("h", [1]))


class DepthBlameApiTests(unittest.TestCase):
    def test_cadena_cada_puerta_baja_uno(self):
        out = api.circuit_depth_blame(CHAIN)
        self.assertEqual(out["depth"], 3)
        self.assertEqual([r["index"] for r in out["gates"]], [0, 1, 2])
        self.assertTrue(all(r["reduction"] == 1 and r["depth_without"] == 2 for r in out["gates"]))
        self.assertEqual(out["blame"], 0)

    def test_caminos_paralelos_nadie_es_culpable(self):
        out = api.circuit_depth_blame(PARALLEL)
        self.assertEqual((out["depth"], out["gates"], out["blame"]), (1, [], None))

    def test_puerta_fuera_del_camino_critico_no_aparece(self):
        out = api.circuit_depth_blame(_req(("h", [0]), ("x", [0]), ("h", [1])))
        self.assertEqual([r["index"] for r in out["gates"]], [0, 1])

    def test_rechazos(self):
        with self.assertRaises(ValueError):
            api.circuit_depth_blame(_req(("cx", [0, 5])))
        with self.assertRaises(ValueError):
            api.circuit_depth_blame(_req(*[("h", [0])] * 201))

    def test_regresion_profundidad_como_circuit_resources(self):
        for req in (CHAIN, PARALLEL):
            self.assertEqual(api.circuit_depth_blame(req)["depth"],
                             api.circuit_resources(req)["depth"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DepthBlameMcpTests(unittest.TestCase):
    def test_uso_culpable_profundidad(self):
        tools, err, text = asyncio.run(_call("circuit_depth_blame", {"request": CHAIN}))
        self.assertFalse(err, text)
        self.assertIn("circuit_depth_blame", tools)
        out = json.loads(text)
        self.assertEqual((out["depth"], out["blame"]), (3, 0))
        _, err, text = asyncio.run(_call("circuit_depth_blame", {"request": PARALLEL}))
        self.assertFalse(err, text)
        self.assertIsNone(json.loads(text)["blame"])
        _, err, _ = asyncio.run(_call("circuit_depth_blame", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)
