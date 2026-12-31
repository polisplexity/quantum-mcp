"""circuit_resources: conteo de puertas Clifford / T / Toffoli, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# 2 Clifford de 1 qubit + 1 cx, 2 t, 1 tdg, 1 ccx: oraculo contado a mano
MIXED = _req(("h", [0]), ("t", [0]), ("cx", [0, 1]), ("tdg", [1]), ("t", [2]),
             ("s", [2]), ("ccx", [0, 1, 2]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ResourcesMcpTests(unittest.TestCase):
    def test_mcp_cuenta_t_y_clifford_uso_resource_count(self):
        tools, err, text = asyncio.run(_call("circuit_resources", {"request": MIXED}))
        self.assertIn("circuit_resources", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes: solo se conocia la profundidad, no cuantas puertas T costaba el circuito
        self.assertEqual((out["gates"], out["clifford"], out["t_count"], out["ccx"]),
                         (7, 3, 3, 1))
        self.assertEqual(out["t_count_with_ccx"], 10)
        self.assertEqual(out["two_qubit"], 1)
        self.assertEqual(out["per_gate"], {"ccx": 1, "cx": 1, "h": 1, "s": 1, "t": 2, "tdg": 1})

    def test_mcp_rechaza_puerta_fuera_de_rango(self):
        _, err, _ = asyncio.run(_call("circuit_resources", {"request": _req(("t", [9]))}))
        self.assertTrue(err)


class ResourcesUnitTests(unittest.TestCase):
    def test_circuito_sin_puertas(self):
        out = api.circuit_resources(_req())
        self.assertEqual((out["gates"], out["clifford"], out["t_count"], out["depth"]),
                         (0, 0, 0, 0))
        self.assertEqual(out["per_gate"], {})

    def test_solo_clifford_no_cuesta_t(self):
        out = api.circuit_resources(_req(("h", [0]), ("cx", [0, 1]), ("swap", [1, 2]),
                                         ("cz", [0, 2])))
        self.assertEqual((out["clifford"], out["t_count"], out["two_qubit"]), (4, 0, 3))

    def test_solo_ccx_se_cobra_siete(self):
        out = api.circuit_resources(_req(("ccx", [0, 1, 2]), ("ccx", [2, 1, 0])))
        self.assertEqual((out["t_count"], out["t_count_with_ccx"], out["clifford"]), (0, 14, 0))

    def test_profundidad_coincide_con_layers(self):
        self.assertEqual(api.circuit_resources(MIXED)["depth"],
                         len(api.circuit_layers(MIXED)["layers"]))

    def test_entradas_invalidas(self):
        for bad in ({"qubits": 2}, "x", _req(("t", [9]))):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_resources(bad)

    def test_declarada_en_capacidades(self):
        self.assertIn("circuit_resources", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
