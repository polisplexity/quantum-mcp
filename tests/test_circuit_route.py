"""circuit_route: SWAPs para que cada puerta de dos qubits caiga en una arista (local)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RouteMcpTests(unittest.TestCase):
    def test_cx_extremos_en_linea_uso_route_swaps(self):
        circuit = _req(("h", [0]), ("cx", [0, 2]))
        tools, err, text = asyncio.run(_call("circuit_route", {
            "request": circuit, "topology": "line", "verify": True}))
        self.assertIn("circuit_route", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["swaps_inserted"], 2)
        self.assertEqual(out["cx_added"], 6)
        self.assertTrue(out["compatible_after"])
        self.assertTrue(out["verified"]["equivalent"])
        # antes: el cx 0-2 no estaba en la linea; despues solo usa aristas 0-1 y 1-2
        self.assertEqual(
            [(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
            [("h", [0]), ("swap", [0, 1]), ("cx", [1, 2]), ("swap", [0, 1])])

    def test_presupuesto_swaps_uso_route_max_swaps(self):
        circuit = _req(("h", [0]), ("cx", [0, 2]))
        args = {"request": circuit, "topology": "line"}
        # antes: el enrutado no decia si cabia en un maximo de SWAPs
        _, err, text = asyncio.run(_call("circuit_route", args))
        self.assertFalse(err, text)
        base = json.loads(text)
        self.assertNotIn("swap_budget", base)
        # oraculo independiente: swaps contados sobre el circuito entregado
        contados = sum(1 for g in base["request"]["gates"] if g["gate"] == "swap")
        self.assertEqual(contados, 2)
        _, err, text = asyncio.run(_call("circuit_route", {**args, "max_swaps": 2}))
        self.assertFalse(err, text)
        justo = json.loads(text)
        self.assertEqual(justo["swap_budget"], {"limit": 2, "actual": 2, "ok": True})
        self.assertEqual(justo["request"], base["request"])  # no cambia el enrutado
        # control negativo: un SWAP menos se marca sin error
        _, err, text = asyncio.run(_call("circuit_route", {**args, "max_swaps": 1}))
        self.assertFalse(err, text)
        self.assertFalse(json.loads(text)["swap_budget"]["ok"])
        # compartir SWAPs puede hacer que quepa
        dos = _req(("cx", [0, 2]), ("cx", [0, 2]))
        _, err, text = asyncio.run(_call("circuit_route", {
            "request": dos, "topology": "line", "share_swaps": True, "max_swaps": 2}))
        self.assertFalse(err, text)
        self.assertTrue(json.loads(text)["swap_budget"]["ok"])
        for malo in (-1, True, "2", 1.5):
            _, err, _ = asyncio.run(_call("circuit_route", {**args, "max_swaps": malo}))
            self.assertTrue(err, malo)

    def test_mcp_rechaza_mapa_y_topologia_juntos(self):
        _, err, _ = asyncio.run(_call("circuit_route", {
            "request": _req(("cx", [0, 1])), "topology": "line",
            "coupling_map": [[0, 1]]}))
        self.assertTrue(err)


class RouteUnitTests(unittest.TestCase):
    def test_sin_cambios_si_ya_es_compatible(self):
        circuit = _req(("cx", [0, 1]), ("cx", [1, 2]))
        out = api.circuit_route(circuit, topology="line")
        self.assertEqual(out["swaps_inserted"], 0)
        self.assertEqual(out["request"]["gates"], circuit["gates"])

    def test_equivale_en_ambos_ordenes_y_distancia_tres(self):
        for wires in ([0, 3], [3, 0]):
            circuit = _req(("h", [wires[0]]), ("cx", wires), ("cz", wires), qubits=4)
            out = api.circuit_route(circuit, topology="line", verify=True)
            self.assertEqual(out["swaps_inserted"], 8, wires)
            self.assertTrue(out["compatible_after"], wires)
            self.assertTrue(out["verified"]["equivalent"], wires)

    def test_mapa_explicito_con_camino_largo(self):
        circuit = _req(("cx", [0, 2]))
        out = api.circuit_route(circuit, coupling_map=[[0, 1], [1, 2]], verify=True)
        self.assertEqual(out["swaps_inserted"], 2)
        self.assertTrue(out["verified"]["equivalent"])

    def test_control_negativo_sin_swaps_no_equivale(self):
        circuit = _req(("h", [0]), ("cx", [0, 2]))
        wrong = _req(("h", [0]), ("cx", [0, 1]))
        self.assertFalse(api.circuit_equivalent(circuit, wrong)["equivalent"])

    def test_errores(self):
        circuit = _req(("cx", [0, 2]))
        with self.assertRaises(ValueError):  # 2 queda aislado
            api.circuit_route(circuit, coupling_map=[[0, 1]])
        with self.assertRaises(ValueError):
            api.circuit_route(circuit, topology="line", verify="si")
        with self.assertRaises(ValueError):
            api.circuit_route(circuit)
        with self.assertRaises(ValueError):  # ccx en linea no es una terna conectada
            api.circuit_route(_req(("ccx", [0, 1, 2])), topology="line")
        out = api.circuit_route(_req(("ccx", [0, 1, 2])), topology="full")
        self.assertEqual(out["swaps_inserted"], 0)

    def test_limite_de_puertas(self):
        circuit = _req(*[("cx", [0, 2])] * 50)
        with self.assertRaises(ValueError):  # 50 * 3 puertas > 128
            api.circuit_route(circuit, topology="line")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ShareSwapsTests(unittest.TestCase):
    def test_dos_cx_extremos_comparten_swaps_uso_route_share_swaps(self):
        circuit = _req(("cx", [0, 2]), ("cx", [0, 2]))
        tools, err, text = asyncio.run(_call("circuit_route", {
            "request": circuit, "topology": "line", "verify": True, "share_swaps": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        # antes (sin share_swaps): 4 SWAPs y 12 cx; despues: 2 SWAPs y 6 cx
        self.assertEqual(out["swaps_inserted"], 2)
        self.assertEqual(out["cx_added"], 6)
        self.assertTrue(out["verified"]["equivalent"])
        self.assertEqual(
            [(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
            [("swap", [0, 1]), ("cx", [1, 2]), ("cx", [1, 2]), ("swap", [0, 1])])

    def test_regresion_sin_share_swaps_igual_que_antes(self):
        circuit = _req(("cx", [0, 2]), ("cx", [0, 2]))
        out = api.circuit_route(circuit, topology="line", verify=True)
        self.assertEqual(out["swaps_inserted"], 4)
        self.assertEqual(out["gate_count"]["after"], 6)

    def test_no_cancela_swaps_del_usuario(self):
        circuit = _req(("swap", [0, 1]), ("swap", [0, 1]), ("cx", [0, 1]))
        out = api.circuit_route(circuit, topology="line", verify=True, share_swaps=True)
        self.assertEqual(out["gate_count"], {"before": 3, "after": 3})
        self.assertEqual(out["swaps_inserted"], 0)

    def test_share_swaps_distinto_de_bool_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_route(_req(("cx", [0, 2])), topology="line", share_swaps="si")

    def test_cx_distintos_no_se_cancelan_si_no_coinciden(self):
        circuit = _req(("cx", [0, 2]), ("cx", [2, 0]))
        out = api.circuit_route(circuit, topology="line", verify=True, share_swaps=True)
        self.assertTrue(out["verified"]["equivalent"])
        self.assertTrue(out["compatible_after"])


if __name__ == "__main__":
    unittest.main()
