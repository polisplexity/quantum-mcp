"""circuit_measurement_dead_gates: fases que la medicion final no ve, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: h0 z0 h0 -> la Z se lee (da 1), no es muerta. x0 t0 cx(0,1) -> la T
# solo precede a un control: muerta. s1 al final sobre q1 tras h1: muerta (ultima puerta).
_LEIDA = (("h", [0]), ("z", [0]), ("h", [0]))
_MIXTO = (("x", [0]), ("t", [0]), ("cx", [0, 1]), ("h", [1]), ("s", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DeadGatesMcpTests(unittest.TestCase):
    def test_uso_puertas_de_fase_muertas(self):
        tools, err, text = asyncio.run(
            _call("circuit_measurement_dead_gates", {"request": _req(*_MIXTO)}))
        self.assertIn("circuit_measurement_dead_gates", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["dead"], [1, 4])
        self.assertTrue(out["verified"])
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["x", "cx", "h"])

    def test_via_mcp_uso_fases_sobre_cero_inicial(self):
        # z0 sobre |0> vale 1 aunque h0 lo lea despues; el cz con ambos cables ya
        # tocados por h y leido por h1 se conserva.
        gates = (("z", [0]), ("h", [0]), ("h", [1]), ("cz", [0, 1]), ("h", [1]))
        tools, err, text = asyncio.run(
            _call("circuit_measurement_dead_gates", {"request": _req(*gates)}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["dead"], [0])
        self.assertTrue(out["verified"])
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "h", "cz", "h"])

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(
            _call("circuit_measurement_dead_gates", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)


class DeadGatesUnitTests(unittest.TestCase):
    def test_la_z_entre_hadamards_se_conserva(self):
        out = api.circuit_measurement_dead_gates(_req(*_LEIDA, qubits=1))
        self.assertEqual((out["dead"], out["removed"]), ([], 0))
        probs = api.circuit_exact_probabilities(out["request"])["probabilities"]
        self.assertEqual(list(probs), ["1"])
        self.assertAlmostEqual(probs["1"], 1.0)

    def test_cz_final_es_muerta_y_cz_antes_de_h_no(self):
        out = api.circuit_measurement_dead_gates(_req(("h", [0]), ("h", [1]), ("cz", [0, 1]), ("h", [0])))
        self.assertEqual(out["dead"], [])
        out = api.circuit_measurement_dead_gates(_req(("h", [0]), ("cz", [0, 1])))
        self.assertEqual(out["dead"], [1])
        self.assertTrue(out["verified"])

    def test_cables_vírgenes_y_negativos(self):
        # cz con q1 aun en |0> es identidad aunque h0 y h1 la lean despues.
        out = api.circuit_measurement_dead_gates(
            _req(("h", [0]), ("cz", [0, 1]), ("h", [0]), ("h", [1])))
        self.assertEqual(out["dead"], [1])
        self.assertTrue(out["verified"])
        # una z tras h NO es virgen: se conserva (H Z H = X, da 1).
        out = api.circuit_measurement_dead_gates(_req(("h", [0]), ("z", [0]), ("h", [0]), qubits=1))
        self.assertEqual(out["dead"], [])
        # un cx cuyo objetivo es q1 saca a q1 de |0>: la z posterior se conserva.
        out = api.circuit_measurement_dead_gates(
            _req(("h", [0]), ("cx", [0, 1]), ("z", [1]), ("h", [1])))
        self.assertEqual(out["dead"], [])
        self.assertTrue(out["verified"])

    def test_objetivo_de_cx_bloquea(self):
        # la z en q1 va seguida de un cx cuyo objetivo es q1: no conmuta.
        out = api.circuit_measurement_dead_gates(_req(("h", [1]), ("z", [1]), ("cx", [0, 1])))
        self.assertEqual(out["dead"], [])

    def test_entrada_intacta_y_vacio(self):
        a = _req(*_MIXTO)
        before = json.dumps(a)
        api.circuit_measurement_dead_gates(a)
        self.assertEqual(json.dumps(a), before)
        self.assertEqual(api.circuit_measurement_dead_gates(_req())["dead"], [])

    def test_anunciada_en_capacidades(self):
        self.assertIn("circuit_measurement_dead_gates", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
