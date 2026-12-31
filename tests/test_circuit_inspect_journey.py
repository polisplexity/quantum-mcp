"""Recorrido QASM -> draw -> critical_path -> gate_slack -> simulate por MCP stdio, Aer local."""

import asyncio
import json
import unittest

from test_circuit_compare_histograms import _call, _have_client

QASM = ('OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\ncreg c[3];\n'
        "x q[1];\nh q[0];\nx q[0];\nh q[0];\ncx q[1],q[2];\n")


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class InspectJourneyTests(unittest.TestCase):
    def test_recorrido_uso_inspeccionar_y_simular(self):
        imported = _ok("circuit_from_qasm", {"qasm": QASM, "shots": 81, "seed": 13})
        self.assertEqual(imported["gates"], 5)
        request = imported["request"]
        drawn = _ok("circuit_draw", {"request": request})
        self.assertEqual(drawn["depth"], 3)
        path = _ok("circuit_critical_path", {"request": request})
        self.assertEqual(path["length"], path["depth"])
        slack = _ok("circuit_gate_slack", {"request": request})
        self.assertEqual(slack["critical"], [1, 2, 3])
        self.assertEqual(slack["movable"], [0, 4])
        # La cadena critica elegida esta contenida en las puertas criticas.
        self.assertTrue({item["index"] for item in path["path"]} <= set(slack["critical"]))
        # Oraculo a mano: h,x,h deja q0 en 0; x(1) y cx(1,2) ponen q1=q2=1 -> "110".
        self.assertEqual(_ok("circuit_simulate", {"request": request})["counts"], {"110": 81})

    def test_recorrido_rechaza_qasm_con_rotaciones(self):
        _, err, text = asyncio.run(_call("circuit_from_qasm", {
            "qasm": QASM.replace("x q[1];", "rx(0.5) q[1];")}))
        self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
