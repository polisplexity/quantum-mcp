"""Hand-computed oracles for accelerator_api edges: classifier table, SDK pins, tolerances.

Local metadata checks only: no Aer run, no GPU, no provider.
"""

from copy import deepcopy
from unittest import mock
import unittest

from quantum_mcp import accelerator_api as api
from quantum_mcp.circuit_checks import digest


def label(wanted, seen, available, enable=False):
    return dict(schema_version=1, requested_device=wanted, observed_device=seen,
                available_devices=list(available), cuStateVec_enable=enable)


def worker(meta, first, second):
    runs = [dict(cuStateVec_enable=enabled, available_devices=["CPU"],
                 observed=dict(device="CPU", method="statevector", noise="ideal", num_qubits=2),
                 probabilities=list(values), compile_ns=10, execute_ns=20,
                 transfer_ns=None, sampling_ns=None)
            for enabled, values in ((False, first), (True, second))]
    return dict(**deepcopy(meta), versions=dict(api.SDK), runs=runs,
                execution_kind="local-aer-device", physical_device=False, sampling=False)


class ClassifierTable(unittest.TestCase):
    def test_every_outcome_by_hand(self):
        table = [
            # (requested, observed, available) -> outcome
            (("CPU", "CPU", ["CPU"]), "cpu_reported"),
            (("CPU", "CPU", ["CPU", "GPU"]), "cpu_reported"),
            (("GPU", "CPU", ["CPU", "GPU"]), "cpu_fallback"),
            (("GPU", None, ["CPU"]), "device_unavailable"),
            (("GPU", None, []), "device_unavailable"),
            (("CPU", None, []), "device_unavailable"),
            (("CPU", None, ["CPU"]), "unverified_device"),
            (("GPU", None, ["GPU"]), "unverified_device"),
            (("GPU", "GPU", ["GPU"]), "unverified_device"),
            (("GPU", "GPU", ["CPU", "GPU"]), "unverified_device"),
        ]
        for (wanted, seen, available), outcome in table:
            request = label(wanted, seen, available)
            with self.subTest(request=request):
                answer = api.accelerator_classify(request)
                self.assertEqual(answer["outcome"], outcome)
                self.assertEqual(answer["input_sha256"], digest(request))
                self.assertEqual(answer["execution_kind"], "supplied-metadata")
                for flag in ("executes_circuit", "cuquantum_verified", "gpu_execution_verified"):
                    self.assertIs(answer[flag], False)

    def test_gpu_record_cannot_describe_cpu_only_control(self):
        with self.assertRaisesRegex(ValueError, "CPU-only"):
            api.accelerator_classify(label("CPU", "GPU", ["CPU", "GPU"]))

    def test_reject_inconsistent_lists(self):
        for available in (["CPU", "CPU"], ["CPU", "GPU", "CPU"], ["TPU"], ("CPU",), "CPU", None):
            request = label("CPU", None, [])
            request["available_devices"] = available
            with self.subTest(available=available), self.assertRaises(ValueError):
                api.accelerator_classify(request)
        for wanted in ("cpu", "TPU", None, 1):
            with self.subTest(wanted=wanted), self.assertRaises(ValueError):
                api.accelerator_classify(label(wanted, None, ["CPU"]))
        with self.assertRaises(ValueError):
            api.accelerator_classify(label("CPU", "GPU", ["CPU"]))  # observed outside available


class Capabilities(unittest.TestCase):
    def test_sdk_ready_only_when_both_pins_match(self):
        cases = [(dict(api.SDK), True),
                 (dict(api.SDK, qiskit="2.6.1"), False),
                 (dict(api.SDK, **{"qiskit-aer": None}), False),
                 (dict(api.SDK, qiskit=None, **{"qiskit-aer": None}), False)]
        for installed, ready in cases:
            with self.subTest(installed=installed), mock.patch.object(api, "_installed",
                                                                      return_value=installed):
                answer = api.accelerator_capabilities()
                self.assertIs(answer["sdk_ready"], ready)
                self.assertEqual(answer["installed_sdk"], installed)
                self.assertEqual(answer["required_sdk"], {"qiskit": "2.6.2", "qiskit-aer": "0.18.4"})
                self.assertIs(answer["gpu_execution"], False)
                self.assertIs(answer["cuquantum_verified"], False)
                self.assertIs(answer["sampling"], False)

    def test_required_sdk_is_a_copy(self):
        answer = api.accelerator_capabilities()
        answer["required_sdk"]["qiskit"] = "0"
        self.assertEqual(api.SDK["qiskit"], "2.6.2")

    def test_missing_package_reported_as_none(self):
        from importlib.metadata import PackageNotFoundError

        def absent(name):
            raise PackageNotFoundError(name)

        with mock.patch.object(api, "version", side_effect=absent):
            self.assertEqual(api._installed(), {"qiskit": None, "qiskit-aer": None})

    def test_compute_refuses_wrong_sdk_before_importing_qiskit(self):
        with mock.patch.object(api, "_installed", return_value=dict(api.SDK, qiskit="2.6.1")):
            with self.assertRaisesRegex(RuntimeError, "2.6.2"):
                api.compute(api.prepare(dict(schema_version=1, fixture="bell", angle=None)))


class Tolerance(unittest.TestCase):
    def setUp(self):
        self.meta = api.prepare(dict(schema_version=1, fixture="bell", angle=None))

    def test_error_below_tolerance_passes_and_is_reported(self):
        near = [0.5 + 4e-13, 0.0, 0.0, 0.5 - 4e-13]
        answer = api.check_result(self.meta, worker(self.meta, near, near))
        self.assertGreater(answer["max_abs_error"], 3e-13)
        self.assertLess(answer["max_abs_error"], 5e-13)
        self.assertEqual(answer["reference"], [0.5, 0, 0, 0.5])
        self.assertEqual(answer["bit_order"], "q[1]q[0]")

    def test_error_above_tolerance_in_both_runs_fails(self):
        far = [0.5 + 3e-12, 0.0, 0.0, 0.5 - 3e-12]  # sums to one, but 3e-12 off the oracle
        with self.assertRaisesRegex(RuntimeError, "disagree"):
            api.check_result(self.meta, worker(self.meta, far, far))

    def test_runs_that_disagree_with_each_other_fail(self):
        # Each run is 6e-13 from the oracle (inside 1e-12) but they differ by 1.2e-12.
        low = [0.5 - 6e-13, 0.0, 0.0, 0.5 + 6e-13]
        high = [0.5 + 6e-13, 0.0, 0.0, 0.5 - 6e-13]
        with self.assertRaisesRegex(RuntimeError, "disagree"):
            api.check_result(self.meta, worker(self.meta, low, high))

    def test_flag_types_and_extra_keys_fail(self):
        good = worker(self.meta, [0.5, 0, 0, 0.5], [0.5, 0, 0, 0.5])
        for update in (dict(physical_device=0), dict(sampling=0), dict(extra=1)):
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(good, **update))
        for bad in (None, [], "ok"):
            with self.subTest(result=bad), self.assertRaises(RuntimeError):
                api.check_result(self.meta, bad)


if __name__ == "__main__":
    unittest.main()
