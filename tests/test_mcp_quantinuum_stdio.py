"""Cliente MCP stdio real contra el servidor quantinuum (serve) y el worker aislado con pytket real.

Vía de uso real: la persona usuaria llama quantinuum_compile por MCP. X(0),X(1),X(1) (defecto de 147)
debe dar '10'; X(0) solo se rechaza con mensaje claro (validación de entrada, no fallo de compilación).
Oráculo escrito a mano (paridad de X por qubit, q0 a la izquierda). Simulación local, sin proveedores ni
hardware. Se omite solo si faltan mcp o pytket en este intérprete o el worker no los ve (dependencia).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.quantinuum_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "pytket"))


def request(targets, level=2):
    return {"schema_version": 1, "qubits": 2, "level": level,
            "gates": [{"type": "x", "target": t} for t in targets]}


async def call(targets, level=2, tool="quantinuum_compile"):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            res = await session.call_tool(tool, {"request": request(targets, level)})
            text = "".join(c.text for c in res.content if getattr(c, "text", None))
            return tools, res.isError, text


def sees_worker():
    if not HAVE:
        return False
    try:
        _, err, _ = asyncio.run(call([0, 1], 0))
    except Exception:
        return False
    return not err


@unittest.skipUnless(sees_worker(), "faltan mcp/pytket o el worker aislado no los ve en este interprete")
class McpStdioCompileTests(unittest.TestCase):
    def test_x0_x1_x1_da_10_en_todos_los_niveles(self):
        for level in (0, 1, 2):
            with self.subTest(level=level):
                tools, err, text = asyncio.run(call([0, 1, 1], level))
                self.assertIn("quantinuum_compile", tools)
                self.assertFalse(err, text)
                out = json.loads(text)
                self.assertAlmostEqual(out["reference"]["10"], 1.0, places=9)
                self.assertLess(out["reference"]["01"], 1e-9)  # control negativo: q0 a la izquierda
                self.assertLess(out["independent_error"], 1e-9)

    def test_x0_solo_se_rechaza_con_mensaje_de_validacion_sin_rutas(self):
        _, err, text = asyncio.run(call([0]))
        self.assertTrue(err)
        self.assertIn("Use every declared qubit", text)
        self.assertNotIn("Traceback", text)
        self.assertNotIn(ROOT, text)

    def test_emulate_x0_x1_x1_por_mcp_da_solo_10_con_pecos(self):
        # Emulacion PECOS por cliente MCP: X cancelada; todos los disparos deben caer en '10'.
        for level in (0, 1, 2):
            with self.subTest(level=level):
                _, err, text = asyncio.run(call([0, 1, 1], level, "quantinuum_emulate"))
                self.assertFalse(err, text)
                out = json.loads(text)
                self.assertEqual(out["engine"], "PECOS")
                # oraculo a mano: todo en '10'; '01' (q0 a la derecha) y el resto en cero (control negativo)
                self.assertEqual(out["counts"], {"00": 0, "01": 0, "10": out["shots"], "11": 0})
                self.assertNotIn("Traceback", text)

    def test_emulate_x0_solo_se_rechaza_sin_rutas(self):
        _, err, text = asyncio.run(call([0], 2, "quantinuum_emulate"))
        self.assertTrue(err)
        self.assertIn("Use every declared qubit", text)
        self.assertNotIn(ROOT, text)


async def reconcile(events, receipt=None):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            req = {"schema_version": 1, "events": events, "receipt": receipt}
            res = await session.call_tool("quantinuum_reconcile", {"request": req})
            return res.isError, "".join(c.text for c in res.content if getattr(c, "text", None))


@unittest.skipUnless(HAVE, "faltan mcp/pytket en este interprete")
class McpStdioReconcileTests(unittest.TestCase):
    """quantinuum_reconcile por cliente MCP: repeticion sintetica de estados, sin tarea remota (fixture)."""

    def test_fallo_sin_recoleccion_no_entrega_nada(self):
        err, text = asyncio.run(reconcile(["queued", "running", "failed"]))
        self.assertFalse(err, text)
        out = json.loads(text)
        # oraculo a mano: estado final failed, sin intentos de recoleccion, sin artefacto
        self.assertEqual((out["state"], out["deliveries"], out["duplicates"], out["unavailable"]),
                         ("failed", 0, 0, 0))
        self.assertIsNone(out["compiled_sha256"])
        self.assertTrue(out["offline_fixture"])
        self.assertFalse(out["physical_device"])
        self.assertFalse(out["persistent"])

    def test_recolecciones_tras_fallo_cuentan_como_no_disponibles(self):
        err, text = asyncio.run(reconcile(["queued", "running", "failed", "collect", "collect"]))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["state"], out["deliveries"], out["unavailable"]), ("failed", 0, 2))
        self.assertIsNone(out["compiled_sha256"])

    def test_interrupcion_y_reanudacion_llegan_a_cancelado(self):
        err, text = asyncio.run(reconcile(["queued", "running", "interrupted", "running", "cancelled"]))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["state"], "cancelled")

    def test_negativos_se_rechazan_sin_rutas_ni_traza(self):
        casos = {
            "transicion ilegal": (["queued", "completed"], None),
            "no empieza en queued": (["running"], None),
            "tercera recoleccion": (["queued", "running", "failed", "collect", "collect", "collect"], None),
            "evento tras recoleccion": (["queued", "running", "collect", "completed"], None),
            "completado sin recibo": (["queued", "running", "completed"], None),
            "recibo en estado no completado": (["queued", "running", "failed"], {"wall_ns": 1}),
        }
        for nombre, (events, receipt) in casos.items():
            with self.subTest(caso=nombre):
                err, text = asyncio.run(reconcile(events, receipt))
                self.assertTrue(err, text)
                self.assertNotIn("Traceback", text)
                self.assertNotIn(ROOT, text)


@unittest.skipUnless(sees_worker(), "faltan mcp/pytket o el worker aislado no los ve en este interprete")
class McpStdioCompletedReceiptTests(unittest.TestCase):
    """Camino completed por MCP: quantinuum_compile -> recibo -> quantinuum_reconcile (simulacion local)."""

    @classmethod
    def setUpClass(cls):
        _, err, text = asyncio.run(call([0, 1, 1], 2))
        assert not err, text
        cls.receipt = json.loads(text)

    def test_recibo_real_se_entrega_una_vez_y_una_recoleccion_es_duplicado(self):
        eventos = ["queued", "running", "completed", "collect", "collect"]
        err, text = asyncio.run(reconcile(eventos, self.receipt))
        self.assertFalse(err, text)
        out = json.loads(text)
        # oraculo a mano: 1 entrega, 1 duplicado, el hash es el del artefacto compilado por MCP
        self.assertEqual((out["state"], out["deliveries"], out["duplicates"], out["unavailable"]),
                         ("completed", 1, 1, 0))
        self.assertEqual(out["compiled_sha256"], self.receipt["compiled_sha256"])
        self.assertFalse(out["physical_device"])

    def test_completado_sin_recoleccion_no_entrega(self):
        err, text = asyncio.run(reconcile(["queued", "running", "completed"], self.receipt))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual((out["deliveries"], out["unavailable"]), (0, 0))
        self.assertIsNone(out["compiled_sha256"])

    def test_recibos_alterados_se_rechazan_sin_rutas(self):
        eventos = ["queued", "running", "completed", "collect"]
        base = self.receipt

        def con(**cambios):
            return {**base, **cambios}
        casos = {
            "probabilidades alteradas": con(probabilities={**base["probabilities"], "10": 0.5, "11": 0.5}),
            "wall_ns cero": con(wall_ns=0),
            "hash compilado cambiado": con(compiled_sha256="0" * 64),
            "peticion cambiada": con(request={**base["request"], "gates": base["request"]["gates"][:1]}),
            "dispositivo fisico": con(physical_device=True),
        }
        for nombre, recibo in casos.items():
            with self.subTest(caso=nombre):
                err, text = asyncio.run(reconcile(eventos, recibo))
                self.assertTrue(err, text)
                self.assertNotIn("Traceback", text)
                self.assertNotIn(ROOT, text)


if __name__ == "__main__":
    unittest.main()
