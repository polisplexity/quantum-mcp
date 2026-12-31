"""circuit_ghz: circuito que prepara un estado GHZ. Local."""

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
class GhzMcpTests(unittest.TestCase):
    def test_mcp_prepara_ghz_uso_prepare_ghz(self):
        # Oraculo a mano: GHZ de 4 qubits solo mide 0000 o 1111, ambos presentes.
        out = _ok("circuit_ghz", {"qubits": 4, "shots": 200, "seed": 3})
        self.assertEqual([g["gate"] for g in out["request"]["gates"]],
                         ["h", "cx", "cx", "cx"])
        self.assertEqual(out["expected"], ["0000", "1111"])
        ran = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(set(ran["counts"]), {"0000", "1111"})
        self.assertEqual(sum(ran["counts"].values()), 200)

    def test_mcp_rechaza_anchos_invalidos(self):
        for bad in (1, 9, True, "3"):
            _, err, _ = asyncio.run(_call("circuit_ghz", {"qubits": bad}))
            self.assertTrue(err, bad)


class GhzUnitTests(unittest.TestCase):
    def test_anunciada_y_bell_con_dos_qubits(self):
        self.assertIn("circuit_ghz", api.circuit_capabilities()["operations"])
        out = api.circuit_ghz(2)
        self.assertEqual(out["gate_count"], 2)
        self.assertEqual(out["expected"], ["00", "11"])

    def test_limites_y_tipos(self):
        self.assertEqual(api.circuit_ghz(8)["gate_count"], 8)
        for bad in (1, 9, True, 2.0):
            with self.assertRaises(ValueError):
                api.circuit_ghz(bad)


if __name__ == "__main__":
    unittest.main()
