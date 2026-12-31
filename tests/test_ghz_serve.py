"""ghz_api.serve: registro de 4 herramientas de solo lectura y ghz_verify asincrono.

FastMCP falso: no arranca stdio, ni workers, ni red, ni proveedores.
Simulacion local; no valida el SDK ni los workers reales.
"""

import asyncio
from copy import deepcopy
import sys
import types
from unittest.mock import patch

import pytest

from quantum_mcp import ghz_api as api
from test_ghz_api import envelope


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
        api.serve()
    (server,) = FakeServer.instances
    return server


NAMES = {"ghz_capabilities", "ghz_example", "ghz_compare", "ghz_verify"}


def test_registra_exactamente_las_cuatro_herramientas():
    server = serve_fake()
    assert set(server.tools) == NAMES
    assert server.transport == "stdio"
    assert server.log_level == "WARNING"
    assert "cannot prove accelerator use" in server.instructions


@pytest.mark.parametrize("name", sorted(NAMES))
def test_anotaciones_solo_lectura_sin_mundo_abierto(name):
    ann = serve_fake().tools[name][1]
    assert (ann.readOnlyHint, ann.destructiveHint, ann.openWorldHint) == (True, False, False)


def test_compare_delega_en_runtime_execute_con_su_nombre():
    fn = serve_fake().tools["ghz_compare"][0]
    llamadas = []

    async def falso(nombre, peticion):
        llamadas.append((nombre, peticion))
        return {"ok": True}

    peticion = {"schema_version": 1, "width": 3}
    with patch.object(api.runtime, "execute", falso):
        assert asyncio.run(fn(peticion)) == {"ok": True}
    assert llamadas == [("ghz_compare", peticion)]


def test_verify_repite_la_peticion_del_recibo_y_marca_verified():
    fn = serve_fake().tools["ghz_verify"][0]
    env = envelope()
    esperado = api._receipt(env)
    llamadas = []

    async def falso(nombre, peticion):
        llamadas.append((nombre, peticion))
        return dict(esperado, wall_ns=7)  # otro reloj no importa

    with patch.object(api.runtime, "execute", falso):
        out = asyncio.run(fn(env))
    assert llamadas == [("ghz_compare", {"schema_version": 1, "width": 2})]
    assert out["verified"] is True and out["wall_ns"] == 7


def test_verify_rechaza_un_resultado_fresco_que_discrepa():
    fn = serve_fake().tools["ghz_verify"][0]
    env = envelope()

    async def falso(nombre, peticion):
        return dict(api._receipt(env), max_deviation=0.0)

    with patch.object(api.runtime, "execute", falso):
        with pytest.raises(ValueError, match="differs"):
            asyncio.run(fn(env))


def test_verify_no_calcula_nada_con_un_recibo_malo():
    fn = serve_fake().tools["ghz_verify"][0]
    malo = deepcopy(envelope())
    malo["receipt"]["device"] = "GPU"
    llamadas = []

    async def falso(nombre, peticion):
        llamadas.append(nombre)
        return {}

    with patch.object(api.runtime, "execute", falso):
        with pytest.raises(ValueError):
            asyncio.run(fn(malo))
    assert llamadas == []
