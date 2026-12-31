"""Cliente MCP stdio real contra el servidor de evidencia de dispositivo (accelerator_api.serve).

Vía de uso real: la persona usuaria pide accelerator_capabilities, accelerator_example, accelerator_classify y
accelerator_compare. El servidor corre en un subproceso SIN el parche de tests/conftest.py y el control corre en
el worker aislado. Oráculos propios: tabla de clasificación escrita a mano y probabilidades conocidas de
Bell / RY(0) / RY(pi/2) / RY(pi) + CX (constantes fijadas a mano, no la fórmula del producto). Es simulación local
en CPU (Aer statevector): no hay GPU, cuQuantum, hardware ni proveedores, y el producto lo declara en sus banderas.
Se omite solo si faltan mcp, qiskit o qiskit_aer, o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from math import cos, pi, sin
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.accelerator_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qiskit", "qiskit_aer"))
BELL = {"schema_version": 1, "fixture": "bell", "angle": None}
TOL = 1e-12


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


def call(name, request=None):
    args = {} if request is None else {"request": request}
    return asyncio.run(session_call([(name, args)]))[1][0]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = call("accelerator_compare", BELL)
    except Exception:
        return False
    return not failed


def classify(requested, observed, available, enable=False):
    failed, text = call("accelerator_classify", {
        "schema_version": 1, "requested_device": requested, "observed_device": observed,
        "available_devices": available, "cuStateVec_enable": enable})
    return failed, text


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit/qiskit_aer o el worker aislado no los ve")
class McpStdioAcceleratorTests(unittest.TestCase):
    def test_tools_capabilities_and_example(self):
        tools, out = asyncio.run(session_call([("accelerator_capabilities", {}), ("accelerator_example", {})]))
        self.assertEqual(tools, {"accelerator_capabilities", "accelerator_example",
                                 "accelerator_classify", "accelerator_compare"})
        caps, example = (json.loads(t) for failed, t in out if not failed)
        self.assertEqual(caps["execution"], "local-only")
        self.assertEqual(caps["device"], "CPU")
        self.assertEqual(caps["cuda_visible_devices"], "-1")
        self.assertIs(caps["gpu_execution"], False)
        self.assertIs(caps["cuquantum_verified"], False)
        self.assertIs(caps["sampling"], False)
        self.assertEqual(example, BELL)

    def test_classify_table_by_hand(self):
        # (pedido, observado, disponibles, resultado esperado escrito a mano)
        table = [("GPU", None, ["CPU"], "device_unavailable"),
                 ("GPU", None, ["CPU", "GPU"], "unverified_device"),
                 ("CPU", None, ["CPU"], "unverified_device"),
                 ("GPU", "CPU", ["CPU"], "cpu_fallback"),
                 ("CPU", "CPU", ["CPU"], "cpu_reported"),
                 ("GPU", "GPU", ["CPU", "GPU"], "unverified_device")]
        for wanted, seen, available, expected in table:
            with self.subTest(wanted=wanted, seen=seen, available=available):
                failed, text = classify(wanted, seen, available)
                self.assertFalse(failed, text)
                got = json.loads(text)
                self.assertEqual(got["outcome"], expected)
                self.assertIs(got["executes_circuit"], False)
                self.assertIs(got["gpu_execution_verified"], False)
                self.assertIs(got["cuquantum_verified"], False)
                self.assertEqual(got["execution_kind"], "supplied-metadata")
        a = json.loads(classify("GPU", "GPU", ["CPU", "GPU"], True)[1])
        b = json.loads(classify("GPU", "GPU", ["CPU", "GPU"], False)[1])
        self.assertNotEqual(a["input_sha256"], b["input_sha256"])

    def test_compare_known_probabilities(self):
        # Probabilidades conocidas a mano para |00>,|01>,|10>,|11> (q[1]q[0]).
        cases = [(BELL, [0.5, 0, 0, 0.5]),
                 ({"schema_version": 1, "fixture": "ry-cx", "angle": 0}, [1, 0, 0, 0]),
                 ({"schema_version": 1, "fixture": "ry-cx", "angle": pi / 2}, [0.5, 0, 0, 0.5]),
                 ({"schema_version": 1, "fixture": "ry-cx", "angle": pi}, [0, 0, 0, 1]),
                 ({"schema_version": 1, "fixture": "ry-cx", "angle": -pi / 2}, [0.5, 0, 0, 0.5]),
                 ({"schema_version": 1, "fixture": "ry-cx", "angle": 1.0},
                  [cos(0.5) ** 2, 0, 0, sin(0.5) ** 2])]
        digests = set()
        for request, expected in cases:
            with self.subTest(request=str(request)):
                failed, text = call("accelerator_compare", request)
                self.assertFalse(failed, text)
                got = json.loads(text)
                self.assertEqual([r["cuStateVec_enable"] for r in got["runs"]], [False, True])
                for row in got["runs"]:
                    self.assertEqual(row["available_devices"], ["CPU"])
                    self.assertEqual(row["observed"], {"device": "CPU", "method": "statevector",
                                                       "noise": "ideal", "num_qubits": 2})
                    for value, want in zip(row["probabilities"], expected, strict=True):
                        self.assertAlmostEqual(value, want, delta=TOL)
                self.assertLessEqual(got["max_abs_error"], TOL)
                self.assertIs(got["gpu_execution_verified"], False)
                self.assertIs(got["cuquantum_verified"], False)
                self.assertIs(got["physical_device"], False)
                self.assertEqual(got["requested_device"], "CPU")
                self.assertEqual(got["bit_order"], "q[1]q[0]")
                self.assertEqual(len(got["input_sha256"]), 64)
                digests.add(got["input_sha256"])
        self.assertEqual(len(digests), len(cases))

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        fixed = {"schema_version": 1, "fixture": "ry-cx", "angle": 0.5}
        bad = [("accelerator_compare", {**BELL, "angle": 0.5}),
               ("accelerator_compare", {**fixed, "angle": 7.0}),
               ("accelerator_compare", {**fixed, "angle": -7.0}),
               ("accelerator_compare", {**fixed, "angle": "0.5"}),
               ("accelerator_compare", {**fixed, "fixture": "ghz"}),
               ("accelerator_compare", {**fixed, "schema_version": 2}),
               ("accelerator_compare", {**fixed, "shots": 10}),
               ("accelerator_compare", {"schema_version": 1, "fixture": "bell"}),
               ("accelerator_classify", {"schema_version": 1, "requested_device": "TPU", "observed_device": None,
                                         "available_devices": ["CPU"], "cuStateVec_enable": False}),
               ("accelerator_classify", {"schema_version": 1, "requested_device": "GPU", "observed_device": "GPU",
                                         "available_devices": ["CPU"], "cuStateVec_enable": False}),
               ("accelerator_classify", {"schema_version": 1, "requested_device": "CPU", "observed_device": "GPU",
                                         "available_devices": ["CPU", "GPU"], "cuStateVec_enable": False}),
               ("accelerator_classify", {"schema_version": 1, "requested_device": "GPU", "observed_device": None,
                                         "available_devices": ["CPU", "CPU"], "cuStateVec_enable": False}),
               ("accelerator_classify", {"schema_version": 1, "requested_device": "GPU", "observed_device": None,
                                         "available_devices": ["CPU"], "cuStateVec_enable": 1})]
        for name, request in bad:
            with self.subTest(name=name, request=str(request)[:70]):
                failed, text = call(name, request)
                self.assertTrue(failed)
                for forbidden in ("Traceback", "site-packages", "\\Users\\", "/home/", ROOT):
                    self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
