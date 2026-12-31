"""Cliente MCP stdio real contra la exportación Canvas (canvas_api.serve).

Vía de uso real: la persona usuaria pide canvas_capabilities y canvas_export con una matriz de caminata.
La matriz real fijada (Helsinki/Amsterdam) no está en el repositorio, así que el servidor del subproceso se
lanza con el protocolo sustituido por el hash de una matriz SINTÉTICA de 6 escuelas (solo en el lanzador de la
prueba; el código del producto no cambia). Un control negativo lanza el servidor sin sustitución y comprueba
que rechaza esa matriz. Oráculo propio: cobertura por pares escrita a mano (conjuntos por sitio, frontera
inclusiva a 1000 m), empates en orden de matriz y geometría lon,lat. Simulación local; sin Twin, hardware ni
proveedores. Los datos de ciudad son sintéticos, no evidencia histórica.
"""

import asyncio
import copy
import importlib.util
import json
import sys
import unittest
from hashlib import sha256
from itertools import combinations
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
SITES = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
CREDIT = "© OpenStreetMap contributors; https://www.openstreetmap.org/copyright"
MANIFEST = "6a71ce0b324b31b95c0baadffc19cb1d711aa34a44db60d699987796981fe673"
DIST = [
    [400, None, None, None, None, None, None, 900],
    [None, 1000, 1001, None, None, None, None, None],
    [None, None, 300, 200, None, None, None, None],
    [None, None, None, None, 800, 700, None, None],
    [None, None, None, None, None, 600, 500, None],
    [2000, None, None, None, None, None, None, None],
]
MATRIX = {
    "city": "helsinki", "license": "ODbL-1.0", "attribution": CREDIT,
    "graph": {"snapshot_manifest_sha256": MANIFEST},
    "sites": [{"id": n, "lon": 24.9 + i / 100, "lat": 60.17 + i / 1000, "node": 10 + i}
              for i, n in enumerate(SITES)],
    "schools": [{"id": str(k + 1), "distances_m": [d for d in row],
                 "status": ["unreachable" if d is None else "routed" for d in row]}
                for k, row in enumerate(DIST)],
}
PIN = sha256(json.dumps(MATRIX, sort_keys=True).encode()).hexdigest()
PATCHED = (f"import sys; sys.path.insert(0, {ROOT!r}); from types import SimpleNamespace; "
           "from quantum_mcp import protocol; "
           f"protocol.load_protocol = lambda raw=None: SimpleNamespace(cities=((\"helsinki\", {PIN!r}),)); "
           "from quantum_mcp.canvas_api import serve; serve()")
PLAIN = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.canvas_api import serve; serve()"
STUDY, PARENT = "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"
REQUEST = {"schema_version": 1, "matrix": MATRIX, "threshold_m": 1000, "sites": ["NE", "SW"],
           "study_id": STUDY, "parent_id": PARENT}
HAVE = importlib.util.find_spec("mcp") is not None


async def session_call(calls, launch=PATCHED):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", launch], cwd=ROOT)
    out = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            for name, args in calls:
                res = await session.call_tool(name, args)
                text = "".join(c.text for c in res.content if getattr(c, "text", None))
                out.append((res.isError, text))
    return tools, out


def call(name, args, launch=PATCHED):
    return asyncio.run(session_call([(name, args)], launch))[1][0]


def export(**changes):
    return call("canvas_export", {"request": {**copy.deepcopy(REQUEST), **changes}})


def no_leaks(case, text):
    for token in ("\\", "Users", "Traceback"):
        case.assertNotIn(token, text)


def covered_by(sites, limit):
    ids = []
    for row in DIST_ROWS:
        if any(row[1][SITES.index(s)] is not None and row[1][SITES.index(s)] <= limit for s in sites):
            ids.append(row[0])
    return ids


DIST_ROWS = [(str(k + 1), row) for k, row in enumerate(DIST)]


