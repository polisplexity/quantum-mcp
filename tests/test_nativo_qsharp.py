# test_nativo_qsharp.py
# Prueba de humo de tools/nativo_qsharp.py: constantes, guardia sin red, distribución analítica
# y un caso local real (QDK sparse + Aer CPU; simulación ideal, no es prueba de Bell física).
import os, sys, unittest
from math import pi, sqrt

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_qsharp as nq


class TestPuras(unittest.TestCase):
    def test_constantes(self):
        self.assertEqual(nq.SHOTS, 4096)
        self.assertEqual(len(nq.PAIRS), 7)
        self.assertEqual(nq.STATES, ("bell", "product", "singlet"))

    def test_offline(self):
        with self.assertRaises(RuntimeError):
            nq.offline("socket.connect", ("h",))
        with self.assertRaises(RuntimeError):
            nq.offline("open", ("C:/u/.azure/x", "r"))
        nq.offline("socket.gethostname", ())
        nq.offline("open", ("datos.json", "r"))

    def test_reference_bell_y_singlete(self):
        p = nq.reference("bell", 0., 0.)
        self.assertAlmostEqual(p["00"], .5)
        self.assertEqual(p["01"], 0.)
        s = nq.reference("singlet", 0., 0.)
        self.assertAlmostEqual(s["01"], .5)
        self.assertEqual(s["00"], 0.)
        for st in nq.STATES:
            self.assertAlmostEqual(sum(nq.reference(st, pi/4, -pi/4).values()), 1.)

    def test_error_detecta_imposible_y_total(self):
        p = nq.reference("bell", 0., 0.)
        with self.assertRaises(RuntimeError):
            nq.error({"00": 2048, "01": 1, "10": 0, "11": 2047}, p)
        with self.assertRaises(RuntimeError):
            nq.error({"00": 1, "01": 0, "10": 0, "11": 1}, p)
        self.assertLess(nq.error({"00": 2048, "01": 0, "10": 0, "11": 2048}, p), 1e-12)


def _filas(estados=None):
    """Filas sintéticas (probabilidades analíticas; conteos = p*SHOTS) para chsh()."""
    filas = []
    for st in estados or nq.STATES:
        for a_u, b_u in nq.PAIRS:
            p = nq.reference(st, a_u*pi/4, b_u*pi/4)
            c = {k: v*nq.SHOTS for k, v in p.items()}
            filas.append(dict(request=dict(state=st), probabilities=p, counts=c, aer_counts=dict(c)))
    return filas


