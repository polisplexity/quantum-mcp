"""circuit_decompose: cz, swap y ccx reescritos con h, t, tdg y cx (local, sin simulador)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DecomposeMcpTests(unittest.TestCase):
    def test_toffoli_a_cx_uso_descomponer_puertas(self):
        circuit = _req(("h", [0]), ("h", [1]), ("ccx", [0, 1, 2]), ("cz", [0, 2]),
                       ("swap", [1, 2]), qubits=3)
        tools, err, text = asyncio.run(_call("circuit_decompose", {
            "request": circuit, "verify": True}))
        self.assertIn("circuit_decompose", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["decomposed_gates"], 3)
        self.assertEqual(out["gate_count"], {"before": 5, "after": 2 + 15 + 3 + 3})
        # ccx (1 gate) -> 6 cx; cz -> 1 cx; swap -> 3 cx
        self.assertEqual(out["two_qubit_gates"], {"before": 3, "after": 10})
        used = {g["gate"] for g in out["request"]["gates"]}
        self.assertTrue(used <= {"h", "t", "tdg", "cx"}, used)
        self.assertTrue(out["verified"]["equivalent"])
        # el circuito original no cambia y la salida se puede certificar aparte
        _, e2, t2 = asyncio.run(_call("circuit_equivalent", {
            "first": circuit, "second": out["request"]}))
        self.assertFalse(e2, t2)
        self.assertTrue(json.loads(t2)["equivalent"])

    def test_decompose_mcp_rechaza_entrada_invalida(self):
        base = _req(("swap", [0, 1]))
        for bad in (["cx"], [], ["cz", "cz"], ["swap", 3]):
            _, err, _ = asyncio.run(_call("circuit_decompose", {"request": base, "gates": bad}))
            self.assertTrue(err, bad)


class DecomposeUnitTests(unittest.TestCase):
    def test_cada_regla_es_equivalente(self):
        for gate, wires, n in (("cz", [0, 1], 2), ("cz", [1, 0], 2), ("swap", [0, 2], 3),
                               ("ccx", [0, 1, 2], 3), ("ccx", [2, 0, 1], 3)):
            out = api.circuit_decompose(_req((gate, wires), qubits=n), verify=True)
            self.assertTrue(out["verified"]["equivalent"], (gate, wires))
            self.assertEqual(out["decomposed"][0]["gate"], gate)

    def test_la_regla_de_cz_no_vale_para_otra_puerta(self):
        # control negativo: una reescritura equivocada si seria detectada por la unitaria
        wrong = _req(("h", [1]), ("cx", [0, 1]), ("h", [0]))
        good = api.circuit_decompose(_req(("cz", [0, 1])))["request"]
        self.assertFalse(api.circuit_equivalent(_req(("cz", [0, 1])), wrong)["equivalent"])
        self.assertTrue(api.circuit_equivalent(_req(("cz", [0, 1])), good)["equivalent"])

    def test_seleccion_deja_el_resto_igual(self):
        circuit = _req(("cz", [0, 1]), ("swap", [0, 1]), ("x", [0]))
        out = api.circuit_decompose(circuit, gates=["swap"])
        self.assertEqual(out["decomposed_gates"], 1)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]],
                         ["cz", "cx", "cx", "cx", "x"])
        self.assertNotIn("verified", out)
        # sin puertas decomponibles: nada cambia
        plain = _req(("h", [0]), ("cx", [0, 1]))
        same = api.circuit_decompose(plain)
        self.assertEqual(same["request"]["gates"], plain["gates"])
        self.assertEqual(same["decomposed_gates"], 0)

    def test_limites_y_tipos(self):
        for bad in ([], ["cx"], ["cz", "cz"], "cz", [1]):
            with self.assertRaises(ValueError):
                api.circuit_decompose(_req(("cz", [0, 1])), gates=bad)
        with self.assertRaises(ValueError):
            api.circuit_decompose(_req(("cz", [0, 1])), verify="si")
        # 9 ccx -> 135 puertas: supera el limite de 128
        many = _req(*[("ccx", [0, 1, 2])] * 9, qubits=3)
        with self.assertRaises(ValueError):
            api.circuit_decompose(many)

    def test_capabilities_lo_anuncia(self):
        self.assertIn("circuit_decompose", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
