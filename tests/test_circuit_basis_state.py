"""circuit_basis_state: circuito que prepara un estado base. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class BasisStateMcpTests(unittest.TestCase):
    def test_mcp_prepara_estado_base_uso_prepare_basis(self):
        # Oraculo a mano: "1011" -> bits activos 0, 1 y 3 (el de la derecha es q0).
        out = _ok("circuit_basis_state", {"bits": "1011", "shots": 32, "seed": 5})
        self.assertEqual([g["qubits"] for g in out["request"]["gates"]], [[0], [1], [3]])
        self.assertEqual((out["qubits"], out["gate_count"]), (4, 3))
        ran = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(ran["counts"], {"1011": 32})

    def test_mcp_rechaza_bits_invalidos(self):
        for bad in ("", "102", "111111111"):
            _, err, _ = asyncio.run(_call("circuit_basis_state", {"bits": bad}))
            self.assertTrue(err, bad)


class BasisStateUnitTests(unittest.TestCase):
    def test_anunciada_y_ceros_sin_puertas(self):
        self.assertIn("circuit_basis_state", api.circuit_capabilities()["operations"])
        out = api.circuit_basis_state("000")
        self.assertEqual(out["request"]["gates"], [])
        self.assertEqual(out["qubits"], 3)

    def test_ocho_bits_validos_y_no_cadena_rechazada(self):
        self.assertEqual(api.circuit_basis_state("11111111")["gate_count"], 8)
        with self.assertRaises(ValueError):
            api.circuit_basis_state(101)


if __name__ == "__main__":
    unittest.main()
