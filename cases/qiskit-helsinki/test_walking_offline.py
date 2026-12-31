"""Local archive guards. No provider or credentials are needed."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import collect
import pair_model
import quantum_walking as walking
import report


class WalkingOfflineTests(unittest.TestCase):
    def test_missing_changed_and_valid_receipts_never_poll(self):
        with TemporaryDirectory() as tmp, patch.object(walking, "connect") as connect:
            source = Path(tmp)
            (source / "job.json").write_text('{"job_id":"fixture"}')
            raw = b'{"status":"DONE","tasks":[]}'
            with patch.object(walking, "OUT", source), patch.object(pair_model, "HARDWARE_SHA256", pair_model.digest(raw)):
                for contents in (None, raw + b" "):
                    if contents:
                        (source / "hardware.json").write_bytes(contents)
                    with self.assertRaises(ValueError):
                        walking.walking_hardware_result()
                    with self.assertRaises(ValueError):
                        walking.live_result()
                    with self.assertRaises(ValueError):
                        report.build(source / "test.html", source=source)
                (source / "hardware.json").write_bytes(raw)
                self.assertEqual(walking.walking_hardware_result(), json.loads(raw))
                self.assertFalse((source / "test.html").exists())
                connect.assert_not_called()

    def test_output_is_separate_and_exclusive(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "walking-v1"
            source.mkdir()
            with patch.object(collect, "OUT", source):
                first, second = collect.new_run(), collect.new_run()
                self.assertNotEqual(first, second)
                alias = first / ".." / "walking-v1"
                with self.assertRaises(ValueError):
                    walking.save(alias / "test.json", {})
                with self.assertRaises(ValueError):
                    asyncio.run(collect.collect(alias))
                with patch.object(report, "recorded_result", return_value={}):
                    with self.assertRaises(ValueError):
                        report.build(alias / "mapa.html")
                walking.save(first / "simulation.json", {"test": 1})
                with self.assertRaises(FileExistsError):
                    walking.save(first / "simulation.json", {})
                self.assertEqual(json.loads((first / "simulation.json").read_bytes()), {"test": 1})
                self.assertFalse(list(source.iterdir()))

    def test_local_output_does_not_reset_the_historical_lock(self):
        with TemporaryDirectory() as tmp, patch.object(walking, "connect") as connect:
            source = Path(tmp)
            (source / "submit.lock").touch()
            with patch.object(walking, "OUT", source), self.assertRaisesRegex(RuntimeError, "already attempted"):
                walking.submit()
            connect.assert_not_called()
