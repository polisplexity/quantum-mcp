"""circuit_compile_batch: compilar varios candidatos para un mismo dispositivo y elegir."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


MAP = [[0, 1], [1, 2]]                       # linea 0-1-2, cx solo 0->1 y 1->2
DISTANT = _req(("cx", [0, 2]))               # necesita enrutar (swap)
STRAIGHT = _req(("cx", [0, 1]), ("cx", [1, 2]))   # ya compatible, 2 cx
REVERSED = _req(("cx", [1, 0]))              # un cx al reves: 1 cx tras orientar
BAD = _req(("x", [7]))                       # qubit fuera de rango


class CompileBatchApiTests(unittest.TestCase):
    def test_ranking_y_errores_por_candidato(self):
        out = api.circuit_compile_batch([DISTANT, STRAIGHT, REVERSED, BAD], MAP)
        self.assertEqual([r["compiled"] for r in out["results"]], [True, True, True, False])
        self.assertEqual(out["results"][1]["two_qubit_gates_after"], 2)
        self.assertEqual(out["results"][2]["two_qubit_gates_after"], 1)
        self.assertGreater(out["results"][0]["two_qubit_gates_after"], 1)
        self.assertTrue(all(r["compatible"] for r in out["results"][:3]))
        self.assertTrue(out["results"][3]["error"])
        self.assertEqual((out["compiled_count"], out["failed_count"]), (3, 1))
        self.assertEqual(out["best"], 2)
        self.assertEqual(out["best_request"]["gates"][0]["gate"], "h")

    def test_presupuesto_filtra_el_mejor(self):
        out = api.circuit_compile_batch([STRAIGHT, REVERSED], MAP, max_two_qubit_gates=1)
        self.assertEqual([r["within_budget"] for r in out["results"]], [False, True])
        self.assertEqual(out["best"], 1)
        none = api.circuit_compile_batch([STRAIGHT, REVERSED], MAP, max_two_qubit_gates=0)
        self.assertIsNone(none["best"])
        self.assertIsNone(none["best_request"])

    def test_empate_menor_indice(self):
        out = api.circuit_compile_batch([STRAIGHT, STRAIGHT], MAP)
        self.assertEqual(out["best"], 0)

    def test_todos_fallan(self):
        out = api.circuit_compile_batch([BAD, "x"], MAP)
        self.assertEqual((out["compiled_count"], out["best"]), (0, None))

    def test_rechazos_globales(self):
        for bad in ([], [STRAIGHT] * 11, "x", None):
            with self.assertRaises(ValueError):
                api.circuit_compile_batch(bad, MAP)
        for bad_map in ([], None, [[0, 1]] * 29):
            with self.assertRaises(ValueError):
                api.circuit_compile_batch([STRAIGHT], bad_map)
        for bad_budget in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                api.circuit_compile_batch([STRAIGHT], MAP, max_depth=bad_budget)
        self.assertEqual(api.circuit_compile_batch([STRAIGHT] * 10, MAP)["compiled_count"], 10)

    def test_no_cambia_compile_for_device(self):
        single = api.circuit_compile_for_device(REVERSED, MAP)
        batch = api.circuit_compile_batch([REVERSED], MAP)
        self.assertEqual(batch["best_request"], single["request"])

    def test_anunciada(self):
        self.assertIn("circuit_compile_batch", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompileBatchMcpTests(unittest.TestCase):
    def test_uso_compilar_lote(self):
        tools, err, text = asyncio.run(_call("circuit_compile_batch", {
            "requests": [STRAIGHT, REVERSED, BAD], "directed_map": MAP}))
        self.assertFalse(err, text)
        self.assertIn("circuit_compile_batch", tools)
        out = json.loads(text)
        self.assertEqual(out["best"], 1)
        self.assertEqual([r["compiled"] for r in out["results"]], [True, True, False])
        _, err, _ = asyncio.run(_call("circuit_compile_batch", {
            "requests": [], "directed_map": MAP}))
        self.assertTrue(err)
