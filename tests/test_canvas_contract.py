"""canvas_api: capacidades, UUID estrictos, parametros y procedencia con oraculos a mano.

Instantaneas sinteticas; simulacion local, sin proveedores ni Twin.
"""

from hashlib import sha256
import json
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import UUID

from quantum_mcp import __version__, canvas_api as canvas, urban_api as urban


class CanvasContractTests(TestCase):
    def setUp(self):
        matrix = {"city": "helsinki", "license": "ODbL-1.0", "attribution": urban.CREDIT,
                  "graph": {"snapshot_manifest_sha256": urban.MANIFESTS["helsinki"]},
                  "sites": [{"id": name, "lon": 24 + i / 100, "lat": 60.2, "node": i}
                            for i, name in enumerate(urban.SITES)],
                  "schools": [{"id": str(i), "distances_m": [1200 if i == k else None for k in range(8)],
                               "status": ["routed" if i == k else "unreachable" for k in range(8)]}
                              for i in range(3)]}
        self.pin = sha256(json.dumps(matrix, sort_keys=True).encode()).hexdigest()
        mock = patch.object(urban.protocol, "load_protocol",
                            return_value=SimpleNamespace(cities=(("helsinki", self.pin),)))
        mock.start()
        self.addCleanup(mock.stop)
        self.request = dict(schema_version=1, matrix=matrix, sites=["N", "NE"], threshold_m=1200,
                            study_id=str(UUID(int=1)), parent_id=str(UUID(int=2)))

    def test_capabilities_declare_a_read_only_local_contract(self):
        info = canvas.canvas_capabilities()
        self.assertEqual(info["operations"], ["canvas_capabilities", "canvas_export"])
        self.assertEqual(info["version"], __version__)
        self.assertEqual(info["limits"]["changes"], 2)
        self.assertEqual(info["limits"]["threshold_m"], [0, 2000])
        self.assertEqual(info["required"], ["schema_version", "matrix", "threshold_m", "sites",
                                            "study_id", "parent_id"])
        self.assertEqual((info["execution"], info["writes"], info["physical_device"]),
                         ("local-only", False, False))
        self.assertEqual(info["sites"], urban.urban_capabilities()["sites"])

    def test_uuid_must_be_canonical_lowercase_and_nonzero(self):
        good = str(UUID(int=0xabcdef))
        self.assertEqual(canvas._uuid(good), good)
        self.assertNotEqual(good.upper(), good)
        for bad in (good.upper(), good.replace("-", ""), good[:-1], "{" + good[:-1] + "}",
                    str(UUID(int=0)), None, 5, b"x" * 36):
            with self.subTest(bad=bad), self.assertRaises((ValueError, TypeError)):
                canvas._uuid(bad)

    def test_uppercase_ids_are_rejected_by_export(self):
        upper = str(UUID(int=0xABCDEF)).upper()
        for key in ("study_id", "parent_id"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                canvas.canvas_export({**self.request, key: upper})

    def test_parameters_provenance_and_title_by_hand(self):
        data = canvas.canvas_export(self.request)
        body = data["alternative"]
        self.assertEqual(body["title"], "Helsinki · N + NE · 1200 m")
        self.assertEqual(body["parameters"]["sitePair"], "N+NE")
        self.assertEqual(body["parameters"]["thresholdM"], 1200)
        self.assertEqual(body["parameters"]["coveredObjects"], 2)
        self.assertEqual(body["parameters"]["totalObjects"], 3)
        self.assertEqual(body["parameters"]["bestCoverage"], 2)
        self.assertEqual(body["parameters"]["coverageGap"], 0)
        self.assertEqual(body["parameters"]["matrixSha256"], self.pin)
        self.assertEqual(body["provenance"]["externalId"], self.pin)
        self.assertEqual(body["provenance"]["provider"], "Polisplexity Quantum MCP")
        self.assertTrue(body["provenance"]["note"].startswith("Hypothetical walking sites."))
        self.assertEqual((data["execution_kind"], data["writes"], data["physical_device"]),
                         ("local-canvas-export", False, False))

    def test_integer_threshold_is_normalised_and_fraction_is_kept(self):
        whole = canvas.canvas_export({**self.request, "threshold_m": 1200.0})
        self.assertIs(type(whole["threshold_m"]), int)
        self.assertEqual(whole["alternative"]["title"].rsplit(" · ", 1)[1], "1200 m")
        fraction = canvas.canvas_export({**self.request, "threshold_m": 1200.5})
        self.assertEqual(fraction["threshold_m"], 1200.5)
        self.assertEqual(fraction["alternative"]["title"].rsplit(" · ", 1)[1], "1200.5 m")

    def test_changes_and_features_are_independent_copies_marked_hypothetical(self):
        data = canvas.canvas_export(self.request)
        changes = data["alternative"]["changes"]
        features = data["geojson"]["features"]
        self.assertEqual([c["properties"]["siteId"] for c in changes], ["N", "NE"])
        for change, feature in zip(changes, features):
            self.assertTrue(change["properties"]["hypothetical"])
            self.assertTrue(change["entityId"].startswith("proposed:"))
            self.assertIsNot(change["geometry"], feature["geometry"])
            self.assertIsNot(change["properties"], feature["properties"])
        features[0]["geometry"]["coordinates"][0] = 0
        self.assertEqual(changes[0]["geometry"]["coordinates"][0], 24)

    def test_serve_registers_only_the_two_read_only_tools(self):
        server = MagicMock()
        registered = []
        server.tool.side_effect = lambda annotations: registered.append(annotations) or (lambda fn: fn)
        fastmcp = MagicMock()
        fastmcp.FastMCP.return_value = server
        types = MagicMock()
        types.ToolAnnotations.side_effect = lambda **kw: kw
        with patch.dict(sys.modules, {"mcp": MagicMock(), "mcp.server": MagicMock(),
                                      "mcp.server.fastmcp": fastmcp, "mcp.types": types}):
            canvas.serve()
        self.assertEqual(len(registered), 2)
        for hints in registered:
            self.assertEqual(hints, {"readOnlyHint": True, "destructiveHint": False,
                                     "openWorldHint": False})
        server.run.assert_called_once_with(transport="stdio")
