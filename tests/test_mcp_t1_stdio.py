"""Cliente MCP stdio real contra la caracterización T1 sintética (t1_api.serve).

Vía de uso real: la persona usuaria pide t1_capabilities, t1_example y t1_fit. El servidor corre en un subproceso
sin el parche de tests/conftest.py y con el worker real de runtime. Oráculo independiente: el propio test regenera
los conteos binomiales con numpy (PCG64) y estima T1 con una regresión lineal de log(P1 - base) sin Qiskit
Experiments; debe coincidir con el ajuste del producto dentro de una tolerancia explícita. Simulación local con
datos sintéticos: no hay dispositivo, hardware ni proveedores. Requiere mcp y el extra experiments-local fijado.
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.t1_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) is not None for m in ("mcp", "numpy", "qiskit_experiments"))
DELAYS = list(range(0, 201, 8))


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


def oracle_counts(t1, shots, seed):
    import numpy as np
    p = 0.03 + 0.94 * np.exp(-np.asarray(DELAYS) / t1)
    rng = np.random.Generator(np.random.PCG64(seed))
    return [int(n) for n in rng.binomial(shots, p)]


def oracle_t1(ones, shots):
    """T1 por regresión lineal de log((P1-0.03)/0.94) sobre el retardo, solo con los puntos de señal clara."""
    import numpy as np
    t = np.asarray(DELAYS, dtype=float)
    y = (np.asarray(ones) / shots - 0.03) / 0.94
    keep = y > 0.05
    slope = np.polyfit(t[keep], np.log(y[keep]), 1)[0]
    return -1.0 / slope


@unittest.skipUnless(HAVE, "faltan mcp, numpy o qiskit-experiments")
class McpStdioT1Tests(unittest.TestCase):
    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("t1_capabilities", {}), ("t1_example", {})]))
        self.assertEqual(tools, {"t1_capabilities", "t1_example", "t1_fit"})
        caps = json.loads(out[0][1])
        self.assertFalse(caps["physical_device"])
        self.assertIsNone(caps["backend"])
        self.assertEqual(caps["delays_us"], DELAYS)
        self.assertEqual(caps["limits"]["t1_us"], [20, 60])
        self.assertEqual(caps["limits"]["shots_per_delay"], [1024, 8192])
        self.assertEqual(json.loads(out[1][1]), {"schema_version": 1, "t1_us": 40, "shots": 4096, "seed": 42})

    def test_fit_counts_and_t1_match_independent_oracle(self):
        for request in ({"schema_version": 1, "t1_us": 40, "shots": 4096, "seed": 42},
                        {"schema_version": 1, "t1_us": 25, "shots": 2048, "seed": 7}):
            failed, text = call("t1_fit", {"request": request})
            self.assertFalse(failed, text)
            result = json.loads(text)
            ones = oracle_counts(request["t1_us"], request["shots"], request["seed"])
            self.assertEqual([row["1"] for row in result["counts"]], ones)
            self.assertTrue(all(row["0"] + row["1"] == request["shots"] for row in result["counts"]))
            self.assertEqual(result["total_shots"], request["shots"] * len(DELAYS))
            self.assertFalse(result["physical_device"])
            self.assertEqual(result["execution_kind"], "synthetic-characterization")
            fit = result["fit"]
            rough = oracle_t1(ones, request["shots"])
            self.assertLess(abs(rough - request["t1_us"]) / request["t1_us"], 0.10)
            self.assertLess(abs(fit["t1_us"] - rough) / rough, 0.10)
            self.assertEqual(fit["quality"], "good")
            self.assertTrue(result["within_five_std"])
            self.assertAlmostEqual(result["difference_us"], fit["t1_us"] - request["t1_us"])

    def test_same_request_is_deterministic_and_seed_changes_counts(self):
        base = {"schema_version": 1, "t1_us": 40, "shots": 1024, "seed": 3}
        a = json.loads(call("t1_fit", {"request": base})[1])
        b = json.loads(call("t1_fit", {"request": base})[1])
        c = json.loads(call("t1_fit", {"request": {**base, "seed": 4}})[1])
        self.assertEqual(a["counts_sha256"], b["counts_sha256"])
        self.assertEqual(a["fit"], b["fit"])
        self.assertNotEqual(a["counts_sha256"], c["counts_sha256"])

    def test_invalid_requests_rejected_without_paths(self):
        ok = {"schema_version": 1, "t1_us": 40, "shots": 4096, "seed": 1}
        bad = [{**ok, "t1_us": 19}, {**ok, "t1_us": 61}, {**ok, "t1_us": True},
               {**ok, "shots": 1023}, {**ok, "shots": 8193}, {**ok, "seed": -1},
               {**ok, "seed": 2**32}, {**ok, "schema_version": 2},
               {k: v for k, v in ok.items() if k != "seed"}, {**ok, "extra": 1}]
        for request in bad:
            failed, text = call("t1_fit", {"request": request})
            self.assertTrue(failed, request)
            self.assertNotIn("\\", text)
            self.assertNotIn("Users", text)
            self.assertNotIn("Traceback", text)
        # Frontera inclusiva aceptada.
        for edge in ({**ok, "t1_us": 20, "shots": 1024, "seed": 0}, {**ok, "t1_us": 60, "shots": 1024, "seed": 2**32 - 1}):
            failed, text = call("t1_fit", {"request": edge})
            self.assertFalse(failed, text)


if __name__ == "__main__":
    unittest.main()
