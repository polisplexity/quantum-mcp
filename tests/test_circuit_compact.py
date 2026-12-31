"""circuit_compact: quita qubits ociosos y renumera, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api, circuits
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _probs(request):
    """Oraculo independiente: probabilidades exactas por estado (cadena, qubit 0 a la derecha)."""
    n, instructions = circuits._plan(request)[0]["qubits"], circuits._plan(request)[1]
    vec = api._unitary(instructions, n)[0]
    return {format(i, f"0{n}b"): abs(a) ** 2 for i, a in enumerate(vec) if abs(a) > 1e-12}


# qubits 1 y 3 ociosos: h(0), cx(0,2)
CIRCUIT = _req(("h", [0]), ("cx", [0, 2]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompactMcpTests(unittest.TestCase):
    def test_mcp_quita_qubits_ociosos_uso_compact_idle(self):
        tools, err, text = asyncio.run(_call("circuit_compact", {"request": CIRCUIT}))
        self.assertIn("circuit_compact", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: el circuito pedia 4 qubits aunque solo 2 trabajaban
        self.assertEqual(out["qubits"], 2)
        self.assertEqual(out["active"], [0, 2])
        self.assertEqual(out["idle"], [1, 3])
        self.assertEqual(out["mapping"], {"0": 0, "2": 1})
        self.assertEqual(out["request"]["gates"][1]["qubits"], [0, 1])
        # control negativo: el original no cambia de tamano
        self.assertEqual(CIRCUIT["qubits"], 4)

    def test_mcp_rechaza_circuito_sin_puertas(self):
        _, err, _ = asyncio.run(_call("circuit_compact", {"request": _req()}))
        self.assertTrue(err)


class CompactUnitTests(unittest.TestCase):
    def test_distribucion_igual_salvo_bits_ociosos(self):
        out = api.circuit_compact(CIRCUIT)
        original = _probs(CIRCUIT)
        compact = _probs(out["request"])
        # reinsertar ceros en los qubits ociosos reproduce la distribucion original
        rebuilt = {}
        for state, p in compact.items():
            bits = ["0"] * 4
            for new, old in enumerate(out["active"]):
                bits[3 - old] = state[len(state) - 1 - new]
            rebuilt["".join(bits)] = p
        self.assertEqual(set(rebuilt), set(original))
        for state, p in original.items():
            self.assertAlmostEqual(rebuilt[state], p)

    def test_sin_ociosos_no_cambia_nada(self):
        full = _req(("h", [0]), ("cx", [0, 1]), qubits=2)
        out = api.circuit_compact(full)
        self.assertEqual(out["request"], full)
        self.assertEqual(out["idle"], [])

    def test_orden_relativo_se_conserva(self):
        out = api.circuit_compact(_req(("cx", [3, 1]), qubits=5))
        self.assertEqual(out["active"], [1, 3])
        self.assertEqual(out["request"]["gates"], [{"gate": "cx", "qubits": [1, 0]}])

    def test_error_de_lectura_por_qubit_se_renumera(self):
        req = _req(("h", [0]), ("cx", [0, 2]),
                   readout_error_by_qubit={"0": 0.1, "1": 0.2, "2": 0.3})
        out = api.circuit_compact(req)["request"]
        self.assertEqual(out["readout_error_by_qubit"], {"0": 0.1, "1": 0.3})
        only_idle = _req(("h", [0]), readout_error_by_qubit={"2": 0.3})
        self.assertNotIn("readout_error_by_qubit", api.circuit_compact(only_idle)["request"])

    def test_entradas_invalidas(self):
        for bad in (_req(), {"qubits": 2}, "x", _req(("h", [9]))):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_compact(bad)

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_compact", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
