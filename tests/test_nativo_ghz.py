# test_nativo_ghz.py
# Prueba de humo de tools/nativo_ghz.py: recuperación de cuentas, validación de distribuciones,
# cota de Hoeffding con filas sintéticas y control exacto en Aer CPU (simulación local).
# El archivo histórico (Zenodo, etapa 38) no está en el worktree: no se verifica aquí.
import os, sys, unittest
from decimal import Decimal

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_ghz as ng


class TestPuras(unittest.TestCase):
    def test_recover_count(self):
        self.assertEqual(ng.recover_count(Decimal("0.507"), 1000), 507)
        self.assertEqual(ng.recover_count(Decimal("1"), 10000), 10000)
        for bad in (Decimal("0.5005"), Decimal("1.1"), Decimal("-0.1"), Decimal("NaN")):
            with self.assertRaises(RuntimeError):
                ng.recover_count(bad, 1000)

    def test_distribution(self):
        self.assertEqual(ng.distribution(["0.5", 0, 0, "0.5"], [0.5, 0, 0, 0.5]), [0.5, 0, 0, 0.5])
        for raw in ([0.5, 0, 0, 0.4], [0.6, 0, 0, 0.4], [0.5, 0.5]):
            with self.assertRaises(RuntimeError):
                ng.distribution(raw, [0.5, 0, 0, 0.5])

    def test_constantes(self):
        self.assertEqual(ng.TOTAL, len(ng.TARGETS) * len(ng.WIDTHS) * len(ng.SHOTS) * 10)


class TestControl(unittest.TestCase):
    def rows(self, zeros_fraction, shots=1000):
        return [dict(target="Aer", shots=shots, csv_line=2, zeros=round(zeros_fraction * shots),
                     ones=shots - round(zeros_fraction * shots), seconds="0.1")]

    def test_aer_cpu_ghz_2_y_3(self):
        for width in ng.WIDTHS:
            out = ng.control(width, self.rows(0.5))
            self.assertEqual(out["observed"]["device"], "CPU")
            for got, want in zip(out["aer"], [0.5] + [0.0] * (2 ** width - 2) + [0.5], strict=True):
                self.assertAlmostEqual(got, want, delta=1e-12)
            self.assertEqual(out["max_frequency_error"], 0.0)

    def test_hoeffding_rechaza_desviacion(self):
        with self.assertRaises(RuntimeError):
            ng.control(2, self.rows(0.9))


if __name__ == "__main__":
    unittest.main()
