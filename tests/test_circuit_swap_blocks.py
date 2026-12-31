"""circuit_swap_blocks: reordenar dos bloques contiguos solo si conmutan de forma exacta."""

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


class SwapBlocksApiTests(unittest.TestCase):
    def test_reordena_si_conmutan(self):
        req = _req(("z", [0]), ("cx", [0, 1]), ("x", [0]))
        out = api.circuit_swap_blocks(req, 0, 1, 2)
        self.assertTrue(out["swapped"])
        self.assertEqual(_names(out["request"]), [("cx", [0, 1]), ("z", [0]), ("x", [0])])
        self.assertTrue(api.circuit_equivalent(req, out["request"])["equivalent"])

    def test_no_reordena_si_no_conmutan(self):
        req = _req(("x", [0]), ("cx", [0, 1]))
        out = api.circuit_swap_blocks(req, 0, 1, 2)
        self.assertFalse(out["swapped"])
        self.assertFalse(out["commute"])
        self.assertEqual(out["request"], req)

    def test_bloques_largos_y_vacios(self):
        req = _req(("h", [0]), ("t", [0]), ("s", [1]), ("x", [1]))
        out = api.circuit_swap_blocks(req, 0, 2, 4)
        self.assertEqual([g for g, _ in _names(out["request"])], ["s", "x", "h", "t"])
        same = api.circuit_swap_blocks(req, 1, 1, 3)
        self.assertTrue(same["swapped"])
        self.assertEqual(_names(same["request"]), _names(req))

    def test_rechaza_limites_invalidos(self):
        req = _req(("h", [0]), ("x", [1]))
        for bad in ((0, 3, 2), (1, 0, 2), (0, 1, 3), (-1, 0, 1), (0, True, 2), (0, 1.0, 2)):
            with self.assertRaises(ValueError):
                api.circuit_swap_blocks(req, *bad)

    def test_regresion_blocks_commute_igual(self):
        self.assertTrue(api.circuit_blocks_commute(_req(("z", [0])),
                                                   _req(("cx", [0, 1])))["commute"])


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SwapBlocksMcpTests(unittest.TestCase):
    def test_uso_reordenar_bloques(self):
        req = _req(("z", [0]), ("cx", [0, 1]), ("x", [0]))
        ok = _ok("circuit_swap_blocks", {"request": req, "start": 0, "middle": 1, "stop": 2})
        self.assertTrue(ok["swapped"])
        before = _ok("circuit_simulate", {"request": req})["counts"]
        after = _ok("circuit_simulate", {"request": ok["request"]})["counts"]
        self.assertEqual(before, {"01": 81})
        self.assertEqual(after, before)
        bad_req = _req(("x", [0]), ("cx", [0, 1]))
        bad = _ok("circuit_swap_blocks", {"request": bad_req, "start": 0, "middle": 1, "stop": 2})
        self.assertFalse(bad["swapped"])
        self.assertEqual(_ok("circuit_simulate", {"request": bad["request"]})["counts"],
                         {"11": 81})
        self.assertIn("circuit_swap_blocks", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_swap_blocks", {"request": req, "start": 0,
                                                              "middle": 3, "stop": 2}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
