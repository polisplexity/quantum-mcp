"""Synthetic connectivity, logical wire order and compilation provenance."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import transpiler_api as api


class LocalRoutingTests(unittest.TestCase):
    def setUp(self):
        self.data = api.transpiler_example()
        self.meta = api.prepare(self.data)
        gates = [["h", 0], ["cx", 0, 1], ["cx", 1, 0], ["cx", 0, 1], ["cx", 1, 2]]
        self.raw = dict(**self.meta, versions=dict(api.SDK), execution_kind="local-transpilation",
                        sampling=False, physical_device=False, provider_execution=False,
                        input_layout=[0, 1, 2], seed_transpiler=36, optimization_level=0, routing="basic",
                        edges=deepcopy(api.LINE), layout=[1, 0, 2], equivalent=True,
                        source=api._describe(deepcopy(api.PROGRAMS["bell"]), api.TARGETS["triangle"]),
                        compiled=api._describe(gates, api.LINE),
                        probabilities=[.5, 0., 0., 0., 0., .5, 0., 0.])

    def test_admitted_targets(self):
        caps = api.transpiler_capabilities()
        self.assertFalse(caps["provider_execution"])
        self.assertEqual(caps["targets"], ["line", "triangle"])
        self.assertEqual(len(caps["fixtures"]), 4)
        self.assertEqual(self.data, dict(schema_version=1, fixture="bell", target="line"))

    def test_version(self):
        with patch.object(api, "version", return_value="other"):
            self.assertFalse(api.transpiler_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.prepare(self.data)

    def test_invalid_controls(self):
        for data in (None, {}, [], dict(self.data, schema_version=True), dict(self.data, schema_version=1.),
                     dict(self.data, target=""), dict(self.data, target=[]), dict(self.data, fixture={}),
                     dict(self.data, target="hosted"), dict(self.data, fixture="arbitrary")):
            with self.assertRaises(ValueError):
                api.prepare(data)

    def test_reject_service_options(self):
        for field in ("backend", "url", "provider", "channel", "qasm", "qpy", "token", "coupling_map",
                      "layout", "target_name", "local_mode", "circuit", "service"):
            with self.assertRaises(ValueError):
                api.prepare({**self.data, field: "unused"})

    def test_known_answer(self):
        checked = api.check_result(self.meta, self.raw)
        self.assertEqual(checked["compiled"]["two_qubit"], 4)
        self.assertEqual(checked["compiled"]["depth"], 5)
        self.assertEqual(checked["compiled"]["sha256"],
                         "c259ea5bdf603aca0797d86f1e73bbc57f2d4a6636dd133964b3feaf443c0b0f")

    def test_disjoint_single_qubit_layers(self):
        desc = api._describe([["h", 0], ["x", 2], ["cx", 1, 2]], api.LINE)
        self.assertEqual(desc["depth"], 2)

    def test_gate_validation(self):
        for bad in ([], [[]], [["h", False]], [["x", 0, 1]], [["cx", 0]], [["cx", 0, 2]],
                    [["cx", 0, 0]], [["h", 3]], [["cx", 1, -1]], [["z", 0]], [["x", 0]]*9):
            with self.assertRaises(RuntimeError):
                api._describe(bad, api.LINE)

    def test_target_compatibility(self):
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, dict(self.raw, compiled=self.raw["source"], layout=[0, 1, 2]))

    def test_wrong_wire_mapping(self):
        for layout in ([0, 1, 2], [0, 0, 2], [0, 1], [1, False, 2], None):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, layout=layout))

    def test_same_initial_state_can_hide_operator_change(self):
        # The first CX below fixes 000 but changes the operator on other inputs.
        original = self.raw["compiled"]["gates"]
        other = [["cx", 1, 2]] + original
        self.assertEqual(api._column(original, 0), api._column(other, 0))
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, dict(self.raw, compiled=api._describe(other, api.LINE)))

    def test_changed_claims(self):
        for k, v in (("provider_execution", True), ("physical_device", True), ("routing", "other"),
                     ("sampling", True), ("input_sha256", ""), ("probabilities", [0.]*8),
                     ("equivalent", False), ("edges", []), ("seed_transpiler", 42)):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.raw, k: v})

    def test_tampered_artifacts(self):
        for key in ("source", "compiled"):
            for field, value in (("sha256", "f"*64), ("qasm", ""), ("depth", 1), ("two_qubit", 0)):
                record = deepcopy(self.raw)
                record[key][field] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(self.meta, record)

    def test_elapsed_time(self):
        for elapsed in (False, 0, 1., -1, None):
            with self.assertRaises(ValueError):
                api._receipt(dict(schema_version=1, receipt=dict(self.raw, wall_ns=elapsed)))

    def test_replay(self):
        with patch.object(api.runtime, "execute_sync", return_value=dict(self.raw, wall_ns=11)) as run:
            ret = api.transpiler_verify(dict(schema_version=1, receipt=dict(self.raw, wall_ns=10)))
            run.assert_called_once_with("transpiler_compile", self.data)
            self.assertTrue(ret["verified"])
            self.assertEqual(ret["wall_ns"], 11)

    def test_replay_mismatch(self):
        with self.assertRaises(ValueError):
            api._verified(self.raw, dict(self.raw, seed_transpiler=1, wall_ns=12))

    def test_local_compilation(self):
        result = api.transpiler_compile(dict(self.data, fixture="basis"))
        self.assertEqual(result["layout"], [0, 2, 1])
        self.assertEqual(result["probabilities"][5], 1.0)
        self.assertEqual(result["compiled"]["two_qubit"], 4)
