"""circuit_mirror: circuito espejo (compute-uncompute) con resultado ideal todo ceros. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 7,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: h(0) t(0) cx(0,1) s(1); el espejo agrega sdg(1) cx(0,1) tdg(0) h(0).
_SRC = (("h", [0]), ("t", [0]), ("cx", [0, 1]), ("s", [1]))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MirrorMcpTests(unittest.TestCase):
    def test_mcp_espejo_da_todo_ceros_uso_mirror_benchmark(self):
        source = _req(*_SRC)
        plain = _ok("circuit_simulate", {"request": source})
        self.assertGreater(len(plain["counts"]), 1)  # el original reparte 00 y 11
        mirror = _ok("circuit_mirror", {"request": source})
        self.assertEqual(mirror["expected"], "00")
        self.assertEqual(mirror["gate_count"], 8)
        self.assertEqual([g["gate"] for g in mirror["request"]["gates"][4:]],
                         ["sdg", "cx", "tdg", "h"])
        ran = _ok("circuit_simulate", {"request": mirror["request"]})
        self.assertEqual(ran["counts"], {"00": 64})

    def test_mcp_rechaza_circuito_que_duplicado_excede_el_limite(self):
        big = _req(*([("x", [0])] * 65))
        _, err, _ = asyncio.run(_call("circuit_mirror", {"request": big}))
        self.assertTrue(err)


class MirrorUnitTests(unittest.TestCase):
    def test_anunciada_y_sin_puertas(self):
        self.assertIn("circuit_mirror", api.circuit_capabilities()["operations"])
        out = api.circuit_mirror(_req())
        self.assertEqual((out["gate_count"], out["expected"]), (0, "00"))

    def test_conserva_ajustes_y_expected_por_ancho(self):
        out = api.circuit_mirror(_req(("h", [2]), qubits=3))
        self.assertEqual(out["expected"], "000")
        self.assertEqual((out["request"]["shots"], out["request"]["seed"]), (64, 7))


if __name__ == "__main__":
    unittest.main()
