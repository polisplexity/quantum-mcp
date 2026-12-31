"""Frontera exacta del umbral en la API local: «distancia ruteada <= threshold_m, sin redondeo».

Clasificación: cobertura adicional de una regla declarada en capabilities (producto sin cambios). Ejecución: llamada
directa a quantum_mcp.api (clásico exacto, sin hardware ni proveedores); no pasa por cliente MCP.
Oráculo a mano: dos sitios A y B y un origen; con d(A)=umbral el origen queda cubierto (óptimo 1); con el siguiente
float mayor (math.nextafter) no (óptimo 0); con el anterior sí. Control negativo: el sitio B (99 m) nunca cubre.
Los valores 1e308 y 0 se aceptan sin desbordar.
"""

import math
import unittest

from quantum_mcp import api


def request(distance, threshold=10):
    return {"schema_version": 1, "name": "frontera", "threshold_m": threshold,
            "matrix": {"sites": [{"id": "A"}, {"id": "B"}],
                       "schools": [{"id": "s1", "distances_m": [distance, 99],
                                    "status": ["routed", "routed"]}]}}


class UmbralFronteraTests(unittest.TestCase):
    def test_exacto_cubre_y_siguiente_float_no(self):
        self.assertEqual(api.solve(request(10))["optimum"], 1)
        self.assertEqual(api.solve(request(math.nextafter(10, 0)))["optimum"], 1)
        self.assertEqual(api.solve(request(math.nextafter(10, math.inf)))["optimum"], 0)

    def test_regla_declarada_en_capabilities(self):
        self.assertIn("<= threshold_m", api.capabilities()["route_rule"])
        self.assertIn("without rounding", api.capabilities()["route_rule"])

    def test_umbral_flotante_y_entero_equivalentes(self):
        self.assertEqual(api.solve(request(10.0, 10))["optimum"], api.solve(request(10, 10.0))["optimum"])
        self.assertEqual(api.solve(request(0.1, 0.1))["optimum"], 1)
        self.assertEqual(api.solve(request(math.nextafter(0.1, 1), 0.1))["optimum"], 0)

    def test_extremos_aceptados_sin_desbordar(self):
        self.assertEqual(api.solve(request(0, 0))["optimum"], 1)
        self.assertEqual(api.solve(request(1e308, 1e308))["optimum"], 1)
        self.assertEqual(api.solve(request(1e308, 10))["optimum"], 0)

    def test_negativo_distancia_incoherente_rechazada(self):
        for bad in (-1, True, float("nan")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.validate(request(bad))


if __name__ == "__main__":
    unittest.main()
