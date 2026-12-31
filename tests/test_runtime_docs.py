"""Enrutado de runtime.execute para docs_lookup con worker fabricado (sin Qiskit real).

La respuesta esperada esta escrita a mano (linea, URL y firma literales, no leidas de METHODS):
QuantumCircuit.cx -> linea 6333 del modulo quantumcircuit; version 1.0.0 -> version_unavailable
con todo nulo y page_status 404. Referencia local en memoria: sin red, hardware ni muestreo.
"""

import asyncio
import json
import unittest
from unittest.mock import patch

from quantum_mcp import docs_api as api, runtime
from test_runtime_gates import free_slots

PINNED = {"qiskit": "2.6.2", "qiskit-docs-mcp-server": "0.3.0", "fastmcp": "3.4.16",
          "httpx": "0.28.1", "beautifulsoup4": "4.15.0", "html2text": "2025.4.15", "defusedxml": "0.7.1"}
CX_SIG = ("(self, control_qubit: 'QubitSpecifier', target_qubit: 'QubitSpecifier', label: 'str | None' = None, "
          "ctrl_state: 'str | int | None' = None) -> 'InstructionSet'")
CX_URL = "https://github.com/Qiskit/qiskit/blob/2.6.2/qiskit/circuit/quantumcircuit.py#L6333"
CX_SHA = "130fff1c441a17a6d1ea8d134b56a63fab05f78041357dd0e20c349ee5dfde0d"


def request(symbol="QuantumCircuit.cx", sdk="2.6.2"):
    return {"schema_version": 1, "symbol": symbol, "sdk_version": sdk}


def worker_result(req=None, **changes):
    """Respuesta de un worker honesto para cx (o para 1.0.0 si se pide)."""
    req = req or request()
    meta = api.prepare(req)
    out = {**meta, "versions": dict(PINNED), "execution_kind": "local-api-reference",
           "physical_device": False, "sampling": False, "collection": "installed-sdk",
           "transport": "in-memory", "fallback": False}
    if req["sdk_version"] == "2.6.2":
        out.update(status="found", signature=CX_SIG, module="qiskit.circuit.quantumcircuit",
                   source_url=CX_URL, source_sha256=CX_SHA, line=6333, page_status=200)
    else:
        out.update(status="version_unavailable", signature=None, module=None, source_url=None,
                   source_sha256=None, line=None, page_status=404)
    out.update(changes)
    return out


class DocsRoutingTests(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(api, "_installed", return_value=dict(PINNED))
        sdk.start()
        self.addCleanup(sdk.stop)

    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("docs_lookup", req))
        return out, seen

    def rejected(self, result, req, exc=RuntimeError):
        with self.assertRaises(exc):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_found_and_unavailable_by_hand(self):
        out, seen = self.execute(worker_result(), request())
        self.assertEqual([op for op, _ in seen], ["docs_lookup"])
        self.assertEqual(json.loads(seen[0][1]), request())
        self.assertEqual((out["status"], out["line"], out["page_status"]), ("found", 6333, 200))
        self.assertEqual((out["signature"], out["source_url"], out["source_sha256"]), (CX_SIG, CX_URL, CX_SHA))
        self.assertEqual((out["physical_device"], out["sampling"], out["fallback"]), (False, False, False))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)
        old = request(sdk="1.0.0")
        out, _ = self.execute(worker_result(old), old)
        self.assertEqual((out["status"], out["page_status"]), ("version_unavailable", 404))
        for key in ("signature", "module", "source_url", "source_sha256", "line"):
            self.assertIsNone(out[key])

    def test_other_symbols_use_their_own_line(self):
        req = request("Statevector.probabilities")
        res = worker_result(req)
        res.update(status="found", module="qiskit.quantum_info.states.statevector", page_status=200,
                   line=597, signature="(self, qargs: 'None | list[int]' = None, decimals: 'None | int' = None)"
                   " -> 'np.ndarray'", source_sha256="e36f4b204202cd2538b729a66d753aa7418f2b67fb63d987723fd4969e189ef5",
                   source_url="https://github.com/Qiskit/qiskit/blob/2.6.2/qiskit/quantum_info/states/"
                              "statevector.py#L597")
        out, _ = self.execute(res, req)
        self.assertEqual(out["line"], 597)
        # una linea de otro simbolo (cx) con la firma de probabilities no pasa
        self.rejected(worker_result(req, line=6333), req)

    def test_tampered_result_rejected(self):
        req = request()
        for change in ({"line": 6334}, {"signature": CX_SIG + " "}, {"source_sha256": "0" * 64},
                       {"source_url": CX_URL.replace("2.6.2", "main")}, {"status": "version_unavailable"},
                       {"page_status": 404}, {"fallback": True}, {"physical_device": True},
                       {"sampling": True}, {"transport": "http"}, {"collection": "web"},
                       {"execution_kind": "hardware"}, {"input_sha256": "0" * 64},
                       {"versions": {**PINNED, "qiskit": "2.6.1"}}, {"price": 0}):
            with self.subTest(change=change):
                self.rejected(worker_result(**change), req)
        r = worker_result()
        r.pop("module")
        self.rejected(r, req)
        self.rejected([], req)
        # el 1.0.0 no puede afirmar que encontro la pagina
        old = request(sdk="1.0.0")
        self.rejected(worker_result(old, status="found", page_status=200), old)
        self.rejected(worker_result(old, line=6333), old)

    def test_invalid_requests_never_reach_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = [None, [], {}, request("QuantumCircuit.h"), request(sdk="2.6.1"), {**request(), "extra": 1},
               {**request(), "schema_version": 2}, {**request(), "schema_version": True},
               {"schema_version": 1, "symbol": "QuantumCircuit.cx"}, {**request(), "symbol": ["x"]},
               {**request(), "sdk_version": 2.6}]
        with patch.object(runtime, "_invoke", fake):
            for req in bad:
                with self.subTest(req=req), self.assertRaises((ValueError, RuntimeError, TypeError)):
                    asyncio.run(runtime.execute("docs_lookup", req))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_missing_pinned_sdk_blocks_before_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        with patch.object(api, "_installed", return_value={**PINNED, "fastmcp": None}), \
                patch.object(runtime, "_invoke", fake):
            with self.assertRaises(RuntimeError):
                asyncio.run(runtime.execute("docs_lookup", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
