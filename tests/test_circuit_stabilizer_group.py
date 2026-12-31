"""circuit_stabilizer_group: grupo estabilizador completo del estado preparado, exacto y local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _pairs(out):
    return [(e["pauli"], e["sign"]) for e in out["elements"]]


class StabilizerGroupApiTests(unittest.TestCase):
    def test_bell_tiene_xx_zz_y_menos_yy(self):
        out = api.circuit_stabilizer_group(_req(("h", [0]), ("cx", [0, 1])))
        self.assertTrue(out["stabilizer_state"])
        self.assertEqual(out["group_size"], 4)
        self.assertEqual(sorted(_pairs(out)), [("XX", 1), ("YY", -1), ("ZZ", 1)])

    def test_estado_base_y_x(self):
        out = api.circuit_stabilizer_group(_req(qubits=2))
        self.assertEqual(sorted(_pairs(out)), [("IZ", 1), ("ZI", 1), ("ZZ", 1)])
        out = api.circuit_stabilizer_group(_req(("x", [0]), qubits=1))
        self.assertEqual(_pairs(out), [("Z", -1)])

    def test_tamano_potencia_de_dos_y_cierre_por_producto(self):
        out = api.circuit_stabilizer_group(
            _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), qubits=3))
        self.assertEqual(out["group_size"], 8)
        self.assertEqual(len(out["elements"]), 7)
        self.assertIn(("XXX", 1), _pairs(out))

    def test_no_estabilizador_se_declara(self):
        out = api.circuit_stabilizer_group(_req(("h", [0]), ("t", [0]), qubits=1))
        self.assertFalse(out["stabilizer_state"])
        self.assertEqual(out["elements"], [])

    def test_entradas_invalidas(self):
        with self.assertRaises(ValueError):
            api.circuit_stabilizer_group(_req(("h", [0]), qubits=5))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class StabilizerGroupMcpTests(unittest.TestCase):
    def test_uso_grupo_estabilizador(self):
        bell = _req(("h", [0]), ("cx", [0, 1]))
        out = _ok("circuit_stabilizer_group", {"request": bell})
        self.assertEqual(sorted(_pairs(out)), [("XX", 1), ("YY", -1), ("ZZ", 1)])
        self.assertEqual(set(_ok("circuit_simulate", {"request": bell})["counts"]),
                         {"00", "11"})
        loose = _ok("circuit_stabilizer_group",
                    {"request": _req(("h", [0]), ("t", [0]), qubits=1)})
        self.assertFalse(loose["stabilizer_state"])
        self.assertIn("circuit_stabilizer_group",
                      _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_stabilizer_group",
                                      {"request": _req(("h", [0]), qubits=5)}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
