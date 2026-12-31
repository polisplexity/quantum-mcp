"""runtime_sampler.serve registra solo sus 3 herramientas locales, de solo lectura.

FastMCP falso: no arranca stdio, ni subprocesos, ni red, ni proveedores.
Simulación local; no valida el SDK ni los workers reales.
"""

import asyncio
import sys
import types
from unittest.mock import patch

import pytest

from quantum_mcp import runtime, runtime_sampler


class FakeAnnotations:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeServer:
    instances = []

    def __init__(self, name, instructions=None, log_level=None):
        self.name, self.instructions, self.log_level = name, instructions, log_level
        self.tools, self.transport = {}, None
        FakeServer.instances.append(self)

    def tool(self, annotations=None):
        def register(fn):
            assert fn.__name__ not in self.tools
            self.tools[fn.__name__] = (fn, annotations)
            return fn
        return register

    def run(self, transport):
        self.transport = transport


def serve_fake():
    FakeServer.instances.clear()
    fastmcp = types.ModuleType("mcp.server.fastmcp")
    fastmcp.FastMCP = FakeServer
    mtypes = types.ModuleType("mcp.types")
    mtypes.ToolAnnotations = FakeAnnotations
    fakes = {"mcp": types.ModuleType("mcp"), "mcp.server": types.ModuleType("mcp.server"),
             "mcp.server.fastmcp": fastmcp, "mcp.types": mtypes}
    with patch.dict(sys.modules, fakes):
        runtime_sampler.serve()
    (server,) = FakeServer.instances
    return server


def test_registra_exactamente_las_tres_herramientas():
    server = serve_fake()
    assert set(server.tools) == {"runtime_capabilities", "runtime_example", "runtime_sample"}
    assert server.transport == "stdio"
    assert server.log_level == "WARNING"
    assert "local Aer CPU only" in server.instructions


@pytest.mark.parametrize("name", ["runtime_capabilities", "runtime_example", "runtime_sample"])
def test_anotaciones_solo_lectura_sin_mundo_abierto(name):
    ann = serve_fake().tools[name][1]
    assert ann.readOnlyHint is True
    assert ann.destructiveHint is False
    assert ann.openWorldHint is False


def test_runtime_sample_delega_en_runtime_execute_con_su_nombre():
    fn = serve_fake().tools["runtime_sample"][0]
    llamadas = []

    async def falso(nombre, peticion):
        llamadas.append((nombre, peticion))
        return {"ok": True}

    peticion = {"circuit": "x"}
    with patch.object(runtime, "execute", falso):
        assert asyncio.run(fn(peticion)) == {"ok": True}
    assert llamadas == [("runtime_sample", peticion)]


def test_las_funciones_registradas_son_las_del_modulo_salvo_sample():
    tools = serve_fake().tools
    assert tools["runtime_capabilities"][0] is runtime_sampler.runtime_capabilities
    assert tools["runtime_example"][0] is runtime_sampler.runtime_example
