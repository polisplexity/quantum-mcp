"""Cliente MCP stdio real contra el servidor principal (quantum_mcp.server.serve), el de la cobertura de escuelas.

Vía de uso real: la persona usuaria pide capabilities, example, validate, solve, thresholds y alternatives sobre el
ejemplo «greedy-trap». Clasificación: cobertura adicional (producto sin cambios). Simulación/cálculo clásico exacto
local: sin hardware ni proveedores. No se ejercita `compare` (muestreo Aer).
Oráculo a mano (umbral 10 m, A/B/C sobre 6 escuelas): A cubre 1,2,3,4; B cubre 1,2,5; C cubre 3,4,6.
AB=5, AC=5, BC=6 -> óptimo BC=6; el voraz toma A y luego B = 5 (brecha 1).
Umbral 3 m: A cubre 1,2,3; B cubre 1,5; C nada -> AB=4. Umbral 20 m: todo cubierto, las tres parejas empatan en 6.
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.server import serve; serve()"
HAVE = importlib.util.find_spec("mcp") is not None
TOOLS = {"capabilities", "example", "validate", "solve", "compare", "thresholds", "alternatives"}


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-I", "-B", "-c", LAUNCH], cwd=ROOT)
    out = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = (await session.list_tools()).tools
            for name, args in calls:
                res = await session.call_tool(name, args)
                text = "".join(c.text for c in res.content if getattr(c, "text", None))
                out.append((res.isError, text))
    return listed, out


def call(name, request=None):
    args = {} if request is None else {"request": request}
    failed, text = asyncio.run(session_call([(name, args)]))[1][0]
    return failed, text


def example():
    failed, text = call("example")
    assert not failed, text
    return json.loads(text)


@unittest.skipUnless(HAVE, "falta el paquete mcp (dependencia ausente)")
class McpStdioServerTests(unittest.TestCase):
    def test_tools_are_the_seven_read_only_closed_ones(self):
        listed, _ = asyncio.run(session_call([]))
        self.assertEqual({t.name for t in listed}, TOOLS)
        for tool in listed:
            self.assertIs(tool.annotations.readOnlyHint, True, tool.name)
            self.assertIs(tool.annotations.destructiveHint, False, tool.name)
            self.assertIs(tool.annotations.openWorldHint, False, tool.name)

    def test_solve_matches_hand_oracle_and_greedy_gap(self):
        ex = example()
        self.assertEqual(ex["threshold_m"], 10)
        failed, text = call("solve", ex)
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["exact"], [["B", "C"]])
        self.assertEqual(got["optimum"], 6)
        self.assertEqual(got["greedy"], {"sites": ["A", "B"], "coverage": 5, "gap": 1})
        self.assertEqual(got["execution_kind"], "classical-exact")
        self.assertEqual(call("solve", ex)[1], text)  # misma entrada, misma salida

    def test_thresholds_rows_match_hand_oracle(self):
        failed, text = call("thresholds", {**example(), "thresholds_m": [3, 10, 20]})
        self.assertFalse(failed, text)
        rows = json.loads(text)["rows"]
        self.assertEqual([(r["threshold_m"], r["coverage"], r["optimal_pairs"]) for r in rows],
                         [(3, 4, [["A", "B"]]), (10, 6, [["B", "C"]]),
                          (20, 6, [["A", "B"], ["A", "C"], ["B", "C"]])])
        self.assertEqual([r["coverage_delta"] for r in rows], [None, 2, 0])

    def test_alternatives_gain_and_loss_match_hand_oracle(self):
        failed, text = call("alternatives", {**example(), "pair_a": ["A", "B"], "pair_b": ["B", "C"]})
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual((got["pair_a"]["coverage"], got["pair_b"]["coverage"]), (5, 6))
        self.assertEqual(got["gained"], ["greedy-trap-6"])
        self.assertEqual(got["lost"], [])
        self.assertEqual(len(got["retained"]), 5)

    def test_validate_accepts_example_and_rejects_bad_requests_without_paths(self):
        ex = example()
        failed, text = call("validate", ex)
        self.assertFalse(failed, text)
        self.assertIs(json.loads(text)["valid"], True)
        bad = [("validate", {**ex, "schema_version": 2}),
               ("validate", {**ex, "threshold_m": -1}),
               ("solve", {**ex, "extra": 1}),
               ("solve", {"schema_version": 1}),
               ("thresholds", {**ex, "thresholds_m": []}),
               ("thresholds", {**ex, "thresholds_m": [5, 5]}),
               ("thresholds", {**ex, "thresholds_m": list(range(1, 10))}),
               ("alternatives", {**ex, "pair_a": ["A", "Z"], "pair_b": ["B", "C"]})]
        for name, request in bad:
            with self.subTest(name=name, request=str(request)[:60]):
                failed, text = call(name, request)
                self.assertTrue(failed)
                self.assertNotIn("Traceback", text)
                self.assertNotIn(ROOT, text)
        self.assertEqual(json.loads(call("solve", ex)[1])["optimum"], 6)  # el servicio sigue vivo


if __name__ == "__main__":
    unittest.main()