class TestLogicaSinSdk(unittest.TestCase):
    """Cubre chsh, seed_check, qsharp_words/aer_counts y run() con dobles; sin qdk ni red."""

    def test_chsh_valores_ideales(self):
        r = nq.chsh(_filas())
        self.assertAlmostEqual(r["bell"]["analytic"], 2*sqrt(2))
        self.assertEqual(r["product"]["analytic"], 0.)
        self.assertAlmostEqual(r["singlet"]["aer"], -2*sqrt(2))
        self.assertAlmostEqual(r["bell"]["qsharp"], 2*sqrt(2))

    def test_chsh_rechaza_valor_analitico_inconsistente(self):
        filas = _filas()
        filas[0]["probabilities"] = dict(nq.reference("bell", 0., 0.))  # ajuste distinto
        with self.assertRaises(RuntimeError):
            nq.chsh(filas)

    def test_seed_check(self):
        base = ["00", "11", "01", "10"]
        orig = nq.qsharp_words
        try:
            nq.qsharp_words = lambda entry, seed: base if seed == 131 else base[1:] + ["00"]
            r = nq.seed_check("x", base)
            self.assertEqual(r["seeds"], [131, 132])
            self.assertEqual(len(r["first_sha256"]), 64)
            with self.assertRaises(RuntimeError):
                nq.seed_check("x", ["11"] + base[1:])
            nq.qsharp_words = lambda entry, seed: ["11", "11", "11", "11"]  # sin desplazamiento
            with self.assertRaises(RuntimeError):
                nq.seed_check("x", base)
        finally:
            nq.qsharp_words = orig

    def test_qsharp_words_con_qdk_falso(self):
        import types
        class R:
            Zero, One = "Z", "O"
        class Ctx:
            muestras = None
            def eval(self, src): self.src = src
            def run(self, entry, shots, seed, type): return Ctx.muestras
        mod = types.ModuleType("qdk"); mod.Context, mod.Result = Ctx, R
        previo = sys.modules.get("qdk")
        sys.modules["qdk"] = mod
        try:
            Ctx.muestras = [("Z", "O")]*nq.SHOTS
            self.assertEqual(set(nq.qsharp_words("e", 1)), {"01"})
            Ctx.muestras = [("Z", "O")]*(nq.SHOTS-1)
            with self.assertRaises(RuntimeError):
                nq.qsharp_words("e", 1)
            Ctx.muestras = [("Z", "?")]*nq.SHOTS
            with self.assertRaises(RuntimeError):
                nq.qsharp_words("e", 1)
        finally:
            if previo is None:
                del sys.modules["qdk"]
            else:
                sys.modules["qdk"] = previo

    def test_reference_producto_y_error_con_tolerancia(self):
        p = nq.reference("product", 0., 0.)
        self.assertAlmostEqual(sum(p.values()), 1.)
        self.assertAlmostEqual(p["00"], .5)
        c = {"00": 2048, "01": 0, "10": 0, "11": 2048}
        with self.assertRaises(RuntimeError):  # fuera de la tolerancia analítica
            nq.error(c, {"00": .3, "01": .2, "10": .2, "11": .3})
        with self.assertRaises(RuntimeError):  # cuenta no entera
            nq.error({"00": 2048.0, "01": 0, "10": 0, "11": 2048}, nq.reference("bell", 0., 0.))

    def test_run_rechaza_version_inesperada(self):
        import types
        try:
            import qiskit_aer  # noqa: F401
        except Exception:
            self.skipTest("qiskit_aer no instalado")
        tel = types.ModuleType("qdk.telemetry"); tel.TELEMETRY_ENABLED = False
        pkg = types.ModuleType("qdk"); pkg.telemetry = tel
        previos = {k: sys.modules.get(k) for k in ("qdk", "qdk.telemetry")}
        sys.modules["qdk"], sys.modules["qdk.telemetry"] = pkg, tel
        orig = nq.version
        nq.version = lambda name: "0.0.0"
        try:
            with self.assertRaises(RuntimeError):
                nq.run()
        finally:
            nq.version = orig
            for k, v in previos.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


class TestSimulacionLocal(unittest.TestCase):
    def test_caso_bell_qdk_y_aer(self):
        try:
            from importlib.metadata import version
            if version("qdk") != "1.35.0":
                self.skipTest("qdk 1.35.0 no disponible")
            from qiskit_aer import AerSimulator
        except Exception:
            self.skipTest("qdk/aer no instalados")
        os.environ["QDK_PYTHON_TELEMETRY"] = os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"
        a, b = 0., pi/4
        entry = f"Pair({a!r}, {b!r}, 0)"
        w1 = nq.qsharp_words(entry, 131)
        self.assertEqual(w1, nq.qsharp_words(entry, 131))
        self.assertEqual(len(w1), nq.SHOTS)
        theory = nq.reference("bell", a, b)
        from collections import Counter
        c = Counter(w1)
        self.assertLessEqual(nq.error({k: c[k] for k in nq.WORDS}, theory), nq.TOLERANCE)
        sim = AerSimulator(method="statevector", device="CPU", max_parallel_threads=1)
        aer = nq.aer_counts(sim, "bell", a, b, 131)
        self.assertEqual(sum(aer.values()), nq.SHOTS)
        self.assertLessEqual(nq.error(aer, theory), nq.TOLERANCE)


if __name__ == "__main__":
    unittest.main()
