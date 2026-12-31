"""serve() de los módulos *_api registra solo las herramientas documentadas, de solo lectura.

Usa un FastMCP falso: no arranca stdio, ni subprocesos, ni red, ni proveedores.
"""

import sys
import types
import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api, cirq_api, qasm_api, qsim_api


class FakeAnnotations:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeServer:
    instances = []

    def __init__(self, name, instructions=None, log_level=None):
        self.name, self.instructions, self.log_level = name, instructions, log_level
        self.tools, self.transport = [], None
        FakeServer.instances.append(self)

    def tool(self, annotations=None):
        def register(fn):
            self.tools.append((fn.__name__, annotations))
            return fn
        return register

    def run(self, transport):
        self.transport = transport


def serve_with_fakes(module):
    FakeServer.instances.clear()
    fastmcp = types.ModuleType("mcp.server.fastmcp")
    fastmcp.FastMCP = FakeServer
    mtypes = types.ModuleType("mcp.types")
    mtypes.ToolAnnotations = FakeAnnotations
    fakes = {"mcp": types.ModuleType("mcp"), "mcp.server": types.ModuleType("mcp.server"),
             "mcp.server.fastmcp": fastmcp, "mcp.types": mtypes}
    with patch.dict(sys.modules, fakes):
        module.serve()
    (server,) = FakeServer.instances
    return server


class ServeRegistrationTests(unittest.TestCase):
    CASES = (
        (qasm_api, {"qasm_capabilities", "qasm_example", "qasm_export", "qasm_import"}),
        (qsim_api, {"qsim_capabilities", "qsim_example", "qsim_profile"}),
        (cirq_api, {"cirq_capabilities", "cirq_example", "cirq_simulate"}),
    )

    def test_tools_are_exactly_the_documented_ones_and_read_only(self):
        for module, expected in self.CASES:
            with self.subTest(module=module.__name__):
                server = serve_with_fakes(module)
                self.assertEqual({n for n, _ in server.tools}, expected)
                self.assertEqual(len(server.tools), len(expected))
                for _, hints in server.tools:
                    self.assertTrue(hints.readOnlyHint)
                    self.assertFalse(hints.destructiveHint)
                    self.assertFalse(hints.openWorldHint)
                self.assertEqual(server.transport, "stdio")
                self.assertEqual(server.log_level, "WARNING")
                self.assertIn("Polisplexity Quantum MCP", server.name)

    def test_circuit_api_serve_if_present(self):
        if not hasattr(circuit_api, "serve"):
            self.skipTest("circuit_api no define serve")
        server = serve_with_fakes(circuit_api)
        self.assertEqual(server.transport, "stdio")
        for _, hints in server.tools:
            self.assertTrue(hints.readOnlyHint)


if __name__ == "__main__":
    unittest.main()
