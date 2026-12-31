"""Input limits, physical state checks and analytical references for QuTiP."""

from copy import deepcopy
from hashlib import sha256
from importlib.metadata import PackageNotFoundError
import json
from math import cos, exp, inf, nextafter, pi, sin
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_engine as engine


def request(**changes):
    return {"schema_version": 1, "omega_rad_per_us": 1.0, "gamma_per_us": 0,
            "times_us": [0, 0.25, 1], **changes}


class QuTiPContractTests(unittest.TestCase):
    def test_boundary_grids_and_metadata(self):
        for omega, rate, times in ((-10, 0, [0, 1e-6]), (10, 5, [0, 1, 1.000001, 10]),
                                   (0, 0, [i / 10 for i in range(101)])):
            data = request(omega_rad_per_us=omega, gamma_per_us=rate, times_us=times)
            original = deepcopy(data)
            payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")
            expected = {
                **original, "input_sha256": sha256(payload).hexdigest(), "initial_state": "+x",
                "solver": "mesolve", "time_unit": "us", "observable_unit": "dimensionless",
                "method": "vern9", "atol": 1e-12, "rtol": 1e-12,
            }
            metadata = engine.prepare(data)
            self.assertEqual(metadata, expected)
            self.assertEqual(engine.prepare(dict(reversed(data.items()))), expected)
            self.assertEqual(data, original)
            data["times_us"].clear()
            self.assertEqual(metadata, expected)

    def test_invalid_schema_and_numeric_parameters_before_import(self):
        invalid = [None, [], {}, request(schema_version=1.0), request(schema_version=True),
                   request(schema_version=2), request(solver="other"), request(normalize_output=True),
                   request(omega_rad_per_us=nextafter(-10, -inf)), request(omega_rad_per_us=11),
                   request(gamma_per_us=-1e-15), request(gamma_per_us=nextafter(5, inf))]
        for key in request():
            invalid.append({k: v for k, v in request().items() if k != key})
        for bad in (True, False, None, "0", [], {}, 1j, float("nan"), inf, -inf, 10**500):
            invalid.extend([request(omega_rad_per_us=bad), request(gamma_per_us=bad),
                            request(times_us=[0, bad])])
        with patch.object(engine, "require_sdk") as load:
            for data in invalid:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    engine.simulate(data)
            load.assert_not_called()

    def test_invalid_times(self):
        for times in (None, 1, "0,1", (), (0, 1), [], [0], [i / 100 for i in range(102)],
                      [False, 1], [1e-12, 1], [-1, 0], [0, 0], [0, 1, 0.5], [0, 2, 2],
                      [0, nextafter(1e-6, 0)], [0, 1, 1.0000009], [0, nextafter(10, inf)]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                engine.prepare(request(times_us=times))

    def test_missing_and_wrong_sdk_versions(self):
        with patch.object(engine, "version", side_effect=PackageNotFoundError):
            self.assertIsNone(engine._installed())
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                engine.simulate(request())
        with patch.object(engine, "version", return_value="0.0.0"):
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                engine.require_sdk()

    def test_reject_nonphysical_density_matrices(self):
        import numpy as np

        for data in ([[1]], [[0.5, 0], [0.1, 0.5]], [[0.5, 0], [0, 0.6]],
                     [[0.5, 0.6], [0.6, 0.5]], [[1, 0], [0, float("nan")]]):
            matrix = np.array(data, dtype=np.complex128)
            state = SimpleNamespace(full=lambda: matrix, tr=matrix.trace)
            with self.subTest(matrix=data), self.assertRaises(RuntimeError):
                engine._check_state(state)
        rounded = np.diag([1 + 1e-11, -1e-11])
        state = SimpleNamespace(full=lambda: rounded, tr=rounded.trace)
        self.assertAlmostEqual(engine._check_state(state), 1, delta=1e-9)


@unittest.skipUnless(engine._installed() == engine.SDK, "Pinned QuTiP SDK absent")
class QuTiPDynamicsTests(unittest.TestCase):
    def check_dynamics(self, omega, rate, times):
        data = request(omega_rad_per_us=omega, gamma_per_us=rate, times_us=times)
        original = deepcopy(data)
        result = engine.simulate(data)
        self.assertEqual(data, original)
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual({k: v for k, v in result.items() if k != "series"},
                         {**engine.prepare(original), "execution_kind": "local-dynamics",
                          "versions": {"qutip": "5.3.0"}})
        series = result["series"]
        self.assertEqual(set(series), {"x", "y", "z", "purity", "trace"})
        for row in series.values():
            self.assertEqual(len(row), len(times))
            self.assertTrue(all(type(v) is float for v in row))
        for i, t in enumerate(times):
            envelope = exp(-rate * t)
            expected = {"x": envelope * cos(omega * t), "y": envelope * sin(omega * t),
                        "z": 0, "purity": (1 + envelope**2) / 2, "trace": 1}
            for key, value in expected.items():
                self.assertAlmostEqual(series[key][i], value, delta=1e-9, msg=f"{key} at {t}")

    def test_closed_rotation_orientation_and_stationary_state(self):
        for omega in (0, pi, -pi):
            with self.subTest(omega=omega):
                self.check_dynamics(omega, 0, [0, 0.25, 0.5, 1, 2])

    def test_dephasing_and_combined_dynamics(self):
        self.check_dynamics(0, 5, [0, 1e-6, 0.125, 1, 10])
        self.check_dynamics(-10, 0.125, [i / 10 for i in range(101)])
