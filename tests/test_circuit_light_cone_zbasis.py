"""circuit_light_cone con z_basis: el cono sabe que un control solo se lee por su valor."""

import asyncio
import itertools
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _kinds(out):
    return [(g["gate"], g["qubits"]) for g in out["request"]["gates"]]


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class LightConeZBasisMcpTests(unittest.TestCase):
    def test_via_mcp_uso_cono_base_z(self):
        # h0; cx(0,1); cx(0,2): leer solo q0. Los cx tienen a q0 de control: no la alteran.
        req = _req(("h", [0]), ("cx", [0, 1]), ("cx", [0, 2]))
        tools, err, text = asyncio.run(_call(
            "circuit_light_cone", {"request": req, "qubits": [0], "z_basis": True}))
        self.assertIn("circuit_light_cone", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(_kinds(out), [("h", [0])])
        self.assertEqual(out["dropped"], [1, 2])
        # Antes (sin z_basis) conservaba las tres puertas.
        _, err, text = asyncio.run(_call(
            "circuit_light_cone", {"request": req, "qubits": [0]}))
        self.assertFalse(err, text)
        self.assertEqual(len(json.loads(text)["request"]["gates"]), 3)

    def test_mcp_rechaza_z_basis_no_booleano(self):
        _, err, _ = asyncio.run(_call("circuit_light_cone", {
            "request": _req(("h", [0])), "qubits": [0], "z_basis": "si"}))
        self.assertTrue(err)


class LightConeZBasisUnitTests(unittest.TestCase):
    def _marginal(self, req, qubits):
        return api.circuit_exact_marginal(req, qubits)["marginal"]

    def test_marginal_se_conserva_en_circuitos_variados(self):
        circuits = [
            _req(("h", [0]), ("cx", [0, 1]), ("cx", [0, 2])),
            _req(("h", [0]), ("h", [1]), ("cz", [0, 1]), ("h", [1]), ("cx", [1, 2])),
            _req(("h", [0]), ("z", [0]), ("h", [0]), ("cx", [0, 1]), ("t", [1]), ("h", [1])),
            _req(("h", [0]), ("h", [1]), ("ccx", [0, 1, 2]), ("s", [2]), ("h", [2])),
            _req(("h", [0]), ("cx", [0, 1]), ("h", [1]), ("cx", [1, 2]), ("z", [0])),
        ]
        for circuit in circuits:
            for size in (1, 2):
                for chosen in itertools.combinations(range(3), size):
                    out = api.circuit_light_cone(circuit, list(chosen), z_basis=True)
                    self.assertEqual(self._marginal(out["request"], list(chosen)),
                                     self._marginal(circuit, list(chosen)),
                                     (chosen, _kinds(out)))

    def test_fase_antes_de_hadamard_no_se_descarta(self):
        # h0; z0; h0 -> q0 = 1. La z se lee por la h posterior: debe quedar.
        circuit = _req(("h", [0]), ("z", [0]), ("h", [0]))
        out = api.circuit_light_cone(circuit, [0], z_basis=True)
        self.assertEqual(out["dropped"], [])
        self.assertEqual(self._marginal(out["request"], [0]), {"1": 1.0})

    def test_fase_pura_antes_de_la_medicion_se_descarta(self):
        out = api.circuit_light_cone(_req(("h", [0]), ("t", [0]), ("z", [0])), [0],
                                     z_basis=True)
        self.assertEqual(_kinds(out), [("h", [0])])

    def test_objetivo_de_cx_si_arrastra_al_control(self):
        circuit = _req(("h", [0]), ("cx", [0, 1]))
        out = api.circuit_light_cone(circuit, [1], z_basis=True)
        self.assertEqual(out["dropped"], [])
        self.assertEqual(out["cone_qubits"], [0, 1])

    def test_por_omision_el_cono_clasico_no_cambia(self):
        circuit = _req(("h", [0]), ("cx", [0, 1]), ("cx", [0, 2]))
        self.assertEqual(api.circuit_light_cone(circuit, [0]),
                         api.circuit_light_cone(circuit, [0], z_basis=False))
        self.assertEqual(len(api.circuit_light_cone(circuit, [0])["request"]["gates"]), 3)

    def test_entrada_intacta(self):
        circuit = _req(("h", [0]), ("cx", [0, 1]))
        copia = json.loads(json.dumps(circuit))
        api.circuit_light_cone(circuit, [0], z_basis=True)
        self.assertEqual(circuit, copia)


if __name__ == "__main__":
    unittest.main()
