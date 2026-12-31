"""Cliente MCP stdio real contra la comparación Bell/GHZ (ghz_api.serve).

Vía de uso real: la persona usuaria pide ghz_capabilities, ghz_example, ghz_compare y ghz_verify.
El servidor corre en un subproceso sin el parche de tests/conftest.py y con el worker real (Qiskit/Aer CPU).
Oráculo independiente: distribuciones exactas escritas aquí (Bell y GHZ de 3), cota de Hoeffding recalculada con
constantes literales (union bound sobre 320 pruebas, alfa 0.01) sobre las filas del JSON empaquetado leído
directamente, estructura 4 destinos x 4 tiradas x 10 pruebas por ancho y recibo con manipulaciones rechazadas.
Simulación local en CPU más evidencia histórica atribuida; no hay hardware, GPU ni proveedores.
"""

import asyncio
import copy
import importlib.util
import json
import sys
import unittest
from importlib.metadata import PackageNotFoundError, version
from math import log, sqrt
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.ghz_api import serve; serve()"
PINS = {"qiskit": "2.6.2", "qiskit-aer": "0.18.4"}
TARGETS = ["Aer", "nvidia:fp32", "nvidia:fp64", "qpp-cpu"]
SHOTS = [1000, 10000, 100000, 1000000]
EXACT = {2: [0.5, 0.0, 0.0, 0.5], 3: [0.5, 0, 0, 0, 0, 0, 0, 0.5]}


def _pins_ok():
    try:
        return all(version(k) == v for k, v in PINS.items())
    except PackageNotFoundError:
        return False


HAVE = importlib.util.find_spec("mcp") is not None and _pins_ok()


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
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


def call(name, args):
    return asyncio.run(session_call([(name, args)]))[1][0]


def no_leaks(case, text):
    for token in ("\\", "Users", "Traceback"):
        case.assertNotIn(token, text)


def independent_rows(width):
    data = json.loads((Path(ROOT) / "quantum_mcp" / "ghz-v1.json").read_bytes())
    return [r for r in data["rows"] if r[0] == width]


@unittest.skipUnless(HAVE, "faltan mcp o qiskit/qiskit-aer fijados")
class McpStdioGhzTests(unittest.TestCase):
    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("ghz_capabilities", {}), ("ghz_example", {})]))
        self.assertEqual(tools, {"ghz_capabilities", "ghz_example", "ghz_compare", "ghz_verify"})
        caps = json.loads(out[0][1])
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["gpu_execution_verified"])
        self.assertEqual(caps["widths"], [2, 3])
        self.assertEqual(caps["historical_targets"], TARGETS)
        self.assertEqual(caps["shots"], SHOTS)
        self.assertEqual(caps["family_size"], 320)
        self.assertEqual(json.loads(out[1][1]), {"schema_version": 1, "width": 2})

    def test_compare_matches_independent_exact_state_and_bounds(self):
        for width in (2, 3):
            failed, text = call("ghz_compare", {"request": {"schema_version": 1, "width": width}})
            self.assertFalse(failed, text)
            rec = json.loads(text)
            self.assertFalse(rec["physical_device"])
            self.assertFalse(rec["sampling"])
            self.assertEqual(rec["execution_kind"], "local-ghz-history")
            self.assertEqual(rec["device"], "CPU")
            self.assertEqual(rec["reference"], EXACT[width])
            self.assertEqual(len(rec["aer"]), 2 ** width)
            for got, want in zip(rec["aer"], EXACT[width], strict=True):
                self.assertAlmostEqual(got, want, places=9)
            self.assertFalse(rec["gpu_execution_verified"])
            self.assertFalse(rec["cuquantum_verified"])
            # Estructura histórica: 4 destinos x 4 tiradas x 10 pruebas por ancho.
            self.assertEqual(len(rec["rows"]), 160)
            cells = {}
            for row in rec["rows"]:
                cells[row["target"], row["shots"]] = cells.get((row["target"], row["shots"]), 0) + 1
                self.assertEqual(row["zeros"] + row["ones"], row["shots"])
            self.assertEqual(cells, {(t, s): 10 for t in TARGETS for s in SHOTS})
            # Cota de Hoeffding con constantes literales: ln(2*320/0.01) = ln(64000).
            expected_outside = []
            for n, target, shots, line, zeros, ones, seconds in independent_rows(width):
                bound = sqrt(log(64000) / (2 * shots))
                if abs(zeros / shots - 0.5) > bound:
                    expected_outside.append({"target": target, "csv_line": line})
            self.assertEqual(rec["outside_bound"], expected_outside)
            self.assertEqual(rec["within_bound"], 160 - len(expected_outside))
            self.assertAlmostEqual(rec["bounds"]["1000"], sqrt(log(64000) / 2000), places=12)
            self.assertEqual(rec["total_historical_shots"], 40 * sum(SHOTS))
            self.assertLess(rec["max_abs_error"], 1e-9)
            self.assertEqual(rec["source"]["license"], "CC BY 4.0")

    def test_verify_accepts_receipt_and_rejects_tampering(self):
        receipt = json.loads(call("ghz_compare", {"request": {"schema_version": 1, "width": 3}})[1])
        receipt["wall_ns"] = 1
        failed, text = call("ghz_verify", {"request": {"schema_version": 1, "receipt": receipt}})
        self.assertFalse(failed, text)
        self.assertTrue(json.loads(text)["verified"])

        def mutate(fn):
            r = copy.deepcopy(receipt)
            fn(r)
            return {"schema_version": 1, "receipt": r}
        bad = [
            mutate(lambda r: r["rows"][0].update(zeros=r["rows"][0]["zeros"] + 1)),
            mutate(lambda r: r["rows"].pop()),
            mutate(lambda r: r["request"].update(width=2)),
            mutate(lambda r: r.update(physical_device=True)),
            mutate(lambda r: r.update(gpu_execution_verified=True)),
            mutate(lambda r: r["aer"].__setitem__(0, 0.4)),
            mutate(lambda r: r.update(wall_ns=0)),
            mutate(lambda r: r.update(wall_ns=True)),
            mutate(lambda r: r.update(extra=1)),
            {"schema_version": 2, "receipt": receipt},
            {"schema_version": 1},
        ]
        for request_bad in bad:
            failed, text = call("ghz_verify", {"request": request_bad})
            self.assertTrue(failed, request_bad)
            no_leaks(self, text)

    def test_invalid_compare_requests_rejected_without_paths(self):
        ok = {"schema_version": 1, "width": 2}
        bad = [{**ok, "width": 4}, {**ok, "width": 1}, {**ok, "width": True}, {**ok, "width": "2"},
               {**ok, "schema_version": 2}, {**ok, "schema_version": True}, {**ok, "extra": 1},
               {"schema_version": 1}]
        for request in bad:
            failed, text = call("ghz_compare", {"request": request})
            self.assertTrue(failed, request)
            no_leaks(self, text)


if __name__ == "__main__":
    unittest.main()
