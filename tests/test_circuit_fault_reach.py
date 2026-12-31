"""circuit_fault_reach: alcance estructural de un error, contrastado con el oraculo exacto."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


CHAIN = (("h", [0]), ("cx", [0, 1]), ("h", [2]), ("cx", [2, 3]), ("cx", [1, 2]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FaultReachMcpTests(unittest.TestCase):
    def test_via_mcp_uso_alcance_de_fallo(self):
        req = _req(("h", [0]), ("cx", [0, 1]), ("h", [2]), ("cx", [2, 3]))
        tools, err, text = asyncio.run(_call(
            "circuit_fault_reach", {"request": req, "qubit": 0}))
        self.assertIn("circuit_fault_reach", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["reached"], [0, 1])
        self.assertEqual(out["safe"], [2, 3])
        self.assertEqual(out["spread"], [0, 1])
        # Un cx puente (1,2) al final lleva el fallo a q2, pero no hacia atras a q3.
        _, err, text = asyncio.run(_call(
            "circuit_fault_reach", {"request": _req(*CHAIN), "qubit": 0}))
        self.assertFalse(err, text)
        puente = json.loads(text)
        self.assertEqual((puente["reached"], puente["safe"]), ([0, 1, 2], [3]))

    def test_via_mcp_uso_alcance_de_fallo_por_tipo(self):
        req = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), qubits=3)
        res = {}
        for error in ("any", "z", "x"):
            _, err, text = asyncio.run(_call(
                "circuit_fault_reach", {"request": req, "qubit": 1, "after": 1, "error": error}))
            self.assertFalse(err, text)
            res[error] = json.loads(text)
        # Un z en el control de cx(1,2) no llega a q2; un x si; "any" es la cota conservadora.
        self.assertEqual(res["z"]["reached"], [0, 1])
        self.assertEqual(res["z"]["safe"], [2])
        self.assertEqual(res["x"]["reached"], [1, 2])
        self.assertEqual(res["any"]["reached"], [0, 1, 2])
        _, err, _ = asyncio.run(_call(
            "circuit_fault_reach", {"request": req, "qubit": 1, "error": "w"}))
        self.assertTrue(err)

    def test_mcp_rechaza_indices_invalidos(self):
        for args in ({"qubit": 4}, {"qubit": True}, {"qubit": 0, "after": 99},
                     {"qubit": 0, "after": -1}, {"qubit": "0"}):
            _, err, _ = asyncio.run(_call(
                "circuit_fault_reach", {"request": _req(*CHAIN), **args}))
            self.assertTrue(err, args)


class FaultReachUnitTests(unittest.TestCase):
    def test_after_desplaza_el_instante_del_fallo(self):
        out = api.circuit_fault_reach(_req(*CHAIN), 0, after=2)
        self.assertEqual(out["reached"], [0])  # el h y el cx de q0 ya ocurrieron
        out = api.circuit_fault_reach(_req(*CHAIN), 1, after=4)
        self.assertEqual(out["reached"], [1, 2])
        self.assertEqual(out["first_reach"], [{"qubit": 1, "gate": None},
                                              {"qubit": 2, "gate": 4}])

    def test_fallo_al_final_no_se_propaga(self):
        out = api.circuit_fault_reach(_req(*CHAIN), 3, after=5)
        self.assertEqual((out["reached"], out["spread"]), ([3], []))

    def test_seguros_conservan_su_marginal_ante_un_error(self):
        # Oraculo independiente: inyectar x o h en la entrada y comparar marginales exactos.
        req = _req(("h", [0]), ("cx", [0, 1]), ("h", [2]), ("cx", [2, 3]))
        out = api.circuit_fault_reach(req, 0)
        base = api.circuit_exact_marginal(req, out["safe"])["marginal"]
        for fault in ("x", "h", "y"):
            faulty = {**req, "gates": [{"gate": fault, "qubits": [0]}] + req["gates"]}
            self.assertEqual(
                api.circuit_exact_marginal(faulty, out["safe"])["marginal"], base)

    def test_seguros_por_tipo_de_error_contra_oraculo(self):
        circuitos = (
            (("h", [0]), ("cx", [0, 1]), ("cz", [1, 2]), ("h", [2]), ("cx", [2, 3])),
            (("h", [1]), ("s", [1]), ("cx", [1, 0]), ("swap", [0, 2]), ("t", [2]),
             ("cx", [2, 3])),
            (("h", [0]), ("h", [1]), ("ccx", [0, 1, 2]), ("cz", [2, 3])),
            (("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), ("cx", [2, 3])),
        )
        pauli = {"x": ["x"], "z": ["z"], "y": ["y"]}
        mas_finos = 0
        for gates in circuitos:
            req = _req(*gates)
            for error in ("x", "z", "y"):
                for after in range(len(gates) + 1):
                    for qubit in range(4):
                        out = api.circuit_fault_reach(req, qubit, after, error)
                        anyr = api.circuit_fault_reach(req, qubit, after)
                        self.assertTrue(set(out["reached"]) <= set(anyr["reached"]))
                        mas_finos += out["reached"] != anyr["reached"]
                        if not out["safe"]:
                            continue
                        lista = [{"gate": g, "qubits": list(q)} for g, q in gates]
                        lista.insert(after, {"gate": pauli[error][0], "qubits": [qubit]})
                        base = api.circuit_exact_marginal(req, out["safe"])["marginal"]
                        sucio = api.circuit_exact_marginal(
                            {**req, "gates": lista}, out["safe"])["marginal"]
                        self.assertEqual(sucio, base, (gates, error, after, qubit))
        self.assertGreater(mas_finos, 0)

    def test_error_invalido_y_valor_por_defecto(self):
        req = _req(*CHAIN)
        with self.assertRaises(ValueError):
            api.circuit_fault_reach(req, 0, 0, "w")
        self.assertEqual(api.circuit_fault_reach(req, 0)["error"], "any")

    def test_entrada_intacta(self):
        req = _req(*CHAIN)
        copia = json.loads(json.dumps(req))
        api.circuit_fault_reach(req, 0)
        self.assertEqual(req, copia)

    def test_indice_invalido_en_python(self):
        for qubit, after in ((9, 0), (True, 0), (0, -1), (0, 6)):
            with self.assertRaises(ValueError):
                api.circuit_fault_reach(_req(*CHAIN), qubit, after)


if __name__ == "__main__":
    unittest.main()
