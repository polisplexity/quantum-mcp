"""Cliente MCP stdio real contra el servidor Lightning (lightning_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria entrega el registro de dos rangos MPI (desplazamientos +pi/2 y -pi/2) y pide
compararlo con un cálculo serial fresco. El servidor corre en un subproceso SIN el parche de tests/conftest.py.
Oráculo propio (a mano, sin PennyLane): para ry-z, <Z> = cos(a); para pair-z (RY,RY,CNOT, Z en el cable 1),
<Z> = cos(a)cos(b). Los valores con desplazamiento se recalculan aquí con esas fórmulas y no con el módulo.
Simulación ideal local en CPU: sin MPI lanzado, proveedores ni hardware. Se omite solo si faltan mcp/pennylane
en este intérprete o el worker aislado no los ve (dependencia ausente).
"""

import asyncio
import copy
import importlib.util
import json
import sys
import unittest
from math import cos, pi, sin
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.lightning_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "pennylane", "pennylane_lightning"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
HEADER = dict(schema_version=1, mpi4py="4.1.2", pennylane="0.45.1", pennylane_lightning="0.45.0",
              mpi_vendor="Intel MPI", world_size=2, single_host=True, precision="complex128",
              device="lightning.qubit")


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


def hand(circuit, angles, sign):
    """Valores <Z> con cada ángulo desplazado sign*pi/2, por fórmula cerrada."""
    result = []
    for index in range(len(angles)):
        shifted = list(angles)
        shifted[index] += sign * pi / 2
        result.append(cos(shifted[0]) if circuit == "ry-z" else cos(shifted[0]) * cos(shifted[1]))
    return result


def hand_gradient(circuit, angles):
    if circuit == "ry-z":
        return [-sin(angles[0])]
    return [-sin(angles[0]) * cos(angles[1]), -cos(angles[0]) * sin(angles[1])]


def record(angles_by_case):
    cases = []
    for circuit, angles in angles_by_case:
        cases.append(dict(request=dict(schema_version=1, circuit=circuit, angles=angles),
                          ranks=[dict(rank=i, shift=s, values=hand(circuit, angles, s))
                                 for i, s in enumerate((1, -1))]))
    return dict(HEADER, cases=cases)


GOOD = record([("ry-z", [1.1]), ("pair-z", [0.3, -1.2])])


def compare(requests):
    return asyncio.run(session_call([("lightning_compare", {"request": r}) for r in requests]))[1]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = compare([GOOD])[0]
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/pennylane o el worker aislado no los ve en este interprete")
class McpStdioLightningTests(unittest.TestCase):
    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("lightning_capabilities", {})]))
        self.assertEqual(tools, {"lightning_capabilities", "lightning_example", "lightning_compare"})
        caps = json.loads(out[0][1])
        self.assertIs(caps["launches_mpi"], False)
        self.assertIs(caps["authenticates_origin"], False)
        self.assertEqual(caps["circuits"], ["ry-z", "pair-z"])
        self.assertEqual(caps["header"], HEADER)

    def test_example_values_match_hand_formulas(self):
        _, out = asyncio.run(session_call([("lightning_example", {})]))
        example = json.loads(out[0][1])
        self.assertEqual({k: example[k] for k in HEADER}, HEADER)
        for case in example["cases"]:
            req = case["request"]
            for rank, sign in zip(case["ranks"], (1, -1)):
                self.assertEqual(rank["shift"], sign)
                for got, want in zip(rank["values"], hand(req["circuit"], req["angles"], sign)):
                    self.assertAlmostEqual(got, want, places=9)

    def test_compare_matches_hand_gradient_and_serial_values(self):
        failed, text = compare([GOOD])[0]
        self.assertFalse(failed, text)
        res = json.loads(text)
        self.assertIs(res["physical_device"], False)
        self.assertIs(res["sampling"], False)
        self.assertIs(res["launches_mpi"], False)
        self.assertLess(res["max_abs_error"], 1e-6)
        for case, grad, serial in zip(GOOD["cases"], res["mpi_gradient"], res["serial"]):
            circuit, angles = case["request"]["circuit"], case["request"]["angles"]
            for got, want in zip(grad, hand_gradient(circuit, angles)):
                self.assertAlmostEqual(got, want, places=9)
            for got, want in zip(serial["gradient"], hand_gradient(circuit, angles)):
                self.assertAlmostEqual(got, want, places=9)
            for row, sign in zip(serial["values"], (1, -1)):
                for got, want in zip(row, hand(circuit, angles, sign)):
                    self.assertAlmostEqual(got, want, places=9)

    def test_tampered_records_rejected_without_paths(self):
        flipped = copy.deepcopy(GOOD)
        flipped["cases"][0]["ranks"][0]["values"] = [-v for v in flipped["cases"][0]["ranks"][0]["values"]]
        small = copy.deepcopy(GOOD)
        small["cases"][1]["ranks"][1]["values"][1] += 1e-3  # fuera de tolerancia
        swapped = copy.deepcopy(GOOD)
        swapped["cases"].reverse()
        ranks = copy.deepcopy(GOOD)
        ranks["cases"][0]["ranks"].reverse()
        world = dict(copy.deepcopy(GOOD), world_size=4)
        extra = dict(copy.deepcopy(GOOD), note="x")
        angle = copy.deepcopy(GOOD)
        angle["cases"][0]["request"]["angles"] = [1.1, 2.0]  # el vector de valores ya no calza
        bad = [flipped, small, swapped, ranks, world, extra, angle]
        for index, (failed, msg) in enumerate(compare(bad)):
            with self.subTest(case=index):
                self.assertTrue(failed, msg)
                self.assertFalse(any(s in msg.lower() for s in SECRETS), msg)

    def test_control_unmodified_record_still_accepted_after_rejections(self):
        small = copy.deepcopy(GOOD)
        small["cases"][0]["ranks"][1]["values"] = [0.0]
        out = compare([small, GOOD])
        self.assertTrue(out[0][0])
        self.assertFalse(out[1][0], out[1][1])


if __name__ == "__main__":
    unittest.main()
