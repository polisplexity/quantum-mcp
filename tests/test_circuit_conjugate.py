"""circuit_conjugate: A, luego B, luego la inversa de A (cambio de base). Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 7,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ConjugateMcpTests(unittest.TestCase):
    def test_mcp_h_z_h_actua_como_x_uso_conjugate_basis(self):
        # Oraculo a mano: H Z H = X, asi que q0 pasa a 1; en los conteos q0 es el bit de la
        # derecha (orden de Qiskit), por eso "01".
        a, b = _req(("h", [0])), _req(("z", [0]))
        alone = _ok("circuit_simulate", {"request": b})
        self.assertEqual(alone["counts"], {"00": 64})  # Z sola no cambia nada
        out = _ok("circuit_conjugate", {"request": a, "inner": b})
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "z", "h"])
        self.assertEqual(out["gate_count"], 3)
        ran = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(ran["counts"], {"01": 64})

    def test_mcp_rechaza_anchos_distintos(self):
        _, err, _ = asyncio.run(_call("circuit_conjugate", {
            "request": _req(("h", [0])), "inner": _req(("z", [0]), qubits=3)}))
        self.assertTrue(err)


class ConjugateUnitTests(unittest.TestCase):
    def test_anunciada_y_daga_de_s_en_la_vuelta(self):
        self.assertIn("circuit_conjugate", api.circuit_capabilities()["operations"])
        out = api.circuit_conjugate(_req(("s", [0]), ("h", [1])), _req(("x", [0])))
        self.assertEqual([g["gate"] for g in out["request"]["gates"]],
                         ["s", "h", "x", "h", "sdg"])
        self.assertEqual((out["basis_gates"], out["inner_gates"], out["gate_count"]), (2, 1, 5))

    def test_excede_limite_de_puertas(self):
        with self.assertRaises(ValueError):
            api.circuit_conjugate(_req(*([("x", [0])] * 64)), _req(*([("x", [0])] * 1)))


if __name__ == "__main__":
    unittest.main()
