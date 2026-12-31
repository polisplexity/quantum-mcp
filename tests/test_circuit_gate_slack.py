"""circuit_gate_slack: holgura por puerta (ASAP frente a ALAP), local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: q0 lleva h,x,h (capas 0,1,2); x en q1 puede ir en 0,1 o 2 (holgura 2);
# cx(1,2) tras x1 ocupa la capa 1 y puede ir hasta la 2 (holgura 1).
_GATES = (("x", [1]), ("h", [0]), ("x", [0]), ("h", [0]), ("cx", [1, 2]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class GateSlackMcpTests(unittest.TestCase):
    def test_mcp_holgura_uso_circuit_gate_slack(self):
        tools, err, text = asyncio.run(_call("circuit_gate_slack", {"request": _req(*_GATES)}))
        self.assertIn("circuit_gate_slack", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["depth"], 3)
        self.assertEqual([(g["asap"], g["alap"], g["slack"]) for g in out["gates"]],
                         [(0, 1, 1), (0, 0, 0), (1, 1, 0), (2, 2, 0), (1, 2, 1)])
        self.assertEqual(out["critical"], [1, 2, 3])
        self.assertEqual(out["movable"], [0, 4])

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(_call("circuit_gate_slack", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)


class GateSlackUnitTests(unittest.TestCase):
    def test_cadena_unica_sin_holgura(self):
        out = api.circuit_gate_slack(_req(("h", [0]), ("x", [0]), ("h", [0])))
        self.assertEqual(out["critical"], [0, 1, 2])
        self.assertEqual(out["movable"], [])

    def test_la_cadena_critica_esta_incluida_en_las_criticas(self):
        req = _req(*_GATES)
        chain = [p["index"] for p in api.circuit_critical_path(req)["path"]]
        self.assertTrue(set(chain) <= set(api.circuit_gate_slack(req)["critical"]))

    def test_empate_de_cadenas_aparecen_ambas(self):
        # h0 y h1 tienen la misma holgura cero antes de cx(0,1): critical_path da una sola.
        req = _req(("h", [0]), ("h", [1]), ("cx", [0, 1]))
        self.assertEqual(api.circuit_gate_slack(req)["critical"], [0, 1, 2])
        self.assertEqual(len(api.circuit_critical_path(req)["path"]), 2)

    def test_vacio_y_entrada_intacta(self):
        a = _req()
        before = json.dumps(a)
        out = api.circuit_gate_slack(a)
        self.assertEqual((out["gates"], out["depth"], out["critical"]), ([], 0, []))
        self.assertEqual(json.dumps(a), before)

    def test_anunciada_en_capacidades(self):
        self.assertIn("circuit_gate_slack", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
