"""circuit_equivalent: igualdad exacta de unitarias salvo fase global (local, sin simulador)."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class EquivalentMcpTests(unittest.TestCase):
    def test_uso_equivalencia_unitaria(self):
        # swap = tres cx alternados; el circuito simplificado conserva la unitaria
        swap = _req(("swap", [0, 1]))
        three = _req(("cx", [0, 1]), ("cx", [1, 0]), ("cx", [0, 1]))
        tools, err, text = asyncio.run(_call("circuit_equivalent",
                                             {"first": swap, "second": three}))
        self.assertIn("circuit_equivalent", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["equivalent"])
        self.assertEqual(out["global_phase_radians"], 0.0)
        # certifica una salida de circuit_simplify
        busy = _req(("h", [0]), ("z", [0]), ("cx", [0, 1]), ("cx", [0, 2]),
                    ("cx", [0, 1]), ("z", [0]), qubits=3)
        _, e1, t1 = asyncio.run(_call("circuit_simplify", {"request": busy}))
        self.assertFalse(e1, t1)
        short = json.loads(t1)["request"]
        _, e2, t2 = asyncio.run(_call("circuit_equivalent", {"first": busy, "second": short}))
        self.assertFalse(e2, t2)
        self.assertTrue(json.loads(t2)["equivalent"])
        # control negativo: x y z no son la misma puerta
        _, e3, t3 = asyncio.run(_call("circuit_equivalent", {
            "first": _req(("x", [0])), "second": _req(("z", [0]))}))
        self.assertFalse(e3, t3)
        self.assertFalse(json.loads(t3)["equivalent"])
        # entrada invalida: distinto numero de qubits se rechaza en el limite MCP
        _, e4, _ = asyncio.run(_call("circuit_equivalent", {
            "first": _req(("x", [0])), "second": _req(("x", [0]), qubits=3)}))
        self.assertTrue(e4)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SimplifyVerifyMcpTests(unittest.TestCase):
    def test_uso_simplificar_verificado(self):
        busy = _req(("h", [0]), ("z", [0]), ("cx", [0, 1]), ("cx", [0, 2]),
                    ("cx", [0, 1]), ("z", [0]), qubits=3)
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": busy, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["gate_count"], 2)
        self.assertTrue(out["verified"]["equivalent"])
        self.assertEqual(out["verified"]["global_phase_radians"], 0.0)
        # sin verify no aparece el campo (compatibilidad)
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": busy}))
        self.assertFalse(err, text)
        self.assertNotIn("verified", json.loads(text))
        # negativo: verify no booleano se rechaza; con mas de 6 qubits se entrega sin verificar
        _, err, _ = asyncio.run(_call("circuit_simplify", {"request": busy, "verify": "maybe"}))
        self.assertTrue(err)
        big = _req(("x", [0]), ("x", [0]), *[("h", [q]) for q in range(1, 7)], qubits=7)
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": big, "verify": True}))
        self.assertFalse(err, text)
        self.assertIsNone(json.loads(text)["verified"]["equivalent"])
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": big}))
        self.assertFalse(err, text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SimplifyMergePhasesMcpTests(unittest.TestCase):
    def test_uso_fusionar_fases(self):
        # t, cx (t en el control conmuta), t, s: t t -> s, s s -> z; queda z y cx
        req = _req(("t", [0]), ("cx", [0, 1]), ("t", [0]), ("s", [0]))
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": req, "merge_phases": True, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["original_gate_count"], 4)
        self.assertEqual(out["gate_count"], 2)
        self.assertEqual(out["merged_gates"], 2)
        self.assertEqual(sorted(g["gate"] for g in out["request"]["gates"]), ["cx", "z"])
        self.assertTrue(out["verified"]["equivalent"])
        # sin merge_phases la salida no cambia (compatibilidad)
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": req}))
        self.assertFalse(err, text)
        base = json.loads(text)
        self.assertEqual(base["gate_count"], 4)
        self.assertNotIn("merged", base)
        # negativos: t y z no se funden en una sola puerta (5/8); valor no booleano rechazado
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": _req(("t", [0]), ("z", [0])), "merge_phases": True}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["gate_count"], 2)
        _, err, _ = asyncio.run(_call("circuit_simplify", {"request": req,
                                                          "merge_phases": "maybe"}))
        self.assertTrue(err)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SimplifyFoldHadamardsMcpTests(unittest.TestCase):
    def test_uso_plegar_hadamard(self):
        # h x h -> z en q0 y h z h -> x en q1; el cx intermedio no interviene
        req = _req(("h", [0]), ("x", [0]), ("h", [0]), ("h", [1]), ("z", [1]), ("h", [1]),
                   ("cx", [0, 1]))
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": req, "fold_hadamards": True, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["original_gate_count"], 7)
        self.assertEqual(out["gate_count"], 3)
        self.assertEqual(out["folded_gates"], 2)
        self.assertEqual(sorted(g["gate"] for g in out["request"]["gates"]), ["cx", "x", "z"])
        self.assertTrue(out["verified"]["equivalent"])
        # sin la opcion la salida no cambia
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": req}))
        self.assertFalse(err, text)
        base = json.loads(text)
        self.assertEqual(base["gate_count"], 7)
        self.assertNotIn("folded", base)
        # negativos: h y h con un cx entre medio sobre el mismo qubit no se pliega; no booleano
        blocked = _req(("h", [0]), ("x", [0]), ("cx", [0, 1]), ("h", [0]))
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": blocked, "fold_hadamards": True}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["gate_count"], 4)
        _, err, _ = asyncio.run(_call("circuit_simplify", {"request": req,
                                                          "fold_hadamards": "si"}))
        self.assertTrue(err)

    def test_cascada_pliegue_uso_plegar_y_cancelar(self):
        # x h z h x: el pliegue deja x x x, que debe cancelarse hasta un solo x
        req = _req(("x", [0]), ("h", [0]), ("z", [0]), ("h", [0]), ("x", [0]))
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": req, "fold_hadamards": True, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["original_gate_count"], 5)
        self.assertEqual(out["gate_count"], 1)
        self.assertEqual(out["request"]["gates"], [{"gate": "x", "qubits": [0]}])
        self.assertEqual(out["post_fold_removed_gates"], 2)
        self.assertTrue(out["verified"]["equivalent"])
        # control negativo: h x z h no se pliega ni se cancela
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": _req(("h", [0]), ("x", [0]), ("z", [0]), ("h", [0])),
            "fold_hadamards": True}))
        self.assertFalse(err, text)
        neg = json.loads(text)
        self.assertEqual(neg["gate_count"], 4)
        self.assertEqual(neg["post_fold_removed_gates"], 0)

    def test_hadamards_alrededor_de_cz_uso_cz_a_cx(self):
        # h(1) cz(0,1) h(1) = cx(0,1): 3 puertas -> 1, certificado por unitaria exacta
        req = _req(("h", [1]), ("cz", [0, 1]), ("h", [1]))
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": req, "fold_hadamards": True, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["gate_count"], 1)
        self.assertEqual(out["request"]["gates"], [{"gate": "cx", "qubits": [0, 1]}])
        self.assertEqual(out["folded_gates"], 1)
        self.assertTrue(out["verified"]["equivalent"])
        # cz simetrico: h sobre el qubit 0 da cx con control 1 y objetivo 0
        out = json.loads(asyncio.run(_call("circuit_simplify", {
            "request": _req(("h", [0]), ("cz", [0, 1]), ("h", [0])),
            "fold_hadamards": True, "verify": True}))[2])
        self.assertEqual(out["request"]["gates"], [{"gate": "cx", "qubits": [1, 0]}])
        self.assertTrue(out["verified"]["equivalent"])
        # inverso: h sobre el objetivo de un cx lo vuelve cz
        out = json.loads(asyncio.run(_call("circuit_simplify", {
            "request": _req(("h", [1]), ("cx", [0, 1]), ("h", [1])),
            "fold_hadamards": True, "verify": True}))[2])
        self.assertEqual(out["request"]["gates"], [{"gate": "cz", "qubits": [0, 1]}])
        self.assertTrue(out["verified"]["equivalent"])
        # negativos: h sobre el control de un cx no se pliega; sin la opcion tampoco
        ctrl = _req(("h", [0]), ("cx", [0, 1]), ("h", [0]))
        out = json.loads(asyncio.run(_call("circuit_simplify", {
            "request": ctrl, "fold_hadamards": True}))[2])
        self.assertEqual(out["gate_count"], 3)
        out = json.loads(asyncio.run(_call("circuit_simplify", {"request": req}))[2])
        self.assertEqual(out["gate_count"], 3)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FuseSwapsMcpTests(unittest.TestCase):
    def test_tres_cx_alternados_uso_fusionar_swap(self):
        three = _req(("cx", [0, 1]), ("cx", [1, 0]), ("cx", [0, 1]))
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": three, "fuse_swaps": True, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["gate_count"], 1)
        self.assertEqual(out["request"]["gates"], [{"gate": "swap", "qubits": [0, 1]}])
        self.assertEqual(out["fused_gates"], 1)
        self.assertTrue(out["verified"]["equivalent"])
        # con otra puerta en medio sobre esos qubits no se fusiona
        blocked = _req(("cx", [0, 1]), ("h", [1]), ("cx", [1, 0]), ("cx", [0, 1]))
        out = json.loads(asyncio.run(_call("circuit_simplify", {
            "request": blocked, "fuse_swaps": True}))[2])
        self.assertEqual(out["gate_count"], 4)
        self.assertEqual(out["fused_gates"], 0)
        # cx cx cx con el mismo sentido no es swap; sin la opcion no cambia
        same = _req(("cx", [0, 1]), ("h", [0]), ("cx", [0, 1]), ("h", [0]), ("cx", [0, 1]))
        out = json.loads(asyncio.run(_call("circuit_simplify", {
            "request": same, "fuse_swaps": True}))[2])
        self.assertEqual(out["fused_gates"], 0)
        out = json.loads(asyncio.run(_call("circuit_simplify", {"request": three}))[2])
        self.assertEqual(out["gate_count"], 3)
        self.assertNotIn("fused_gates", out)

    def test_fusion_en_unitaria_y_cancela_con_swap_vecino(self):
        # swap + tres cx = dos swap seguidos: se fusiona y luego se cancelan
        req = _req(("swap", [0, 1]), ("cx", [0, 1]), ("cx", [1, 0]), ("cx", [0, 1]))
        out = api.circuit_simplify(req, fuse_swaps=True, verify=True)
        self.assertEqual(out["gate_count"], 0)
        self.assertTrue(out["verified"]["equivalent"])
        with self.assertRaises(ValueError):
            api.circuit_simplify(req, fuse_swaps="si")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FlipCxMcpTests(unittest.TestCase):
    def test_cx_entre_hadamards_uso_invertir_cx(self):
        wrapped = _req(("h", [0]), ("h", [1]), ("cx", [0, 1]), ("h", [0]), ("h", [1]))
        _, err, text = asyncio.run(_call("circuit_simplify", {
            "request": wrapped, "flip_cx": True, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["gate_count"], 1)
        self.assertEqual(out["request"]["gates"], [{"gate": "cx", "qubits": [1, 0]}])
        self.assertEqual(out["flipped_gates"], 1)
        self.assertTrue(out["verified"]["equivalent"])
        # falta una h en un qubit: no se invierte
        partial = _req(("h", [0]), ("cx", [0, 1]), ("h", [0]), ("h", [1]))
        out = json.loads(asyncio.run(_call("circuit_simplify", {
            "request": partial, "flip_cx": True}))[2])
        self.assertEqual(out["gate_count"], 4)
        self.assertEqual(out["flipped_gates"], 0)
        # una puerta intermedia en un qubit tambien lo impide; sin la opcion no cambia
        blocked = _req(("h", [0]), ("h", [1]), ("t", [1]), ("cx", [0, 1]), ("h", [0]),
                       ("h", [1]))
        out = json.loads(asyncio.run(_call("circuit_simplify", {
            "request": blocked, "flip_cx": True}))[2])
        self.assertEqual(out["flipped_gates"], 0)
        out = json.loads(asyncio.run(_call("circuit_simplify", {"request": wrapped}))[2])
        self.assertEqual(out["gate_count"], 5)
        self.assertNotIn("flipped_gates", out)

    def test_inversion_en_unitaria_y_valida_tipo(self):
        # dos cx invertidos seguidos en 3 qubits, con el segundo compartiendo qubit
        req = _req(("h", [0]), ("h", [2]), ("cx", [0, 2]), ("h", [0]), ("h", [2]),
                   ("cx", [2, 1]), qubits=3)
        out = api.circuit_simplify(req, flip_cx=True, verify=True)
        self.assertEqual(out["gate_count"], 2)
        self.assertTrue(out["verified"]["equivalent"])
        with self.assertRaises(ValueError):
            api.circuit_simplify(req, flip_cx="si")


class SimplifyFoldHadamardsUnitTests(unittest.TestCase):
    def test_folds_are_unitary_equivalent(self):
        for mid in ("x", "z"):
            out = api.circuit_simplify(_req(("h", [0]), (mid, [0]), ("h", [0])),
                                       fold_hadamards=True, verify=True)
            self.assertEqual(out["gate_count"], 1)
            self.assertTrue(out["verified"]["equivalent"])
        # y no se pliega
        out = api.circuit_simplify(_req(("h", [0]), ("y", [0]), ("h", [0])), fold_hadamards=True)
        self.assertEqual(out["gate_count"], 3)


class SimplifyMergePhasesUnitTests(unittest.TestCase):
    def test_every_merge_is_unitary_equivalent(self):
        names = ["t", "s", "z", "sdg", "tdg"]
        for a in names:
            for b in names:
                req = _req((a, [0]), (b, [0]))
                out = api.circuit_simplify(req, merge_phases=True, verify=True)
                self.assertTrue(out["verified"]["equivalent"], (a, b))
                self.assertLessEqual(out["gate_count"], 2)

    def test_blocked_by_noncommuting_gate(self):
        req = _req(("t", [0]), ("h", [0]), ("t", [0]))
        self.assertEqual(api.circuit_simplify(req, merge_phases=True)["gate_count"], 3)
        with self.assertRaises(ValueError):
            api.circuit_simplify(req, merge_phases=1)


class SimplifyVerifyUnitTests(unittest.TestCase):
    def test_verify_field_matches_equivalent(self):
        req = _req(("s", [0]), ("sdg", [0]), ("h", [1]))
        out = api.circuit_simplify(req, verify=True)
        self.assertEqual(out["gate_count"], 1)
        self.assertEqual(out["verified"]["max_deviation"], 0.0)
        with self.assertRaises(ValueError):
            api.circuit_simplify(req, verify=1)


class EquivalentUnitTests(unittest.TestCase):
    def test_hand_oracles(self):
        eq = api.circuit_equivalent
        self.assertTrue(eq(_req(("s", [0]), ("s", [0])), _req(("z", [0])))["equivalent"])
        self.assertTrue(eq(_req(("t", [0]), ("t", [0])), _req(("s", [0])))["equivalent"])
        self.assertTrue(eq(_req(("h", [0]), ("z", [0]), ("h", [0])),
                           _req(("x", [0])))["equivalent"])
        # CNOT = H en el objetivo, CZ, H en el objetivo
        self.assertTrue(eq(_req(("cx", [0, 1])),
                           _req(("h", [1]), ("cz", [0, 1]), ("h", [1])))["equivalent"])
        # Toffoli no es un solo CNOT
        self.assertFalse(eq(_req(("ccx", [0, 1, 2]), qubits=3),
                            _req(("cx", [0, 1]), qubits=3))["equivalent"])
        # x z = - z x: equivalentes con fase global pi
        out = eq(_req(("x", [0]), ("z", [0])), _req(("z", [0]), ("x", [0])))
        self.assertTrue(out["equivalent"])
        self.assertAlmostEqual(abs(out["global_phase_radians"]), math.pi, places=9)
        # t no es s ni la identidad
        self.assertFalse(eq(_req(("t", [0])), _req(("s", [0])))["equivalent"])
        self.assertFalse(eq(_req(("t", [0])), _req())["equivalent"])
        self.assertTrue(eq(_req(("t", [0]), ("tdg", [0])), _req())["equivalent"])

    def test_qubit_order_matters(self):
        # cx(0,1) y cx(1,0) son distintas
        self.assertFalse(api.circuit_equivalent(
            _req(("cx", [0, 1])), _req(("cx", [1, 0])))["equivalent"])

    def test_limits_and_listing(self):
        with self.assertRaises(ValueError):
            seven = _req(*[("h", [q]) for q in range(7)], qubits=7)
            api.circuit_equivalent(seven, seven)  # 7 touched qubits: too many for exact
        with self.assertRaises(ValueError):
            api.circuit_equivalent(_req(qubits=2), _req(qubits=3))
        with self.assertRaises(ValueError):
            api.circuit_equivalent({"qubits": 2}, _req())
        self.assertIn("circuit_equivalent", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
