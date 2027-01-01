"""Maximin assignment with two sites, finite places and distinct origin rows."""
import asyncio
from copy import deepcopy
from fractions import Fraction
import importlib.util
from itertools import combinations, product
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import cpsat_api as api


TOOL = "cpsat_zone_assignment"
ROOT = str(Path(__file__).resolve().parents[1])


def table():
    return {"schema_version": 1, "sites": ["A", "B", "C"],
            "origins": [["A", "C"] for _ in range(3)] + [["A"], ["B", "C"], ["B"]],
            "zones": ["West"] * 4 + ["East"] * 2, "capacities": {"A": 1, "B": 2, "C": 3}}


def ratio(share):
    return Fraction(share["numerator"], share["denominator"])


def brute(req, pair):
    """Enumerate every assignment, including leaving each origin unassigned."""
    opts = [[None] + [s for s in pair if s in row] for row in req["origins"]]
    zones = req["zones"]
    groups = [[i for i, z in enumerate(zones) if z == key] for key in set(zones)]
    best = (0, 0)
    for plan in product(*opts):
        if any(plan.count(s) > req["capacities"][s] for s in pair):
            continue
        floor = min(Fraction(sum(plan[i] is not None for i in rows), len(rows)) for rows in groups)
        best = max(best, (floor, len(plan) - plan.count(None)))
    return best


