"""circuit_correlation_groups: grupos de qubits correlacionados (informacion mutua exacta)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# q0-q1 en Bell, q2-q3 en Bell: dos grupos independientes
DOS_BELL = (("h", [0]), ("cx", [0, 1]), ("h", [2]), ("cx", [2, 3]))


class CorrelationGroupsApiTests(unittest.TestCase):
    def test_dos_pares_independientes(self):
        out = api.circuit_correlation_groups(_req(*DOS_BELL))
        self.assertEqual(out["groups"], [[0, 1], [2, 3]])
        self.assertEqual(out["isolated"], [])
        self.assertEqual([p["qubits"] for p in out["correlated_pairs"]], [[0, 1], [2, 3]])

    def test_ghz_un_grupo(self):
        ghz = (("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]))
        out = api.circuit_correlation_groups(_req(*ghz, qubits=3))
        self.assertEqual(out["groups"], [[0, 1, 2]])

    def test_producto_todo_aislado(self):
        out = api.circuit_correlation_groups(_req(("h", [0]), ("x", [2])))
        self.assertEqual(out["groups"], [[0], [1], [2], [3]])
        self.assertEqual(out["isolated"], [0, 1, 2, 3])
        self.assertEqual(out["correlated_pairs"], [])

    def test_bell_mas_qubit_libre(self):
        out = api.circuit_correlation_groups(_req(("h", [0]), ("cx", [0, 1]), qubits=3))
        self.assertEqual(out["groups"], [[0, 1], [2]])
        self.assertEqual(out["isolated"], [2])

    def test_limite_solo_pares(self):
        # CX(1,2) sobre dos Bell no da correlacion entre q0-q2 (y q0-q1 sigue ligado):
        # los grupos son solo por pares, limite documentado de la herramienta.
        out = api.circuit_correlation_groups(_req(*DOS_BELL, ("cx", [1, 2])))
        self.assertEqual(out["groups"], [[0, 1], [2, 3]])
        self.assertEqual(api.circuit_quantum_mutual_information(
            _req(*DOS_BELL, ("cx", [1, 2])), 0, 2)["mutual_information_bits"], 0.0)

    def test_anunciada(self):
        self.assertIn("circuit_correlation_groups", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CorrelationGroupsMcpTests(unittest.TestCase):
    def test_uso_grupos_de_correlacion(self):
        _, err, text = asyncio.run(_call("circuit_correlation_groups", {"request": _req(*DOS_BELL)}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["groups"], [[0, 1], [2, 3]])
        # Antes/despues: una cadena GHZ de 4 qubits pasa a un solo grupo.
        unidos = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), ("cx", [2, 3]))
        _, err, text = asyncio.run(_call("circuit_correlation_groups", {"request": unidos}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["groups"], [[0, 1, 2, 3]])
        # Entrada invalida rechazada por el servidor.
        _, err, _ = asyncio.run(_call("circuit_correlation_groups", {"request": {"qubits": 0}}))
        self.assertTrue(err)
