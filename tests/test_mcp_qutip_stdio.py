"""Cliente MCP stdio real contra el servidor QuTiP (qutip_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide qutip_capabilities, qutip_example y qutip_simulate por MCP. El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio, con números escritos a mano a partir
de la solución analítica (qubit en +x, H = omega Z/2, desfase puro con L = sqrt(gamma/2) Z): x = e^(-gamma t)
cos(omega t), y = e^(-gamma t) sin(omega t), z = 0, pureza = (1 + e^(-2 gamma t))/2. No se importa la
referencia del producto. Simulación de dinámica local en CPU: sin ruido de hardware, proveedores ni red. Se omite
solo si faltan mcp o qutip 5.3.0 en este intérprete o el worker no los ve (dependencia ausente, no fallo).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.qutip_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qutip"))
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


def request(omega, gamma, times):
    return {"schema_version": 1, "omega_rad_per_us": omega, "gamma_per_us": gamma, "times_us": times}


def sim(req):
    _, out = asyncio.run(session_call([("qutip_simulate", {"request": req})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("qutip_example", {})]))
        failed, _ = sim(json.loads(out[0][1]))
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/qutip o el worker aislado no los ve en este interprete")
class McpStdioQutipTests(unittest.TestCase):
    def check_series(self, got, expected, places=7):
        for name, values in expected.items():
            self.assertEqual(len(got["series"][name]), len(values), name)
            for have, want in zip(got["series"][name], values):
                self.assertAlmostEqual(have, want, places=places, msg=name)

    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("qutip_capabilities", {})]))
        self.assertEqual(tools, {"qutip_capabilities", "qutip_example", "qutip_simulate",
                                 "qutip_relaxation", "qutip_hahn_echo", "qutip_rabi", "qutip_zeno",
                                 "qutip_leggett_garg", "qutip_path_interference",
                                 "qutip_excitation_transfer", "qutip_qubit_transfer", "qutip_adiabatic_passage", "qutip_lossy_passage", "qutip_passage_plan",
                                 "qutip_frequency_sweep", "qutip_cavity_exchange", "qutip_cavity_emission",
                                 "qutip_photon_g2", "qutip_photon_counts", "qutip_photon_detector",
                                 "qutip_ramsey_field", "qutip_thermometry", "qutip_tomography", "qutip_helstrom",
                                 "qutip_bell_witness", "qutip_fluorescence", "qutip_lifetime",
                                 "qutip_homodyne", "qutip_sideband", "qutip_wigner_origin",
                                 "qutip_fano", "qutip_double_passage", "qutip_telegraph_echo",
                                 "qutip_coherence_budget", "qutip_entanglement_swap",
                                 "qutip_bell_purification", "qutip_noisy_teleportation", "qutip_entanglement_memory",
                                 "qutip_link_window", "qutip_parallel_links",
                                 "qutip_restart_policy", "qutip_otto_cycle", "qutip_ergotropy"})
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["required_sdk"], "5.3.0")
        self.assertIs(caps["sdk_ready"], True)
        self.assertEqual(caps["time_unit"], "us")
        self.assertEqual(caps["limits"]["gamma_per_us"], [0, 5])
        self.assertEqual(caps["limits"]["points"], [2, 101])

    def test_example_precession_with_dephasing_matches_hand_values(self):
        # omega = pi, gamma = 0.5; t = 0, 0.5, 1, 1.5, 2 (ejemplo del producto)
        _, out = asyncio.run(session_call([("qutip_example", {})]))
        failed, text = sim(json.loads(out[0][1]))
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["execution_kind"], "local-dynamics")
        e = [1.0, 0.7788007831, 0.6065306597, 0.4723665527, 0.3678794412]  # e^(-0.5 t)
        self.check_series(got, {
            "x": [1.0, 0.0, -0.6065306597, 0.0, 0.3678794412],
            "y": [0.0, e[1], 0.0, -e[3], 0.0],
            "z": [0.0] * 5,
            "purity": [1.0, 0.8032653299, 0.6839397206, 0.6115651200, 0.5676676416],
            "trace": [1.0] * 5,
        })
        self.assertLessEqual(got["max_abs_error"], got["abs_tolerance"])

    def test_pure_precession_quarter_turns_without_dephasing(self):
        # omega = pi/2, gamma = 0: +x -> +y -> -x, pureza 1
        failed, text = sim(request(1.5707963267948966, 0, [0, 1, 2]))
        self.assertFalse(failed, text)
        self.check_series(json.loads(text), {
            "x": [1.0, 0.0, -1.0], "y": [0.0, 1.0, 0.0], "z": [0.0] * 3,
            "purity": [1.0] * 3, "trace": [1.0] * 3})

    def test_pure_dephasing_without_precession(self):
        # omega = 0, gamma = 1: x = e^-t, pureza (1 + e^-2t)/2
        failed, text = sim(request(0, 1, [0, 1]))
        self.assertFalse(failed, text)
        self.check_series(json.loads(text), {
            "x": [1.0, 0.3678794412], "y": [0.0, 0.0], "purity": [1.0, 0.5676676416]})

    def test_negative_omega_reverses_the_rotation(self):
        failed, text = sim(request(-1.5707963267948966, 0, [0, 1]))
        self.assertFalse(failed, text)
        self.check_series(json.loads(text), {"x": [1.0, 0.0], "y": [0.0, -1.0]})

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        ok = request(1, 0.5, [0, 1])
        bad = {
            "omega_alto": {**ok, "omega_rad_per_us": 10.5},
            "gamma_negativo": {**ok, "gamma_per_us": -0.1},
            "gamma_alto": {**ok, "gamma_per_us": 5.5},
            "tiempo_inicial_no_cero": {**ok, "times_us": [0.5, 1]},
            "tiempos_decrecientes": {**ok, "times_us": [0, 2, 1]},
            "paso_menor_a_1e-6": {**ok, "times_us": [0, 0.0000005]},
            "un_solo_punto": {**ok, "times_us": [0]},
            "102_puntos": {**ok, "times_us": [i / 20 for i in range(102)]},
            "tiempo_fuera_de_rango": {**ok, "times_us": [0, 11]},
            "campo_extra": {**ok, "extra": 1},
            "omega_booleano": {**ok, "omega_rad_per_us": True},
            "schema_2": {**ok, "schema_version": 2},
        }
        for name, req in bad.items():
            with self.subTest(case=name):
                failed, text = sim(req)
                self.assertTrue(failed, f"{name} no fue rechazado: {text}")
                low = text.lower()
                for secret in SECRETS:
                    self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
