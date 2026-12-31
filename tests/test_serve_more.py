"""serve() de accelerator, leap, perceval, qaoa y lightning con FastMCP falso.

Comprueba registro exacto, solo lectura, stdio, y que las herramientas asincronas delegan en
runtime.execute con el nombre correcto. Sin stdio real, subprocesos, red, hardware ni proveedores.
"""

import asyncio
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

from quantum_mcp import accelerator_api, leap_api, lightning_api, perceval_api, qaoa_api


class Hints:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Server:
    last = None

    def __init__(self, name, instructions=None, log_level=None):
        self.name, self.log_level, self.fns, self.transport = name, log_level, {}, None
        Server.last = self

    def tool(self, annotations=None):
        def register(fn):
            self.fns[fn.__name__] = (fn, annotations)
            return fn
        return register

    def run(self, transport):
        self.transport = transport


def serve(module):
    fastmcp = types.ModuleType("mcp.server.fastmcp")
    fastmcp.FastMCP = Server
    mtypes = types.ModuleType("mcp.types")
    mtypes.ToolAnnotations = Hints
    fakes = {"mcp": types.ModuleType("mcp"), "mcp.server": types.ModuleType("mcp.server"),
             "mcp.server.fastmcp": fastmcp, "mcp.types": mtypes}
    Server.last = None
    with patch.dict(sys.modules, fakes):
        module.serve()
    return Server.last


# (modulo, herramientas esperadas, {herramienta asincrona: tarea del runtime})
CASES = (
    (accelerator_api, {"accelerator_capabilities", "accelerator_example", "accelerator_compare",
                       "accelerator_classify"}, {"accelerator_compare": "accelerator_compare"}),
    (leap_api, {"leap_capabilities", "leap_example", "leap_limits", "leap_compare", "leap_verify"},
     {"leap_compare": "leap_compare"}),
    (perceval_api, {"perceval_capabilities", "perceval_example", "perceval_simulate"},
     {"perceval_simulate": "perceval_simulate"}),
    (qaoa_api, {"qaoa_capabilities", "qaoa_example", "qaoa_compare"}, {"qaoa_compare": "qaoa_compare"}),
    (lightning_api, {"lightning_capabilities", "lightning_example", "lightning_compare"},
     {"lightning_compare": "lightning_compare"}),
)


class ServeMoreTests(unittest.TestCase):
    def test_registro_exacto_solo_lectura_y_stdio(self):
        for module, expected, _ in CASES:
            with self.subTest(module=module.__name__):
                server = serve(module)
                self.assertEqual(set(server.fns), expected)
                for _, hints in server.fns.values():
                    self.assertIs(hints.readOnlyHint, True)
                    self.assertIs(hints.destructiveHint, False)
                    self.assertIs(hints.openWorldHint, False)
                self.assertEqual(server.transport, "stdio")
                self.assertEqual(server.log_level, "WARNING")
                self.assertIn("Polisplexity Quantum MCP", server.name)

    def test_herramientas_asincronas_delegan_en_runtime(self):
        for module, _, delegated in CASES:
            server = serve(module)
            for tool, task in delegated.items():
                with self.subTest(module=module.__name__, tool=tool):
                    mock = AsyncMock(return_value={"ok": tool})
                    request = {"marca": tool}
                    with patch.object(module.runtime, "execute", mock):
                        result = asyncio.run(server.fns[tool][0](request))
                    self.assertEqual(result, {"ok": tool})
                    mock.assert_awaited_once_with(task, request)

    def test_control_negativo_nombre_de_tarea_distinto(self):
        """Si una herramienta delegara en otra tarea, la comprobacion lo detecta."""
        server = serve(qaoa_api)
        mock = AsyncMock(return_value={})
        with patch.object(qaoa_api.runtime, "execute", mock):
            asyncio.run(server.fns["qaoa_compare"][0]({"a": 1}))
        with self.assertRaises(AssertionError):
            mock.assert_awaited_once_with("lightning_compare", {"a": 1})

    def test_leap_verify_no_ejecuta_con_recibo_invalido(self):
        server = serve(leap_api)
        mock = AsyncMock(return_value={})
        with patch.object(leap_api.runtime, "execute", mock):
            with self.assertRaises(Exception):
                asyncio.run(server.fns["leap_verify"][0]({"receipt": "no es un recibo"}))
        mock.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
