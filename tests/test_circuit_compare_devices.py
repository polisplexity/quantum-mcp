"""circuit_compare_devices: compilar un circuito para varios dispositivos descritos y elegir."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


LINE = {"name": "linea", "directed_map": [[0, 1], [1, 2]]}
TRIANGLE = {"name": "triangulo", "directed_map": [[0, 1], [1, 2], [0, 2]]}
REVERSE_LINE = {"name": "linea-inversa", "directed_map": [[1, 0], [2, 1]]}
DISTANT = _req(("cx", [0, 2]))
REVERSED = _req(("cx", [1, 0]))


class CompareDevicesApiTests(unittest.TestCase):
    def test_distante_gana_el_triangulo(self):
        out = api.circuit_compare_devices(DISTANT, [LINE, TRIANGLE])
        line, tri = out["results"]
        self.assertEqual(tri["two_qubit_gates_after"], 1)
        self.assertGreater(line["two_qubit_gates_after"], 1)
        self.assertEqual((out["best"], out["best_name"]), (1, "triangulo"))
        self.assertEqual(out["best_request"]["gates"], [{"gate": "cx", "qubits": [0, 2]}])

    def test_desempate_por_profundidad(self):
        out = api.circuit_compare_devices(REVERSED, [LINE, REVERSE_LINE])
        self.assertEqual(out["results"][0]["two_qubit_gates_after"],
                         out["results"][1]["two_qubit_gates_after"])
        self.assertGreater(out["results"][0]["depth_after"], out["results"][1]["depth_after"])
        self.assertEqual(out["best"], 1)

    def test_empate_total_menor_indice_y_nombre_por_defecto(self):
        out = api.circuit_compare_devices(REVERSED, [{"directed_map": [[1, 0]]},
                                                     {"directed_map": [[1, 0]]}])
        self.assertEqual((out["best"], out["best_name"]), (0, "device0"))

    def test_dispositivo_inadecuado_no_oculta_el_resto(self):
        out = api.circuit_compare_devices(DISTANT, [{"name": "malo", "directed_map": [[0, 9]]},
                                                    TRIANGLE])
        self.assertFalse(out["results"][0]["compiled"])
        self.assertTrue(out["results"][0]["error"])
        self.assertEqual((out["compiled_count"], out["failed_count"], out["best"]), (1, 1, 1))

    def test_presupuesto_filtra_y_puede_dejar_sin_mejor(self):
        out = api.circuit_compare_devices(DISTANT, [LINE, TRIANGLE], max_two_qubit_gates=1)
        self.assertEqual([r["within_budget"] for r in out["results"]], [False, True])
        self.assertEqual(out["best"], 1)
        none = api.circuit_compare_devices(DISTANT, [LINE], max_two_qubit_gates=1)
        self.assertIsNone(none["best"])
        self.assertIsNone(none["best_name"])
        self.assertIsNone(none["best_request"])

    def test_rechazos_globales(self):
        for bad in ([], [TRIANGLE] * 7, "x", None, [3], [{"directed_map": [[0, 1]], "extra": 1}],
                    [{"name": "", "directed_map": [[0, 1]]}],
                    [{"name": "x" * 41, "directed_map": [[0, 1]]}], [{"name": 5}]):
            if bad == [{"name": 5}]:
                bad = [{"name": 5, "directed_map": [[0, 1]]}]
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_compare_devices(DISTANT, bad)
        for bad_budget in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                api.circuit_compare_devices(DISTANT, [TRIANGLE], max_depth=bad_budget)
        with self.assertRaises(ValueError):
            api.circuit_compare_devices(_req(("x", [7])), [TRIANGLE])

    def test_no_cambia_compile_for_device(self):
        single = api.circuit_compile_for_device(REVERSED, REVERSE_LINE["directed_map"])
        multi = api.circuit_compare_devices(REVERSED, [REVERSE_LINE])
        self.assertEqual(multi["best_request"], single["request"])

    def test_anunciada(self):
        self.assertIn("circuit_compare_devices", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareDevicesMcpTests(unittest.TestCase):
    def test_uso_comparar_dispositivos(self):
        tools, err, text = asyncio.run(_call("circuit_compare_devices", {
            "request": DISTANT, "devices": [LINE, TRIANGLE]}))
        self.assertFalse(err, text)
        self.assertIn("circuit_compare_devices", tools)
        out = json.loads(text)
        self.assertEqual((out["best"], out["best_name"]), (1, "triangulo"))
        self.assertEqual([r["compiled"] for r in out["results"]], [True, True])
        _, err, _ = asyncio.run(_call("circuit_compare_devices", {
            "request": DISTANT, "devices": []}))
        self.assertTrue(err)
