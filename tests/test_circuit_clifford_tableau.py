"""circuit_clifford_tableau: imagen de X y Z por qubit, exacta y local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _flat(out):
    return {(r["qubit"], k): (r[k]["output"], r[k]["sign"])
            for r in out["tableau"] for k in ("x", "z")}


class CliffordTableauApiTests(unittest.TestCase):
    def test_h_y_cx(self):
        got = _flat(api.circuit_clifford_tableau(_req(("h", [0]), ("cx", [0, 1]))))
        # H(0) luego CX(0,1), calculado a mano con U P U^dagger (caracter derecho = qubit 0).
        self.assertEqual(got[(0, "x")], ("IZ", 1))
        self.assertEqual(got[(0, "z")], ("XX", 1))
        self.assertEqual(got[(1, "x")], ("XI", 1))
        self.assertEqual(got[(1, "z")], ("ZZ", 1))

    def test_swap_con_tres_cx_igual_que_swap(self):
        three = api.circuit_clifford_tableau(
            _req(("cx", [0, 1]), ("cx", [1, 0]), ("cx", [0, 1])))
        swap = api.circuit_clifford_tableau(_req(("swap", [0, 1])))
        self.assertEqual(_flat(three), _flat(swap))
        self.assertEqual(_flat(swap)[(0, "x")], ("XI", 1))

    def test_t_t_es_clifford_aunque_la_lista_de_puertas_no_lo_diga(self):
        r = _req(("t", [0]), ("t", [0]), qubits=1)
        self.assertFalse(api.circuit_clifford_check(r)["clifford"])
        out = api.circuit_clifford_tableau(r)
        self.assertTrue(out["clifford"])
        self.assertEqual(_flat(out), {(0, "x"): ("Y", 1), (0, "z"): ("Z", 1)})

    def test_t_sola_no_es_clifford(self):
        out = api.circuit_clifford_tableau(_req(("t", [0]), qubits=1))
        self.assertFalse(out["clifford"])
        self.assertEqual(out["non_clifford_generators"], ["X"])
        self.assertIsNone(out["tableau"][0]["x"])
        self.assertEqual(out["tableau"][0]["z"]["output"], "Z")

    def test_entradas_invalidas(self):
        with self.assertRaises(ValueError):
            api.circuit_clifford_tableau(_req(("h", [0]), qubits=5))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CliffordTableauMcpTests(unittest.TestCase):
    def test_uso_tableau_clifford(self):
        tt = _req(("t", [0]), ("t", [0]), qubits=1)
        self.assertFalse(_ok("circuit_clifford_check", {"request": tt})["clifford"])
        out = _ok("circuit_clifford_tableau", {"request": tt})
        self.assertTrue(out["clifford"])
        self.assertEqual(out["tableau"][0]["x"]["output"], "Y")
        bell = _req(("h", [0]), ("cx", [0, 1]))
        self.assertEqual(_flat(_ok("circuit_clifford_tableau", {"request": bell}))[(0, "z")],
                         ("XX", 1))
        self.assertEqual(set(_ok("circuit_simulate", {"request": bell})["counts"]),
                         {"00", "11"})
        spread = _ok("circuit_clifford_tableau", {"request": _req(("t", [0]), qubits=1)})
        self.assertFalse(spread["clifford"])
        self.assertIn("circuit_clifford_tableau",
                      _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_clifford_tableau",
                                      {"request": _req(("h", [0]), qubits=5)}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
