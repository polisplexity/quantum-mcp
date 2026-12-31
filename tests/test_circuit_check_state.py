"""circuit_check_state: contrasta el estado ideal de un circuito con un estado objetivo."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

S = 0.7071067811865476
BELL = {"00": [S, 0], "11": [S, 0]}


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL_REQ = _req(("h", [0]), ("cx", [0, 1]))


class CheckStateApiTests(unittest.TestCase):
    def test_bell_coincide(self):
        out = api.circuit_check_state(BELL_REQ, BELL)
        self.assertTrue(out["matches"])
        self.assertTrue(out["matches_up_to_phase"])
        self.assertAlmostEqual(out["fidelity"], 1.0, places=9)
        self.assertTrue(out["target_is_normalised"])

    def test_fase_global(self):
        neg = {k: [-v[0], 0] for k, v in BELL.items()}
        out = api.circuit_check_state(BELL_REQ, neg)
        self.assertFalse(out["matches"])
        self.assertTrue(out["matches_up_to_phase"])
        self.assertAlmostEqual(abs(out["global_phase_radians"]), 3.141592653590, places=9)

    def test_fase_relativa_no_es_fase_global(self):
        minus = {"00": [S, 0], "11": [-S, 0]}
        out = api.circuit_check_state(BELL_REQ, minus)
        self.assertFalse(out["matches_up_to_phase"])
        self.assertAlmostEqual(out["fidelity"], 0.0, places=9)

    def test_objetivo_sin_normalizar_se_avisa(self):
        out = api.circuit_check_state(BELL_REQ, {"00": [1, 0], "11": [1, 0]})
        self.assertFalse(out["target_is_normalised"])
        self.assertFalse(out["matches"])
        self.assertAlmostEqual(out["fidelity"], 1.0, places=9)

    def test_entradas_invalidas(self):
        for bad in ({}, {"0": [1, 0]}, {"0a": [1, 0]}, {"00": [1]}, {"00": [True, 0]},
                    {"00": [float("nan"), 0]}, {"00": [0, 0]}, [["00", [1, 0]]]):
            with self.assertRaises(ValueError):
                api.circuit_check_state(BELL_REQ, bad)
        for tol in (0.0, 0.5):
            with self.assertRaises(ValueError):
                api.circuit_check_state(BELL_REQ, BELL, tolerance=tol)

    def test_anunciada(self):
        self.assertIn("circuit_check_state", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CheckStateMcpTests(unittest.TestCase):
    def test_uso_verificar_estado_objetivo(self):
        tools, err, text = asyncio.run(_call("circuit_check_state", {
            "request": BELL_REQ, "amplitudes": {"00": [S, 0], "11": [-S, 0]}}))
        self.assertFalse(err, text)
        self.assertIn("circuit_check_state", tools)
        out = json.loads(text)
        self.assertFalse(out["matches_up_to_phase"])
        _, err, text = asyncio.run(_call("circuit_check_state", {
            "request": BELL_REQ, "amplitudes": BELL}))
        self.assertFalse(err, text)
        good = json.loads(text)
        self.assertTrue(good["matches"])
        _, err, text = asyncio.run(_call("circuit_check_state", {
            "request": BELL_REQ, "amplitudes": {"0": [1, 0]}}))
        self.assertTrue(err)
