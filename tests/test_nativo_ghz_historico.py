# test_nativo_ghz_historico.py
# Cubre tools/nativo_ghz.historical() con un archivo ZIP SINTETICO (no el de Zenodo): verifica
# recuperacion de cuentas, orden, conteos por grupo y rechazos. Evidencia: simulacion/sintetico local.
import csv, hashlib, io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_ghz as ng

COLS = ["Width (n)", "Depth", "Shots", "Target", "Package", "Time (s)",
        "Probability n x |0>", "Probability n x |1>"]


def make_csv(target, mutate=None):
    rows = []
    for n in ng.WIDTHS:
        for s in ng.SHOTS:
            for i in range(10):
                zeros = s // 2 + (i - 5)          # cuenta entera conocida
                rows.append({"Width (n)": n, "Depth": n, "Shots": s, "Target": target,
                             "Package": "Qiskit" if target == "Aer" else "CudaQ",
                             "Time (s)": "0.00%d" % (i + 1),
                             "Probability n x |0>": repr(zeros / s),
                             "Probability n x |1>": repr((s - zeros) / s)})
    if mutate:
        mutate(rows)
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, COLS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8"), len(rows)


class Base(unittest.TestCase):
    def build(self, mutate=None, target_mut=None, meta_mut=None, hash_ok=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        tools = root / "a" / "tools"
        (tools / "integraciones/38").mkdir(parents=True)
        runs = root / "quantum-mcp/runs/accelerator-38"
        runs.mkdir(parents=True)
        files, zbuf = {}, io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as z:
            for t in ng.TARGETS:
                data, rows = make_csv(t, mutate if t == (target_mut or "Aer") else None)
                path = "d/%s.csv" % t.replace(":", "_")
                z.writestr(path, data)
                files[t] = {"csv_path": path, "sha256": hashlib.sha256(data).hexdigest(), "rows": rows}
        raw = zbuf.getvalue()
        (runs / ng.ARCHIVE).write_bytes(raw)
        meta = {"archive": ng.ARCHIVE, "sha256": hashlib.sha256(raw).hexdigest(),
                "doi": "10.5281/zenodo.21189705", "license": "CC-BY-4.0", "files": files}
        if meta_mut:
            meta_mut(meta)
        (tools / "integraciones/38/zenodo.json").write_text(json.dumps(meta))
        old = (ng.__file__, ng.ARCHIVE_HASH)
        ng.__file__ = str(tools / "nativo_ghz.py")
        ng.ARCHIVE_HASH = meta["sha256"] if hash_ok else "0" * 64
        self.addCleanup(lambda: (setattr(ng, "__file__", old[0]), setattr(ng, "ARCHIVE_HASH", old[1])))


class TestHistorical(Base):
    def test_valido_cuentas_orden_y_metadatos(self):
        self.build()
        meta, sel = ng.historical()
        self.assertEqual(sorted(sel), [2, 3])
        self.assertEqual([len(sel[n]) for n in (2, 3)], [160, 160])
        for rows in sel.values():
            keys = [(r["target"], r["shots"], r["csv_line"]) for r in rows]
            self.assertEqual(keys, sorted(keys))
            for r in rows:
                self.assertEqual(r["zeros"] + r["ones"], r["shots"])
        first = sel[2][0]       # Aer, 1000 disparos, fila i=0 -> ceros 500-5
        self.assertEqual((first["target"], first["shots"], first["zeros"], first["ones"], first["seconds"]),
                         ("Aer", 1000, 495, 505, "0.001"))
        self.assertEqual(meta["license_url"], "https://creativecommons.org/licenses/by/4.0/")
        self.assertIn("sorted by target", meta["changes"])

    def test_rechazos(self):
        def drop(rows): rows.pop()
        def dup(rows): rows.append(dict(rows[0]))
        def badtarget(rows): rows[0]["Target"] = "otro"
        def shots(rows): rows[0]["Shots"] = 7
        def time0(rows): rows[0]["Time (s)"] = "0"
        def lost(rows): rows[0]["Probability n x |1>"] = "0.4"
        def frac(rows): rows[0]["Probability n x |0>"] = "0.50031"
        casos = [("Missing or repeated", dict(mutate=drop)), ("Missing or repeated", dict(mutate=dup)),
                 ("Unexpected GHZ", dict(mutate=badtarget)), ("Unexpected GHZ", dict(mutate=shots)),
                 ("Invalid archived time", dict(mutate=time0)),
                 ("do not account", dict(mutate=lost)),
                 ("cannot represent", dict(mutate=frac)),
                 ("Unexpected archive", dict(hash_ok=False)),
                 ("Unrecognized source", dict(meta_mut=lambda m: m.update(doi="x"))),
                 ("Unrecognized source", dict(meta_mut=lambda m: m.update(license="MIT"))),
                 ("checksum mismatch", dict(meta_mut=lambda m: m["files"]["Aer"].update(sha256="0" * 64)))]
        for esperado, kw in casos:
            with self.subTest(esperado=esperado, caso=sorted(kw)):
                self.build(**kw)
                with self.assertRaises(RuntimeError) as cm:
                    ng.historical()
                self.assertIn(esperado, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
