"""Contract, equivalence and cost tests for the three-wire Gym benchmark."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import gym_api as api


class GymTests(unittest.TestCase):
    def setUp(self):
        found = patch.object(api, "_installed", return_value=dict(api.SDK))
        found.start()
        self.addCleanup(found.stop)
        self.data = dict(schema_version=1, fixture="chain")
        self.meta = api.prepare(self.data)
        gates = [[0, 1], [1, 2]]
        self.raw = dict(**self.meta, versions=dict(api.SDK), execution_kind="local-gym-synthesis",
                        physical_device=False, sampling=False, policy_trained=False,
                        method="breadth-first", routing="basic", optimization_level=1,
                        seed_transpiler=34, bit_order="q2q1q0", equivalent=True, target=gates,
                        edges=[list(pair) for pair in api.EDGES], actions=[0, 2],
                        truth_table=[0, 7, 6, 1, 4, 3, 2, 5], final_layout=[0, 1, 2],
                        gym=dict(gates=deepcopy(gates), depth=2, cx_count=2),
                        baseline=dict(gates=deepcopy(gates), depth=2, cx_count=2,
                                      routed_cx=2, restore_cx=0),
                        trace=[dict(state=[1,0,0,0,1,0,0,1,1], reward=-0.010099999606609344, done=False),
                               dict(state=[1,0,0,0,1,0,0,0,1], reward=0.9898999929428101, done=True)])

    def test_known_answer(self):
        self.assertEqual(api.truth([[0, 2]]), [0, 5, 2, 7, 4, 1, 6, 3])
        self.assertEqual(api.check_result(self.meta, self.raw), self.raw)

    def test_scope(self):
        self.assertEqual(api.gym_example(), {"schema_version": 1, "fixture": "bridge"})
        caps = api.gym_capabilities()
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["policy_trained"])
        self.assertEqual(caps["limits"]["states"], 168)

    def test_dependency(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.gym_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.prepare(self.data)

    def test_strict_choices(self):
        for bad in (None, {}, [], dict(self.data, schema_version=True), dict(self.data, schema_version=1.),
                    dict(self.data, fixture=[]), dict(self.data, fixture="other")):
            with self.assertRaises(ValueError):
                api.prepare(bad)

    def test_disallow_custom_models(self):
        for key in ("policy", "checkpoint", "url", "path", "program", "actions", "training", "backend"):
            with self.assertRaises(ValueError):
                api.prepare({**self.data, key: "custom"})

    def test_wrong_reference_or_execution_scope(self):
        for key, value in (("truth_table", list(range(8))), ("target", []), ("input_sha256", ""),
                           ("equivalent", False), ("physical_device", True), ("policy_trained", True),
                           ("versions", {}), ("seed_transpiler", 17), ("bit_order", "q0q1q2")):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.raw, key: value})

    def test_wrong_circuit(self):
        for name in ("gym", "baseline"):
            for edge in ([0, 2], [False, 1], [1, 0], [0], [1, 1]):
                record = deepcopy(self.raw)
                record[name]["gates"][0] = edge
                with self.assertRaises(RuntimeError):
                    api.check_result(self.meta, record)

    def test_wrong_cost(self):
        for key in ("routed_cx", "restore_cx", "cx_count", "depth"):
            record = deepcopy(self.raw)
            record["baseline"][key] += 1
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, record)

    def test_wrong_layout(self):
        for layout in ([0, 0, 1], [0, 2, 1], [False, 1, 2], [], None):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, final_layout=layout))

    def test_wrong_path(self):
        for actions in ([2, 0], [0, 1], [False, 2], [0, 2, 2]):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, actions=actions))

    def test_wrong_trace(self):
        for key, value in (("state", [0]*9), ("reward", 0.0), ("done", True)):
            row = deepcopy(self.raw)
            row["trace"][0][key] = value
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, row)

    def test_invalid_receipts(self):
        for value in (None, False, -1, 0, 1.):
            with self.assertRaises(ValueError):
                api._receipt(dict(schema_version=1, receipt=dict(self.raw, wall_ns=value)))

    def test_recompute(self):
        with patch.object(api.runtime, "execute_sync", return_value=dict(self.raw, wall_ns=20)) as run:
            result = api.gym_verify(dict(schema_version=1, receipt=dict(self.raw, wall_ns=10)))
            run.assert_called_once_with("gym_synthesize", self.data)
            self.assertTrue(result["verified"])
            self.assertEqual(result["wall_ns"], 20)

    def test_replay_mismatch(self):
        with self.assertRaises(ValueError):
            api._verified(self.raw, dict(self.raw, actions=[2, 0], wall_ns=10))


@unittest.skipUnless(api._installed() == api.SDK, "Requires gym-local")
class NativeGymTests(unittest.TestCase):
    def test_remote_cx_on_local_line(self):
        result = api.gym_synthesize(api.gym_example())
        self.assertEqual(result["actions"], [0, 2, 0, 2])
        self.assertEqual(result["baseline"]["routed_cx"], 4)
        self.assertEqual(result["baseline"]["restore_cx"], 3)
        self.assertEqual(result["gym"]["cx_count"], 4)
