"""Cliente MCP stdio real contra las estimaciones de recursos (estimator_api.serve).

Vía de uso real: la persona usuaria pide estimator_capabilities, estimator_example, estimator_run y estimator_verify.
El servidor corre en un subproceso sin el parche de tests/conftest.py y con el worker real (QDK local).
Oráculo independiente: tablas literales de la frontera física (qubits, ns a 500 ns) escritas en este archivo,
propiedades de frontera de Pareto (qubits crecientes, tiempo decreciente, error <= 0.01), razón exacta 3/2 del
tiempo al pasar de 500 a 1000 ns de medición y recibo verificable con manipulaciones rechazadas. Estimación local
sintética: sin dispositivo, hardware ni proveedores. Requiere mcp, qdk 1.35.0, pyqir 0.12.9 y pandas 2.3.3.
"""

import asyncio
import copy
import importlib.util
import json
import sys
import unittest
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.estimator_api import serve; serve()"
PINS = {"qdk": "1.35.0", "pyqir": "0.12.9", "pandas": "2.3.3"}


def _pins_ok():
    try:
        return all(version(k) == v for k, v in PINS.items())
    except PackageNotFoundError:
        return False


HAVE = importlib.util.find_spec("mcp") is not None and _pins_ok()
# Tabla propia (qubits físicos, ns) a 500 ns de medición.
FRONTIER = {
    8: [(8967, 9200000), (10927, 6900000), (14847, 4600000), (18767, 3450000), (22771, 3220000),
        (26607, 2300000)],
    1: [(4447, 900000), (5127, 675000), (6147, 450000), (7167, 340000), (8867, 235000), (9207, 225000),
        (51051, 141000)],
}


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


@unittest.skipUnless(HAVE, "faltan mcp o el extra estimator-local fijado")
class McpStdioEstimatorTests(unittest.TestCase):
    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("estimator_capabilities", {}), ("estimator_example", {})]))
        self.assertEqual(tools, {"estimator_capabilities", "estimator_example", "estimator_run",
                                 "estimator_verify"})
        caps = json.loads(out[0][1])
        self.assertFalse(caps["physical_device"])
        self.assertFalse(caps["sampling"])
        self.assertTrue(caps["sdk_ready"])
        self.assertEqual(caps["installed_sdk"], PINS)
        self.assertEqual(caps["limits"]["repetitions"], [8, 1])
        self.assertEqual(caps["limits"]["measurement_ns"], [500, 1000])
        self.assertEqual(json.loads(out[1][1]), {"schema_version": 1, "repetitions": 8, "measurement_ns": 500})

    def test_every_workload_matches_independent_frontier(self):
        for reps in (8, 1):
            for ns in (500, 1000):
                failed, text = call("estimator_run", {"request": {"schema_version": 1, "repetitions": reps,
                                                                    "measurement_ns": ns}})
                self.assertFalse(failed, text)
                rec = json.loads(text)
                self.assertFalse(rec["physical_device"])
                self.assertFalse(rec["sampling"])
                self.assertEqual(rec["execution_kind"], "local-resource-estimate")
                self.assertIn(f"1..{reps}", rec["program"])
                points = rec["points"]
                self.assertEqual(len(points), len(FRONTIER[reps]), (reps, ns))
                for row, (qubits, base_ns) in zip(points, FRONTIER[reps], strict=True):
                    self.assertEqual(row["qubits"], qubits)
                    # 500 ns -> tiempo de la tabla; 1000 ns -> exactamente 3/2.
                    self.assertEqual(row["runtime_ns"] * 2, base_ns * (2 if ns == 500 else 3), (reps, ns))
                    self.assertTrue(0 <= row["error"] <= 0.01)
                qs = [r["qubits"] for r in points]
                ts = [r["runtime_ns"] for r in points]
                self.assertEqual(qs, sorted(set(qs)))
                self.assertEqual(ts, sorted(set(ts), reverse=True))
                self.assertGreater(rec["wall_ns"], 0)

    def test_verify_accepts_receipt_and_rejects_tampering(self):
        request = {"schema_version": 1, "repetitions": 1, "measurement_ns": 1000}
        receipt = json.loads(call("estimator_run", {"request": request})[1])
        failed, text = call("estimator_verify", {"request": {"schema_version": 1, "receipt": receipt}})
        self.assertFalse(failed, text)
        self.assertTrue(json.loads(text)["verified"])

        def mutate(fn):
            r = copy.deepcopy(receipt)
            fn(r)
            return {"schema_version": 1, "receipt": r}
        bad = [
            mutate(lambda r: r["points"][0].update(qubits=r["points"][0]["qubits"] + 1)),
            mutate(lambda r: r["points"].pop()),
            mutate(lambda r: r["request"].update(measurement_ns=500)),
            mutate(lambda r: r.update(program=r["program"] + " ")),
            mutate(lambda r: r.update(physical_device=True)),
            mutate(lambda r: r.update(wall_ns=0)),
            mutate(lambda r: r.update(wall_ns=True)),
            mutate(lambda r: r.update(extra=1)),
            {"schema_version": 2, "receipt": receipt},
            {"schema_version": 1},
        ]
        for request_bad in bad:
            failed, text = call("estimator_verify", {"request": request_bad})
            self.assertTrue(failed, request_bad)
            no_leaks(self, text)
        # Error dentro de la banda pero distinto del recalculado: lo detecta la recomputación local.
        altered = mutate(lambda r: r["points"][0].update(error=r["points"][0]["error"] / 2))
        failed, text = call("estimator_verify", {"request": altered})
        self.assertTrue(failed)
        no_leaks(self, text)

    def test_invalid_run_requests_rejected_without_paths(self):
        ok = {"schema_version": 1, "repetitions": 8, "measurement_ns": 500}
        bad = [{**ok, "repetitions": 4}, {**ok, "measurement_ns": 750}, {**ok, "schema_version": 2},
               {**ok, "schema_version": True}, {**ok, "repetitions": "8"}, {**ok, "extra": 1},
               {k: v for k, v in ok.items() if k != "measurement_ns"}]
        for request in bad:
            failed, text = call("estimator_run", {"request": request})
            self.assertTrue(failed, request)
            no_leaks(self, text)


if __name__ == "__main__":
    unittest.main()
