"""Geometric blockade queries on synthetic layouts, independent of pulse dynamics."""

import asyncio
from itertools import combinations, product
import importlib.util
import json
from math import dist, inf, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import pulser_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "pulser_blockade_sets"


def request(**updates):
    return {"schema_version": 1, "coordinates_um": [[0, 0], [8, 0], [8, 8], [0, 8]],
            "blockade_radius_um": 8, **updates}


def solve(**updates):
    return api.pulser_blockade_sets(request(**updates))


class BlockadeGeometryTests(unittest.TestCase):
    def test_decimal_boundary_and_extremes_without_sdk(self):
        with patch.object(api, "_installed", side_effect=AssertionError), \
                patch.object(api.runtime, "_invoke", side_effect=AssertionError):
            self.assertEqual(solve(coordinates_um=[[.1, .2], [.4, .6]],
                                   blockade_radius_um=.5)["conflicts"], [[0, 1]])
            self.assertEqual(solve(blockade_radius_um=7.999999999999999)["maximum_sets"],
                             [[0, 1, 2, 3]])
            self.assertEqual(solve(blockade_radius_um=12)["maximum_sets"], [[0], [1], [2], [3]])
            self.assertEqual(solve(coordinates_um=[[-50, 0], [50, 0]],
                                   blockade_radius_um=100)["maximum_sets"], [[0], [1]])

    def test_first_maximal_group_need_not_be_largest(self):
        result = solve(coordinates_um=[[0, 0], [6, 0], [-6, 0], [0, 6], [0, -6]])
        self.assertEqual(result["maximum_sets"], [[1, 2, 3, 4]])
        self.assertEqual(result["maximum_size"], 4)

    def test_all_ties_at_size_limit(self):
        points = [[x*5, y] for x in range(8) for y in (0, 1)]
        result = solve(coordinates_um=points, blockade_radius_um=2)
        expected = [list(group) for group in product(*[(i, i+1) for i in range(0, 16, 2)])]
        self.assertEqual(result["maximum_sets"], expected)
        self.assertEqual(result["maximum_size"], 8)

    def test_compare_all_subsets_on_a_small_lattice(self):
        lattice = [[x, y] for x in range(3) for y in range(2)]
        for size in range(2, 7):
            for points in combinations(lattice, size):
                for radius in (1, 2, 3):
                    groups = []
                    for mask in product((False, True), repeat=size):
                        group = [i for i, active in enumerate(mask) if active]
                        if all(dist(points[i], points[j]) > radius for i, j in combinations(group, 2)):
                            groups.append(group)
                    optimum = max(map(len, groups))
                    result = solve(coordinates_um=list(points), blockade_radius_um=radius)
                    self.assertEqual(result["maximum_sets"],
                                     sorted(g for g in groups if len(g) == optimum))

    def test_invalid_requests(self):
        bad = [None, [], {}, api.pulser_example(), request(duration_ns=800),
               request(schema_version=True), request(schema_version=1.0)]
        bad.extend(request(blockade_radius_um=r) for r in (True, "8", -1, 0, 101, nan, inf, 10**500))
        bad.extend(request(coordinates_um=pts) for pts in (
            None, [], [[0, 0]], [[i, 0] for i in range(17)], [[1, 1], [1.0, 1]],
            [[0, 0], [40, 40]], [[0, 0], (0, 1)], [[0, 0], [0, 1, 2]]))
        bad.extend(request(coordinates_um=[[0, 0], [x, 1]]) for x in (True, nan, inf, 10**500, "2"))
        for req in bad:
            with self.subTest(req=req), self.assertRaises(ValueError):
                api.pulser_blockade_sets(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_bloqueo_geometrico(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def run():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "pulser-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("pulser_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(data["operations"]), set(tools))
                self.assertFalse(data["blockade_sets"]["requires_sdk"])

                async def query(req):
                    result = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(result.isError, result.content[0].text)
                    return json.loads(result.content[0].text)

                first = await query(data["blockade_sets"]["example"])
                self.assertEqual(first["execution_kind"], "local-blockade-geometry")
                self.assertFalse(first["sampling"] or first["physical_device"])
                self.assertEqual(first["index_base"], 0)
                self.assertEqual(first["conflicts"], [[0, 1], [0, 3], [1, 2], [2, 3]])
                self.assertEqual(first["maximum_size"], 2)
                self.assertEqual(first["maximum_sets"], [[0, 2], [1, 3]])
                for bad in (request(coordinates_um=[[1, 1], [1, 1]]),
                            request(blockade_radius_um=False), api.pulser_example()):
                    result = await client.call_tool(TOOL, {"request": bad})
                    self.assertTrue(result.isError)
                self.assertEqual(await query(request()), first)

        asyncio.run(run())
