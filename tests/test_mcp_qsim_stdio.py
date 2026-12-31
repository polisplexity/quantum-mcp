"""Cliente MCP stdio real contra el servidor qsim (qsim_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide qsim_capabilities, qsim_example y qsim_profile por MCP. El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio (a mano, sin qsim): orden de bits
q[n-1]...q[0] (q0 a la derecha); X(0) da 01, X(1) en 3 qubits da 010, CCX voltea q2 solo con q0 y q1 en 1,
H(0) reparte 00/01 al 50 %, Bell reparte 00/11, X·X vuelve a 00. El perfil de tiempos se comprueba solo por
coherencia (cinco repeticiones en caliente, mediana entre mínimo y máximo, bytes del vector = 8 * 2**n con
complex64), nunca por valores absolutos. Simulación ideal local en CPU: sin ruido, proveedores ni hardware.
Se omite solo si faltan mcp, cirq o qsimcirq 0.22.1 en este intérprete o el worker no los ve (dependencia
ausente, no fallo).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.qsim_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "cirq", "qsimcirq"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")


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


def profile(**changes):
    _, out = asyncio.run(session_call([("qsim_example", {})]))
    request = {**json.loads(out[0][1]), **changes}
    _, out = asyncio.run(session_call([("qsim_profile", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = profile()
    except Exception:
        return False
    return not failed


def gates(*items):
    return [{"gate": g, "qubits": list(q)} for g, q in items]


@unittest.skipUnless(sees_worker(), "faltan mcp/cirq/qsimcirq o el worker aislado no los ve en este interprete")
class McpStdioQsimTests(unittest.TestCase):
    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("qsim_capabilities", {})]))
        self.assertEqual(tools, {"qsim_capabilities", "qsim_example", "qsim_profile"})
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["backend"], "qsimcirq.QSimSimulator")
        self.assertIs(caps["use_gpu"], False)
        self.assertEqual(caps["max_parallel_threads"], 1)
        self.assertEqual(caps["required_sdk"], "0.22.1")
        self.assertIs(caps["sdk_matches"], True)

    def test_bell_example_exact_probabilities_and_coherent_profile(self):
        failed, text = profile()
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["execution_kind"], "ideal-simulation")
        self.assertEqual(set(got["counts"]), {"00", "11"})
        self.assertEqual(sum(got["counts"].values()), got["shots"])
        for key, want in (("00", 0.5), ("11", 0.5), ("01", 0.0), ("10", 0.0)):
            self.assertAlmostEqual(got["ideal_probabilities"][key], want, places=6)
        prof = got["profile"]
        warm = prof["warm_simulation_ns"]
        self.assertEqual(len(warm), 5)
        self.assertTrue(all(isinstance(v, int) and v > 0 for v in warm + [prof["first_simulation_ns"]]))
        self.assertTrue(min(warm) <= prof["median_warm_ns"] <= max(warm))
        self.assertEqual(prof["statevector_bytes"], 8 * 2 ** 2)
        self.assertGreater(prof["process_peak_rss_bytes"], 0)
        self.assertAlmostEqual(prof["raw_squared_norm"], 1.0, places=4)

    def test_bit_order_oracle_q0_on_the_right(self):
        cases = [
            (2, gates(("x", [0])), "01"),
            (2, gates(("x", [1])), "10"),
            (3, gates(("x", [1])), "010"),
            (3, gates(("x", [0]), ("x", [1]), ("ccx", [0, 1, 2])), "111"),
            (3, gates(("x", [0]), ("ccx", [0, 1, 2])), "001"),  # control negativo: q1 en 0
            (2, gates(("x", [0]), ("x", [1]), ("x", [1])), "01"),
            (3, [], "000"),  # circuito vacío: qubits ociosos materializados
        ]
        for n, gl, want in cases:
            with self.subTest(qubits=n, expected=want):
                failed, text = profile(qubits=n, gates=gl, shots=32, seed=5)
                self.assertFalse(failed, text)
                got = json.loads(text)
                self.assertEqual(got["counts"], {want: 32})
                self.assertAlmostEqual(got["ideal_probabilities"][want], 1.0, places=6)
                self.assertEqual(got["profile"]["statevector_bytes"], 8 * 2 ** n)

    def test_h0_splits_between_00_and_01(self):
        failed, text = profile(qubits=2, gates=gates(("h", [0])), shots=200, seed=11)
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(set(got["counts"]), {"00", "01"})  # nunca 10 ni 11
        self.assertEqual(sum(got["counts"].values()), 200)
        self.assertAlmostEqual(got["ideal_probabilities"]["01"], 0.5, places=6)

    def test_same_seed_repeats_counts_and_other_seed_keeps_probabilities(self):
        base = dict(qubits=2, gates=gates(("h", [0])), shots=100)
        a = json.loads(profile(seed=3, **base)[1])
        b = json.loads(profile(seed=3, **base)[1])
        c = json.loads(profile(seed=4, **base)[1])
        self.assertEqual(a["counts"], b["counts"])
        for key in a["ideal_probabilities"]:
            self.assertAlmostEqual(a["ideal_probabilities"][key], c["ideal_probabilities"][key], places=6)

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        bad = {
            "readout_error": dict(readout_error=0.1),
            "shots_0": dict(shots=0),
            "shots_4097": dict(shots=4097),
            "qubits_9": dict(qubits=9),
            "gate_desconocida": dict(gates=gates(("zz", [0]))),
            "qubit_fuera": dict(gates=gates(("x", [5]))),
            "cx_misma_pareja": dict(gates=gates(("cx", [1, 1]))),
        }
        for name, change in bad.items():
            with self.subTest(case=name):
                failed, text = profile(**change)
                self.assertTrue(failed, f"{name} no fue rechazado: {text}")
                low = text.lower()
                for secret in SECRETS:
                    self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
