"""Pruebas locales de tools/validate_inventory.py (validacion y render del inventario).

Oraculos a mano sobre catalogos sinteticos; sin red, sin proveedores.
"""
from copy import deepcopy
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import validate_inventory as vi


def entry(key="bell-pilot", **over):
    base = dict(id=key, name="Bell", family="Fam", decision="pilot", upstream="u",
                reuse="r", build="b", test="t", status="candidate",
                sources=["https://example.org/a"])
    base.update(over)
    return base


def catalog(*entries):
    entries = list(entries) or [entry()]
    return dict(schema_version=1, project="Demo", edition="E1",
                first_entry=entries[0].get("id", "primero"), entries=entries)


class TestValidate(unittest.TestCase):
    def test_valid_catalog_passes(self):
        self.assertIsNone(vi.validate(catalog(entry(), entry("second-one", decision="research"))))

    def test_schema_and_first_entry(self):
        bad = catalog()
        bad["schema_version"] = 2
        with self.assertRaisesRegex(ValueError, "schema"):
            vi.validate(bad)
        bad = catalog()
        bad["first_entry"] = "other"
        with self.assertRaisesRegex(ValueError, "first pilot"):
            vi.validate(bad)
        bad = catalog()
        bad["entries"] = []
        with self.assertRaisesRegex(ValueError, "first pilot"):
            vi.validate(bad)

    def test_missing_or_blank_or_nonstring_field(self):
        for field in vi.FIELDS:
            for value in ("", "   ", None, 5):
                with self.subTest(field=field, value=value):
                    e = entry()
                    e[field] = value
                    with self.assertRaisesRegex(ValueError, "Missing " + field):
                        vi.validate(catalog(e))
            e = entry()
            del e[field]
            # Regresion: una primera entrada sin "id" daba KeyError; ahora ValueError
            # (la primera entrada ya no coincide con first_entry).
            esperado = "first pilot" if field == "id" else "Missing " + field
            with self.subTest(field=field, value="ausente"):
                with self.assertRaisesRegex(ValueError, esperado):
                    vi.validate(catalog(e))

    def test_entry_id_pattern_and_duplicates(self):
        for key in ("Upper", "-lead", "trail-", "dou--ble", "sp ace", "under_score"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
                    vi.validate(catalog(entry(key)))
        for key in ("a", "a1", "a-b-9"):
            with self.subTest(ok=key):
                vi.validate(catalog(entry(key)))
        with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
            vi.validate(catalog(entry("same"), entry("same")))

    def test_decision_and_status_sets(self):
        for d in vi.DECISIONS:
            vi.validate(catalog(entry(decision=d)))
        for s in vi.STATUSES:
            vi.validate(catalog(entry(status=s)))
        self.assertEqual(vi.DECISIONS, {"pilot", "evaluate", "alternate", "dependency",
                                        "reference", "research"})
        self.assertEqual(vi.STATUSES, {"candidate", "native-verified", "mcp-verified",
                                       "agent-reviewed"})
        for over in (dict(decision="Pilot"), dict(status="verified"), dict(status="mcp")):
            with self.subTest(over=over):
                with self.assertRaisesRegex(ValueError, "Invalid decision or status"):
                    vi.validate(catalog(entry(**over)))

    def test_sources_rules(self):
        for src in ("http://example.org/a", "ftp://example.org", "https://", "example.org/a",
                    "https://user@example.org/a", "https://user:pw@example.org/a", ""):
            with self.subTest(src=src):
                with self.assertRaisesRegex(ValueError, "Invalid public source"):
                    vi.validate(catalog(entry(sources=[src])))
        for bad in ([], None, "https://example.org", ()):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "No upstream sources"):
                    vi.validate(catalog(entry(sources=bad)))
        # una sola fuente mala entre buenas se rechaza
        with self.assertRaisesRegex(ValueError, "Invalid public source"):
            vi.validate(catalog(entry(sources=["https://example.org/a", "http://x.org"])))


