"""Two-site capacity choices checked by enumerating assignments and via MCP stdio."""
import asyncio
from copy import deepcopy
import importlib.util
from itertools import combinations, product
import json
from pathlib import Path
import sys
import unittest

from quantum_mcp import cpsat_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "cpsat_site_capacity"


def table():
    return {"schema_version": 1, "sites": ["A", "B", "C"],
            "origins": [["A", "C"], ["A", "C"], ["A", "C"], ["A"], ["B"], ["B"]],
            "capacities": {"A": 1, "B": 2, "C": 3}}


def brute_force(rows, pair, limits):
    options = [[None] + [s for s in pair if s in row] for row in rows]
    return max(len(rows) - assignment.count(None) for assignment in product(*options)
               if all(assignment.count(s) <= limits[s] for s in pair))


class CapacityTests(unittest.TestCase):
    def check_assignment(self, req, example):
        pair, rows = example["pair"], req["origins"]
        self.assertEqual(set(example["assigned_rows"]), set(pair))
        used = []
        for site, indices in example["assigned_rows"].items():
            self.assertLessEqual(len(indices), req["capacities"][site])
            for i in indices:
                self.assertIn(site, rows[i])
            used.extend(indices)
        outside = [i for i, row in enumerate(rows) if not set(pair).intersection(row)]
        self.assertEqual(example["no_access_rows"], outside)
        self.assertEqual(example["reachable"], len(rows) - len(outside))
        self.assertEqual(example["served"], len(used))
        self.assertEqual(sorted(used + outside + example["no_capacity_rows"]), list(range(len(rows))))

    def test_capacity_changes_the_best_pair(self):
        req = table()
        untouched = deepcopy(req)
        out = api.cpsat_site_capacity(req)
        self.assertEqual(req, untouched)
        first, second = out["unlimited"]["example"], out["limited"]["example"]
        self.assertEqual(first["assigned_rows"], {"A": [0], "B": [4, 5]})
        self.assertEqual(first["no_capacity_rows"], [1, 2, 3])
        self.assertEqual(second["assigned_rows"], {"B": [4, 5], "C": [0, 1, 2]})
        self.assertEqual(second["no_access_rows"], [3])
        self.assertEqual(out["served_gain"], 2)
        req["capacities"]["A"] = 4
        changed = api.cpsat_site_capacity(req)
        self.assertNotEqual(out["input_sha256"], changed["input_sha256"])
        self.assertEqual(changed["limited"]["optimum"], 6)

    def test_flexible_first_row_must_leave_room_for_exclusive_demand(self):
        req = dict(table(), sites=["A", "B"], capacities={"A": 1, "B": 1},
                   origins=[["A", "B"], ["A"], []])
        ex = api.cpsat_site_capacity(req)["limited"]["example"]
        self.assertEqual(ex["assigned_rows"], {"A": [1], "B": [0]})
        self.check_assignment(req, ex)

    def test_ties_zeros_and_empty_rows(self):
        req = dict(table(), sites=["C", "B", "A"], origins=[[], ["A"], ["B"]],
                   capacities={"A": 0, "B": 0, "C": 0})
        out = api.cpsat_site_capacity(req)
        self.assertEqual(out["limited"]["optimal_pairs"], [["C", "B"], ["C", "A"], ["B", "A"]])
        ex = out["limited"]["example"]
        self.assertEqual(ex["pair"], ["B", "A"])
        self.assertEqual(ex["no_capacity_rows"], [1, 2])
        self.check_assignment(req, ex)

    def test_against_all_feasible_placements(self):
        sites = ["Q", "E", "R"]
        for rows in product([[], ["Q"], ["E"], ["R"], ["Q", "E"], sites], repeat=3):
            for limits in product(range(3), repeat=3):
                caps = dict(zip(sites, limits))
                req = dict(table(), sites=sites, origins=list(rows), capacities=caps)
                out = api.cpsat_site_capacity(req)
                scores = {p: (sum(bool(set(p).intersection(row)) for row in rows),
                              brute_force(rows, p, caps)) for p in combinations(sites, 2)}
                for k, name in enumerate(("unlimited", "limited")):
                    best = max(s[k] for s in scores.values())
                    ties = [p for p in scores if scores[p][k] == best]
                    self.assertEqual(out[name]["optimum"], best)
                    self.assertEqual(out[name]["optimal_pairs"], [list(p) for p in ties])
                    ex = out[name]["example"]
                    self.assertEqual(ex["pair"], list(max(ties, key=lambda p: scores[p][1-k])))
                    self.assertEqual(ex["served"], scores[tuple(ex["pair"])][1])
                    self.check_assignment(req, ex)

    def test_largest_incidence_and_all_ties(self):
        sites = [f"S{i}" for i in range(64)]
        req = dict(table(), sites=sites, origins=[sites]*256, capacities=dict.fromkeys(sites, 256))
        out = api.cpsat_site_capacity(req)
        self.assertEqual(out["pairs_checked"], 2016)
        self.assertEqual(len(out["limited"]["optimal_pairs"]), 2016)
        self.assertEqual(out["limited"]["optimum"], 256)
        self.check_assignment(req, out["limited"]["example"])

    def test_strict_capacity_validation(self):
        caps = table()["capacities"]
        for value in (True, False, -1, 257, 1.0, "1", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                api.cpsat_site_capacity(dict(table(), capacities=dict(caps, B=value)))
        for obj in (None, {}, api.cpsat_example(), dict(table(), capacities=[1, 2, 3]),
                    dict(table(), capacities={"A": 1}), dict(table(), capacities=dict(caps, D=2)),
                    dict(table(), origins=[["D"]]), dict(table(), mode="prove")):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                api.cpsat_site_capacity(obj)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires MCP")
    def test_mcp_uso_asignacion_cupos(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "cpsat-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("cpsat_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(data["operations"]), set(tools))
                self.assertFalse(data["site_capacity"]["requires_solver"])

                async def compare(obj):
                    res = await client.call_tool(TOOL, {"request": obj})
                    self.assertFalse(res.isError)
                    return json.loads(res.content[0].text)

                first = await compare(table())
                self.assertEqual(first["unlimited"]["optimal_pairs"], [["A", "B"]])
                self.assertEqual(first["unlimited"]["example"]["served"], 3)
                self.assertEqual(first["limited"]["optimal_pairs"], [["B", "C"]])
                self.assertEqual(first["limited"]["optimum"], 5)
                self.assertEqual(first["served_gain"], 2)
                self.check_assignment(table(), first["limited"]["example"])
                for cap in ({"A": True, "B": 2, "C": 3}, {"A": 0}, {"A": -1, "B": 2, "C": 3}):
                    bad = await client.call_tool(TOOL, {"request": dict(table(), capacities=cap)})
                    self.assertTrue(bad.isError)
                zero = await compare(dict(table(), capacities={"A": 0, "B": 0, "C": 0}))
                self.assertEqual(len(zero["limited"]["optimal_pairs"]), 3)
                self.assertEqual(zero["limited"]["optimum"], 0)
                self.assertEqual(await compare(table()), first)

        asyncio.run(exercise())
