"""circuit_transition_amplitude: amplitud exacta entre dos estados base cualesquiera."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class TransitionApiTests(unittest.TestCase):
    def test_cx_desde_01(self):
        # El caracter de la derecha es el qubit 0: 01 = qubit 0 en 1.
        out = api.circuit_transition_amplitude(_req(("cx", [0, 1])), "01", "11")
        self.assertEqual(out["probability"], 1.0)
        self.assertEqual(out["amplitude"], {"real": 1.0, "imag": 0.0})
        out = api.circuit_transition_amplitude(_req(("cx", [0, 1])), "01", "01")
        self.assertEqual(out["probability"], 0.0)
        self.assertNotIn("phase_radians", out)

    def test_signo_de_hadamard_desde_1(self):
        req = _req(("h", [0]))
        plus = api.circuit_transition_amplitude(req, "00", "01")
        minus = api.circuit_transition_amplitude(req, "01", "01")
        self.assertAlmostEqual(plus["amplitude"]["real"], 0.707106781187, places=9)
        self.assertAlmostEqual(minus["amplitude"]["real"], -0.707106781187, places=9)
        self.assertAlmostEqual(minus["phase_radians"], 3.141592653590, places=9)
        self.assertAlmostEqual(minus["probability"], 0.5, places=9)

    def test_entradas_invalidas(self):
        req = _req(("x", [0]))
        for args in (("0", "00"), ("00", "0"), ("0a", "00"), ("00", "02"), (1, "00"), ("00", None)):
            with self.assertRaises(ValueError, msg=args):
                api.circuit_transition_amplitude(req, *args)
        with self.assertRaises(ValueError):
            api.circuit_transition_amplitude(_req(("x", [0]), qubits=9), "0" * 9, "0" * 9)


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class TransitionMcpTests(unittest.TestCase):
    def test_uso_amplitud_de_transicion(self):
        tool = "circuit_transition_amplitude"
        req = _req(("h", [0]), ("cx", [0, 1]))
        out = _ok(tool, {"request": req, "input_bits": "10", "output_bits": "10"})
        # Desde |10> (qubit 1 en 1) el par de Bell invertido da amplitud 1/raiz(2) en 10 y 01.
        self.assertAlmostEqual(out["probability"], 0.5, places=9)
        other = _ok(tool, {"request": req, "input_bits": "10", "output_bits": "01"})
        self.assertAlmostEqual(other["amplitude"]["real"], 0.707106781187, places=9)
        # Las probabilidades de salida desde 10 suman 1 sobre los cuatro destinos.
        total = sum(_ok(tool, {"request": req, "input_bits": "10", "output_bits": b})["probability"]
                    for b in ("00", "01", "10", "11"))
        self.assertAlmostEqual(total, 1.0, places=9)
        # Desde |00| coincide con la herramienta existente.
        base = _ok("circuit_exact_probabilities", {"request": req})["probabilities"]
        got = _ok(tool, {"request": req, "input_bits": "00", "output_bits": "11"})["probability"]
        self.assertAlmostEqual(got, base["11"], places=9)
        self.assertIn(tool, _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call(tool, {"request": req, "input_bits": "1", "output_bits": "10"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
