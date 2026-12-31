"""circuit_rebase reescribe tambien puertas de un qubit (z, x, y, s, sdg); MCP stdio con Aer local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates):
    return {**api.circuit_example(), "qubits": 2, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


def _names(out):
    return [g["gate"] for g in out["request"]["gates"]]


class RebaseOneQubitTests(unittest.TestCase):
    def test_z_en_base_h_s_cx_y_x_en_base_h_s(self):
        z = api.circuit_rebase(_req(("z", [0])), ["h", "s", "cx"], verify=True)
        self.assertEqual(_names(z), ["s", "s"])
        self.assertIs(z["verified"]["equivalent"], True)
        x = api.circuit_rebase(_req(("x", [0])), ["h", "s"], verify=True)
        self.assertEqual(_names(x), ["h", "s", "s", "h"])
        self.assertIs(x["verified"]["equivalent"], True)
        y = api.circuit_rebase(_req(("y", [1])), ["h", "s"], verify=True)
        self.assertEqual(set(_names(y)), {"h", "s"})
        self.assertIs(y["verified"]["equivalent"], True)

    def test_s_sdg_en_base_t_y_alternativas(self):
        s = api.circuit_rebase(_req(("s", [0])), ["t", "h"], verify=True)
        self.assertEqual(_names(s), ["t", "t"])
        sdg = api.circuit_rebase(_req(("sdg", [0])), ["s", "h"], verify=True)
        self.assertEqual(_names(sdg), ["s", "s", "s"])
        self.assertIs(sdg["verified"]["equivalent"], True)

    def test_t_y_tdg_entre_si_siete_veces(self):
        t = api.circuit_rebase(_req(("h", [0]), ("t", [0])), ["h", "tdg"], verify=True)
        self.assertEqual(_names(t), ["h"] + ["tdg"] * 7)
        self.assertIs(t["verified"]["equivalent"], True)
        tdg = api.circuit_rebase(_req(("tdg", [1])), ["t"], verify=True)
        self.assertEqual(_names(tdg), ["t"] * 7)
        self.assertIs(tdg["verified"]["equivalent"], True)
        # ccx con base h, cx, t (sin tdg): sus tdg pasan a t x7
        req3 = {**_req(("ccx", [0, 1, 2])), "qubits": 3}
        ccx = api.circuit_rebase(req3, ["h", "cx", "t"], verify=True)
        self.assertTrue(set(_names(ccx)) <= {"h", "cx", "t"})
        self.assertIs(ccx["verified"]["equivalent"], True)

    def test_y_en_base_clifford_t_h_t(self):
        y = api.circuit_rebase(_req(("h", [0]), ("y", [1])), ["h", "t"], verify=True)
        self.assertTrue(set(_names(y)) <= {"h", "t"})
        self.assertIs(y["verified"]["equivalent"], True)
        self.assertEqual(y["rebased"][0]["index"], 1)
        # y sigue yendo a z x si la base lo permite (regresion)
        zx = api.circuit_rebase(_req(("y", [0])), ["z", "x"])
        self.assertEqual(_names(zx), ["z", "x"])
        with self.assertRaises(ValueError):
            api.circuit_rebase(_req(("y", [0])), ["h", "cx"])

    def test_negativos_sin_regla_aplicable(self):
        with self.assertRaises(ValueError):
            api.circuit_rebase(_req(("t", [0])), ["h", "s"])   # t no cabe sin t ni tdg
        with self.assertRaises(ValueError):
            api.circuit_rebase(_req(("z", [0])), ["h", "cx"])  # z necesita s o x

    def test_regresion_puertas_en_la_base_y_cz_siguen_igual(self):
        same = api.circuit_rebase(_req(("z", [0]), ("h", [1])), ["z", "h"])
        self.assertEqual(_names(same), ["z", "h"])
        self.assertEqual(same["rebased"], [])
        cz = api.circuit_rebase(_req(("cz", [0, 1])), ["h", "cx"])
        self.assertEqual(_names(cz), ["h", "cx", "h"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RebaseOneQubitMcpTests(unittest.TestCase):
    def test_recorrido_mcp_uso_rebase_one_qubit(self):
        circuit = _req(("x", [0]), ("z", [1]), ("h", [1]), ("y", [0]))
        base = _ok("circuit_simulate", {"request": circuit})
        out = _ok("circuit_rebase", {"request": circuit, "basis": ["h", "s"],
                                     "verify": True})
        self.assertTrue(set(_names(out)) <= {"h", "s"})
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RebaseTTdgMcpTests(unittest.TestCase):
    def test_recorrido_mcp_uso_rebase_t_sin_tdg(self):
        circuit = _req(("h", [0]), ("t", [0]), ("h", [0]), ("cx", [0, 1]), ("tdg", [1]))
        base = _ok("circuit_simulate", {"request": circuit})
        out = _ok("circuit_rebase", {"request": circuit, "basis": ["h", "cx", "tdg"],
                                     "verify": True})
        self.assertTrue(set(_names(out)) <= {"h", "cx", "tdg"})
        self.assertEqual(_names(out).count("tdg"), 8)
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])

@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RebaseYCliffordTMcpTests(unittest.TestCase):
    def test_recorrido_mcp_uso_rebase_y_clifford_t(self):
        circuit = _req(("h", [0]), ("y", [1]), ("cx", [0, 1]))
        base = _ok("circuit_simulate", {"request": circuit})
        out = _ok("circuit_rebase", {"request": circuit, "basis": ["h", "t", "cx"],
                                     "verify": True})
        self.assertTrue(set(_names(out)) <= {"h", "t", "cx"})
        self.assertGreater(out["gate_count"]["after"], out["gate_count"]["before"])
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])
        _, bad, _ = asyncio.run(_call("circuit_rebase", {"request": circuit,
                                                         "basis": ["h", "cx"]}))
        self.assertTrue(bad)

    def test_recorrido_mcp_uso_rebase_base_solo_tdg(self):
        # base con tdg pero sin t ni s: z = tdg^4, luego x e y llegan por z
        circuit = _req(("h", [0]), ("x", [1]), ("y", [1]), ("cx", [0, 1]))
        base = _ok("circuit_simulate", {"request": circuit})
        out = _ok("circuit_rebase", {"request": circuit, "basis": ["h", "tdg", "cx"],
                                     "verify": True})
        self.assertTrue(set(_names(out)) <= {"h", "tdg", "cx"})
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])
        # z directo en una base con solo t: cuatro t
        zt = _ok("circuit_rebase", {"request": _req(("z", [0])), "basis": ["t"],
                                    "verify": True})
        self.assertEqual(_names(zt), ["t"] * 4)
        self.assertIs(zt["verified"]["equivalent"], True)
        # control negativo: sin t, tdg ni s no hay forma de llegar a x
        _, bad, _ = asyncio.run(_call("circuit_rebase", {"request": circuit,
                                                         "basis": ["h", "cx"]}))
        self.assertTrue(bad)

@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RebasePauliBasesMcpTests(unittest.TestCase):
    def test_recorrido_mcp_uso_rebase_bases_pauli(self):
        # z con base {x, y}: x y = i z; x con base {y, z}: y z = i x (fase global)
        circuit = _req(("x", [0]), ("z", [0]), ("x", [1]), ("cx", [0, 1]))
        base = _ok("circuit_simulate", {"request": circuit})
        for basis, gate in ((["x", "y", "cx"], "z"), (["y", "z", "cx"], "x")):
            out = _ok("circuit_rebase", {"request": _req((gate, [0])), "basis": basis,
                                         "verify": True})
            self.assertTrue(set(_names(out)) <= set(basis))
            self.assertEqual(len(_names(out)), 2)
            self.assertIs(out["verified"]["equivalent"], True)
        full = _ok("circuit_rebase", {"request": circuit, "basis": ["x", "y", "cx"],
                                      "verify": True})
        self.assertEqual(_names(full).count("y"), 1)
        self.assertIs(full["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": full["request"]})
        self.assertEqual(after["counts"], base["counts"])
        # negativo: con solo x y cx no se llega a z
        _, bad, _ = asyncio.run(_call("circuit_rebase", {"request": _req(("z", [0])),
                                                         "basis": ["x", "cx"]}))
        self.assertTrue(bad)


if __name__ == "__main__":
    unittest.main()
