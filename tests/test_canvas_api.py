"""Synthetic walking snapshots exercise the Canvas export without a server."""

from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from quantum_mcp import canvas_api as canvas, urban_api as urban


class CanvasTests(TestCase):
    def setUp(self):
        matrix = {"city": "helsinki", "license": "ODbL-1.0", "attribution": urban.CREDIT,
                  "graph": {"snapshot_manifest_sha256": urban.MANIFESTS["helsinki"]},
                  "sites": [{"id": name, "lon": 24 + i / 100, "lat": 60.2, "node": i}
                            for i, name in enumerate(urban.SITES)],
                  "schools": [{"id": str(i), "distances_m": [1200 if i == k else None for k in range(8)],
                               "status": ["routed" if i == k else "unreachable" for k in range(8)]}
                              for i in range(3)]}
        pin = sha256(json.dumps(matrix, sort_keys=True).encode()).hexdigest()
        mock = patch.object(urban.protocol, "load_protocol",
                            return_value=SimpleNamespace(cities=(("helsinki", pin),)))
        mock.start()
        self.addCleanup(mock.stop)
        self.request = dict(schema_version=1, matrix=matrix, sites=["N", "NE"], threshold_m=1200,
                            study_id=str(UUID(int=1)), parent_id=str(UUID(int=2)))

    def test_ordered_delta_and_unchanged_input(self):
        before = deepcopy(self.request)
        data = canvas.canvas_export(self.request)
        self.assertEqual(self.request, before)
        self.assertEqual(data["covered"], ["0", "1"])
        self.assertEqual(data["optimal_pairs"], [["N", "NE"], ["N", "E"], ["NE", "E"]])
        body = data["alternative"]
        self.assertEqual(body["parentId"], self.request["parent_id"])
        self.assertNotIn("worldId", body)
        self.assertEqual(len(body["changes"]), 2)
        for i, change in enumerate(body["changes"]):
            self.assertEqual(change["op"], "add")
            self.assertEqual(change["geometry"]["coordinates"], [24 + i / 100, 60.2])
            self.assertEqual(change["properties"]["license"], "ODbL-1.0")
            self.assertNotIn("authorityStatus", change["properties"])
            self.assertEqual(data["geojson"]["features"][i]["id"], change["entityId"])

    def test_replay_and_scope_of_ids(self):
        body = canvas.canvas_export(self.request)["alternative"]
        self.assertEqual(body, canvas.canvas_export({**self.request, "threshold_m": 1200.0})["alternative"])
        for key, value in (("parent_id", str(UUID(int=3))), ("study_id", str(UUID(int=4))),
                           ("threshold_m", 1199.99), ("sites", ["N", "E"])):
            other = canvas.canvas_export({**self.request, key: value})["alternative"]
            self.assertNotEqual(body["eventId"], other["eventId"])
            self.assertEqual(body["changes"][0]["entityId"] == other["changes"][0]["entityId"],
                             key != "study_id")

    def test_suboptimal_alternative_reports_gap(self):
        data = canvas.canvas_export({**self.request, "sites": ["N", "S"]})
        self.assertEqual((data["coverage"], data["gap"]), (1, 1))
        self.assertEqual(data["alternative"]["parameters"]["coverageGap"], 1)

    def test_reject_untrusted_placement(self):
        for key, value in (("parent_id", self.request["study_id"]), ("study_id", str(UUID(int=0))),
                           ("parent_id", "bad"), ("sites", ["N", "N"]), ("sites", ["S", "N"]),
                           ("threshold_m", True), ("geometry", {}), ("changes", []), ("worldId", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                canvas.canvas_export({**self.request, key: value})

    def test_reject_modified_coordinates(self):
        self.request["matrix"]["sites"][0]["lon"] += 0.001
        with self.assertRaises(ValueError):
            canvas.canvas_export(self.request)
