"""circuit_commutes_with_pauli: decide si un circuito conserva o invierte el signo de un Pauli."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class CommutesWithPauliApiTests(unittest.TestCase):
    def test_conserva(self):
        for gates, pauli in (((("z", [0]),), "IZ"), ((("cx", [0, 1]),), "IZ"),
                             ((("cx", [0, 1]),), "XI"), ((("x", [0]),), "IX"), ((("cz", [0, 1]),), "ZI"), ((), "XY")):
            out = api.circuit_commutes_with_pauli(_req(*gates), pauli)
            self.assertEqual(out["relation"], "commutes", (gates, pauli))
            self.assertTrue(out["commutes"])

    def test_invierte_signo_sin_confundir_con_fase_global(self):
        # Z X = -X Z: iguales salvo fase global (pi); no debe darse por conservado.
        out = api.circuit_commutes_with_pauli(_req(("z", [0])), "IX")
        self.assertEqual(out["relation"], "anticommutes")
        self.assertFalse(out["commutes"])
        self.assertEqual(api.circuit_commutes_with_pauli(_req(("x", [0])), "IZ")["relation"],
                         "anticommutes")
        # H lleva Z a X: ni conserva ni invierte.
        self.assertEqual(api.circuit_commutes_with_pauli(_req(("h", [0])), "IZ")["relation"],
                         "neither")

    def test_orden_de_caracteres_y_minusculas(self):
        # El caracter derecho actua en el qubit 0, como en circuit_pauli_expectation.
        r = _req(("x", [0]))
        self.assertEqual(api.circuit_commutes_with_pauli(r, "ZI")["relation"], "commutes")
        self.assertEqual(api.circuit_commutes_with_pauli(r, "iz")["relation"], "anticommutes")

    def test_entradas_invalidas(self):
        r = _req(("h", [0]))
        for bad in ("Z", "ZZZ", "ZA", "", None, 5, ["Z", "Z"]):
            with self.assertRaises(ValueError, msg=bad):
                api.circuit_commutes_with_pauli(r, bad)


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CommutesWithPauliMcpTests(unittest.TestCase):
    def test_uso_conservacion_de_pauli(self):
        # CX(control 0, objetivo 1): Z del control se conserva; X del control se propaga a XX
        # (no se conserva) y ZZ se convierte en Z del objetivo.
        cx = _req(("cx", [0, 1]))
        self.assertEqual(_ok("circuit_commutes_with_pauli",
                             {"request": cx, "pauli": "IZ"})["relation"], "commutes")
        for pauli in ("IX", "ZZ"):
            self.assertEqual(_ok("circuit_commutes_with_pauli",
                                 {"request": cx, "pauli": pauli})["relation"], "neither", pauli)
        # La lectura simulada confirma el efecto: |01> bajo CX(0,1) pasa a |11>.
        prepared = _req(("x", [0]), ("cx", [0, 1]))
        self.assertEqual(_ok("circuit_simulate", {"request": prepared})["counts"], {"11": 81})
        # Z en el qubit 0 invierte el signo de X, aunque no cambie los conteos.
        flip = _req(("z", [0]))
        self.assertEqual(_ok("circuit_commutes_with_pauli",
                             {"request": flip, "pauli": "IX"})["relation"], "anticommutes")
        self.assertEqual(_ok("circuit_simulate", {"request": flip})["counts"], {"00": 81})
        self.assertIn("circuit_commutes_with_pauli",
                      _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_commutes_with_pauli",
                                      {"request": flip, "pauli": "Z"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
