"""circuit_stabilizers: generadores estabilizadores del estado preparado, exactos y locales."""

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
    return [(g["qubit"], g["pauli"], g["sign"]) for g in out["stabilizers"]]


def _fixes_state(request, out):
    """Oraculo independiente: sign*P aplicado al estado U|0> lo deja igual."""
    n = out["qubits"]
    psi = api._unitary(circuits_plan(request), n)[0]      # columna 0 = U|0...0>
    for g in out["stabilizers"]:
        p = api._pauli_matrix(g["pauli"])
        moved = [g["sign"] * sum(p[r][c] * psi[c] for c in range(len(psi)))
                 for r in range(len(psi))]
        if any(abs(a - b) > 1e-9 for a, b in zip(moved, psi)):
            return False
    return True


def circuits_plan(request):
    return api.circuits._plan(request)[1]


class StabilizersApiTests(unittest.TestCase):
    def test_bell(self):
        r = _req(("h", [0]), ("cx", [0, 1]))
        out = api.circuit_stabilizers(r)
        self.assertTrue(out["stabilizer_state"])
        self.assertEqual(_flat(out), [(0, "XX", 1), (1, "ZZ", 1)])
        self.assertTrue(_fixes_state(r, out))

    def test_x_da_menos_z_y_estado_base(self):
        self.assertEqual(_flat(api.circuit_stabilizers(_req(("x", [0]), qubits=1))),
                         [(0, "Z", -1)])
        self.assertEqual(_flat(api.circuit_stabilizers(_req(qubits=2))),
                         [(0, "IZ", 1), (1, "ZI", 1)])

    def test_ghz_tres_qubits_conserva_estado(self):
        r = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), qubits=3)
        out = api.circuit_stabilizers(r)
        self.assertEqual(_flat(out), [(0, "XXX", 1), (1, "IZZ", 1), (2, "ZZI", 1)])
        self.assertTrue(_fixes_state(r, out))

    def test_no_clifford_se_declara(self):
        out = api.circuit_stabilizers(_req(("h", [0]), ("t", [0]), qubits=1))
        self.assertFalse(out["stabilizer_state"])
        self.assertEqual(out["non_stabilizer_qubits"], [0])
        self.assertEqual(out["stabilizers"], [])

    def test_entradas_invalidas(self):
        with self.assertRaises(ValueError):
            api.circuit_stabilizers(_req(("h", [0]), qubits=5))


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class StabilizersMcpTests(unittest.TestCase):
    def test_uso_estabilizadores_estado(self):
        bell = _req(("h", [0]), ("cx", [0, 1]))
        out = _ok("circuit_stabilizers", {"request": bell})
        self.assertTrue(out["stabilizer_state"])
        self.assertEqual(_flat(out), [(0, "XX", 1), (1, "ZZ", 1)])
        self.assertEqual(set(_ok("circuit_simulate", {"request": bell})["counts"]),
                         {"00", "11"})
        flipped = _ok("circuit_stabilizers", {"request": _req(("x", [0]), qubits=1)})
        self.assertEqual(_flat(flipped), [(0, "Z", -1)])
        loose = _ok("circuit_stabilizers",
                    {"request": _req(("h", [0]), ("t", [0]), qubits=1)})
        self.assertFalse(loose["stabilizer_state"])
        self.assertIn("circuit_stabilizers",
                      _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_stabilizers",
                                      {"request": _req(("h", [0]), qubits=5)}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
