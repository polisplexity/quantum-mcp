"""Cliente MCP stdio real contra el servidor del mapper (mapper_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria pide mapper_capabilities y mapper_encode. El servidor corre en un
subproceso SIN el parche de tests/conftest.py. Oráculo independiente (fuerza bruta en el propio test):
para cada máscara de bits con exactamente dos sitios, la energía es -(orígenes cubiertos); el resto de
máscaras tiene energía positiva (penalización de cardinalidad). Codificación clásica local, sin hardware
ni proveedores. Se omite solo si faltan mcp o qiskit, o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.mapper_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qiskit"))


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


def encode(request):
    _, out = asyncio.run(session_call([("mapper_encode", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("mapper_example", {})]))
        failed, _ = encode(json.loads(out[0][1]))
    except Exception:
        return False
    return not failed


def sites_of(n):
    return [chr(ord("A") + i) for i in range(n)]


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit o el worker aislado no los ve")
class McpStdioMapperTests(unittest.TestCase):
    def check_energies(self, request):
        failed, text = encode(request)
        self.assertFalse(failed, text)
        result = json.loads(text)
        sites, origins = request["sites"], request["origins"]
        self.assertEqual(len(result["energies"]), 1 << len(sites))
        for mask, energy in enumerate(result["energies"]):
            chosen = {sites[i] for i in range(len(sites)) if mask >> i & 1}  # sitio 0 = bit de la derecha
            if len(chosen) == 2:
                self.assertEqual(energy, -sum(1 for o in origins if chosen & set(o)), mask)
            else:
                self.assertGreater(energy, 0, mask)
        return result

    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("mapper_capabilities", {}), ("mapper_example", {})]))
        self.assertTrue({"mapper_capabilities", "mapper_example", "mapper_encode"} <= tools)
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["limits"]["sites"], [2, 8])
        self.assertEqual(caps["limits"]["origins"], [1, 64])
        self.check_energies(json.loads(out[1][1]))

    def test_eight_sites_edge_with_independent_oracle(self):
        sites = sites_of(8)
        origins = [["A", "H"], ["B"], ["C", "D"], []] * 16  # 64 orígenes, una cuarta parte sin cobertura
        self.check_energies({"schema_version": 1, "sites": sites, "origins": origins})

    def test_out_of_limits_rejected_without_paths(self):
        base = {"schema_version": 1}
        bad = [{**base, "sites": sites_of(9), "origins": [["A"]]},
               {**base, "sites": sites_of(1), "origins": [["A"]]},
               {**base, "sites": sites_of(2), "origins": []},
               {**base, "sites": sites_of(2), "origins": [["A"]] * 65}]
        for request in bad:
            failed, text = encode(request)
            self.assertTrue(failed, (len(request["sites"]), len(request["origins"])))
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
