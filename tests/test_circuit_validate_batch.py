"""circuit_validate_batch: validar varios circuitos candidatos en una llamada."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL = _req(("h", [0]), ("cx", [0, 1]))
BAD_QUBIT = _req(("x", [5]))
BAD_GATE = _req(("nope", [0]))


class ValidateBatchApiTests(unittest.TestCase):
    def test_mezcla_validos_e_invalidos(self):
        out = api.circuit_validate_batch([BELL, BAD_QUBIT, _req(("x", [0])), BAD_GATE])
        self.assertEqual([r["valid"] for r in out["results"]], [True, False, True, False])
        self.assertEqual(out["results"][0]["gates"], 2)
        self.assertEqual(out["results"][0]["depth"], 2)
        self.assertEqual(out["results"][0]["qubits"], 2)
        self.assertEqual((out["valid_count"], out["invalid_count"], out["first_invalid"]),
                         (2, 2, 1))
        self.assertTrue(out["results"][1]["error"])
        self.assertNotIn("error", out["results"][0])

    def test_todos_validos(self):
        out = api.circuit_validate_batch([BELL])
        self.assertEqual((out["invalid_count"], out["first_invalid"]), (0, None))

    def test_elemento_no_objeto(self):
        out = api.circuit_validate_batch([BELL, "x", 3])
        self.assertEqual([r["valid"] for r in out["results"]], [True, False, False])

    def test_lista_invalida_se_rechaza_entera(self):
        for bad in ([], [BELL] * 21, "x", None, {"a": 1}):
            with self.assertRaises(ValueError):
                api.circuit_validate_batch(bad)
        self.assertEqual(api.circuit_validate_batch([BELL] * 20)["valid_count"], 20)

    def test_no_cambia_circuit_validate(self):
        self.assertTrue(api.circuit_validate(BELL)["valid"])
        with self.assertRaises(ValueError):
            api.circuit_validate(BAD_QUBIT)

    def test_anunciada(self):
        self.assertIn("circuit_validate_batch", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ValidateBatchMcpTests(unittest.TestCase):
    def test_uso_validar_lote(self):
        tools, err, text = asyncio.run(_call("circuit_validate_batch", {
            "requests": [BELL, BAD_QUBIT]}))
        self.assertFalse(err, text)
        self.assertIn("circuit_validate_batch", tools)
        out = json.loads(text)
        self.assertEqual([r["valid"] for r in out["results"]], [True, False])
        self.assertEqual(out["first_invalid"], 1)
        _, err, _ = asyncio.run(_call("circuit_validate_batch", {"requests": []}))
        self.assertTrue(err)