class AssignmentTests(unittest.TestCase):
    def witness(self, req, example):
        used = []
        self.assertEqual(set(example["pair"]), set(example["assigned_rows"]))
        for site, rows in example["assigned_rows"].items():
            self.assertLessEqual(len(rows), req["capacities"][site])
            for k in rows:
                self.assertIn(site, req["origins"][k])
            used.extend(rows)
        self.assertEqual(len(used), example["served"])
        self.assertEqual(sorted(used + example["no_access_rows"] + example["no_capacity_rows"]),
                         list(range(len(req["zones"]))))
        outside = [i for i, opts in enumerate(req["origins"]) if set(opts).isdisjoint(example["pair"])]
        self.assertEqual(outside, example["no_access_rows"])
        self.assertEqual(example["reachable"], len(req["zones"]) - len(outside))
        floors = {}
        for row in example["zones"]:
            ids = {i for i, z in enumerate(req["zones"]) if z == row["zone"]}
            self.assertEqual(row["origins"], len(ids))
            self.assertEqual(row["served"], len(ids.intersection(used)))
            self.assertEqual(row["reachable"], len(ids.difference(outside)))
            floors[row["zone"]] = Fraction(row["served"], len(ids))
        self.assertEqual(list(floors), list(dict.fromkeys(req["zones"])))
        self.assertEqual(min(floors.values()), ratio(example["minimum_share"]))
        self.assertEqual([z for z, f in floors.items() if f == min(floors.values())], example["worst_zones"])

    def test_finite_places_reverse_choice(self):
        req = table()
        original = deepcopy(req)
        with patch.object(api, "_installed", return_value={"ortools": None}):
            out = api.cpsat_zone_assignment(req)
        self.assertEqual(req, original)
        self.assertFalse(out["physical_device"] or out["sampling"])
        self.assertEqual(out["execution_kind"], "local-exact-enumeration")
        self.assertEqual(out["pairs_checked"], 3)
        old, new = (out[k]["example"] for k in ("unlimited", "limited"))
        self.witness(req, old)
        self.witness(req, new)
        self.assertEqual(old["pair"], ["A", "B"])
        self.assertEqual(ratio(old["minimum_reachable_share"]), 1)
        self.assertEqual(ratio(old["minimum_share"]), Fraction(1, 4))
        self.assertEqual(old["served"], 3)
        self.assertEqual(new["assigned_rows"], {"B": [4, 5], "C": [0, 1, 2]})
        self.assertEqual(new["no_access_rows"], [3])
        self.assertEqual(new["worst_zones"], ["West"])
        self.assertEqual(ratio(new["minimum_share"]), Fraction(3, 4))
        req["capacities"]["A"] = 4
        more = api.cpsat_zone_assignment(req)
        self.assertEqual(more["limited"]["example"]["served"], 6)
        self.assertNotEqual(out["input_sha256"], more["input_sha256"])
        req["zones"][0] = "East"
        self.assertNotEqual(more["input_sha256"], api.cpsat_zone_assignment(req)["input_sha256"])

    def test_total_alone_can_leave_one_zone_without_places(self):
        req = dict(table(), sites=["A", "B"], capacities={"A": 3, "B": 0},
                   origins=[["A"] for _ in range(6)])
        out = api.cpsat_zone_assignment(req)
        ex = out["limited"]["example"]
        self.witness(req, ex)
        self.assertEqual(ex["worst_zones"], ["West", "East"])
        self.assertEqual([x["served"] for x in ex["zones"]], [2, 1])
        self.assertEqual(ratio(ex["minimum_share"]), Fraction(1, 2))
        self.assertEqual(len(ex["no_capacity_rows"]), 3)

    def test_tradeoff_and_tied_pairs_in_input_order(self):
        req = dict(table(), sites=["B", "A", "C"], origins=[["A"], ["A"], ["B"], ["B"], ["C"], []],
                   capacities={"A": 2, "B": 2, "C": 1})
        out = api.cpsat_zone_assignment(req)
        self.assertEqual(out["limited"]["optimal_pairs"], [["B", "C"], ["A", "C"]])
        self.assertEqual(out["limited"]["example"]["pair"], ["B", "C"])
        self.assertEqual(out["limited"]["example"]["served"], 3)
        self.assertEqual(ratio(out["limited"]["optimum"]), Fraction(1, 2))
        self.assertEqual(brute(req, ("B", "A")), (0, 4))

    def test_unreachable_zone_breaks_ties_by_service(self):
        req = dict(table(), origins=[["A"], ["B"], ["C"], ["C"], [], []])
        result = api.cpsat_zone_assignment(req)["limited"]
        self.assertEqual(len(result["optimal_pairs"]), 3)
        self.assertEqual(result["example"]["pair"], ["A", "C"])
        self.assertEqual(result["example"]["worst_zones"], ["East"])
        self.assertEqual(ratio(result["optimum"]), 0)

    def test_reassign_shared_row_to_preserve_quota_and_fill_places(self):
        req = dict(table(), sites=["A", "B"], origins=[["A", "B"], [], ["B"], ["B"]],
                   zones=["U", "U", "V", "V"], capacities={"A": 1, "B": 2})
        ex = api.cpsat_zone_assignment(req)["limited"]["example"]
        self.witness(req, ex)
        self.assertEqual(ex["assigned_rows"], {"A": [0], "B": [2, 3]})
        self.assertEqual(ratio(ex["minimum_share"]), Fraction(1, 2))

    def test_exhaustive_small_tables(self):
        sites = ["C", "A", "B"]
        pairs = list(combinations(sites, 2))
        options = [list(row) for n in range(4) for row in combinations(sites, n)]
        for rows in product(options, repeat=3):
            for caps in ({"A": 0, "B": 1, "C": 2}, {"A": 1, "B": 1, "C": 1}):
                req = dict(table(), sites=sites, origins=list(rows), zones=["U", "V", "V"], capacities=caps)
                out = api.cpsat_zone_assignment(req)
                expected = {p: brute(req, p) for p in pairs}
                best = max(expected, key=expected.get)
                floor = expected[best][0]
                self.assertEqual(out["limited"]["optimal_pairs"],
                                 [list(p) for p, v in expected.items() if v[0] == floor])
                self.assertEqual(out["limited"]["example"]["pair"], list(best))
                self.assertEqual(ratio(out["limited"]["optimum"]), floor)
                old = api.cpsat_site_equity({k: v for k, v in req.items() if k != "capacities"})["maximin"]
                self.assertEqual(out["unlimited"]["optimal_pairs"], old["optimal_pairs"])
                self.assertEqual(out["unlimited"]["example"]["pair"], old["example"]["pair"])
                for key in ("unlimited", "limited"):
                    ex = out[key]["example"]
                    self.witness(req, ex)
                    self.assertEqual((ratio(ex["minimum_share"]), ex["served"]), expected[tuple(ex["pair"])])

    def test_limits_all_shared_and_all_quotas_binding(self):
        sites = [f"S{i}" for i in range(64)]
        req = dict(table(), sites=sites, origins=[sites] * 256, zones=[f"Z{i}" for i in range(256)],
                   capacities=dict.fromkeys(sites, 128))
        result = api.cpsat_zone_assignment(req)["limited"]
        self.assertEqual(len(result["optimal_pairs"]), 2016)
        self.assertEqual(result["example"]["served"], 256)
        self.assertEqual(ratio(result["optimum"]), 1)
        self.witness(req, result["example"])

    def test_invalid_inputs_and_legacy_contracts(self):
        req = table()
        for key in ("zones", "capacities"):
            with self.assertRaises(ValueError):
                api.cpsat_zone_assignment({k: v for k, v in req.items() if k != key})
        for value in (-1, 257, False, True, 1.0, "1", None):
            with self.assertRaises(ValueError):
                api.cpsat_zone_assignment(dict(req, capacities=dict(req["capacities"], C=value)))
        for bad in (None, {}, dict(req, zones=["Z"] * 6), dict(req, zones=["Y", "X"]),
                    dict(req, zones=["Y"] * 5 + [False]), dict(req, origins=[["A", "A"]] * 6),
                    dict(req, mode="prove"), dict(req, schema_version=True), dict(req, capacities={"A": 1})):
            with self.assertRaises(ValueError):
                api.cpsat_zone_assignment(bad)
        for legacy in (api.cpsat_site_capacity, api.cpsat_site_equity):
            with self.assertRaises(ValueError):
                legacy(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires MCP")
    def test_mcp_uso_cupos_por_zona(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "cpsat-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                catalog = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(catalog[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("cpsat_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(catalog), set(data["operations"]))
                self.assertFalse(data["zone_assignment"]["requires_solver"])
                args = data["zone_assignment"]["example"]
                self.assertEqual(args, {"request": table()})
                result = await client.call_tool(TOOL, args)
                self.assertFalse(result.isError)
                out = json.loads(result.content[0].text)
                self.assertEqual(out["unlimited"]["optimal_pairs"], [["A", "B"]])
                self.assertEqual(out["limited"]["optimal_pairs"], [["B", "C"]])
                self.assertEqual(out["limited"]["optimum"], {"numerator": 3, "denominator": 4})
                self.witness(table(), out["limited"]["example"])
                for bad in (dict(table(), capacities={"A": 1, "B": False, "C": 3}),
                            dict(table(), zones=["X"] * 6), dict(table(), capacities={"A": 1})):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                retry = await client.call_tool(TOOL, args)
                self.assertFalse(retry.isError)
                self.assertEqual(json.loads(retry.content[0].text), out)

        asyncio.run(exercise())
