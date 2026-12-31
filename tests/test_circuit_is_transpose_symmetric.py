"""circuit_is_transpose_symmetric: decide de forma exacta si la unitaria es igual a su traspuesta."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class TransposeSymmetricApiTests(unittest.TestCase):
    def test_simetricas(self):
        for gates in ((("h", [0]),), (("cx", [0, 1]),), (("s", [0]),), (("t", [1]),),
                      (("swap", [0, 1]),), (("cz", [0, 1]),)):
            out = api.circuit_is_transpose_symmetric(_req(*gates))
            self.assertTrue(out["symmetric"], gates)
        self.assertTrue(api.circuit_is_transpose_symmetric(_req())["symmetric"])

    def test_no_simetricas(self):
        # y^T = -y; dos cx cruzados forman un ciclo de 3 estados (no simetrico).
        for gates in ((("y", [0]),), (("cx", [0, 1]), ("cx", [1, 0])),
                      (("h", [0]), ("s", [0]))):
            out = api.circuit_is_transpose_symmetric(_req(*gates))
            self.assertFalse(out["symmetric"], gates)
            self.assertGreater(out["max_deviation"], 1e-6)

    def test_distinta_de_hermitiana(self):
        y = _req(("y", [0]))
        self.assertTrue(api.circuit_is_hermitian(y)["hermitian"])
        self.assertFalse(api.circuit_is_transpose_symmetric(y)["symmetric"])
        s = _req(("s", [0]))
        self.assertFalse(api.circuit_is_hermitian(s)["hermitian"])
        self.assertTrue(api.circuit_is_transpose_symmetric(s)["symmetric"])

    def test_limite_de_qubits(self):
        with self.assertRaises(ValueError):
            api.circuit_is_transpose_symmetric(_req(("x", [0]), qubits=5))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class TransposeSymmetricMcpTests(unittest.TestCase):
    def test_uso_unitaria_traspuesta_simetrica(self):
        tool = "circuit_is_transpose_symmetric"
        self.assertTrue(_ok(tool, {"request": _req(("h", [0]), ("cx", [0, 1]))})["symmetric"]
                        is False)
        self.assertTrue(_ok(tool, {"request": _req(("h", [0]))})["symmetric"])
        # Un circuito simetrico y su inversa dan la misma lectura en el simulador.
        s = _req(("x", [0]), ("x", [1]), ("swap", [0, 1]))
        self.assertTrue(_ok(tool, {"request": s})["symmetric"])
        self.assertEqual(_ok("circuit_simulate", {"request": s})["counts"], {"11": 81})
        # x en un solo hilo seguido de swap es un ciclo de 4 estados: no simétrico.
        self.assertFalse(_ok(tool, {"request": _req(("x", [0]), ("swap", [0, 1]))})["symmetric"])
        self.assertFalse(_ok(tool, {"request": _req(("y", [0]))})["symmetric"])
        self.assertIn(tool, _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call(tool, {"request": {"gates": "x"}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
