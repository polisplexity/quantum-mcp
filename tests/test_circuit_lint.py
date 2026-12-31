"""circuit_lint: revision previa de un circuito, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LintMcpTests(unittest.TestCase):
    def test_mcp_senala_ocioso_y_redundante_uso_circuit_lint(self):
        req = _req(("h", [0]), ("x", [1]), ("x", [1]), ("cx", [0, 1]), qubits=3)
        tools, err, text = asyncio.run(_call("circuit_lint", {"request": req}))
        self.assertIn("circuit_lint", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        codes = {f["code"]: f for f in out["findings"]}
        self.assertEqual(set(codes), {"idle_qubit", "removable_gates"})
        self.assertEqual(codes["idle_qubit"]["qubits"], [2])
        self.assertEqual(out["removed_gates"], 2)
        self.assertEqual(codes["removable_gates"]["gates"][0]["gates"], [1, 2])
        self.assertFalse(out["clean"])

    def test_mcp_fix_devuelve_circuito_saneado_uso_circuit_lint_fix(self):
        req = _req(("h", [0]), ("x", [1]), ("x", [1]), ("cx", [0, 2]), qubits=4)
        _, err, text = asyncio.run(_call("circuit_lint", {"request": req, "fix": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["fixed_qubits"], out["fixed_gates"]), (2, 2))
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["fixed"]["gates"]],
                         [("h", [0]), ("cx", [0, 1])])
        # control negativo: sin fix no hay circuito saneado; fix no booleano se rechaza
        _, _, plain = asyncio.run(_call("circuit_lint", {"request": req}))
        self.assertNotIn("fixed", json.loads(plain))
        _, err2, _ = asyncio.run(_call("circuit_lint", {"request": req, "fix": "si"}))
        self.assertTrue(err2)
        # el saneado simula igual que el original sobre los qubits activos (referencia: Bell)
        sim = json.loads(asyncio.run(_call("circuit_simulate",
                                           {"request": out["fixed"]}))[2])
        self.assertEqual(set(sim["counts"]), {"00", "11"})

    def test_mcp_senala_puertas_fuera_de_base_uso_circuit_lint_base(self):
        req = _req(("h", [0]), ("cz", [0, 1]), ("swap", [1, 2]), qubits=3)
        _, err, text = asyncio.run(_call("circuit_lint",
                                         {"request": req, "basis": ["h", "cx"]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        f = {x["code"]: x for x in out["findings"]}["outside_basis"]
        self.assertEqual([(g["index"], g["gate"]) for g in f["gates"]], [(1, "cz"), (2, "swap")])
        self.assertEqual(f["outside_counts"], {"cz": 1, "swap": 1})
        self.assertFalse(out["clean"])
        # control: dentro de la base no hay hallazgo; sin basis tampoco; base invalida se rechaza
        ok = json.loads(asyncio.run(_call("circuit_lint", {
            "request": req, "basis": ["h", "cz", "swap"]}))[2])
        self.assertNotIn("outside_basis", [x["code"] for x in ok["findings"]])
        plain = json.loads(asyncio.run(_call("circuit_lint", {"request": req}))[2])
        self.assertNotIn("outside_basis", [x["code"] for x in plain["findings"]])
        for bad in ([], ["h", "h"], ["nope"], "h"):
            _, err2, _ = asyncio.run(_call("circuit_lint", {"request": req, "basis": bad}))
            self.assertTrue(err2, bad)

    def test_mcp_senala_acoplamiento_uso_circuit_lint_acoplamiento(self):
        req = _req(("cx", [0, 1]), ("cx", [1, 0]), ("cx", [0, 2]), qubits=3)
        _, err, text = asyncio.run(_call("circuit_lint",
                                         {"request": req, "directed_map": [[0, 1]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        f = {x["code"]: x for x in out["findings"]}["coupling_violation"]
        self.assertEqual([(g["index"], g["status"]) for g in f["gates"]],
                         [(1, "reversed"), (2, "absent")])
        self.assertEqual(f["fix"], "circuit_route")
        self.assertFalse(out["clean"])
        # control: mapa que admite todo y llamada sin mapa no dan hallazgo
        ok = json.loads(asyncio.run(_call("circuit_lint", {
            "request": req, "directed_map": [[0, 1], [1, 0], [0, 2]]}))[2])
        self.assertNotIn("coupling_violation", [x["code"] for x in ok["findings"]])
        plain = json.loads(asyncio.run(_call("circuit_lint", {"request": req}))[2])
        self.assertNotIn("coupling_violation", [x["code"] for x in plain["findings"]])
        for bad in ([], [[0, 0]], [[0, 9]], "x"):
            _, err2, _ = asyncio.run(_call("circuit_lint",
                                           {"request": req, "directed_map": bad}))
            self.assertTrue(err2, bad)

    def test_doc_ejemplo_circuit_lint_docs(self):
        req = _req(("h", [0]), ("h", [0]), ("cx", [1, 0]), qubits=3)
        _, err, text = asyncio.run(_call("circuit_lint", {
            "request": req, "fix": True, "directed_map": [[0, 1]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        f = {x["code"]: x for x in out["findings"]}
        self.assertEqual([(g["index"], g["status"]) for g in f["coupling_violation"]["gates"]],
                         [(2, "reversed")])
        self.assertEqual(f["coupling_violation"]["fix"], "circuit_orient_cx")
        self.assertEqual(f["idle_qubit"]["qubits"], [2])
        self.assertEqual(f["removable_gates"]["removed_gates"], 2)
        self.assertEqual(out["fixed"]["qubits"], 2)
        self.assertEqual(out["fixed"]["gates"], [{"gate": "cx", "qubits": [1, 0]}])
        self.assertFalse(out["clean"])
        # lo documentado: sin argumentos opcionales no aparece 'fixed' ni acoplamiento
        plain = json.loads(asyncio.run(_call("circuit_lint", {"request": req}))[2])
        self.assertNotIn("fixed", plain)
        self.assertNotIn("coupling_violation", [x["code"] for x in plain["findings"]])

    def test_fix_todo_cancelado_y_vacio(self):
        out = api.circuit_lint(_req(("z", [0]), ("z", [0]), qubits=2), fix=True)
        self.assertEqual(out["fixed_gates"], 0)
        self.assertEqual(api.circuit_lint(_req(qubits=2), fix=True)["fixed_gates"], 0)
        self.assertNotIn("fixed", api.circuit_lint(_req(("h", [0]))))

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(_call("circuit_lint", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)


class LintUnitTests(unittest.TestCase):
    def test_circuito_limpio(self):
        out = api.circuit_lint(_req(("h", [0]), ("cx", [0, 1]), qubits=2))
        self.assertTrue(out["clean"])
        self.assertEqual(out["findings"], [])
        self.assertEqual(out["removed_gates"], 0)

    def test_circuito_vacio_solo_avisa_vacio(self):
        out = api.circuit_lint(_req())
        self.assertEqual([f["code"] for f in out["findings"]], ["empty_circuit"])

    def test_entrada_intacta_y_anunciada(self):
        a = _req(("z", [0]), ("z", [0]))
        before = json.dumps(a)
        out = api.circuit_lint(a)
        self.assertEqual(json.dumps(a), before)
        self.assertEqual(out["removed_gates"], 2)
        self.assertIn("circuit_lint", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
