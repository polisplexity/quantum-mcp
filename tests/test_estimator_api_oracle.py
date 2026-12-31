"""Independent oracle for estimator_api.check_result: frontier shape, 500/1000 ns scaling and provenance.

Synthetic and local: no QDK worker. The frontier is rebuilt here from the published reference pairs
(copied as literals, not imported) and the 1000 ns runtime is derived as exactly 3/2 of the 500 ns one.
"""

from copy import deepcopy
from hashlib import sha256
import unittest
from unittest.mock import patch

from quantum_mcp import estimator_api as api
from quantum_mcp.circuit_checks import digest

FRONTIER = {
    8: [(8967, 9200000), (10927, 6900000), (14847, 4600000), (18767, 3450000),
        (22771, 3220000), (26607, 2300000)],
    1: [(4447, 900000), (5127, 675000), (6147, 450000), (7167, 340000),
        (8867, 235000), (9207, 225000), (51051, 141000)],
}


def raw_for(meta, scale_num=1, scale_den=1):
    reps = meta["request"]["repetitions"]
    points = [dict(qubits=q, runtime_ns=ns * scale_num // scale_den, error=.004)
              for q, ns in FRONTIER[reps]]
    return dict(**meta, versions=dict(api.SDK), program=api.program_for(meta["request"]),
                model=api.model_for(meta["request"]), points=points,
                execution_kind="local-resource-estimate", physical_device=False, sampling=False)


class EstimatorOracle(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(api, "_installed", return_value=dict(api.REQUIRED))
        sdk.start()
        self.addCleanup(sdk.stop)

    def meta(self, reps, ns):
        return api.prepare(dict(schema_version=1, repetitions=reps, measurement_ns=ns))

    def test_reference_table_equals_independent_literals(self):
        for reps, rows in FRONTIER.items():
            self.assertEqual([tuple(r) for r in api.REFERENCE[reps]], rows)

    def test_frontier_is_a_tradeoff_in_all_four_configurations(self):
        # More physical qubits must always buy strictly less time, at both measurement times.
        for reps in (8, 1):
            for ns, (num, den) in ((500, (1, 1)), (1000, (3, 2))):
                with self.subTest(reps=reps, ns=ns):
                    meta = self.meta(reps, ns)
                    out = api.check_result(meta, raw_for(meta, num, den))
                    qs = [p["qubits"] for p in out["points"]]
                    ts = [p["runtime_ns"] for p in out["points"]]
                    self.assertEqual(qs, sorted(set(qs)))
                    self.assertEqual(ts, sorted(set(ts), reverse=True))
                    for p, (_, base) in zip(out["points"], FRONTIER[reps]):
                        self.assertEqual(p["runtime_ns"] * 2, base * (2 if ns == 500 else 3))

    def test_scaling_is_not_accepted_for_the_wrong_measurement_time(self):
        for reps in (8, 1):
            for ns, (num, den) in ((500, (3, 2)), (1000, (1, 1)), (1000, (2, 1))):
                with self.subTest(reps=reps, ns=ns, scale=(num, den)):
                    meta = self.meta(reps, ns)
                    with self.assertRaises(RuntimeError):
                        api.check_result(meta, raw_for(meta, num, den))

    def test_off_by_one_in_any_runtime_or_qubit_is_rejected(self):
        for reps in (8, 1):
            meta = self.meta(reps, 500)
            for i in range(len(FRONTIER[reps])):
                for key in ("qubits", "runtime_ns"):
                    for delta in (-1, 1):
                        raw = raw_for(meta)
                        raw["points"][i][key] += delta
                        with self.subTest(reps=reps, i=i, key=key, delta=delta):
                            with self.assertRaises(RuntimeError):
                                api.check_result(meta, raw)

    def test_1000_ns_rejects_values_that_only_fit_after_rounding(self):
        # 3/2 of 225000 is 337500; 337499 or 337501 are not the pinned model's answer.
        meta = self.meta(1, 1000)
        for delta in (-1, 1):
            raw = raw_for(meta, 3, 2)
            self.assertEqual(raw["points"][5]["runtime_ns"], 337500)
            raw["points"][5]["runtime_ns"] += delta
            with self.assertRaises(RuntimeError):
                api.check_result(meta, raw)

    def test_error_budget_boundary(self):
        meta = self.meta(8, 500)
        for err, ok in ((0.0, True), (0.01, True), (0.0100001, False), (-1e-12, False)):
            raw = raw_for(meta)
            raw["points"][2]["error"] = err
            with self.subTest(err=err):
                if ok:
                    self.assertEqual(api.check_result(meta, raw)["points"][2]["error"], err)
                else:
                    with self.assertRaises(RuntimeError):
                        api.check_result(meta, raw)

    def test_hashes_and_program_text(self):
        for reps in (8, 1):
            meta = self.meta(reps, 500)
            out = api.check_result(meta, raw_for(meta))
            self.assertIn("for _ in 1.." + str(reps) + " {", out["program"])
            self.assertEqual(out["program_sha256"], sha256(out["program"].encode()).hexdigest())
            self.assertEqual(out["model_sha256"], digest(out["model"]))
            self.assertEqual(out["model"]["slow_down_factor"], [1., 1.5, 2., 3., 4.])
            self.assertEqual(out["model"]["max_error"], .01)

    def test_input_result_is_not_mutated(self):
        meta = self.meta(8, 500)
        raw = raw_for(meta)
        before = deepcopy(raw)
        api.check_result(meta, raw)
        self.assertEqual(raw, before)


if __name__ == "__main__":
    unittest.main()
