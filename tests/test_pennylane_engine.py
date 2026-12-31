"""Validate the local gradient contract and optional PennyLane device results."""

from copy import deepcopy
from hashlib import sha256
from importlib.metadata import PackageNotFoundError
import json
from math import cos, inf, nextafter, pi, sin, tau
import unittest
from unittest.mock import patch

from quantum_mcp import pennylane_engine as engine


def request(**changes):
    return {"schema_version": 1, "circuit": "ry-z", "angles": [0], **changes}


def digest(data):
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("ascii")).hexdigest()


class GradientContractTests(unittest.TestCase):
    def test_request_identity_and_boundary_values(self):
        for name, angles in (("ry-z", [0]), ("ry-z", [tau]), ("pair-z", [-tau, tau]),
                             ("pair-z", [1, -2.5])):
            data = request(circuit=name, angles=angles.copy())
            original = deepcopy(data)
            expected = {
                **original, "input_sha256": digest(original), "qubits": len(angles),
                "observable": "Z0" if len(angles) == 1 else "Z1",
                "angle_unit": "radian", "precision": "complex128",
                "diff_method": "parameter-shift", "shots": None,
            }
            metadata = engine.prepare(data)
            self.assertEqual(metadata, expected)
            self.assertEqual(data, original)
            self.assertEqual(engine.prepare(dict(reversed(data.items()))), expected)
            data["angles"].clear()
            self.assertEqual(metadata, expected)

    def test_invalid_schema_circuit_and_options_rejected_before_sdk_import(self):
        bad = [None, [], {}, request(schema_version=True), request(schema_version=1.0),
               request(schema_version=2), request(circuit="RY-Z"), request(circuit=[]),
               request(circuit=None), request(circuit="pair-z"), request(angles=[1, 2]),
               request(circuit="pair-z", angles=[0, 1, 2]), request(angles=[]),
               request(angles=(0,)), request(angles="0"), request(angles=None), request(angles=0),
               request(device="other"), request(shots=None), request(diff_method="backprop"),
               request(precision="complex64"), request(angle_unit="degree"), request(qubits=1)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        with patch.object(engine, "require_sdk") as loader:
            for data in bad:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    engine.evaluate(data)
            loader.assert_not_called()

    def test_nonfinite_out_of_range_and_non_numeric_angles(self):
        bad = [False, True, "0", None, [], {}, 0j, float("nan"), inf, -inf,
               nextafter(tau, inf), nextafter(-tau, -inf), 10**500, -10**500]
        for value in bad:
            for data in (request(angles=[value]), request(circuit="pair-z", angles=[0, value])):
                with self.subTest(data=data), self.assertRaises(ValueError):
                    engine.prepare(data)

    def test_absent_and_mismatched_dependencies_fail_closed(self):
        def partial(name):
            if name == "pennylane-lightning":
                raise PackageNotFoundError(name)
            return engine.SDK[name]

        with patch.object(engine, "version", side_effect=partial):
            self.assertEqual(engine._installed(), {**engine.SDK, "pennylane-lightning": None})
            with self.assertRaisesRegex(RuntimeError, "pennylane-lightning"):
                engine.require_sdk()
        for package in engine.SDK:
            versions = {**engine.SDK, package: "0.0.0"}
            with patch.object(engine, "_installed", return_value=versions), \
                    patch.object(engine, "_evaluate_device") as device:
                with self.assertRaises(RuntimeError):
                    engine.evaluate(request())
                device.assert_not_called()


@unittest.skipUnless(engine._installed() == engine.SDK, "Pinned PennyLane dependencies absent")
class LocalGradientTests(unittest.TestCase):
    def check_result(self, data, value, derivatives):
        original = deepcopy(data)
        result = engine.evaluate(data)
        self.assertEqual(original, data)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual({k: v for k, v in result.items() if k != "devices"},
                         {**engine.prepare(data), "execution_kind": "ideal-gradient",
                          "versions": engine.SDK})
        self.assertEqual(set(result["devices"]), {"default.qubit", "lightning.qubit"})
        for name, measured in result["devices"].items():
            with self.subTest(device=name, data=data):
                self.assertEqual(set(measured), {"expectation", "gradient"})
                self.assertIs(type(measured["expectation"]), float)
                self.assertAlmostEqual(measured["expectation"], value, delta=1e-9)
                self.assertIs(type(measured["gradient"]), list)
                self.assertEqual(len(measured["gradient"]), len(derivatives))
                for observed, expected in zip(measured["gradient"], derivatives, strict=True):
                    self.assertIs(type(observed), float)
                    self.assertAlmostEqual(observed, expected, delta=1e-9)

    def test_ry_z_value_and_derivative(self):
        for a in (0, 1, pi / 2, -0.7, -tau, tau):
            self.check_result(request(angles=[a]), cos(a), [-sin(a)])

    def test_pair_z_both_derivatives_in_input_order(self):
        for a, b in ((0, 0), (1, -2), (pi / 2, 0), (0, -pi / 2), (0.3, -0.8), (tau, -tau)):
            self.check_result(request(circuit="pair-z", angles=[a, b]), cos(a) * cos(b),
                              [-sin(a) * cos(b), -cos(a) * sin(b)])
