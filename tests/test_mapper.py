"""Contracts for the constrained mapper, with an independent row-by-row oracle."""

import asyncio
from copy import deepcopy
from itertools import combinations
import unittest
from unittest.mock import patch

from quantum_mcp import mapper_api as api, mapper_engine, runtime


def fixture(data):
    # Direct per-row contributions and a Walsh expansion of the full energy table.
    sites, rows = data["sites"], data["origins"]
    n = len(sites)
    energies = []
    for mask in range(2**n):
        chosen = {site for i, site in enumerate(sites) if mask >> i & 1}
        energy = (len(rows) + 1) * (len(chosen) - 2)**2
        for row in rows:
            k = len(chosen.intersection(row))
            energy += k * (k - 3) // 2
        energies.append(energy)
    constant = energies[0]
    linear = [energies[1 << i] - constant for i in range(n)]
    cross = [[i, j, energies[(1 << i) | (1 << j)] - linear[i] - linear[j] - constant]
             for i, j in combinations(range(n), 2)]
    terms = []
    for support in range(1, 1 << n):
        weight = sum((-1)**((support & mask).bit_count()) * e
                     for mask, e in enumerate(energies)) / len(energies)
        if weight:
            terms.append([format(support, f"0{n}b").replace("0", "I").replace("1", "Z"), weight])
    return {**deepcopy(data), "execution_kind": "local-optimization-mapping", "versions": dict(api.SDK),
            "energies": energies, "qubo": {"constant": constant, "linear": linear, "quadratic": cross},
            "ising": {"offset": sum(energies) / len(energies), "terms": sorted(terms)}}


class MapperTests(unittest.TestCase):
    def setUp(self):
        self.data = api.mapper_example()

    def test_reject_before_discovery(self):
        for key, values in {"sites": [[], ["A"], ["A", "A"], ["A", "B\n"], ["A", []]],
                            "origins": [[], [[]]*65, [["A", "A"]], [[False]], [["Z"]], [None]],
                            "penalty": [0], "angle": [1], "schema_version": [True, 1.0, 2]}.items():
            for value in values:
                with self.subTest(key=key, value=value), patch.object(api, "_installed") as installed:
                    with self.assertRaises(ValueError):
                        api.mapper_encode({**self.data, key: value})
                    installed.assert_not_called()

    def test_missing_sdk_is_local_failure(self):
        with patch.object(api, "_installed", return_value={}), patch.object(runtime, "_invoke") as invoke:
            self.assertFalse(api.mapper_capabilities()["sdk_ready"])
            with self.assertRaisesRegex(RuntimeError, "mapper-local"):
                api.mapper_encode(self.data)
            invoke.assert_not_called()

    def test_example_every_pair_ties_for_three(self):
        out = api.check_result(self.data, fixture(self.data))
        self.assertEqual(out["optimum"], 3)
        self.assertEqual(len(out["optimal_pairs"]), 6)
        self.assertEqual(out["pairs"][0], {"bits": "0011", "mask": 3, "sites": ["A", "B"],
                                          "coverage": 3, "covered_rows": [0, 1, 2]})
        self.assertEqual(out["penalty"], 6)

    def test_eight_sites_full_overlap_and_unreachable(self):
        sites = list("HGFEABCD")
        for rows, total in [([[]], 0), ([sites] * 64, 64), ([sites, sites, []], 2)]:
            data = {"schema_version": 1, "sites": sites, "origins": rows}
            out = api.check_result(data, fixture(data))
            self.assertEqual(out["optimum"], total)
            self.assertEqual(len(out["optimal_pairs"]), 28)
            self.assertEqual(out["infeasible"], 228)
            for mask, e in enumerate(out["energies"]):
                if mask.bit_count() == 2:
                    self.assertEqual(e, -total)
                else:
                    self.assertGreater(e, 0)

    def test_input_order_and_unique_optimum(self):
        data = {**self.data, "sites": ["Z", "B", "A", "D"], "origins": [["Z"], ["D"], ["Z", "D"], []]}
        rec = api.check_result(data, fixture(data))
        self.assertEqual(rec["optimal_pairs"], [["Z", "D"]])
        self.assertEqual(rec["energies"][9], -3)
        self.assertEqual(rec["pairs"][2]["bits"], "1001")
        self.assertEqual(rec["auxiliary_variables"], [])

    def test_reject_mutations(self):
        valid = fixture(self.data)
        for path, value in [(("qubo", "constant"), 0), (("ising", "offset"), -1.0),
                            (("ising", "terms", 0, 0), "IIII"), (("energies", 0), 0),
                            (("energies", 3), -4), (("versions", "qiskit"), "0"),
                            (("sites", 0), "D"), (("energies", 15), -100)]:
            changed = deepcopy(valid)
            ref = changed
            for field in path[:-1]:
                ref = ref[field]
            ref[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                api.check_result(self.data, changed)

    def test_cancellation_and_reuse(self):
        async def verify():
            started = asyncio.Event()

            async def hold(*args):
                started.set()
                await asyncio.Event().wait()

            with patch.object(runtime, "_invoke", hold):
                task = asyncio.create_task(runtime.execute("mapper_encode", self.data))
                await asyncio.wait_for(started.wait(), 2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            with patch.object(runtime, "_invoke", return_value=fixture(self.data)):
                out = await runtime.execute("mapper_encode", self.data)
                self.assertFalse(out["sampling"])
        with patch.object(api, "_installed", return_value=api.SDK):
            asyncio.run(verify())

    @unittest.skipUnless(api.mapper_capabilities()["sdk_ready"], "Mapper SDK unavailable")
    def test_native_mapping_and_worker(self):
        data = {**self.data, "origins": [["D"], ["B"], ["B", "D"], ["A", "B", "D"], []]}
        native = mapper_engine.compute(data)
        ref = fixture(data)
        for name, result in native.items():
            self.assertEqual(result, ref[name])
        self.assertEqual(api.mapper_encode(data), api.check_result(data, ref))
