"""circuit_is_symmetric: decide de forma exacta si un circuito trata igual a dos qubits."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class IsSymmetricApiTests(unittest.TestCase):
    def test_simetricos(self):
        for gates in ((("cz", [0, 1]),), (("h", [0]), ("h", [1])), (("swap", [0, 1]),),
                      (("x", [0]), ("x", [1]), ("cz", [0, 1])), ()):
            out = api.circuit_is_symmetric(_req(*gates), 0, 1)
            self.assertTrue(out["symmetric"], gates)
            self.assertEqual(out["qubits_swapped"], [0, 1])

    def test_no_simetricos(self):
        for gates in ((("x", [0]),), (("h", [0]), ("cx", [0, 1])), (("t", [1]),)):
            self.assertFalse(api.circuit_is_symmetric(_req(*gates), 0, 1)["symmetric"], gates)

    def test_tres_qubits_y_orden_de_argumentos(self):
        ghz = _req(("h", [0]), ("cx", [0, 1]), ("cx", [0, 2]), qubits=3)
        self.assertTrue(api.circuit_is_symmetric(ghz, 1, 2)["symmetric"])
        self.assertFalse(api.circuit_is_symmetric(ghz, 0, 1)["symmetric"])
        self.assertEqual(api.circuit_is_symmetric(ghz, 2, 1)["symmetric"], True)

    def test_entradas_invalidas_y_regresion(self):
        r = _req(("h", [0]))
        for a, b in ((0, 0), (0, 2), (-1, 1), (True, 1), (0, 1.0), ("0", 1)):
            with self.assertRaises(ValueError, msg=(a, b)):
                api.circuit_is_symmetric(r, a, b)
        self.assertTrue(api.circuit_equivalent(r, r)["equivalent"])


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IsSymmetricMcpTests(unittest.TestCase):
    def test_uso_simetria_de_qubits(self):
        # x(0) y x(1) dan 01 y 10: el circuito distingue los qubits y la herramienta lo dice.
        lopsided = _req(("x", [0]))
        self.assertEqual(_ok("circuit_simulate", {"request": lopsided})["counts"], {"01": 81})
        bad = _ok("circuit_is_symmetric", {"request": lopsided, "qubit_a": 0, "qubit_b": 1})
        self.assertFalse(bad["symmetric"])
        mirrored = _ok("circuit_relabel", {"request": lopsided, "mapping": [1, 0]})["request"]
        self.assertEqual(_ok("circuit_simulate", {"request": mirrored})["counts"], {"10": 81})
        # x en ambos: simetrico; la simulacion no depende del orden.
        both = _req(("x", [0]), ("x", [1]), ("cz", [0, 1]))
        ok = _ok("circuit_is_symmetric", {"request": both, "qubit_a": 1, "qubit_b": 0})
        self.assertTrue(ok["symmetric"])
        self.assertEqual(_ok("circuit_simulate", {"request": both})["counts"], {"11": 81})
        self.assertIn("circuit_is_symmetric", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_is_symmetric",
                                      {"request": both, "qubit_a": 0, "qubit_b": 0}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
