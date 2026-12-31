"""Cliente MCP stdio real contra el servidor local de SamplerV2 (runtime_sampler.serve) con su worker aislado.

Via de uso real: la persona usuaria pide conteos de un circuito acotado; el SDK qiskit-ibm-runtime 0.52.1 se usa en
modo local-testing sobre Aer CPU. Es SIMULACION local con muestreo: sin cuenta, nube, hardware ni proveedor.
Oraculo a mano, independiente de la referencia del producto:
  X en q0 (2 qubits)    -> todos los disparos en "01" (q0 es el bit de la derecha)
  X en q1               -> todos en "10"
  H(0), CX(0,1) (Bell)  -> solo "00" y "11", cada uno cerca de la mitad; misma semilla repite los conteos
Se omite si faltan mcp o qiskit-ibm-runtime 0.52.1 en el interprete (dependencia ausente); p. ej. quantum-pytest-env.
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.runtime_sampler import serve; serve()"
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")


def _sdk_ok():
    try:
        return version("qiskit-ibm-runtime") == "0.52.1"
    except PackageNotFoundError:
        return False


HAVE = importlib.util.find_spec("mcp") is not None and _sdk_ok()


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
    out = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name: t for t in (await session.list_tools()).tools}
            for name, args in calls:
                res = await session.call_tool(name, args)
                text = "".join(c.text for c in res.content if getattr(c, "text", None))
                out.append((res.isError, text))
    return tools, out


def sample(*requests):
    return asyncio.run(session_call([("runtime_sample", {"request": r}) for r in requests]))[1]


def req(qubits, *gates, shots=200, seed=7):
    return {"schema_version": 1, "qubits": qubits, "shots": shots, "seed": seed,
            "readout_error": 0.0, "gates": list(gates)}


def sees_worker():
    if not HAVE:
        return False
    try:
        (failed, _), = sample(req(1, {"gate": "x", "qubits": [0]}, shots=1))
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "falta mcp o qiskit-ibm-runtime 0.52.1, o el worker aislado no los ve")
class McpStdioRuntimeSamplerTests(unittest.TestCase):
    def counts(self, request):
        (failed, text), = sample(request)
        self.assertFalse(failed, text)
        r = json.loads(text)
        self.assertEqual((r["primitive"], r["execution_mode"], r["physical_device"]),
                         ("SamplerV2", "local-testing", False))
        self.assertEqual(sum(r["counts"].values()), request["shots"])
        return r["counts"]

    def test_tools_are_read_only_and_local(self):
        tools, out = asyncio.run(session_call([("runtime_capabilities", {})]))
        self.assertEqual(set(tools), {"runtime_capabilities", "runtime_example", "runtime_sample"})
        for tool in tools.values():
            self.assertTrue(tool.annotations.readOnlyHint)
            self.assertFalse(tool.annotations.openWorldHint)
        (failed, text), = out
        caps = json.loads(text)
        self.assertFalse(failed)
        self.assertEqual((caps["sdk_matches"], caps["physical_device"]), (True, False))

    def test_x_gates_match_hand_oracle_with_q0_rightmost(self):
        self.assertEqual(self.counts(req(2, {"gate": "x", "qubits": [0]})), {"01": 200})
        self.assertEqual(self.counts(req(2, {"gate": "x", "qubits": [1]})), {"10": 200})

    def test_bell_has_only_correlated_outcomes_and_seed_repeats(self):
        bell = req(2, {"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]}, shots=400)
        first = self.counts(bell)
        self.assertEqual(set(first), {"00", "11"})
        for word in first:
            self.assertTrue(140 <= first[word] <= 260, first)
        self.assertEqual(self.counts(bell), first)

    def test_invalid_requests_are_rejected_without_paths_and_service_survives(self):
        x = {"gate": "x", "qubits": [0]}
        bad = [req(2, x, shots=0), req(0, x), req(2, {"gate": "nope", "qubits": [0]}),
               req(2, {"gate": "x", "qubits": [5]}), {**req(2, x), "url": "x"},
               {**req(2, x), "backend": "ibm_brisbane"}, req(2, x, shots=True)]
        results = sample(*bad, req(2, x))
        for failed, text in results[:-1]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())
        failed, text = results[-1]
        self.assertFalse(failed, text)
        self.assertEqual(json.loads(text)["counts"], {"01": 200})


if __name__ == "__main__":
    unittest.main()
