"""circuit_find_identity_blocks: localiza tramos de puertas que no hacen nada, con prueba exacta."""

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


SAMPLE = (("x", [0]), ("h", [0]), ("h", [0]), ("cx", [0, 1]), ("cx", [0, 1]), ("z", [1]))


class FindIdentityBlocksApiTests(unittest.TestCase):
    def test_encuentra_bloques_sin_solaparse(self):
        out = api.circuit_find_identity_blocks(_req(*SAMPLE))
        self.assertEqual([(b["start"], b["stop"]) for b in out["blocks"]], [(1, 3), (3, 5)])
        self.assertEqual(out["removable_gates"], 4)
        self.assertEqual(_names(out["request"]), [("x", [0]), ("z", [1])])
        self.assertTrue(api.circuit_equivalent(_req(*SAMPLE), out["request"])["equivalent"])

    def test_sin_bloques_deja_el_circuito_igual(self):
        req = _req(("x", [0]), ("h", [1]), ("cx", [0, 1]))
        out = api.circuit_find_identity_blocks(req)
        self.assertEqual(out["blocks"], [])
        self.assertEqual(out["request"], req)

    def test_prefiere_el_tramo_mas_corto_y_no_solapa(self):
        out = api.circuit_find_identity_blocks(_req(("x", [0]), ("x", [0]), ("x", [0])))
        self.assertEqual([(b["start"], b["stop"]) for b in out["blocks"]], [(0, 2)])
        self.assertEqual(_names(out["request"]), [("x", [0])])

    def test_respeta_max_length_y_fase_global(self):
        req = _req(("z", [0]), ("x", [0]), ("z", [0]), ("x", [0]))  # ZXZX = -I
        self.assertEqual(api.circuit_find_identity_blocks(req, 3)["blocks"], [])
        out = api.circuit_find_identity_blocks(req, 4)
        self.assertEqual(out["request"]["gates"], [])
        self.assertAlmostEqual(abs(out["blocks"][0]["global_phase_radians"]), 3.141592653590,
                               places=9)

    def test_rechaza_max_length_invalido(self):
        for bad in (0, 9, True, 2.0, "3"):
            with self.assertRaises(ValueError):
                api.circuit_find_identity_blocks(_req(("x", [0])), bad)

    def test_regresion_is_identity_igual(self):
        self.assertTrue(api.circuit_is_identity(_req(("h", [0]), ("h", [0])))["identity"])


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FindIdentityBlocksMcpTests(unittest.TestCase):
    def test_uso_buscar_bloques_identidad(self):
        req = _req(*SAMPLE)
        ok = _ok("circuit_find_identity_blocks", {"request": req})
        self.assertEqual([(b["start"], b["stop"]) for b in ok["blocks"]], [(1, 3), (3, 5)])
        self.assertEqual(len(ok["request"]["gates"]), 2)
        before = _ok("circuit_simulate", {"request": req})["counts"]
        after = _ok("circuit_simulate", {"request": ok["request"]})["counts"]
        self.assertEqual(after, before)
        self.assertEqual(before, {"01": 81})
        clean = _ok("circuit_find_identity_blocks",
                    {"request": _req(("x", [0]), ("h", [1]))})
        self.assertEqual(clean["blocks"], [])
        self.assertIn("circuit_find_identity_blocks",
                      _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_find_identity_blocks",
                                      {"request": req, "max_length": 0}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
