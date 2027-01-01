"""Minimum feasible trip limit with two sites and finite places."""
import asyncio
from copy import deepcopy
import importlib.util
from itertools import combinations, product
import json
from pathlib import Path
import random
import sys
import unittest

from quantum_mcp import cpsat_api as api


TOOL = "cpsat_site_deadline"


def table():
    return {"schema_version": 1, "sites": ["A", "B", "C"], "capacities": {"A": 2, "B": 2, "C": 2},
            "minutes": [[1, 9, 4], [1, 9, 5], [1, 9, 6], [9, 1, 1]]}


def brute(req):
    # Enumerate actual assignments, including the possibility of an unserved row.
    rows = req["minutes"]
    sites = req["sites"]
    solutions = []
    for i, j in combinations(range(len(sites)), 2):
        choices = [[None] + [k for k in (i, j) if row[k] is not None] for row in rows]
        for assignment in product(*choices):
            if any(assignment.count(k) > req["capacities"][sites[k]] for k in (i, j)):
                continue
            served = [row[k] for row, k in zip(rows, assignment, strict=True) if k is not None]
            solutions.append((len(served), max(served, default=0), [sites[i], sites[j]]))
    return solutions


class DeadlineTests(unittest.TestCase):
    def witness(self, req, example, limit):
        pair = example["pair"]
        self.assertEqual(len(set(pair)), 2)
        self.assertEqual(set(example["assigned_rows"]), set(pair))
        rows = req["minutes"]
        columns = {site: req["sites"].index(site) for site in pair}
        assigned = []

        def fits(t):
            return t is not None and (limit is None or t <= limit)

        for site, ids in example["assigned_rows"].items():
            self.assertLessEqual(len(ids), req["capacities"][site])
            self.assertTrue(all(fits(rows[i][columns[site]]) for i in ids))
            assigned.extend(ids)
        outside = [i for i, row in enumerate(rows) if not any(fits(row[k]) for k in columns.values())]
        self.assertEqual(example["no_access_rows"], outside)
        self.assertEqual(example["reachable"], len(rows) - len(outside))
        self.assertEqual(example["served"], len(assigned))
        self.assertEqual(sorted(assigned + outside + example["no_capacity_rows"]), list(range(len(rows))))

    def test_binding_capacity(self):
        req = table()
        original = deepcopy(req)
        result = api.cpsat_site_deadline(req)
        self.assertEqual(req, original)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["minimum_minutes"], 4)
        self.assertEqual(result["optimal_pairs"], [["A", "C"]])
        self.assertEqual(result["example"]["assigned_rows"], {"A": [1, 2], "C": [3, 0]})
        below = result["one_minute_less"]
        self.assertEqual((below["minutes"], below["max_served"]), (3, 3))
        self.assertEqual(below["example"]["no_access_rows"], [])
        self.assertEqual(below["example"]["no_capacity_rows"], [2])
        self.witness(req, below["example"], 3)
        req["capacities"]["A"] = 3
        more = api.cpsat_site_deadline(req)
        self.assertEqual(more["minimum_minutes"], 1)
        self.assertNotEqual(result["input_sha256"], more["input_sha256"])

    def test_zero_and_ties_follow_site_order(self):
        req = dict(table(), sites=["C", "A", "B"], minutes=[[0, None, None], [None, 0, 0]])
        out = api.cpsat_site_deadline(req)
        self.assertEqual(out["minimum_minutes"], 0)
        self.assertIsNone(out["one_minute_less"])
        self.assertEqual(out["optimal_pairs"], [["C", "A"], ["C", "B"]])
        self.witness(req, out["example"], 0)

    def test_infeasible_outside_and_overflow(self):
        for rows, count in (([[None] * 3], 0), ([[1, None, None]] * 3 + [[None] * 3], 2),
                            ([[1, 1, 1]] * 5, 4)):
            req = dict(table(), minutes=rows)
            out = api.cpsat_site_deadline(req)
            self.assertEqual(out["status"], "infeasible")
            self.assertIsNone(out["minimum_minutes"])
            self.assertIsNone(out["one_minute_less"])
            self.assertEqual(out["optimal_pairs"], [])
            self.assertEqual(out["example"]["served"], count)
            self.witness(req, out["example"], None)

    def test_sparse_times_check_global_best_below(self):
        req = dict(table(), minutes=[[0, None, 8], [None, 0, 8], [None, None, 8]])
        out = api.cpsat_site_deadline(req)
        self.assertEqual(out["optimal_pairs"], [["A", "C"], ["B", "C"]])
        self.assertEqual(out["minimum_minutes"], 8)
        below = out["one_minute_less"]
        self.assertEqual((below["minutes"], below["max_served"]), (7, 2))
        self.assertEqual(below["example"]["pair"], ["A", "B"])

    def test_extremes(self):
        sites = [f"X{i}" for i in range(64)]
        req = dict(table(), sites=sites, minutes=[[1_000_000] * 64] * 256, capacities=dict.fromkeys(sites, 128))
        out = api.cpsat_site_deadline(req)
        self.assertEqual(len(out["optimal_pairs"]), 2016)
        self.assertEqual(out["minimum_minutes"], 1_000_000)
        self.assertEqual(out["one_minute_less"]["max_served"], 0)
        self.witness(req, out["example"], 1_000_000)

    def test_invalid_tables(self):
        for key in table():
            with self.assertRaises(ValueError):
                api.cpsat_site_deadline({k: v for k, v in table().items() if k != key})
        for bad in (None, [], dict(table(), mode="first"), dict(table(), sites=["A", "A", "C"]),
                    dict(table(), schema_version=True), dict(table(), capacities={"A": 1, "B": 0}),
                    dict(table(), capacities={"A": 3, "B": True, "C": 0})):
            with self.assertRaises(ValueError):
                api.cpsat_site_deadline(bad)
        for rows in ([], None, [None], [[1, 2]], [[None] * 4], [[0] * 3] * 257,
                     *([[None, 0, t]] for t in (-1, 1_000_001, True, 2.0, "1", {}, []))):
            with self.assertRaises(ValueError):
                api.cpsat_site_deadline(dict(table(), minutes=rows))

    def test_exhaustive_assignments(self):
        rng = random.Random(763)
        for _ in range(256):
            n = rng.randint(1, 5)
            sites = list("ABCD")[:rng.randint(2, 4)]
            req = dict(table(), sites=sites, capacities={s: rng.randint(0, n) for s in sites},
                       minutes=[rng.choices([None, None, 0, 1, 2, 8], k=len(sites)) for _ in range(n)])
            out = api.cpsat_site_deadline(req)
            solutions = brute(req)
            best = min((t for count, t, _ in solutions if count == n), default=None)
            pairs = [p for count, t, p in solutions if count == n and t == best]
            self.assertEqual(out["minimum_minutes"], best)
            self.assertEqual(out["optimal_pairs"], [list(p) for p in combinations(sites, 2) if list(p) in pairs])
            self.assertEqual(out["example"]["served"], max(count for count, _, _ in solutions))
            self.witness(req, out["example"], best)
            below = out["one_minute_less"]
            if best:
                self.assertEqual(below["max_served"], max(count for count, t, _ in solutions if t < best))
                self.assertEqual(below["example"]["served"], below["max_served"])
                self.witness(req, below["example"], best - 1)
            else:
                self.assertIsNone(below)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires MCP")
    def test_mcp_uso_plazo_con_cupos(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "cpsat-serve"],
                                           cwd=str(Path(__file__).resolve().parents[1]))
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("cpsat_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(tools), set(data["operations"]))
                self.assertFalse(data["site_deadline"]["requires_solver"])
                args = data["site_deadline"]["example"]
                self.assertEqual(args, {"request": table()})
                result = await client.call_tool(TOOL, args)
                self.assertFalse(result.isError)
                out = json.loads(result.content[0].text)
                self.assertEqual(out["minimum_minutes"], 4)
                self.assertEqual(out["optimal_pairs"], [["A", "C"]])
                self.assertEqual(out["one_minute_less"]["max_served"], 3)
                self.witness(table(), out["example"], 4)
                for rows in ([[1, 2]], [[None, -1, 2]], [[0, 1, True]]):
                    bad = {"request": dict(table(), minutes=rows)}
                    self.assertTrue((await client.call_tool(TOOL, bad)).isError)
                retry = await client.call_tool(TOOL, args)
                self.assertFalse(retry.isError)
                self.assertEqual(json.loads(retry.content[0].text), out)

        asyncio.run(exercise())
