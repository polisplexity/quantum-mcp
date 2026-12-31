"""circuit_entangling_layers: capas de puertas multiqubit, estatico y local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class EntanglingLayersApiTests(unittest.TestCase):
    def test_cx_disjuntas_comparten_capa(self):
        out = api.circuit_entangling_layers(_req(("cx", [0, 1]), ("cx", [2, 3])))
        self.assertEqual((out["entangling_count"], out["entangling_depth"]), (2, 1))
        self.assertEqual(out["layers"], [{"layer": 1, "gates": [0, 1], "pairs": [[0, 1], [2, 3]]}])

    def test_cadena_y_monoqubit_no_cuenta(self):
        out = api.circuit_entangling_layers(
            _req(("h", [0]), ("cx", [0, 1]), ("t", [1]), ("cx", [1, 2]), ("cz", [3, 2])))
        self.assertEqual(out["entangling_depth"], 3)
        self.assertEqual([layer["gates"] for layer in out["layers"]], [[1], [3], [4]])
        self.assertEqual(out["layers"][2]["pairs"], [[2, 3]])

    def test_coherente_con_validate(self):
        req = _req(("cx", [0, 1]), ("h", [2]), ("cx", [1, 2]), ("ccx", [0, 1, 3]))
        out = api.circuit_entangling_layers(req)
        res = api.circuit_validate(req)["resources"]
        self.assertEqual(out["entangling_depth"], res["entangling_depth"])
        self.assertEqual(out["entangling_count"], res["multi_qubit_gates"])

    def test_sin_multiqubit_y_entrada_invalida(self):
        out = api.circuit_entangling_layers(_req(("h", [0]), ("x", [1])))
        self.assertEqual((out["entangling_depth"], out["layers"]), (0, []))
        with self.assertRaises(ValueError):
            api.circuit_entangling_layers({"qubits": 2})


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class EntanglingLayersMcpTests(unittest.TestCase):
    def test_uso_capas_entrelazantes(self):
        req = _req(("h", [0]), ("cx", [0, 1]), ("cx", [2, 3]), ("cx", [1, 2]))
        out = _ok("circuit_entangling_layers", {"request": req})
        self.assertEqual(out["entangling_depth"], 2)
        self.assertEqual([layer["gates"] for layer in out["layers"]], [[1, 2], [3]])
        self.assertIn("circuit_entangling_layers", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_entangling_layers", {"request": {"qubits": 2}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
