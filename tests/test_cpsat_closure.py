"""Classical selection with a single closure, checked row by row and over MCP."""
import asyncio
from copy import deepcopy
import importlib.util
from itertools import combinations, product
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import cpsat_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "cpsat_site_closure"


def table():
    return {"schema_version": 1, "sites": ["A", "B", "C"],
            "origins": [["A", "B"], ["A", "B"], ["A", "B"], ["A"], ["C"], ["C"]]}


class ClosureTests(unittest.TestCase):
    def test_disjoint_service_can_survive_either_closure(self):
        result = api.cpsat_site_closure(table())
        normal, robust = result["normal"]["example"], result["one_closed"]["example"]
        self.assertEqual(normal["pair"], ["A", "C"])
        self.assertEqual(normal["both_open"], 6)
        self.assertEqual(normal["worst_remaining"], 2)
        self.assertEqual(normal["closures"], [
            {"closed": "A", "open": "C", "remaining": 2, "lost_rows": [0, 1, 2, 3]},
            {"closed": "C", "open": "A", "remaining": 4, "lost_rows": [4, 5]}])
        self.assertEqual(robust["pair"], ["A", "B"])
        self.assertEqual(robust["closures"], [
            {"closed": "A", "open": "B", "remaining": 3, "lost_rows": [3]},
            {"closed": "B", "open": "A", "remaining": 4, "lost_rows": []}])
        self.assertEqual(result["normal_coverage_cost"], 2)
        self.assertEqual(result["worst_case_gain"], 1)

    def test_all_three_site_tables_of_three_rows(self):
        sites = ["Z", "A", "K"]
        options = [[s for i, s in enumerate(sites) if mask & (1 << i)] for mask in range(8)]
        for rows in product(options, repeat=3):
            res = api.cpsat_site_closure(dict(table(), sites=sites, origins=list(rows)))
            scores = {}
            for a, b in combinations(sites, 2):
                totals = [sum(any(x in row for x in active) for row in rows)
                          for active in ([a, b], [b], [a])]
                scores[a, b] = totals[0], min(totals[1:])
            for k, name in enumerate(("normal", "one_closed")):
                best = max(pair[k] for pair in scores.values())
                tied = [list(pair) for pair, counts in scores.items() if counts[k] == best]
                self.assertEqual(res[name]["optimum"], best)
                self.assertEqual(res[name]["optimal_pairs"], tied)
                chosen = max(tied, key=lambda pair: scores[tuple(pair)][1-k])
                sample = res[name]["example"]
                self.assertEqual(sample["pair"], chosen)
                for row in sample["closures"]:
                    self.assertEqual(row["lost_rows"], [i for i, reach in enumerate(rows)
                                     if row["closed"] in reach and row["open"] not in reach])

    def test_largest_all_tied(self):
        sites = [f"P{i}" for i in range(64)]
        req = dict(table(), sites=sites, origins=[[]]*256)
        out = api.cpsat_site_closure(req)
        self.assertEqual(out["pairs_checked"], 2016)
        for key in ("normal", "one_closed"):
            self.assertEqual(out[key]["optimal_pairs"], [list(p) for p in combinations(sites, 2)])
            self.assertEqual(out[key]["optimum"], 0)
            self.assertEqual(out[key]["example"]["pair"], sites[:2])
            self.assertEqual(out[key]["example"]["closures"][0]["lost_rows"], [])

    def test_comparison_is_independent_of_solver(self):
        req = table()
        original = deepcopy(req)
        with patch.object(api, "_installed", return_value={"ortools": None}), \
             patch.object(api.runtime, "execute_sync", side_effect=AssertionError):
            self.assertFalse(api.cpsat_capabilities()["sdk_ready"])
            result = api.cpsat_site_closure(req)
        self.assertEqual(result["execution_kind"], "local-exact-enumeration")
        self.assertNotIn("proven_optimal", result)
        self.assertNotIn("status", result)
        self.assertEqual(req, original)

    def test_rejects_invalid_incidence_and_solver_mode(self):
        for bad in (None, {}, dict(table(), mode="prove"), dict(table(), schema_version=True),
                    dict(table(), sites=["A", "A"]), dict(table(), sites=["S"]*65),
                    dict(table(), origins=[["A", "A"]]), dict(table(), origins=[["X"]]),
                    dict(table(), origins=[[]]*257), dict(table(), origins=[[True]])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.cpsat_site_closure(bad)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires MCP")
    def test_mcp_uso_cierre_sede(self):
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
                self.assertFalse(data["site_closure"]["requires_solver"])

                async def compare(obj):
                    res = await client.call_tool(TOOL, {"request": obj})
                    self.assertFalse(res.isError)
                    return json.loads(res.content[0].text)

                first = await compare(table())
                self.assertEqual(first["normal"]["optimal_pairs"], [["A", "C"]])
                self.assertEqual(first["one_closed"]["optimal_pairs"], [["A", "B"]])
                self.assertEqual(first["one_closed"]["optimum"], 3)
                self.assertEqual(first["one_closed"]["example"]["closures"][0]["lost_rows"], [3])
                self.assertEqual(first["origin_index_base"], 0)
                self.assertEqual(first["worst_case_gain"], 1)
                for change in ({"origins": [["X"]]}, {"mode": "first"}, {"schema_version": True},
                               {"origins": [["A", "A"]]}, {"sites": ["A"]}):
                    bad = await client.call_tool(TOOL, {"request": dict(table(), **change)})
                    self.assertTrue(bad.isError)
                ties = await compare(dict(table(), origins=[[], ["A", "B", "C"]]))
                self.assertEqual(len(ties["one_closed"]["optimal_pairs"]), 3)
                self.assertEqual(ties["one_closed"]["optimum"], 1)
                self.assertEqual(await compare(table()), first)

        asyncio.run(exercise())
