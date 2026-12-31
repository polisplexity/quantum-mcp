"""Cliente MCP stdio real contra el servidor IQM (iqm_api.serve) y su worker aislado con el entorno IQM fijado.

Via de uso real: la persona usuaria pide validar una puerta CZ sobre la linea sintetica QB1-QB2-QB3 y muestrear solo las
colocaciones permitidas. Es SIMULACION local en CPU (iqm-client 28.0.0, dispositivo sintetico): sin hardware ni proveedor.
Oraculo a mano, independiente de iqm_api.check_result: P(11) = sin^2(pi*n/8) con n en octavos de vuelta
(n=0 -> 0, n=2 -> 1/2, n=4 -> 1, n=1 -> (1-cos(pi/4))/2); 00 y 11 son las unicas salidas posibles; la puerta move y las
parejas no adyacentes (QB1,QB3) se rechazan sin muestrear. Se omite si faltan mcp o el entorno IQM (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import math
import os
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.iqm_api import serve; serve()"
IQM_ENV = os.environ.get("QUANTUM_MCP_IQM_ENV", "")
HAVE = bool(IQM_ENV) and importlib.util.find_spec("mcp") is not None
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
SHOTS = 2048


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT,
                                   env={"QUANTUM_MCP_IQM_ENV": IQM_ENV})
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


def simulate(*requests):
    return asyncio.run(session_call([("iqm_simulate", {"request": r}) for r in requests]))[1]


def req(layout=("QB1", "QB2"), gate="cz", n=2, seed=128):
    return {"schema_version": 1, "layout": list(layout), "gate": gate, "angle_eighths": n,
            "shots": SHOTS, "seed": seed}


@unittest.skipUnless(HAVE, "requires mcp and QUANTUM_MCP_IQM_ENV")
class McpStdioIqmTests(unittest.TestCase):
    def test_tools_are_read_only_and_local(self):
        tools, out = asyncio.run(session_call([("iqm_capabilities", {})]))
        self.assertEqual(set(tools), {"iqm_capabilities", "iqm_example", "iqm_simulate", "iqm_reconcile"})
        for tool in tools.values():
            self.assertTrue(tool.annotations.readOnlyHint)
            self.assertFalse(tool.annotations.openWorldHint)
        (failed, text), = out
        caps = json.loads(text)
        self.assertFalse(failed)
        self.assertTrue(caps["sdk_ready"])
        self.assertEqual((caps["execution"], caps["physical_device"]), ("local-only", False))

    def test_sampling_matches_hand_probability_for_every_angle(self):
        angles = range(5)
        results = simulate(*[req(n=n) for n in angles])
        for n, (failed, text) in zip(angles, results):
            self.assertFalse(failed, text)
            r = json.loads(text)
            p11 = {0: 0.0, 1: (1 - math.cos(math.pi / 4)) / 2, 2: 0.5, 3: (1 + math.cos(math.pi / 4)) / 2, 4: 1.0}[n]
            self.assertEqual((r["status"], r["execution_kind"], r["physical_device"]),
                             ("accepted", "local-iqm-validation", False))
            self.assertAlmostEqual(r["probabilities"]["11"], p11, places=12)
            self.assertAlmostEqual(r["probabilities"]["00"], 1 - p11, places=12)
            self.assertEqual(r["probabilities"]["01"] + r["probabilities"]["10"], 0)
            self.assertEqual(sum(r["counts"].values()), SHOTS)
            self.assertEqual(r["counts"]["01"] + r["counts"]["10"], 0)
            self.assertLessEqual(abs(r["counts"]["11"] / SHOTS - p11), 0.06)
            if n in (0, 4):
                self.assertEqual(r["counts"]["11"], 0 if n == 0 else SHOTS)

    def test_move_and_nonadjacent_layouts_are_rejected_without_sampling(self):
        results = simulate(req(gate="move"), req(layout=("QB1", "QB3")), req(layout=("QB3", "QB1")))
        for (failed, text), status in zip(results, ("unsupported_gate", "unsupported_layout", "unsupported_layout")):
            self.assertFalse(failed, text)
            r = json.loads(text)
            self.assertEqual((r["status"], r["sampling"], r["shots"]), (status, False, 0))
            self.assertIsNone(r["counts"])
            self.assertIsNone(r["probabilities"])

    def test_same_seed_repeats_and_layout_changes_input_hash(self):
        (_, a), (_, b), (_, c) = simulate(req(seed=7), req(seed=7), req(layout=("QB2", "QB1"), seed=7))
        ra, rb, rc = json.loads(a), json.loads(b), json.loads(c)
        self.assertEqual(ra["counts"], rb["counts"])
        self.assertEqual(ra["input_sha256"], rb["input_sha256"])
        self.assertNotEqual(ra["input_sha256"], rc["input_sha256"])
        self.assertEqual(rc["mapping"], {"a": "QB2", "b": "QB1"})

    def test_invalid_requests_are_rejected_without_paths_and_service_survives(self):
        bad = [req(n=5), req(n=True), req(seed=0), req(seed=65536), req(gate="swap"),
               req(layout=("QB1", "QB1")), req(layout=("QB1", "QB4")), {**req(), "url": "x"},
               {**req(), "shots": 100}, {**req(), "schema_version": 2}]
        results = simulate(*bad, req())
        for failed, text in results[:-1]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())
        self.assertFalse(results[-1][0])

    def test_reconcile_replays_synthetic_events_and_rejects_illegal_ones(self):
        ok = {"schema_version": 1, "events": ["queued", "running", "failed"], "receipt": None}
        bad = {"schema_version": 1, "events": ["queued", "completed"], "receipt": None}
        _, out = asyncio.run(session_call([("iqm_reconcile", {"request": ok}), ("iqm_reconcile", {"request": bad})]))
        self.assertFalse(out[0][0], out[0][1])
        r = json.loads(out[0][1])
        self.assertEqual((r["state"], r["deliveries"], r["persistent"], r["physical_device"]), ("failed", 0, False, False))
        self.assertTrue(out[1][0])
        for s in SECRETS:
            self.assertNotIn(s, out[1][1].lower())


if __name__ == "__main__":
    unittest.main()