class TestRender(unittest.TestCase):
    def test_exact_output_for_one_entry(self):
        out = vi.render(catalog(entry(sources=["https://e.org/1", "https://e.org/2"])))
        lines = out.split("\n")
        self.assertEqual(lines[0], "# Demo integration inventory")
        self.assertEqual(lines[2], "Edition E1 · 1 entries.")
        self.assertIn("- [Bell](#bell-pilot) — Fam", lines)
        self.assertIn('<a id="bell-pilot"></a>', lines)
        self.assertIn("## Bell", lines)
        self.assertIn("**Family** — Fam. **Decision** — pilot. **Status** — candidate.", lines)
        self.assertIn("- **Sources** — [Upstream source 1](https://e.org/1), "
                      "[Upstream source 2](https://e.org/2)", lines)
        for label, value in (("Upstream interface", "u"), ("Reuse", "r"), ("Build", "b"),
                             ("Acceptance test", "t")):
            self.assertIn(f"- **{label}** — {value}", lines)
        self.assertTrue(out.endswith("\n") and not out.endswith("\n\n"))
        self.assertNotIn("\r", out)

    def test_order_and_count_follow_entries(self):
        out = vi.render(catalog(entry("zeta"), entry("alpha"), entry("mid")))
        self.assertIn("3 entries.", out)
        self.assertLess(out.index('<a id="zeta">'), out.index('<a id="alpha">'))
        self.assertLess(out.index('<a id="alpha">'), out.index('<a id="mid">'))
        self.assertEqual(out.count("<a id="), 3)

    def test_render_does_not_mutate_input(self):
        cat = catalog(entry(), entry("two"))
        before = deepcopy(cat)
        vi.render(cat)
        self.assertEqual(cat, before)


class TestMain(unittest.TestCase):
    def run_main(self, cat, document, argv, create=True):
        with tempfile.TemporaryDirectory() as tmp:
            reg = Path(tmp) / "tools.json"
            doc = Path(tmp) / "INVENTORY.md"
            reg.write_text(json.dumps(cat), encoding="utf-8")
            if create:
                doc.write_bytes(document if isinstance(document, bytes) else document.encode())
            out, err = io.StringIO(), io.StringIO()
            code = 0
            with mock.patch.object(vi, "REGISTRY", reg), mock.patch.object(vi, "DOCUMENT", doc), \
                    mock.patch.object(sys, "argv", ["validate_inventory.py"] + argv), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    vi.main()
                except SystemExit as exc:
                    code = exc.code
            return code, out.getvalue(), err.getvalue(), (doc.read_bytes() if doc.exists() else None)

    def test_check_passes_when_in_sync(self):
        cat = catalog(entry(), entry("two"))
        code, out, _, _ = self.run_main(cat, vi.render(cat), [])
        self.assertEqual(code, 0)
        self.assertEqual(out, "Demo: 2 inventory entries verified\n")

    def test_stale_document_exits_2_and_is_not_rewritten(self):
        cat = catalog()
        code, out, err, data = self.run_main(cat, "viejo\n", [])
        self.assertEqual(code, 2)
        self.assertIn("The document is stale", err)
        self.assertEqual(out, "")
        self.assertEqual(data, "viejo\n".encode())

    def test_missing_document_is_stale(self):
        code, _, err, data = self.run_main(catalog(), "", [], create=False)
        self.assertEqual(code, 2)
        self.assertIn("stale", err)
        self.assertIsNone(data)

    def test_write_regenerates_with_lf_only(self):
        cat = catalog()
        code, out, _, data = self.run_main(cat, "viejo\r\n", ["--write"])
        self.assertEqual(code, 0)
        self.assertEqual(data, vi.render(cat).encode("utf-8"))
        self.assertNotIn(b"\r", data)
        self.assertIn("1 inventory entries verified", out)

    def test_invalid_catalog_fails_before_touching_document(self):
        cat = catalog()
        cat["entries"][0]["status"] = "bogus"
        with self.assertRaises(ValueError):
            self.run_main(cat, "viejo\n", ["--write"])

    def test_real_registry_is_valid_and_document_in_sync(self):
        cat = json.loads(vi.REGISTRY.read_text(encoding="utf-8"))
        vi.validate(cat)
        self.assertEqual(vi.DOCUMENT.read_text(encoding="utf-8"), vi.render(cat))


if __name__ == "__main__":
    unittest.main()
