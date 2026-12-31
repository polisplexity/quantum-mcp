"""Zone shares, tied choices, row changes and recovery over real MCP stdio."""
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

TOOL = "cpsat_site_equity"
ROOT = str(Path(__file__).resolve().parents[1])


def table():
    return {"schema_version": 1, "sites": ["A", "B", "C"],
            "origins": [["A"], ["A"], ["A"], ["A"], ["B"], ["B"], ["B"], ["C"], ["C"]],
            "zones": ["West"] * 7 + ["East"] * 2}


class ZoneTests(unittest.TestCase):
    def test_distinct_tradeoff_and_input_digest(self):
        req = table()
        untouched = deepcopy(req)
        with patch.object(api, "_installed", return_value={"ortools": None}):
            out = api.cpsat_site_equity(req)
        self.assertEqual(req, untouched)
        self.assertFalse(out["physical_device"] or out["sampling"])
        self.assertEqual(out["execution_kind"], "local-exact-enumeration")
        self.assertEqual(out["total"]["example"]["worst_zones"], ["East"])
        self.assertEqual(out["maximin"]["example"]["worst_zones"], ["West"])
        self.assertEqual(out["coverage_cost"], 1)
        self.assertEqual(out["gained_rows"], [7, 8])
        self.assertEqual(out["lost_rows"], [4, 5, 6])
        req["zones"][1] = "East"
        self.assertNotEqual(api.cpsat_site_equity(req)["input_sha256"], out["input_sha256"])

    def test_unreachable_zone_keeps_all_ties_and_favors_higher_total(self):
        req = dict(table(), sites=["C", "A", "B"], origins=[["A"], ["B"], []], zones=["X", "X", "Y"])
        out = api.cpsat_site_equity(req)
        fair = out["maximin"]
        self.assertEqual(fair["optimum"], {"numerator": 0, "denominator": 1})
        self.assertEqual(fair["optimal_pairs"], [["C", "A"], ["C", "B"], ["A", "B"]])
        self.assertEqual(fair["example"]["pair"], ["A", "B"])
        self.assertEqual(out["coverage_cost"], 0)
        self.assertEqual(out["gained_rows"] + out["lost_rows"], [])

    def test_equal_total_prefers_better_floor_then_input_order(self):
        req = dict(table(), sites=["B", "A", "C"], origins=[["A"], ["B"], ["C"], []],
                   zones=["X", "X", "Y", "Y"])
        out = api.cpsat_site_equity(req)
        self.assertEqual(len(out["total"]["optimal_pairs"]), 3)
        self.assertEqual(out["maximin"]["optimal_pairs"], [["B", "C"], ["A", "C"]])
        self.assertEqual(out["total"]["example"], out["maximin"]["example"])
        self.assertEqual(out["total"]["example"]["pair"], ["B", "C"])

    def test_equal_shares_preserve_raw_counts_and_unreachable_rows(self):
        req = dict(table(), sites=["A", "B"], origins=[["A", "B"], [], ["B"], ["B"], [], []],
                   zones=["Z", "Z", "X", "X", "X", "X"])
        example = api.cpsat_site_equity(req)["maximin"]["example"]
        self.assertEqual(example["minimum_share"], {"numerator": 1, "denominator": 2})
        self.assertEqual(example["worst_zones"], ["Z", "X"])
        self.assertEqual(example["covered"], 3)
        self.assertEqual(example["zones"], [{"zone": "Z", "covered": 1, "origins": 2},
                                            {"zone": "X", "covered": 2, "origins": 4}])

    def test_full_small_grid_with_scaled_integer_scores(self):
        sites = ["C", "B", "A"]
        options = [list(row) for n in range(4) for row in combinations(sites, n)]
        for rows in product(options, repeat=4):
            req = dict(table(), sites=sites, origins=list(rows), zones=["U", "V", "V", "V"])
            out = api.cpsat_site_equity(req)
            scores = {}
            for a, b in combinations(sites, 2):
                hits = [int(a in row or b in row) for row in rows]
                scores[a, b] = sum(hits), min(3 * hits[0], sum(hits[1:]))
            for k, name in enumerate(("total", "maximin")):
                goal = max(s[k] for s in scores.values())
                ties = [p for p, s in scores.items() if s[k] == goal]
                self.assertEqual(out[name]["optimal_pairs"], [list(p) for p in ties])
                example = out[name]["example"]
                winner = max(ties, key=lambda p: scores[p][1-k])
                self.assertEqual(example["pair"], list(winner))
                self.assertEqual(example["covered"], scores[winner][0])
                share = example["minimum_share"]
                self.assertEqual(3 * share["numerator"], scores[winner][1] * share["denominator"])

    def test_all_unreachable_at_limits(self):
        req = dict(table(), sites=[f"S{i}" for i in range(64)], origins=[[] for _ in range(256)],
                   zones=[f"Zone{i}" for i in range(256)])
        out = api.cpsat_site_equity(req)
        self.assertEqual(out["pairs_checked"], 2016)
        self.assertEqual(out["maximin"]["example"]["worst_zones"], req["zones"])
        self.assertEqual(len(out["total"]["optimal_pairs"]), 2016)
        self.assertEqual(out["total"]["optimal_pairs"], out["maximin"]["optimal_pairs"])
        self.assertEqual(out["total"]["optimum"], 0)

    def test_zone_contract_is_strict_and_does_not_change_other_operations(self):
        req = table()
        for value in (None, {}, True, "bad", [], ["X"] * 9, ["X", "Y"], req["zones"] + ["X"]):
            with self.subTest(zones=value), self.assertRaises(ValueError):
                api.cpsat_site_equity(dict(req, zones=value))
        for label in ("", "A ", "0", "Z" * 25, False, 1, 2.5, {}, [], None):
            with self.subTest(label=label), self.assertRaises(ValueError):
                api.cpsat_site_equity(dict(req, zones=[label] + req["zones"][1:]))
        for bad in (None, [], {}, api.cpsat_example(), dict(req, mode="prove"), dict(req, capacities={}),
                    dict(req, schema_version=True), dict(req, origins=[["D"]] * 9)):
            with self.assertRaises(ValueError):
                api.cpsat_site_equity(bad)
        with self.assertRaises(ValueError):
            api.cpsat_site_closure(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires MCP")
    def test_mcp_uso_cobertura_por_zona(self):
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
                self.assertFalse(data["site_equity"]["requires_solver"])
                args = data["site_equity"]["example"]
                self.assertEqual(args, {"request": table()})
                first = await client.call_tool(TOOL, args)
                self.assertFalse(first.isError)
                result = json.loads(first.content[0].text)
                self.assertEqual(result["total"]["optimal_pairs"], [["A", "B"]])
                self.assertEqual(result["total"]["optimum"], 7)
                self.assertEqual(result["maximin"]["optimal_pairs"], [["A", "C"]])
                self.assertEqual(result["maximin"]["optimum"], {"numerator": 4, "denominator": 7})
                self.assertEqual(result["maximin"]["example"]["covered"], 6)
                self.assertEqual(result["gained_rows"], [7, 8])
                for zones in (["X"] * 9, ["X", "Y"], [True] + table()["zones"][1:]):
                    bad = await client.call_tool(TOOL, {"request": dict(table(), zones=zones)})
                    self.assertTrue(bad.isError)
                retry = await client.call_tool(TOOL, args)
                self.assertFalse(retry.isError)
                self.assertEqual(json.loads(retry.content[0].text), result)

        asyncio.run(exercise())
