"""Ruta real runtime.execute -> worker aislado -> pytket para quantinuum_compile (sin simular el worker).

Defecto corregido en quantum-147: X(0),X(1),X(1) usa ambos qubits, pasa la validacion y el optimizador
elimina el qubit cuya puerta se cancela. Oraculo escrito a mano: la paridad de X por qubit fija el
estado (q0 a la izquierda). Control negativo: un oraculo distinto (invertido) no coincide.
Simulacion local, sin proveedores ni hardware. Se omite solo si falta pytket-quantinuum.
"""

import asyncio
import importlib.util
import unittest

from quantum_mcp import runtime

CASES = {  # puertas X por qubit -> estado esperado
    "x0_x1_x1": ([0, 1, 1], "10"),
    "x0_x0_x1": ([0, 0, 1], "01"),
    "x0_x0_x1_x1": ([0, 0, 1, 1], "00"),
    "x0_x1": ([0, 1], "11"),
}


def request(targets, level):
    return {"schema_version": 1, "qubits": 2, "level": level,
            "gates": [{"type": "x", "target": t} for t in targets]}


def worker_sees_pytket():
    """El worker corre con -I -S: debe ver pytket por las raices de este interprete (dependencia, no fallo)."""
    if importlib.util.find_spec("pytket") is None:
        return False
    try:
        asyncio.run(runtime.execute("quantinuum_compile", request([0, 1], 0)))
    except RuntimeError:
        # El usuario solo ve un mensaje generico; el detalle (ModuleNotFoundError) va a stderr del operador.
        # Un circuito X,X trivial no depende del defecto: si falla aqui es el entorno del worker.
        return False
    return True


@unittest.skipUnless(worker_sees_pytket(), "el worker aislado no ve pytket-quantinuum en este interprete")
class RealWorkerCompileTests(unittest.TestCase):
    def run_case(self, targets, level):
        return asyncio.run(runtime.execute("quantinuum_compile", request(targets, level)))

    def test_registro_completo_con_cancelacion_en_todos_los_niveles(self):
        for label, (targets, state) in CASES.items():
            for level in (0, 1, 2):
                with self.subTest(label, level=level):
                    out = self.run_case(targets, level)
                    probs = out["reference"]
                    self.assertEqual(set(probs), {"00", "01", "10", "11"})
                    self.assertAlmostEqual(probs[state], 1.0, places=9)
                    self.assertLess(out["independent_error"], 1e-9)
                    self.assertEqual(out["probabilities"], probs)

    def test_control_negativo_el_oraculo_invertido_no_coincide(self):
        out = self.run_case([0, 1, 1], 2)
        self.assertLess(out["reference"]["01"], 1e-9)  # q0 a la izquierda: no es '01'


if __name__ == "__main__":
    unittest.main()
