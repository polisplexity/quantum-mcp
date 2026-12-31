"""Test device attribution and phase accounting independently of GPU availability."""

from copy import deepcopy
from math import pi, tau
import unittest

from quantum_mcp import accelerator_api as api
from quantum_mcp.circuit_checks import digest


def bell():
    return dict(schema_version=1, fixture="bell", angle=None)


def rotation(angle):
    return dict(schema_version=1, fixture="ry-cx", angle=angle)


def report(observed, devices=("CPU",)):
    return dict(schema_version=1, requested_device="GPU", available_devices=list(devices),
                observed_device=observed, cuStateVec_enable=True)


def worker(meta, probabilities):
    runs = []
    for enabled in (False, True):
        runs.append(dict(cuStateVec_enable=enabled, available_devices=["CPU"],
                         observed=dict(device="CPU", method="statevector", noise="ideal",
                                       num_qubits=2),
                         probabilities=list(probabilities), compile_ns=35, execute_ns=140,
                         transfer_ns=None, sampling_ns=None))
    return dict(**deepcopy(meta), versions={"qiskit": "2.6.2", "qiskit-aer": "0.18.4"},
                runs=runs, execution_kind="local-aer-device", physical_device=False,
                sampling=False)


class AcceleratorTests(unittest.TestCase):
    def setUp(self):
        self.meta = api.prepare(bell())
        self.result = worker(self.meta, [0.5, 0.0, 0.0, 0.5])

    def test_example_and_digest(self):
        self.assertEqual(api.accelerator_example(), bell())
        self.assertEqual(self.meta, dict(request=bell(), input_sha256=digest(bell())))

    def test_rotation_endpoints(self):
        for angle in (-tau, 0, tau):
            meta = api.prepare(rotation(angle))
            self.assertEqual(meta["input_sha256"], digest(rotation(angle)))

    def test_reject_bad_angle(self):
        for angle in (False, "0", None, float("inf"), float("nan"), -tau - 0.001, tau + 0.001):
            with self.subTest(angle=angle), self.assertRaises(ValueError):
                api.prepare(rotation(angle))

    def test_reject_invalid_request_shape(self):
        for request in (None, {}, dict(bell(), angle=0.0), dict(bell(), fixture="unknown"),
                        dict(bell(), schema_version=True), dict(bell(), schema_version=1.0),
                        dict(bell(), backend="GPU"), dict(schema_version=1, fixture="bell")):
            with self.subTest(request=request), self.assertRaises(ValueError):
                api.prepare(request)

    def test_cpu_flag_does_not_prove_acceleration(self):
        answer = api.check_result(self.meta, self.result)
        self.assertIs(answer["cuquantum_verified"], False)
        self.assertLessEqual(answer["max_abs_error"], 1e-12)

    def test_ry_cx_asymmetric_distribution(self):
        # RY(pi/3) gives cos²(pi/6) = 3/4 on 00 and sin²(pi/6) = 1/4 on 11.
        meta = api.prepare(rotation(pi / 3))
        good = worker(meta, [0.75, 0.0, 0.0, 0.25])
        self.assertLessEqual(api.check_result(meta, good)["max_abs_error"], 1e-12)
        with self.assertRaises(RuntimeError):
            api.check_result(meta, worker(meta, [0.25, 0.0, 0.0, 0.75]))

    def test_reject_wrong_experiment(self):
        for update in (dict(input_sha256="0" * 64), dict(request=rotation(pi / 2)),
                       dict(execution_kind="physical"), dict(physical_device=True),
                       dict(sampling=True), dict(versions={}), dict(runs=[])):
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.result, **update))

    def test_reject_reversed_or_duplicate_runs(self):
        off, on = self.result["runs"]
        for runs in ([on, off], [off, off], [off], [off, on, on]):
            with self.subTest(runs=runs), self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.result, runs=runs))

    def test_reject_altered_aer_metadata(self):
        for key, value in (("device", "GPU"), ("method", "density_matrix"),
                           ("noise", "noisy"), ("num_qubits", 3)):
            bad = deepcopy(self.result)
            bad["runs"][1]["observed"][key] = value
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                api.check_result(self.meta, bad)

    def test_reject_unrecorded_or_fictitious_phases(self):
        for key, value in (("compile_ns", -1), ("compile_ns", True), ("execute_ns", 5.5),
                           ("execute_ns", None), ("transfer_ns", 0), ("sampling_ns", 1)):
            bad = deepcopy(self.result)
            bad["runs"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                api.check_result(self.meta, bad)

    def test_reject_invalid_probabilities_in_either_run(self):
        for index in (0, 1):
            for values in ([0.5, 0, 0], [0.5, False, 0, 0.5], [float("nan"), 0, 0, 0.5],
                           [0.4, 0, 0, 0.6], [0.5, 0.5, 0, 0]):
                bad = deepcopy(self.result)
                bad["runs"][index]["probabilities"] = values
                with self.subTest(index=index, values=values), self.assertRaises(RuntimeError):
                    api.check_result(self.meta, bad)

    def test_distinguish_missing_device_fallback_and_unverified_gpu(self):
        for request, expected in ((report(None), "device_unavailable"),
                                  (report("CPU"), "cpu_fallback"),
                                  (report("GPU", ("CPU", "GPU")), "unverified_device")):
            with self.subTest(expected=expected):
                checked = api.accelerator_classify(request)
                self.assertEqual(checked["outcome"], expected)
                self.assertIs(checked["cuquantum_verified"], False)

    def test_reject_impossible_or_malformed_reports(self):
        for request in (report("GPU"), report("XPU"), dict(report("CPU"), cuStateVec_enable=1),
                        dict(report("CPU"), schema_version=True),
                        dict(report("CPU"), available_devices="CPU"),
                        dict(report("CPU"), cuquantum_verified=True)):
            with self.subTest(request=request), self.assertRaises(ValueError):
                api.accelerator_classify(request)

    def test_installed_cpu_backend(self):
        if not api.accelerator_capabilities()["sdk_ready"]:
            self.skipTest("Pinned Qiskit and Aer dependencies unavailable")
        checked = api.accelerator_compare(rotation(pi / 4))
        self.assertIs(checked["cuquantum_verified"], False)
        self.assertEqual([r["cuStateVec_enable"] for r in checked["runs"]], [False, True])
        for row in checked["runs"]:
            self.assertEqual(row["observed"]["device"], "CPU")
            self.assertAlmostEqual(row["probabilities"][3], (2 - 2 ** 0.5) / 4, places=12)
