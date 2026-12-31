"""z_target de circuit_simplify: z(t) cx(c,t) z(t) -> cx(c,t) z(c), por API y por MCP stdio."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, *gates):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


class ZTargetApiTests(unittest.TestCase):
    def test_reduce_tres_puertas_a_dos_y_es_equivalente(self):
        circuit = _req(2, ("z", [1]), ("cx", [0, 1]), ("z", [1]))
        out = api.circuit_simplify(circuit, z_target=True, verify=True)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("cx", [0, 1]), ("z", [0])])
        self.assertEqual(out["shifted_gates"], 1)
        self.assertEqual(out["gate_count"], 2)
        self.assertIs(out["verified"]["equivalent"], True)

    def test_negativo_sin_la_opcion_no_cambia_nada(self):
        out = api.circuit_simplify(_req(2, ("z", [1]), ("cx", [0, 1]), ("z", [1])))
        self.assertEqual(out["gate_count"], 3)
        self.assertNotIn("shifted", out)

    def test_negativo_z_en_el_control_o_no_vecina_no_se_mueve(self):
        for gates in ((("z", [0]), ("cx", [0, 1]), ("z", [0])),   # cancela por conmutar
                      (("z", [1]), ("h", [1]), ("cx", [0, 1]), ("z", [1]))):
            out = api.circuit_simplify(_req(2, *gates), z_target=True)
            self.assertEqual(out["shifted_gates"], 0)

    def test_all_rules_no_lo_activa_y_rechaza_no_booleano(self):
        out = api.circuit_simplify(_req(2, ("z", [1]), ("cx", [0, 1]), ("z", [1])),
                                   all_rules=True)
        self.assertEqual(out["gate_count"], 3)
        with self.assertRaises(ValueError):
            api.circuit_simplify(_req(2, ("z", [1])), z_target="yes")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ZTargetMcpTests(unittest.TestCase):
    def test_recorrido_uso_simplify_z_target(self):
        circuit = _req(2, ("x", [0]), ("z", [1]), ("cx", [0, 1]), ("z", [1]))
        base = _ok("circuit_simulate", {"request": circuit})
        self.assertEqual(base["counts"], {"11": 81})
        out = _ok("circuit_simplify", {"request": circuit, "z_target": True, "verify": True})
        self.assertEqual(out["shifted_gates"], 1)
        self.assertEqual(out["gate_count"], 3)
        self.assertIs(out["verified"]["equivalent"], True)
        after = _ok("circuit_simulate", {"request": out["request"]})
        self.assertEqual(after["counts"], base["counts"])
        plain = _ok("circuit_simplify", {"request": circuit})
        self.assertEqual(plain["gate_count"], 4)


if __name__ == "__main__":
    unittest.main()
