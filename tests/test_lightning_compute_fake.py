"""lightning_api.compute con un SDK falso inyectado: orden de los desplazamientos y rutas de error.

Sin PennyLane real: el qnode falso evalua la expresion analitica de forma independiente.
"""

from math import cos, pi, sin
from types import SimpleNamespace
from unittest import mock
import unittest

from quantum_mcp import lightning_api as api, pennylane_engine


def make_qml(name="lightning.qubit", shots=None, calls=None):
    def device(label, wires, c_dtype):
        return SimpleNamespace(name=name, wires=wires, shots=SimpleNamespace(total_shots=shots))

    def qnode(dev, **kwargs):
        def wrap(fn):
            def run(theta):
                if calls is not None:
                    calls.append(list(theta))
                if dev.wires == 1:
                    return cos(theta[0])
                return cos(theta[0]) * cos(theta[1])
            return run
        return wrap

    return SimpleNamespace(device=device, qnode=qnode)


def request():
    cases = [dict(request=dict(schema_version=1, circuit="ry-z", angles=[0.7])),
             dict(request=dict(schema_version=1, circuit="pair-z", angles=[-0.4, 0.8]))]
    return dict(cases=cases)


def run(qml):
    with mock.patch.object(pennylane_engine, "require_sdk", return_value=dict(pennylane_engine.SDK)), \
            mock.patch.object(pennylane_engine, "_load_sdk", return_value=qml):
        return api.compute(request())


class ComputeFakeSdkTests(unittest.TestCase):
    def test_shift_order_and_gradient_match_analytic(self):
        calls = []
        out = run(make_qml(calls=calls))
        self.assertEqual(out["versions"], pennylane_engine.SDK)
        # ry-z: +pi/2 luego -pi/2; pair-z: por angulo, primero todos los +, luego los -.
        self.assertEqual(calls[0], [0.7 + pi / 2])
        self.assertEqual(calls[1], [0.7 - pi / 2])
        self.assertEqual(calls[2], [-0.4 + pi / 2, 0.8])
        self.assertEqual(calls[3], [-0.4, 0.8 + pi / 2])
        self.assertEqual(calls[4], [-0.4 - pi / 2, 0.8])
        self.assertEqual(len(calls), 6)
        a, b, c = 0.7, -0.4, 0.8
        self.assertAlmostEqual(out["serial"][0]["gradient"][0], -sin(a), places=12)
        grad = out["serial"][1]["gradient"]
        self.assertAlmostEqual(grad[0], -sin(b) * cos(c), places=12)
        self.assertAlmostEqual(grad[1], -cos(b) * sin(c), places=12)
        self.assertAlmostEqual(out["serial"][0]["values"][1][0], -out["serial"][0]["values"][0][0], places=12)

    def test_wrong_device_name_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "ideal Lightning CPU"):
            run(make_qml(name="default.qubit"))

    def test_sampling_device_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "ideal Lightning CPU"):
            run(make_qml(shots=100))

    def test_missing_sdk_propagates(self):
        with mock.patch.object(pennylane_engine, "require_sdk", side_effect=RuntimeError("no sdk")):
            with self.assertRaisesRegex(RuntimeError, "no sdk"):
                api.compute(request())


if __name__ == "__main__":
    unittest.main()
