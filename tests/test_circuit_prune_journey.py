"""Recorrido prune + simulate por MCP stdio con Aer local: indices conservados y simulacion."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _htH(qubits=1):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": "h", "qubits": [0]}, {"gate": "t", "qubits": [0]},
                      {"gate": "h", "qubits": [0]}]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class PruneJourneyTests(unittest.TestCase):
    def test_recorrido_poda_simula_aer_uso_poda_indices_conservados(self):
        # H,T,H: quitar T (indice 1) deja H,H = identidad; kept dice que puertas originales sobreviven.
        circuit = _htH()
        out = _ok("circuit_prune", {"request": circuit, "tolerance": 0.15})
        self.assertEqual(out["kept"], [0, 2])
        self.assertEqual([r["index"] for r in out["removed"]], [1])
        self.assertEqual(sorted(out["kept"] + [r["index"] for r in out["removed"]]),
                         [0, 1, 2])
        pruned = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(pruned["counts"], {"0": 81})
        original = _ok("circuit_simulate", {"request": circuit})
        self.assertIn("1", original["counts"])  # P(1)=0.146: 81 disparos casi seguro lo ven

    def test_sin_poda_conserva_todos_los_indices(self):
        # Negativo/regresion: tolerancia 0 no quita nada util aqui; kept lista las tres.
        out = _ok("circuit_prune", {"request": _htH(), "tolerance": 0})
        self.assertEqual(out["kept"], [0, 1, 2])
        self.assertEqual(out["removed"], [])


if __name__ == "__main__":
    unittest.main()
