"""circuit_relabel: renombra los qubits con una permutacion, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from quantum_mcp import circuits
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(request):
    return [(g["gate"], g["qubits"]) for g in request["gates"]]


def _basis_after(request):
    """Indice del estado base al que lleva |0..0> (oraculo exacto, sin simulador)."""
    meta, ins = circuits._plan(request)
    column = api._unitary(ins, meta["qubits"])[0]
    return max(range(len(column)), key=lambda k: abs(column[k]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RelabelMcpTests(unittest.TestCase):
    def test_mcp_renombra_qubits_uso_circuit_relabel(self):
        req = _req(("x", [0]), ("cx", [0, 1]))
        tools, err, text = asyncio.run(_call("circuit_relabel",
                                             {"request": req, "mapping": [2, 0, 1]}))
        self.assertIn("circuit_relabel", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_names(out["request"]), [("x", [2]), ("cx", [2, 0])])
        self.assertFalse(out["identity"])
        # x(0), cx(0,1) deja 11 (indice 3); renombrado 0->2, 1->0 deja los bits 2 y 0 (indice 5)
        self.assertEqual((_basis_after(req), _basis_after(out["request"])), (3, 5))

    def test_mcp_rechaza_una_no_permutacion(self):
        _, err, _ = asyncio.run(_call("circuit_relabel",
                                      {"request": _req(("h", [0])), "mapping": [0, 0, 1]}))
        self.assertTrue(err)


class RelabelUnitTests(unittest.TestCase):
    def test_identidad_no_cambia_el_circuito(self):
        req = _req(("h", [0]), ("cx", [0, 2]))
        out = api.circuit_relabel(req, [0, 1, 2])
        self.assertTrue(out["identity"])
        self.assertEqual(_names(out["request"]), _names(req))

    def test_la_inversa_devuelve_el_original(self):
        req = _req(("h", [0]), ("cx", [0, 1]), ("ccx", [0, 1, 2]))
        mid = api.circuit_relabel(req, [1, 2, 0])["request"]
        back = api.circuit_relabel(mid, [2, 0, 1])["request"]
        self.assertEqual(_names(back), _names(req))

    def test_no_modifica_la_entrada(self):
        req = _req(("x", [0]))
        api.circuit_relabel(req, [1, 0, 2])
        self.assertEqual(_names(req), [("x", [0])])

    def test_rechaza_mapeos_invalidos(self):
        req = _req(("h", [0]))
        for bad in ([0, 1], [0, 1, 3], [0, 0, 1], [0, 1, True], [0.0, 1, 2], "012", None):
            with self.assertRaises(ValueError):
                api.circuit_relabel(req, bad)


if __name__ == "__main__":
    unittest.main()
