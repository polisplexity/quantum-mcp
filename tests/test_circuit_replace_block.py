"""circuit_replace_block: reescritura de un bloque solo si es equivalente de forma exacta."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(request):
    return [(g["gate"], g["qubits"]) for g in request["gates"]]


HZH = (("h", [0]), ("z", [0]), ("h", [0]))


class ReplaceBlockApiTests(unittest.TestCase):
    def test_reemplaza_si_equivalente(self):
        req = _req(("x", [0]), *HZH, ("cx", [0, 1]))
        out = api.circuit_replace_block(req, 1, 4, _req(("x", [0])))
        self.assertTrue(out["replaced"])
        self.assertEqual(_names(out["request"]), [("x", [0]), ("x", [0]), ("cx", [0, 1])])
        self.assertEqual(out["gate_counts"], {"before": 5, "block": 3, "replacement": 1,
                                              "after": 3})
        self.assertTrue(api.circuit_equivalent(req, out["request"])["equivalent"])

    def test_no_reemplaza_si_no_equivalente(self):
        req = _req(("x", [0]), *HZH, ("cx", [0, 1]))
        out = api.circuit_replace_block(req, 1, 4, _req(("z", [0])))
        self.assertFalse(out["replaced"])
        self.assertFalse(out["equivalent"])
        self.assertEqual(out["request"], req)

    def test_bloque_vacio_por_identidad_y_fase(self):
        req = _req(("h", [0]), ("x", [1]))
        out = api.circuit_replace_block(req, 1, 1, _req())
        self.assertTrue(out["replaced"])
        self.assertEqual(_names(out["request"]), _names(req))
        phase = api.circuit_replace_block(_req(("z", [0]), ("x", [0]), ("z", [0]), ("x", [0])),
                                          0, 4, _req())
        self.assertTrue(phase["replaced"])  # ZXZX = -I: igual salvo fase global
        self.assertEqual(phase["request"]["gates"], [])

    def test_rechaza_entradas_invalidas(self):
        req = _req(("h", [0]), ("x", [1]))
        for bad in ((0, 3), (2, 1), (-1, 1), (True, 2), (0, 1.0)):
            with self.assertRaises(ValueError):
                api.circuit_replace_block(req, bad[0], bad[1], _req(("h", [0])))
        with self.assertRaises(ValueError):  # distinto numero de qubits
            api.circuit_replace_block(req, 0, 1, _req(("h", [0]), qubits=3))

    def test_respeta_limite_de_puertas(self):
        req = _req(*([("x", [0])] * 128))
        big = _req(*([("x", [0])] * 129), qubits=2)
        with self.assertRaises(ValueError):
            api.circuit_replace_block(req, 0, 1, big)

    def test_regresion_equivalent_igual(self):
        self.assertTrue(api.circuit_equivalent(_req(*HZH), _req(("x", [0])))["equivalent"])


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ReplaceBlockMcpTests(unittest.TestCase):
    def test_uso_reescribir_bloque(self):
        req = _req(("x", [0]), *HZH, ("cx", [0, 1]))
        ok = _ok("circuit_replace_block", {"request": req, "start": 1, "stop": 4,
                                           "replacement": _req(("x", [0]))})
        self.assertTrue(ok["replaced"])
        self.assertEqual(len(ok["request"]["gates"]), 3)
        before = _ok("circuit_simulate", {"request": req})["counts"]
        after = _ok("circuit_simulate", {"request": ok["request"]})["counts"]
        self.assertEqual(before, {"00": 81})
        self.assertEqual(after, before)
        bad = _ok("circuit_replace_block", {"request": req, "start": 1, "stop": 4,
                                            "replacement": _req(("z", [0]))})
        self.assertFalse(bad["replaced"])
        self.assertEqual(_ok("circuit_simulate", {"request": bad["request"]})["counts"], before)
        self.assertIn("circuit_replace_block", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_replace_block", {
            "request": req, "start": 4, "stop": 1, "replacement": _req()}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
