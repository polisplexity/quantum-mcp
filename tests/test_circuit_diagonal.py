"""circuit_diagonal: decide si un circuito solo anade fases a los estados base. Local."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DiagonalMcpTests(unittest.TestCase):
    def test_mcp_cz_fase_uso_fase_diagonal(self):
        # Oraculo a mano: CZ solo cambia el signo de 11; el resto de fases es 0.
        _, err, text = asyncio.run(_call("circuit_diagonal",
                                         {"request": _req(2, [("cz", (0, 1))])}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["diagonal"])
        radians = {p["state"]: p["radians"] for p in out["phases"]}
        self.assertEqual(radians["00"], 0.0)
        self.assertEqual(radians["01"], 0.0)
        self.assertEqual(radians["10"], 0.0)
        self.assertAlmostEqual(radians["11"], math.pi, places=9)

    def test_mcp_cx_no_es_diagonal(self):
        _, err, text = asyncio.run(_call("circuit_diagonal",
                                         {"request": _req(2, [("cx", (0, 1))])}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertFalse(out["diagonal"])
        self.assertEqual(out["first_off_diagonal_input"], "01")
        self.assertNotIn("phases", out)

    def test_mcp_rechaza_siete_qubits(self):
        _, err, _ = asyncio.run(_call("circuit_diagonal",
                                      {"request": _req(7, [("z", (0,))])}))
        self.assertTrue(err)


class DiagonalUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_diagonal", api.circuit_capabilities()["operations"])

    def test_s_da_media_vuelta_en_uno(self):
        out = api.circuit_diagonal(_req(1, [("s", (0,))]))
        self.assertTrue(out["diagonal"])
        self.assertAlmostEqual(out["phases"][1]["radians"], math.pi / 2, places=9)

    def test_fase_global_no_cuenta_como_relativa(self):
        # Z y X·Z·X·Z... : X Z X = -Z, fase relativa del estado 1 sigue siendo pi.
        out = api.circuit_diagonal(_req(1, [("x", (0,)), ("z", (0,)), ("x", (0,))]))
        self.assertTrue(out["diagonal"])
        self.assertAlmostEqual(out["phases"][0]["radians"], math.pi, places=9)
        self.assertEqual(out["phases"][1]["radians"], 0.0)
        self.assertAlmostEqual(out["relative_to_first"][1]["radians"], math.pi, places=9)

    def test_identidad_y_hh_son_diagonales_sin_fase(self):
        for gates in ([], [("h", (0,)), ("h", (0,))]):
            out = api.circuit_diagonal(_req(1, gates))
            self.assertTrue(out["diagonal"])
            self.assertEqual([p["radians"] for p in out["relative_to_first"]], [0.0, 0.0])

    def test_t_dos_veces_igual_s(self):
        a = api.circuit_diagonal(_req(1, [("t", (0,)), ("t", (0,))]))
        b = api.circuit_diagonal(_req(1, [("s", (0,))]))
        for x, y in zip(a["phases"], b["phases"]):
            self.assertAlmostEqual(x["radians"], y["radians"], places=9)

    def test_hadamard_no_diagonal_y_siete_qubits_rechazado(self):
        self.assertFalse(api.circuit_diagonal(_req(1, [("h", (0,))]))["diagonal"])
        with self.assertRaises(ValueError):
            api.circuit_diagonal(_req(7, [("z", (0,))]))


if __name__ == "__main__":
    unittest.main()
