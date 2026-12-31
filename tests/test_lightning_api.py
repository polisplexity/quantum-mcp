"""Check the two-rank Lightning comparison with independent analytic fixtures."""

from copy import deepcopy
from math import cos, pi, sin, tau
import unittest

from quantum_mcp import lightning_api as api, pennylane_engine
from quantum_mcp.circuit_checks import digest


def worker_sees_sdk():
    """Whether a worker started like runtime._command (-I -S, purelib/platlib only) imports PennyLane."""
    import subprocess
    import sys
    import sysconfig
    roots = list(dict.fromkeys(sysconfig.get_path(k) for k in ("purelib", "platlib")))
    code = ("import sys; sys.path[:0] = sys.argv[1:]; "
            "import pennylane, pennylane_lightning, autograd")
    interpreter = getattr(sys, "_base_executable", sys.executable)
    done = subprocess.run([interpreter, "-B", "-I", "-S", "-c", code, *roots],
                          capture_output=True, timeout=120)
    return done.returncode == 0


def fixture(a=0.7, b=-0.4, c=0.8):
    # Both circuits have zero constant term, so each positive shift equals
    # the derivative, and the negative shift has the opposite sign.
    cases = []
    for circuit, angles, gradient in (
        ("ry-z", [a], [-sin(a)]),
        ("pair-z", [b, c], [-sin(b) * cos(c), -cos(b) * sin(c)]),
    ):
        cases.append({
            "request": {"schema_version": 1, "circuit": circuit, "angles": angles},
            "ranks": [{"rank": 0, "shift": 1, "values": gradient},
                      {"rank": 1, "shift": -1, "values": [-x for x in gradient]}],
        })
    return {"schema_version": 1, "mpi4py": "4.1.2", "mpi_vendor": "Intel MPI",
            "world_size": 2, "single_host": True, "precision": "complex128",
            "device": "lightning.qubit", "pennylane": "0.45.1",
            "pennylane_lightning": "0.45.0", "cases": cases}


class LightningComparisonTests(unittest.TestCase):
    def setUp(self):
        self.request = fixture()
        self.meta = api.prepare(self.request)
        serial = []
        for case in self.request["cases"]:
            values = [row["values"].copy() for row in case["ranks"]]
            serial.append({"values": values, "gradient": values[0].copy()})
        self.good = {**deepcopy(self.meta), "execution_kind": "local-lightning-comparison",
                     "physical_device": False, "sampling": False,
                     "versions": dict(pennylane_engine.SDK), "serial": serial}

    def test_example_and_execution_boundary(self):
        caps = api.lightning_capabilities()
        self.assertIs(caps["launches_mpi"], False)
        self.assertIs(type(caps["sdk_ready"]), bool)
        api.prepare(api.lightning_example())
        self.assertEqual(self.meta, {"request": self.request, "input_sha256": digest(self.request)})

    def test_new_angles_including_endpoints(self):
        for request in (fixture(-pi / 2, 0, pi / 2), fixture(tau, -tau, 0.3)):
            self.assertEqual(api.prepare(request)["input_sha256"], digest(request))

    def test_reject_unexpected_mpi_identity(self):
        for update in ({"world_size": 3}, {"single_host": False}, {"schema_version": True},
                       {"device": "lightning.gpu"}, {"precision": "complex64"}, {"mpi4py": "4.0"},
                       {"mpi_vendor": "other"}, {"pennylane_lightning": "0"}, {"extra": None}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                api.prepare({**self.request, **update})

    def test_reject_wrong_case_or_rank_order(self):
        for field in ("cases", "ranks"):
            request = fixture()
            rows = request["cases"] if field == "cases" else request["cases"][0]["ranks"]
            rows.reverse()
            with self.subTest(field=field), self.assertRaises(ValueError):
                api.prepare(request)

    def test_invalid_angles(self):
        for angle in (True, float("inf"), float("nan"), tau + 0.1, -tau - 0.1, "0.7"):
            request = fixture()
            request["cases"][0]["request"]["angles"][0] = angle
            with self.subTest(angle=angle), self.assertRaises(ValueError):
                api.prepare(request)

    def test_reject_bad_rank_payload(self):
        for update in ({"rank": 1}, {"rank": False}, {"shift": -1}, {"shift": True},
                       {"values": [False]}, {"values": []}, {"values": [float("nan")]},
                       {"values": [sin(0.7)]}):
            request = fixture()
            request["cases"][0]["ranks"][0].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                api.prepare(request)

    def test_common_offset_cannot_hide_in_gradient(self):
        for row in self.request["cases"][1]["ranks"]:
            row["values"][1] += 0.01
        with self.assertRaises(ValueError):
            api.prepare(self.request)

    def test_signed_gradient_and_parameter_order(self):
        checked = api.check_result(self.meta, self.good)
        expected = [row["gradient"] for row in self.good["serial"]]
        self.assertEqual(checked["mpi_gradient"], expected)
        self.assertLess(checked["max_abs_error"], 1e-14)
        self.assertGreater(checked["abs_tolerance"], 0)

    def test_reject_forged_execution_metadata(self):
        for update in ({"physical_device": True}, {"sampling": True}, {"versions": {}},
                       {"execution_kind": "hardware"}, {"input_sha256": "0" * 64},
                       {"serial": []}, {"request": fixture(0.31)}):
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.good, **update})

    def test_reject_corrupt_serial_gradient(self):
        for gradient in ([], [True], [float("nan")], [float("inf")], [sin(0.7)]):
            bad = deepcopy(self.good)
            bad["serial"][0]["gradient"] = gradient
            with self.subTest(gradient=gradient), self.assertRaises(RuntimeError):
                api.check_result(self.meta, bad)

    def test_serial_offset_cannot_hide_in_gradient(self):
        for values in self.good["serial"][1]["values"]:
            values[0] += 0.01
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.good)

    def test_real_serial_worker_if_installed(self):
        if not api.lightning_capabilities()["sdk_ready"]:
            self.skipTest("Optional PennyLane CPU dependencies unavailable")
        if not worker_sees_sdk():
            self.skipTest("SDK visible to the parent only (.pth); the -I -S worker cannot import it")
        checked = api.lightning_compare(fixture(pi / 2, -pi / 2, 0.0))
        self.assertLessEqual(checked["max_abs_error"], checked["abs_tolerance"])
        self.assertAlmostEqual(checked["mpi_gradient"][0][0], -1.0)
        self.assertAlmostEqual(checked["mpi_gradient"][1][0], 1.0)
