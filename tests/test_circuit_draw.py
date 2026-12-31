"""circuit_draw por MCP stdio: diagramas de texto con oraculo escrito a mano."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _circuit(qubits, gates):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": q} for g, q in gates]}


def _draw(qubits, gates):
    _, err, text = asyncio.run(_call("circuit_draw", {"request": _circuit(qubits, gates)}))
    return err, text


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DrawTests(unittest.TestCase):
    def test_bell_uso_dibujar_circuito(self):
        err, text = _draw(2, [("h", [1]), ("cx", [1, 0])])
        self.assertFalse(err, text)
        out = json.loads(text)
        # Oraculo escrito a mano: H en q1 (capa 0), luego control en q1 y objetivo en q0.
        self.assertEqual(out["lines"], ["q0: ----X-", "q1: -H--@-"])
        self.assertEqual(out["diagram"], "q0: ----X-\nq1: -H--@-")
        self.assertEqual((out["depth"], out["qubits"]), (2, 2))

    def test_cruce_y_ancho_variable(self):
        err, text = _draw(3, [("h", [0]), ("cx", [0, 2])])
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["lines"], ["q0: -H--@-", "q1: ----|-", "q2: ----X-"])
        err, text = _draw(2, [("sdg", [0]), ("h", [1])])
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["lines"], ["q0: -SDG-", "q1: --H--"])
        err, text = _draw(3, [("ccx", [0, 1, 2]), ("swap", [0, 2])])
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["lines"], ["q0: -@--x-", "q1: -@--|-", "q2: -X--x-"])

    def test_cruce_en_columna_propia_uso_dibujo_sin_ocultar_cruces(self):
        # Oraculo escrito a mano: una puerta sobre un cable cruzado va a otra columna.
        casos = [
            ([("cx", [0, 2]), ("h", [1])], ["q0: -@----", "q1: -|--H-", "q2: -X----"]),
            ([("h", [1]), ("cx", [0, 2])], ["q0: ----@-", "q1: -H--|-", "q2: ----X-"]),
        ]
        for gates, esperado in casos:
            with self.subTest(gates=gates):
                err, text = _draw(3, gates)
                self.assertFalse(err, text)
                out = json.loads(text)
                self.assertEqual(out["lines"], esperado)
                # La profundidad sigue siendo la de circuit_layers; el dibujo usa 2 columnas.
                self.assertEqual((out["depth"], out["columns"]), (1, 2))
                self.assertEqual(out["depth"], api.circuit_layers(_circuit(3, gates))["depth"])
        # Regresion: puertas disjuntas sin cruce siguen compartiendo columna.
        out = json.loads(_draw(3, [("h", [0]), ("h", [1]), ("x", [2])])[1])
        self.assertEqual((out["depth"], out["columns"]), (1, 1))

    def test_profundidad_coincide_con_capas_y_sin_puertas(self):
        gates = [("h", [0]), ("h", [1]), ("cx", [0, 1]), ("t", [2]), ("cz", [1, 2])]
        out = json.loads(_draw(3, gates)[1])
        self.assertEqual(out["depth"], api.circuit_layers(_circuit(3, gates))["depth"])
        self.assertEqual(len(out["lines"]), 3)
        self.assertEqual(json.loads(_draw(2, [])[1])["lines"], ["q0: ", "q1: "])

    def test_rechaza_entrada_invalida(self):
        for qubits, gates in [(2, [("rx", [0])]), (2, [("cx", [0, 0])]), (2, [("h", [5])]),
                              (2, [("cx", [0])])]:
            with self.subTest(gates=gates):
                err, _ = _draw(qubits, gates)
                self.assertTrue(err)
        self.assertIn("circuit_draw", api.circuit_capabilities()["operations"]
                      if "operations" in api.circuit_capabilities() else
                      json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