@unittest.skipUnless(HAVE, "falta mcp")
class McpStdioCanvasTests(unittest.TestCase):
    def test_capabilities_by_client(self):
        tools, out = asyncio.run(session_call([("canvas_capabilities", {})]))
        self.assertEqual(tools, {"canvas_capabilities", "canvas_export"})
        caps = json.loads(out[0][1])
        self.assertFalse(out[0][0])
        self.assertEqual(caps["operations"], ["canvas_capabilities", "canvas_export"])
        self.assertEqual(caps["sites"], SITES)
        self.assertFalse(caps["writes"])
        self.assertFalse(caps["physical_device"])
        self.assertEqual(caps["execution"], "local-only")
        self.assertEqual(caps["limits"]["threshold_m"], [0, 2000])
        self.assertEqual(caps["limits"]["changes"], 2)

    def test_export_matches_hand_oracle(self):
        # Oráculo propio: sitio -> escuelas a <= 1000 m. Óptimo 3 solo con SW (cubre 4 y 5) más otro.
        self.assertEqual(covered_by(["NE", "SW"], 1000), ["2", "4", "5"])
        pairs = {tuple(p): covered_by(p, 1000) for p in combinations(SITES, 2)}
        best = max(len(v) for v in pairs.values())
        winners = [list(p) for p, v in pairs.items() if len(v) == best]
        self.assertEqual((best, winners), (3, [["N", "SW"], ["NE", "SW"], ["E", "SW"],
                                               ["SE", "SW"], ["SW", "NW"]]))
        failed, text = export()
        self.assertFalse(failed, text)
        data = json.loads(text)
        self.assertEqual((data["coverage"], data["gap"], data["covered"]), (3, 0, ["2", "4", "5"]))
        self.assertEqual((data["optimum"], data["optimal_pairs"], data["origins"]), (best, winners, 6))
        self.assertEqual((data["writes"], data["physical_device"]), (False, False))
        self.assertEqual(data["execution_kind"], "local-canvas-export")
        self.assertEqual((data["matrix_sha256"], data["study_id"], data["parent_id"]), (PIN, STUDY, PARENT))
        body = data["alternative"]
        self.assertEqual(body["parentId"], PARENT)
        self.assertEqual([c["op"] for c in body["changes"]], ["add", "add"])
        for change, name in zip(body["changes"], ["NE", "SW"]):
            i = SITES.index(name)
            self.assertEqual(change["geometry"], {"type": "Point", "coordinates": [24.9 + i / 100, 60.17 + i / 1000]})
            self.assertEqual(change["properties"]["siteId"], name)
            self.assertIs(change["properties"]["hypothetical"], True)
            self.assertEqual(change["properties"]["studyId"], STUDY)
        self.assertEqual([f["id"] for f in data["geojson"]["features"]], [c["entityId"] for c in body["changes"]])
        self.assertEqual(body["parameters"]["coveredObjects"], 3)
        self.assertEqual(body["parameters"]["sitePair"], "NE+SW")
        self.assertEqual(body["parameters"]["thresholdM"], 1000)
        self.assertEqual(body["provenance"]["externalId"], PIN)

    def test_suboptimal_gap_boundary_and_replay(self):
        data = json.loads(export(sites=["E", "SE"])[1])
        self.assertEqual((data["covered"], data["coverage"], data["gap"]), (["3"], 1, 2))
        # Frontera inclusiva: la escuela 2 está a 1000 m de NE y no se cubre a 999.99.
        self.assertEqual(json.loads(export(threshold_m=999.99)[1])["covered"], ["4", "5"])
        self.assertEqual(covered_by(["NE", "SW"], 999.99), ["4", "5"])
        a, b = export()[1], export(threshold_m=1000.0)[1]
        self.assertEqual(json.loads(a)["alternative"], json.loads(b)["alternative"])
        other = json.loads(export(sites=["N", "SW"])[1])["alternative"]
        self.assertNotEqual(json.loads(a)["alternative"]["eventId"], other["eventId"])

    def test_invalid_requests_rejected_without_paths(self):
        tampered = copy.deepcopy(MATRIX)
        tampered["schools"][0]["distances_m"][0] = 401
        cases = [
            {"sites": ["SW", "NE"]}, {"sites": ["N", "N"]}, {"sites": ["N"]}, {"sites": ["N", "Z"]},
            {"parent_id": STUDY}, {"study_id": "0000000A-0000-0000-0000-000000000001"},
            {"study_id": "00000000-0000-0000-0000-000000000000"}, {"threshold_m": 2001},
            {"threshold_m": True}, {"matrix": tampered}, {"schema_version": 2},
        ]
        for changes in cases:
            with self.subTest(changes=list(changes)):
                failed, text = export(**changes)
                self.assertTrue(failed, text)
                no_leaks(self, text)
        failed, text = call("canvas_export", {"request": {k: v for k, v in REQUEST.items() if k != "parent_id"}})
        self.assertTrue(failed, text)
        no_leaks(self, text)

    def test_unpinned_server_rejects_synthetic_matrix(self):
        failed, text = call("canvas_export", {"request": REQUEST}, PLAIN)
        self.assertTrue(failed, text)
        self.assertIn("pinned", text)
        no_leaks(self, text)


if __name__ == "__main__":
    unittest.main()
