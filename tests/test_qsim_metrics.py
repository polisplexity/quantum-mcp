"""qsim_metrics: limites de check_profile, ramas de _peak_bytes y conteo de measure (local, sin proveedores)."""

import sys
import types
import unittest
from unittest.mock import patch

import numpy as np

from quantum_mcp import qsim_metrics


def valid_profile(width=3):
    # Perfil construido a mano, sin pasar por measure: 5 repeticiones, mediana 30.
    warm = [50, 10, 30, 20, 40]
    nbytes = 8 * (1 << width)
    return {"first_simulation_ns": 99, "warm_simulation_ns": warm, "median_warm_ns": 30,
            "statevector_bytes": nbytes, "process_peak_rss_bytes": nbytes + 1,
            "memory_source": qsim_metrics._SOURCES[sys.platform], "raw_squared_norm": 1.0}


class CheckProfileTests(unittest.TestCase):
    def test_hand_built_profile_is_accepted(self):
        qsim_metrics.check_profile(valid_profile(), 3)

    def test_boundaries_accepted(self):
        profile = valid_profile()
        profile["process_peak_rss_bytes"] = profile["statevector_bytes"]  # igual, no menor
        for norm in (1.0 + 0.9e-5, 1.0 - 0.9e-5):
            with self.subTest(norm=norm):
                qsim_metrics.check_profile({**profile, "raw_squared_norm": norm}, 3)

    def test_rejections(self):
        base = valid_profile()
        cases = {
            "norma fuera de tolerancia": {"raw_squared_norm": 1.0 + 2e-5},
            "norma entera, no float": {"raw_squared_norm": 1},
            "norma ausente": {"raw_squared_norm": None},
            "norma infinita": {"raw_squared_norm": float("inf")},
            "seis repeticiones": {"warm_simulation_ns": [1, 2, 3, 4, 5, 6]},
            "repeticion float": {"warm_simulation_ns": [50, 10, 30, 20, 40.0]},
            "repeticion cero": {"warm_simulation_ns": [50, 10, 0, 20, 40]},
            "warm no es lista": {"warm_simulation_ns": (50, 10, 30, 20, 40)},
            "bytes bool": {"statevector_bytes": True},
            "first float": {"first_simulation_ns": 99.0},
            "memoria menor que el vector": {"process_peak_rss_bytes": 63},
            "memoria ausente": {"process_peak_rss_bytes": None},
            "fuente de otra plataforma": {"memory_source": "otra"},
        }
        for name, update in cases.items():
            with self.subTest(name), self.assertRaises(RuntimeError):
                qsim_metrics.check_profile({**base, **update}, 3)

    def test_missing_key_and_non_dict(self):
        for key in valid_profile():
            profile = valid_profile()
            del profile[key]
            with self.subTest(missing=key), self.assertRaises(RuntimeError):
                qsim_metrics.check_profile(profile, 3)
        for bad in (None, [], "perfil", 3):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError, "Missing"):
                qsim_metrics.check_profile(bad, 3)

    def test_width_must_match_statevector_bytes(self):
        qsim_metrics.check_profile(valid_profile(4), 4)
        with self.assertRaises(RuntimeError):
            qsim_metrics.check_profile(valid_profile(4), 3)


class PeakBytesTests(unittest.TestCase):
    def fake_resource(self, maxrss):
        return types.SimpleNamespace(RUSAGE_SELF=0,
                                     getrusage=lambda who: types.SimpleNamespace(ru_maxrss=maxrss))

    def test_linux_converts_kib_darwin_keeps_bytes(self):
        for platform, expected in (("linux", 3 * 1024), ("darwin", 3)):
            with self.subTest(platform), patch.object(qsim_metrics.sys, "platform", platform), \
                    patch.dict(sys.modules, {"resource": self.fake_resource(3)}):
                self.assertEqual(qsim_metrics._peak_bytes(), expected)

    def test_unknown_platform_fails(self):
        with patch.object(qsim_metrics.sys, "platform", "plan9"):
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                qsim_metrics._peak_bytes()

    def test_real_peak_is_positive_int(self):
        peak = qsim_metrics._peak_bytes()
        self.assertIs(type(peak), int)
        self.assertGreater(peak, 1 << 20)


class MeasureTests(unittest.TestCase):
    def test_runs_one_cold_plus_five_warm_and_reports_real_bytes(self):
        calls = []
        vector = np.zeros(16, dtype=np.complex64)

        def simulate():
            calls.append(1)
            # A no-op can read as 0 ns on the ~100 ns Windows clock and the profile
            # validator rightly rejects 0; real work keeps the timings positive.
            sum(range(20000))
            return vector

        state, profile = qsim_metrics.measure(simulate)
        self.assertEqual(len(calls), 6)
        self.assertIs(state, vector)
        self.assertEqual(profile["statevector_bytes"], 128)
        self.assertEqual(len(profile["warm_simulation_ns"]), 5)
        profile["raw_squared_norm"] = 1.0
        qsim_metrics.check_profile(profile, 4)

    def test_simulate_error_propagates(self):
        with self.assertRaises(ZeroDivisionError):
            qsim_metrics.measure(lambda: 1 / 0)


if __name__ == "__main__":
    unittest.main()
