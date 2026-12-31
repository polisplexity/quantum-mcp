# test_nativo_estimator_validacion.py
# Valida con un QDK FALSO (modulos inyectados en sys.modules, sin QDK real ni proveedores) la
# comprobacion de la tabla de estimaciones de tools/nativo_estimator.py: estimate_once y case.
# Simulacion local; el estimador real se prueba en test_nativo_estimator.py.
import os, sys, types, unittest
from types import SimpleNamespace as Row
from unittest import mock

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_estimator as ne


def fake_qdk(tables):
    """Devuelve el dict de modulos falsos; cada llamada a estimate entrega la siguiente tabla."""
    pending = list(tables)
    qdk = types.ModuleType("qdk")
    qsharp = types.ModuleType("qdk.qsharp")
    qsharp.init = lambda: None
    qsharp.eval = lambda program: None
    qdk.qsharp = qsharp
    code = types.ModuleType("qdk.code")
    code.AdderStudy = object()
    qre = types.ModuleType("qdk.qre")
    qre.LatticeSurgery = mock.MagicMock()
    qre.PSSPC = mock.MagicMock()
    qre.estimate = lambda *a, **k: pending.pop(0)
    app = types.ModuleType("qdk.qre.application")
    app.QSharpApplication = mock.MagicMock()
    models = types.ModuleType("qdk.qre.models")
    for name in ("GateBased", "RoundBasedFactory", "SurfaceCode"):
        setattr(models, name, mock.MagicMock())
    return {"qdk": qdk, "qdk.qsharp": qsharp, "qdk.code": code, "qdk.qre": qre,
            "qdk.qre.application": app, "qdk.qre.models": models}


def ok(q, r, e=0.001):
    return Row(qubits=q, runtime=r, error=e)


class TestValidacionTabla(unittest.TestCase):
    def run_once(self, table):
        with mock.patch.dict(sys.modules, fake_qdk([table])):
            return ne.estimate_once("p", 500)

    def test_tabla_valida_se_ordena_por_qubits(self):
        points, elapsed = self.run_once([ok(20, 5), ok(10, 9)])
        self.assertEqual([(p["qubits"], p["runtime_ns"]) for p in points], [(10, 9), (20, 5)])
        self.assertGreaterEqual(elapsed, 0)

    def test_tabla_vacia_se_rechaza(self):
        with self.assertRaisesRegex(RuntimeError, "no feasible"):
            self.run_once([])

    def test_valores_invalidos_se_rechazan(self):
        casos = {
            "qubits cero": ([ok(0, 5)], "qubit count"),
            "qubits bool": ([ok(True, 5)], "qubit count"),
            "qubits float": ([ok(10.0, 5)], "qubit count"),
            "runtime cero": ([ok(10, 0)], "runtime"),
            "runtime negativo": ([ok(10, -3)], "runtime"),
            "error sobre presupuesto": ([ok(10, 5, 0.02)], "Error budget"),
            "error negativo": ([ok(10, 5, -0.001)], "Error budget"),
            "error entero": ([ok(10, 5, 0)], "Error budget"),
            "qubits duplicados": ([ok(10, 9), ok(10, 5)], "dominated or duplicate"),
            "dominado": ([ok(10, 5), ok(20, 7)], "dominated or duplicate"),
            "runtime repetido": ([ok(10, 5), ok(20, 5)], "dominated or duplicate"),
        }
        for nombre, (tabla, mensaje) in casos.items():
            with self.subTest(nombre):
                with self.assertRaisesRegex(RuntimeError, mensaje):
                    self.run_once(tabla)

    def test_error_en_el_limite_se_acepta(self):
        points, _ = self.run_once([ok(10, 5, ne.MAX_ERROR), ok(11, 4, 0.0)])
        self.assertEqual(len(points), 2)


class TestCase(unittest.TestCase):
    def test_repeticion_distinta_se_rechaza(self):
        with mock.patch.dict(sys.modules, fake_qdk([[ok(10, 9)], [ok(10, 8)]])):
            with self.assertRaisesRegex(RuntimeError, "Reinitializing"):
                ne.case(1, 500)

    def test_repeticion_igual_y_programa_con_repeticiones(self):
        with mock.patch.dict(sys.modules, fake_qdk([[ok(10, 9)], [ok(10, 9)]])):
            c = ne.case(3, 500)
        self.assertTrue(c["repeat_identical"])
        self.assertIn("1..3", c["program"])
        self.assertEqual(c["request"], dict(schema_version=1, repetitions=3, measurement_ns=500))

    def test_frontera_de_referencia_solo_para_8_y_500(self):
        ref = [ok(q, r) for q, r in ne.REFERENCE_FRONTIER]
        with mock.patch.dict(sys.modules, fake_qdk([ref, ref])):
            self.assertEqual(len(ne.case(8, 500)["points"]), 6)
        alterada = [ok(q + (1 if i == 2 else 0), r) for i, (q, r) in enumerate(ne.REFERENCE_FRONTIER)]
        with mock.patch.dict(sys.modules, fake_qdk([alterada, alterada])):
            with self.assertRaisesRegex(RuntimeError, "reference frontier changed"):
                ne.case(8, 500)
        # Otras entradas no se comparan con la referencia fijada.
        with mock.patch.dict(sys.modules, fake_qdk([alterada, alterada])):
            self.assertEqual(len(ne.case(8, 1000)["points"]), 6)


if __name__ == "__main__":
    unittest.main()
