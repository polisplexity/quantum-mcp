# test_nativo_qir.py
# Prueba de humo de tools/nativo_qir.py: constantes, guardia sin red y compilación/simulación local
# (QDK 1.35.0 + pyqir 0.12.9). Es compilación y simulación Q# local; el QIR NO se ejecuta ni hay hardware.
import os, sys, unittest
from importlib.metadata import version

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_qir as nq


def source(fixture):
    return ("operation Pair() : (Result, Result) { use (a,b) = (Qubit(), Qubit()); "
            + nq.BODIES[fixture] + " let n = M(b); return (m,n); }")


class TestPuras(unittest.TestCase):
    def test_constantes(self):
        self.assertEqual(nq.SHOTS, 4096)
        self.assertEqual(set(nq.BODIES), set(nq.QIS))
        self.assertEqual(set(nq.BODIES), {"bell", "opposite", "fixed", "feedback"})
        self.assertEqual(nq.TAGS, {"base": "base_profile", "adaptive_ri": "adaptive_profile"})

    def test_offline(self):
        with self.assertRaises(RuntimeError):
            nq.offline("socket.connect", ("h",))
        with self.assertRaises(RuntimeError):
            nq.offline("open", ("C:/u/.qiskit/x", "r"))
        nq.offline("socket.gethostname", ())
        nq.offline("open", ("datos.json", "r"))

    def test_require(self):
        nq.require(True, "x")
        with self.assertRaises(RuntimeError):
            nq.require(False, "x")


class TestLocal(unittest.TestCase):
    def setUp(self):
        try:
            if version("qdk") != "1.35.0" or version("pyqir") != "0.12.9":
                self.skipTest("versiones de qdk/pyqir distintas")
            import qdk, pyqir  # noqa
        except Exception:
            self.skipTest("qdk/pyqir no instalados")
        os.environ["QDK_PYTHON_TELEMETRY"] = os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"

    def test_compila_bell_en_ambos_perfiles(self):
        from qdk import TargetProfile
        for profile, target in (("base", TargetProfile.Base), ("adaptive_ri", TargetProfile.Adaptive_RI)):
            r = nq.compile_case("bell", source("bell"), profile, target)
            self.assertEqual(r["status"], "compiled")
            self.assertEqual(r["gates"], nq.QIS["bell"])
            self.assertEqual(r["profile_tag"], nq.TAGS[profile])
            self.assertTrue(r["round_trip"] and r["llvm_verified"])

    def test_feedback_base_no_soportado_y_adaptive_si(self):
        from qdk import TargetProfile
        neg = nq.compile_case("feedback", source("feedback"), "base", TargetProfile.Base)
        self.assertEqual(neg["status"], "unsupported_profile")
        self.assertEqual(neg["diagnostic_code"], nq.DIAGNOSTIC)
        ok = nq.compile_case("feedback", source("feedback"), "adaptive_ri", TargetProfile.Adaptive_RI)
        self.assertEqual(ok["status"], "compiled")
        self.assertEqual(ok["read_results"], [0])

    def test_simulacion_repetible_y_dentro_de_tolerancia(self):
        a = nq.simulate("opposite", source("opposite"), 136)
        b = nq.simulate("opposite", source("opposite"), 136)
        self.assertEqual(a["counts"], b["counts"])
        self.assertEqual(sum(a["counts"].values()), nq.SHOTS)
        self.assertEqual(a["counts"]["00"] + a["counts"]["11"], 0)
        self.assertLessEqual(a["max_abs_error"], nq.LIMIT)


if __name__ == "__main__":
    unittest.main()
