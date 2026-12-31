"""circuit_idle_windows: capas en que un qubit espera entre sus puertas, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano. Capas ASAP: h0=0, h1=0, cx01=1, x0=2, x0=3, cx01=4 (profundidad 5).
# q1 ocupa 0,1,4 y espera en 2-3; q0 siempre ocupado; q2 sin puertas.
_GATES = (("h", [0]), ("h", [1]), ("cx", [0, 1]), ("x", [0]), ("x", [0]), ("cx", [0, 1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IdleWindowsMcpTests(unittest.TestCase):
    def test_mcp_encuentra_la_espera_uso_circuit_idle_windows(self):
        tools, err, text = asyncio.run(_call("circuit_idle_windows", {"request": _req(*_GATES)}))
        self.assertIn("circuit_idle_windows", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["depth"], 5)
        self.assertEqual(out["most_exposed"], 1)
        q0, q1, q2 = out["qubits"]
        self.assertEqual((q0["idle_between"], q0["windows"]), (0, []))
        self.assertEqual((q1["busy"], q1["windows"], q1["idle_between"]), (3, [[2, 3]], 2))
        self.assertEqual((q1["leading"], q1["trailing"]), (0, 0))
        self.assertTrue(q2["idle"])
        self.assertIsNone(q2["leading"])

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(_call("circuit_idle_windows", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)


class IdleWindowsUnitTests(unittest.TestCase):
    def test_leading_y_trailing_no_cuentan_como_espera(self):
        # x2 en la capa 0; h0, cx(0,1) encadenan; q1 entra tarde (leading 1) y q2 sale pronto.
        out = api.circuit_idle_windows(_req(("x", [2]), ("h", [0]), ("cx", [0, 1])))
        q = out["qubits"]
        self.assertEqual((q[1]["leading"], q[1]["trailing"], q[1]["idle_between"]), (1, 0, 0))
        self.assertEqual((q[2]["leading"], q[2]["trailing"]), (0, 1))
        self.assertIsNone(out["most_exposed"])

    def test_ventanas_separadas_y_empate_al_indice_menor(self):
        # Capas: cx01=0, cx12=1, cx12=2, cx01=3. q0 ocupa 0 y 3 (espera 1-2); q1 siempre;
        # q2 ocupa 1-2 (leading 1, trailing 1). Solo q0 espera: gana el indice 0.
        out = api.circuit_idle_windows(_req(("cx", [0, 1]), ("cx", [1, 2]), ("cx", [1, 2]),
                                            ("cx", [0, 1])))
        q = out["qubits"]
        self.assertEqual(q[0]["windows"], [[1, 2]])
        self.assertEqual(q[1]["idle_between"], 0)
        self.assertEqual((q[2]["leading"], q[2]["trailing"], q[2]["idle_between"]), (1, 1, 0))
        self.assertEqual(out["most_exposed"], 0)

    def test_circuito_vacio_y_entrada_intacta(self):
        a = _req()
        before = json.dumps(a)
        out = api.circuit_idle_windows(a)
        self.assertTrue(all(r["idle"] for r in out["qubits"]))
        self.assertEqual((out["depth"], out["most_exposed"]), (0, None))
        self.assertEqual(json.dumps(a), before)

    def test_anunciada_en_capacidades(self):
        self.assertIn("circuit_idle_windows", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
