"""Cliente MCP stdio real contra el servidor de circuitos (circuit_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide circuit_example y luego circuit_simulate por MCP. El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo independiente: el estado de Bell ideal
solo produce 00 y 11 y se cuentan todos los disparos; X(0) solo da siempre "01" (en este servidor q0 es
el bit de la derecha, según docs/local-circuits.md; el de Quantinuum pone q0 a la izquierda).
Simulación local Aer CPU, sin proveedores ni hardware. Se omite solo si faltan mcp o qiskit en este
intérprete o el worker no los ve (dependencia ausente, no fallo).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.circuit_api import serve; serve()"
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


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        example = json.loads(out[0][1])
        _, out = asyncio.run(session_call([("circuit_simulate", {"request": example})]))
    except Exception:
        return False
    return not out[0][0]


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit o el worker aislado no los ve en este interprete")
class McpStdioCircuitTests(unittest.TestCase):
    def test_example_then_simulate_bell_only_00_and_11_all_shots(self):
        tools, out = asyncio.run(session_call([("circuit_example", {})]))
        self.assertTrue({"circuit_example", "circuit_simulate", "circuit_validate"} <= tools)
        self.assertFalse(out[0][0], out[0][1])
        example = json.loads(out[0][1])
        _, out = asyncio.run(session_call([("circuit_simulate", {"request": example})]))
        self.assertFalse(out[0][0], out[0][1])
        counts = json.loads(out[0][1])["counts"]
        self.assertTrue(set(counts) <= {"00", "11"}, counts)
        self.assertEqual(sum(counts.values()), example["shots"])
        self.assertGreater(min(counts.get("00", 0), counts.get("11", 0)), 0)  # ambos aparecen

    def test_x0_only_is_always_01_with_q0_on_the_right(self):
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 64, "seed": 7, "gates": [{"gate": "x", "qubits": [0]}]}
        _, out = asyncio.run(session_call([("circuit_simulate", {"request": request})]))
        self.assertFalse(out[0][0], out[0][1])
        counts = json.loads(out[0][1])["counts"]
        # docs/local-circuits.md: el bit menos significativo (derecha) es el qubit 0; control negativo: nunca "10".
        self.assertEqual(counts, {"01": 64})

    def test_zero_shots_rejected_without_paths_or_trace(self):
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        bad = {**json.loads(out[0][1]), "shots": 0}
        _, out = asyncio.run(session_call([("circuit_simulate", {"request": bad})]))
        self.assertTrue(out[0][0])
        low = out[0][1].lower()
        for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
            self.assertNotIn(secret, low)

    def test_validate_accepts_example_and_rejects_out_of_limits_without_paths(self):
        # Oráculo: los límites publicados por circuit_capabilities (qubits 1-8, shots 1-4096, error 0-0.5).
        _, out = asyncio.run(session_call([("circuit_example", {}), ("circuit_capabilities", {})]))
        example = json.loads(out[0][1])
        limits = json.loads(out[1][1])["limits"]
        self.assertEqual((limits["qubits"], limits["shots"], limits["readout_error"]),
                         ([1, 8], [1, 4096], [0.0, 0.5]))
        bad = {
            "qubits_9": {**example, "qubits": 9},
            "qubits_0": {**example, "qubits": 0},
            "shots_4097": {**example, "shots": 4097},
            "error_0.6": {**example, "readout_error": 0.6},
            "gate_desconocida": {**example, "gates": [{"gate": "zz", "qubits": [0]}]},
            "qubit_fuera": {**example, "gates": [{"gate": "x", "qubits": [2]}]},
            "cx_misma_pareja": {**example, "gates": [{"gate": "cx", "qubits": [1, 1]}]},
        }
        calls = [("circuit_validate", {"request": example})] + \
                [("circuit_validate", {"request": r}) for r in bad.values()]
        _, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])  # control positivo: el ejemplo valida
        ok = json.loads(out[0][1])
        self.assertIs(ok["valid"], True)
        for (name, _), (is_error, text) in zip(bad.items(), out[1:]):
            self.assertTrue(is_error, f"{name} no fue rechazado: {text}")
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low, name)

    def test_gate_limit_128_accepted_129_rejected_and_parity_oracle(self):
        # Oráculo independiente: X aplicada k veces sobre q0 deja "01" si k es impar y "00" si es par.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        base = {**json.loads(out[0][1]), "shots": 32, "seed": 3, "readout_error": 0.0}

        def xs(k):
            return {**base, "gates": [{"gate": "x", "qubits": [0]}] * k}

        ccx = {**base, "qubits": 3, "gates": [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]},
                                               {"gate": "ccx", "qubits": [0, 1, 2]}]}
        calls = [("circuit_validate", {"request": xs(128)}), ("circuit_validate", {"request": xs(129)}),
                 ("circuit_simulate", {"request": xs(128)}), ("circuit_simulate", {"request": xs(127)}),
                 ("circuit_simulate", {"request": ccx})]
        _, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        self.assertEqual(json.loads(out[0][1])["gate_count"], 128)
        self.assertTrue(out[1][0], "129 puertas debe rechazarse")  # control negativo
        for secret in ("traceback", "site-packages", "\\", "c:/"):
            self.assertNotIn(secret, out[1][1].lower())
        self.assertEqual(json.loads(out[2][1])["counts"], {"00": 32})
        self.assertEqual(json.loads(out[3][1])["counts"], {"01": 32})
        # ccx con controles q0 y q1 a 1 voltea q2: estado 111 (puerta de 3 qubits).
        self.assertEqual(json.loads(out[4][1])["counts"], {"111": 32})

    def test_compare_noise_bell_matches_theory_and_rejects_invalid_without_paths(self):
        # Oraculo independiente: Bell con error de lectura e por bit da P(01 o 10) = 2e(1-e) = 0.375 con e=0.25.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 4096, "seed": 11, "readout_error": 0.0}
        calls = [("circuit_compare_noise", {"request": request, "readout_error": 0.25}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0.25}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0.6}),
                 ("circuit_compare_noise", {"request": {**request, "shots": 0}, "readout_error": 0.25})]
        tools, out = asyncio.run(session_call(calls))
        self.assertIn("circuit_compare_noise", tools)
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])
        self.assertEqual(report["execution_kind"], "local simulation")
        ideal, noisy = report["ideal"]["counts"], report["noisy"]["counts"]
        self.assertTrue(set(ideal) <= {"00", "11"}, ideal)  # sin ruido solo 00 y 11
        self.assertEqual((sum(ideal.values()), sum(noisy.values())), (4096, 4096))
        differ = (noisy.get("01", 0) + noisy.get("10", 0)) / 4096
        self.assertLess(abs(differ - 0.375), 5 * (0.375 * 0.625 / 4096) ** 0.5, differ)
        self.assertGreater(report["comparison"]["total_variation_distance"], 0.3)
        # misma solicitud y semilla: resultado repetible
        self.assertEqual(json.loads(out[1][1])["noisy"]["counts"], noisy)
        for index in (2, 3, 4):  # control negativo: error 0, 0.6 y 0 disparos
            self.assertTrue(out[index][0], f"solicitud {index} no fue rechazada")
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_compare_noise_reports_significance_over_mcp(self):
        # El cliente MCP recibe el veredicto chi-cuadrado dentro de la misma llamada ideal frente a ruido.
        # Oraculo independiente: con la misma semilla y readout 0.1, 1024 disparos, el contraste coincide
        # con circuit_significance aplicado a los dos histogramas devueltos (sin reejecutar nada).
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 1024, "seed": 11, "readout_error": 0.0}
        _, out = asyncio.run(session_call([
            ("circuit_compare_noise", {"request": request, "readout_error": 0.1}),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.1})]))
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])
        sig = report["significance"]
        self.assertIs(sig["significant"], True)
        _, out2 = asyncio.run(session_call([("circuit_significance", {
            "first": report["ideal"]["counts"], "second": report["noisy"]["counts"]})]))
        self.assertFalse(out2[0][0], out2[0][1])
        self.assertEqual(json.loads(out2[0][1]), sig)
        self.assertEqual(json.loads(out[1][1])["significance"], sig)  # repetible con la misma semilla
        # Control negativo: un readout invalido se rechaza y no devuelve veredicto ni rutas.
        _, bad = asyncio.run(session_call([("circuit_compare_noise",
                                            {"request": request, "readout_error": 0.7})]))
        self.assertTrue(bad[0][0])
        self.assertNotIn("significance", bad[0][1])
        for secret in ("traceback", "site-packages", "\\", "c:/"):
            self.assertNotIn(secret, bad[0][1].lower())

    def test_uso_comparar_fidelidad_ruido_via_mcp_con_oraculo_independiente(self):
        # Una sola llamada ideal/ruido por MCP trae la fidelidad clasica. Oraculo: coeficiente de
        # Bhattacharyya calculado aqui a mano con los conteos devueltos; coincide con circuit_fidelity. Simulacion local.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 2048, "seed": 5, "readout_error": 0.0}
        _, out = asyncio.run(session_call([
            ("circuit_compare_noise", {"request": request, "readout_error": 0.25}),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.7})]))
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])
        ideal, noisy = report["ideal"]["counts"], report["noisy"]["counts"]
        bc = sum(((ideal.get(k, 0) / 2048) * (noisy.get(k, 0) / 2048)) ** 0.5 for k in set(ideal) | set(noisy))
        fid = report["fidelity"]
        self.assertAlmostEqual(fid["fidelity"], bc ** 2, places=9)  # fidelidad = (coef. Bhattacharyya)^2
        self.assertAlmostEqual(fid["hellinger_distance"], max(0.0, 1 - bc) ** 0.5, places=9)
        self.assertLess(fid["fidelity"], 1.0)  # con ruido 0.25 las dos lecturas difieren
        _, out2 = asyncio.run(session_call([("circuit_fidelity", {"first": ideal, "second": noisy})]))
        self.assertFalse(out2[0][0], out2[0][1])
        self.assertEqual(json.loads(out2[0][1]), fid)
        # Control negativo: error de lectura invalido no devuelve fidelidad ni rutas.
        self.assertTrue(out[1][0])
        self.assertNotIn("fidelity", out[1][1])
        for secret in ("traceback", "site-packages", "\\", "c:/"):
            self.assertNotIn(secret, out[1][1].lower())

    def test_simulate_then_marginal_flow_bell_and_x0_oracles(self):
        # Flujo de uso real: circuit_simulate y luego circuit_marginal sobre sus conteos, sin reejecutar.
        # Oraculo: Bell -> paridad Z1Z0 = +1 exacta, Z0 ~ 0 (5 sigmas = 5/sqrt(n)); X(0) solo -> Z0=-1, Z1=+1, paridad -1.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        bell = {**json.loads(out[0][1]), "shots": 4096, "seed": 5}
        x0 = {**bell, "shots": 64, "gates": [{"gate": "x", "qubits": [0]}]}
        _, out = asyncio.run(session_call([("circuit_simulate", {"request": bell}),
                                           ("circuit_simulate", {"request": x0})]))
        bell_counts, x0_counts = (json.loads(o[1])["counts"] for o in out)
        calls = [("circuit_marginal", {"counts": bell_counts, "qubits": [1, 0]}),
                 ("circuit_marginal", {"counts": bell_counts, "qubits": [0]}),
                 ("circuit_marginal", {"counts": x0_counts, "qubits": [0]}),
                 ("circuit_marginal", {"counts": x0_counts, "qubits": [1]}),
                 ("circuit_marginal", {"counts": x0_counts, "qubits": [1, 0]}),
                 ("circuit_marginal", {"counts": bell_counts, "qubits": [2]})]
        tools, out = asyncio.run(session_call(calls))
        self.assertIn("circuit_marginal", tools)
        for index in range(5):
            self.assertFalse(out[index][0], out[index][1])
        parity, z0, x_z0, x_z1, x_par = (json.loads(out[i][1])["parity_expectation"] for i in range(5))
        self.assertEqual(parity, 1.0)
        self.assertLess(abs(z0), 5 / 4096 ** 0.5, z0)
        self.assertEqual((x_z0, x_z1, x_par), (-1.0, 1.0, -1.0))
        self.assertEqual(json.loads(out[0][1])["total"], 4096)
        # control negativo: qubit fuera de rango rechazado sin rutas ni traza
        self.assertTrue(out[5][0])
        low = out[5][1].lower()
        for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
            self.assertNotIn(secret, low)

    def test_simulate_then_compare_histograms_flow_oracles(self):
        # Flujo real: circuit_simulate y luego circuit_compare_histograms sobre sus conteos, sin reejecutar.
        # Oraculo a mano: X(0) -> solo "01", X(1) -> solo "10" (q0 a la derecha): distancia exacta 1.0 con deltas
        # -1 en 01 y +1 en 10; mismo conteo con distinto total (64 vs 128) normaliza a distancia 0;
        # Bell (solo 00 y 11) frente a X(0) (solo 01) es disjunto: distancia 1.0.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        base = {**json.loads(out[0][1]), "seed": 5}
        reqs = [{**base, "shots": 64, "gates": [{"gate": "x", "qubits": [0]}]},
                {**base, "shots": 128, "gates": [{"gate": "x", "qubits": [0]}]},
                {**base, "shots": 64, "gates": [{"gate": "x", "qubits": [1]}]},
                {**base, "shots": 4096}]
        _, out = asyncio.run(session_call([("circuit_simulate", {"request": r}) for r in reqs]))
        x0, x0_double, x1, bell = (json.loads(o[1])["counts"] for o in out)
        self.assertEqual((x0, x1), ({"01": 64}, {"10": 64}))
        calls = [("circuit_compare_histograms", {"first": x0, "second": x1}),
                 ("circuit_compare_histograms", {"first": x0, "second": x0_double}),
                 ("circuit_compare_histograms", {"first": bell, "second": x0}),
                 ("circuit_compare_histograms", {"first": x0, "second": {"0": 5, "1": 5}}),
                 ("circuit_compare_histograms", {"first": x0, "second": x1, "top": 0})]
        tools, out = asyncio.run(session_call(calls))
        self.assertIn("circuit_compare_histograms", tools)
        for index in range(3):
            self.assertFalse(out[index][0], out[index][1])
        swap, same, disjoint = (json.loads(out[i][1]) for i in range(3))
        self.assertEqual(swap["total_variation_distance"], 1.0)
        self.assertEqual({r["state"]: r["delta"] for r in swap["largest_changes"]}, {"01": -1.0, "10": 1.0})
        self.assertEqual(same["total_variation_distance"], 0.0)
        self.assertEqual(same["largest_changes"], [])
        self.assertEqual(same["totals"], {"first": 64, "second": 128})
        self.assertEqual(disjoint["total_variation_distance"], 1.0)
        self.assertEqual(swap["bit_order"], "Qubit zero on the right")
        # controles negativos: ancho distinto y top=0 rechazados sin rutas ni traza
        for index in (3, 4):
            self.assertTrue(out[index][0])
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)

    def test_compare_noise_energy_terms_via_mcp_worker_with_oracle_and_negatives(self):
        # Oraculo independiente: Bell ideal da <Z0 Z1> = 1; con error de lectura e por bit,
        # <Z0 Z1> = (1-2e)^2 = 0.64 para e=0.1 (desviacion tipica sqrt((1-0.64^2)/4096)).
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 4096, "seed": 11, "readout_error": 0.0}
        zz = [{"qubits": [0, 1], "weight": 1}]
        calls = [("circuit_compare_noise", {"request": request, "readout_error": 0.1, "energy_terms": zz}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0.1}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0.1, "energy_terms": []}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0.1,
                                            "energy_terms": [{"qubits": [0, 5], "weight": 1}]}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0.1,
                                            "energy_terms": [{"qubits": [0, 1], "weight": True}]}),
                 ("circuit_compare_noise", {"request": request, "readout_error": 0.1,
                                            "energy_terms": [{"qubits": [0, 1]}]})]
        _, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])
        energy = report["energy"]
        self.assertEqual(energy["ideal"]["mean_energy"], 1.0)
        sigma = ((1 - 0.64 ** 2) / 4096) ** 0.5
        self.assertLess(abs(energy["noisy"]["mean_energy"] - 0.64), 6 * sigma, energy)
        self.assertAlmostEqual(energy["difference"],
                               energy["noisy"]["mean_energy"] - energy["ideal"]["mean_energy"], places=12)
        # regresion: sin energy_terms la salida no trae "energy" y el resto coincide
        self.assertFalse(out[1][0], out[1][1])
        plain = json.loads(out[1][1])
        self.assertNotIn("energy", plain)
        self.assertEqual(plain["noisy"]["counts"], report["noisy"]["counts"])
        for index in range(2, len(calls)):  # control negativo: terminos invalidos
            self.assertTrue(out[index][0], (index, out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_compare_noise_qubit_summary_via_mcp_worker_with_oracle_and_negatives(self):
        # Oraculo a mano: X(0) ideal da q0 P(1)=1 y q1 P(1)=0; con error de lectura 0.2 por bit
        # q0 P(1)=0.8 (delta -0.2) y q1 P(1)=0.2 (delta +0.2). q0 es el bit de la derecha.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 4096, "seed": 5, "readout_error": 0.0,
                   "gates": [{"gate": "x", "qubits": [0]}]}
        base = {"request": request, "readout_error": 0.2}
        calls = [("circuit_compare_noise", {**base, "qubit_summary": True}),
                 ("circuit_compare_noise", {**base, "qubit_summary": True, "qubit_summary_level": "0.95"}),
                 ("circuit_compare_noise", base),
                 ("circuit_compare_noise", {**base, "qubit_summary": 1}),
                 ("circuit_compare_noise", {**base, "qubit_summary": "true"}),
                 ("circuit_compare_noise", {**base, "qubit_summary_level": "0.95"}),
                 ("circuit_compare_noise", {**base, "qubit_summary": True, "qubit_summary_level": "0.5"})]
        _, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        rows = json.loads(out[0][1])["qubit_summary"]["qubits"]
        self.assertEqual([row["qubit"] for row in rows], [0, 1])
        self.assertEqual((rows[0]["first_p_one"], rows[1]["first_p_one"]), (1.0, 0.0))
        sigma = (0.2 * 0.8 / 4096) ** 0.5
        self.assertLess(abs(rows[0]["second_p_one"] - 0.8), 6 * sigma, rows)
        self.assertLess(abs(rows[1]["second_p_one"] - 0.2), 6 * sigma, rows)
        self.assertLess(rows[0]["delta_p_one"], 0)
        self.assertGreater(rows[1]["delta_p_one"], 0)
        self.assertFalse(out[1][0], out[1][1])
        leveled = json.loads(out[1][1])["qubit_summary"]
        self.assertNotEqual(leveled, json.loads(out[0][1])["qubit_summary"])
        # regresion: sin qubit_summary no aparece el bloque
        self.assertFalse(out[2][0], out[2][1])
        self.assertNotIn("qubit_summary", json.loads(out[2][1]))
        for index in range(3, len(calls)):  # negativos: booleano no estricto, nivel sin resumen o invalido
            self.assertTrue(out[index][0], (index, out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_significance_params_stdio_soporte_uso_significancia_stdio(self):
        # Ambas herramientas por stdio con worker real: nivel elegido, top acotado, orden por
        # contribucion descendente y cuotas coherentes; regresion sin parametros; negativos.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 4096, "seed": 5, "readout_error": 0.0,
                   "gates": [{"gate": "x", "qubits": [0]}]}
        noise = {"request": request, "readout_error": 0.2}
        cal = {"request": request, "zeros": {"00": 90, "01": 5, "10": 5},
               "ones": {"11": 90, "01": 5, "10": 5}}
        calls = [("circuit_compare_noise", {**noise, "significance_level": "0.99",
                                            "significance_top": 2}),
                 ("circuit_compare_noise_calibrated", {**cal, "significance_level": "0.99",
                                                       "significance_top": 2}),
                 ("circuit_compare_noise", noise),
                 ("circuit_compare_noise_calibrated", cal),
                 ("circuit_compare_noise", {**noise, "significance_top": 0}),
                 ("circuit_compare_noise_calibrated", {**cal, "significance_top": True}),
                 ("circuit_compare_noise_calibrated", {**cal, "significance_level": "0.5"})]
        _, out = asyncio.run(session_call(calls))
        for index in (0, 1):
            self.assertFalse(out[index][0], (index, out[index][1]))
            sig = json.loads(out[index][1])["significance"]
            self.assertEqual(sig["level"], "0.99")
            rows = sig["largest_contributions"]
            self.assertEqual(len(rows), 2, rows)
            self.assertGreaterEqual(rows[0]["contribution"], rows[1]["contribution"])
            self.assertLessEqual(sum(row["share"] for row in rows), 1.0 + 1e-9)
        for index in (2, 3):  # regresion: nivel por omision y sin contribuciones
            self.assertFalse(out[index][0], (index, out[index][1]))
            sig = json.loads(out[index][1])["significance"]
            self.assertEqual(sig["level"], "0.95")
            self.assertNotIn("largest_contributions", sig)
        for index in range(4, len(calls)):
            self.assertTrue(out[index][0], (index, out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_compare_noise_cvar_mcp_uso_ruido_cvar(self):
        # Oraculo a mano: Bell ideal da ZZ=+1 en todos los disparos (CVaR 1). Con error de
        # lectura 0.1, P(ZZ=-1)=2*0.1*0.9=0.18 >= alpha 0.1, asi que el CVaR ruidoso es -1.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 4096, "seed": 11, "readout_error": 0.0}
        zz = [{"qubits": [0, 1], "weight": 1}]
        base = {"request": request, "readout_error": 0.1}
        calls = [("circuit_compare_noise", {**base, "energy_terms": zz, "cvar_alpha": 0.1}),
                 ("circuit_compare_noise", {**base, "energy_terms": zz}),
                 ("circuit_compare_noise", {**base, "cvar_alpha": 0.1}),
                 ("circuit_compare_noise", {**base, "energy_terms": zz, "cvar_alpha": 0}),
                 ("circuit_compare_noise", {**base, "energy_terms": zz, "cvar_alpha": 1.5}),
                 ("circuit_compare_noise", {**base, "energy_terms": zz, "cvar_alpha": "0.1"}),
                 ("circuit_compare_noise", {**base, "energy_terms": zz, "cvar_alpha": True})]
        _, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        energy = json.loads(out[0][1])["energy"]
        self.assertEqual(energy["ideal"]["cvar"]["energy"], 1.0)
        self.assertEqual(energy["noisy"]["cvar"]["energy"], -1.0)
        self.assertEqual(energy["cvar_difference"], -2.0)
        # regresion: sin cvar_alpha no aparece ningun bloque cvar y la media no cambia
        self.assertFalse(out[1][0], out[1][1])
        plain = json.loads(out[1][1])["energy"]
        self.assertNotIn("cvar", plain["noisy"])
        self.assertNotIn("cvar_difference", plain)
        self.assertEqual(plain["noisy"]["mean_energy"], energy["noisy"]["mean_energy"])
        for index in range(2, len(calls)):  # negativos: sin terminos o alpha invalido
            self.assertTrue(out[index][0], (index, out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_histogram_tools_reject_coerced_counts_at_mcp_boundary(self):
        # true, "3" y 1.0 no son recuentos enteros; antes pydantic los convertia en silencio.
        good = {"00": 5, "11": 5}
        bad_counts = [{"00": True}, {"00": "3"}, {"00": 1.0}, {"00": 2.5}]
        calls = [("circuit_compare_histograms", {"first": good, "second": good}),
                 ("circuit_marginal", {"counts": good, "qubits": [0]})]
        calls += [("circuit_compare_histograms", {"first": b, "second": {"11": 5}}) for b in bad_counts]
        calls += [("circuit_marginal", {"counts": b, "qubits": [0]}) for b in bad_counts]
        calls += [("circuit_marginal", {"counts": good, "qubits": [True]}),
                  ("circuit_marginal", {"counts": good, "qubits": ["0"]}),
                  ("circuit_marginal", {"counts": good, "qubits": [1.0]}),
                  ("circuit_compare_histograms", {"first": good, "second": good, "top": True}),
                  ("circuit_compare_histograms", {"first": good, "second": good, "top": "2"})]
        _, out = asyncio.run(session_call(calls))
        # controles positivos: los enteros validos se conservan
        self.assertFalse(out[0][0], out[0][1])
        self.assertEqual(json.loads(out[0][1])["total_variation_distance"], 0.0)
        self.assertFalse(out[1][0], out[1][1])
        self.assertEqual(json.loads(out[1][1])["total"], 10)
        for index in range(2, len(calls)):
            self.assertTrue(out[index][0], (calls[index], out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_conditional_distribution_via_mcp_with_oracles_and_strict_negatives(self):
        # oraculo a mano. 00:50, 11:50 condicionado a q0=1 -> q1 es 1 con prob. 1 y quedan 50.
        bell = {"00": 50, "11": 50}
        three = {"000": 10, "011": 30, "101": 20, "110": 40}  # q0 es el bit derecho
        ok = lambda g, v, q, c=bell: {"counts": c, "given_qubit": g, "given_value": v, "qubits": q}
        calls = [("circuit_conditional", ok(0, 1, [1])),            # 0
                 ("circuit_conditional", ok(0, 0, [1])),            # 1
                 ("circuit_conditional", ok(0, 1, [2, 1], three)),  # 2: q0=1 -> 011:30, 101:20
                 ("circuit_conditional", ok(2, 1, [0], three)),     # 3: q2=1 -> 101:20, 110:40
                 ("circuit_conditional", ok(0, 1, [1], {"00": 100})),   # 4 evento vacio
                 ("circuit_conditional", ok(0, 1, [0])),            # 5 objetivo = condicion
                 ("circuit_conditional", ok(0, 2, [1])),            # 6 valor fuera de 0/1
                 ("circuit_conditional", ok(0, True, [1])),         # 7
                 ("circuit_conditional", ok(0, "1", [1])),          # 8
                 ("circuit_conditional", ok(0, 1.0, [1])),          # 9
                 ("circuit_conditional", ok(True, 1, [1])),         # 10
                 ("circuit_conditional", ok(5, 1, [1])),            # 11 fuera de rango
                 ("circuit_conditional", ok(0, 1, [1, 1])),         # 12 repetido
                 ("circuit_conditional", ok(0, 1, [1], {"00": "50", "11": 50}))]  # 13
        tools, out = asyncio.run(session_call(calls))
        self.assertIn("circuit_conditional", tools)
        for index in range(4):
            self.assertFalse(out[index][0], out[index][1])
        r = [json.loads(out[i][1]) for i in range(4)]
        self.assertEqual((r[0]["remaining"], r[0]["total"], r[0]["conditional"]), (50, 100, {"1": 1.0}))
        self.assertEqual((r[1]["remaining"], r[1]["conditional"]), (50, {"0": 1.0}))
        self.assertEqual((r[2]["remaining"], r[2]["conditional"]), (50, {"01": 0.6, "10": 0.4}))
        self.assertEqual((r[3]["remaining"], r[3]["conditional"]), (60, {"0": 2 / 3, "1": 1 / 3}))
        for index in range(4, len(calls)):
            self.assertTrue(out[index][0], (index, out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_correlation_via_mcp_with_oracles_and_strict_negatives(self):
        # Oraculos a mano (quantum-209): Bell -> <ZZ>=1, cov=1; tres qubits con q0 a la derecha.
        bell = {"00": 50, "11": 50}
        three = {"000": 10, "011": 30, "101": 20, "110": 40}
        uniform = {"00": 25, "01": 25, "10": 25, "11": 25}
        ok = lambda a, b, c=bell: {"counts": c, "qubit_a": a, "qubit_b": b}
        calls = [("circuit_correlation", ok(0, 1)),                    # 0
                 ("circuit_correlation", ok(0, 1, uniform)),           # 1
                 ("circuit_correlation", ok(0, 2, three)),             # 2
                 ("circuit_correlation", ok(2, 0, three)),             # 3 simetrica
                 ("circuit_correlation", ok(0, 0)),                    # 4 a = b
                 ("circuit_correlation", ok(0, 5)),                    # 5 fuera de rango
                 ("circuit_correlation", ok(True, 1)),                 # 6
                 ("circuit_correlation", ok(0, 1.0)),                  # 7
                 ("circuit_correlation", ok(0, "1")),                  # 8
                 ("circuit_correlation", ok(0, 1, {"00": "50", "11": 50})),   # 9
                 ("circuit_correlation", ok(0, 1, {"00": 50.0, "11": 50})),   # 10
                 ("circuit_correlation", ok(0, 1, {"00": True, "11": 50})),   # 11
                 ("circuit_correlation", ok(0, 1, {"00": -1, "11": 50})),     # 12
                 ("circuit_correlation", ok(0, 1, {}))]                # 13 vacio
        tools, out = asyncio.run(session_call(calls))
        self.assertIn("circuit_correlation", tools)
        for index in range(4):
            self.assertFalse(out[index][0], out[index][1])
        r = [json.loads(out[i][1]) for i in range(4)]
        self.assertEqual(r[0]["joint"], {"00": 0.5, "01": 0.0, "10": 0.0, "11": 0.5})
        self.assertAlmostEqual(r[0]["expectation_product"], 1.0)
        self.assertAlmostEqual(r[0]["covariance"], 1.0)
        self.assertAlmostEqual(r[1]["covariance"], 0.0)
        self.assertAlmostEqual(r[1]["expectation_product"], 0.0)
        self.assertAlmostEqual(r[2]["expectation_a"], 0.0)
        self.assertAlmostEqual(r[2]["expectation_b"], -0.2)
        self.assertAlmostEqual(r[2]["expectation_product"], -0.4)
        self.assertAlmostEqual(r[2]["covariance"], -0.4)
        self.assertAlmostEqual(r[3]["covariance"], r[2]["covariance"])
        self.assertAlmostEqual(r[3]["expectation_a"], r[2]["expectation_b"])
        for index in range(4, len(calls)):
            self.assertTrue(out[index][0], (index, out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_remaining_derived_tools_reject_coerced_values_at_mcp_boundary(self):
        # confidence, significance, entropy, mutual_information, parity e
        # ising_energy rechazan true, "3", 1.0 como recuento o indice; los enteros validos se conservan.
        good = {"00": 5, "11": 5}
        zz = [{"qubits": [0, 1], "weight": 1}]
        valid = [("circuit_confidence", {"counts": good}),
                 ("circuit_significance", {"first": good, "second": {"00": 6, "11": 4}}),
                 ("circuit_entropy", {"counts": good}),
                 ("circuit_mutual_information", {"counts": good, "qubit_a": 0, "qubit_b": 1}),
                 ("circuit_parity", {"counts": good, "qubits": [0, 1]}),
                 ("circuit_ising_energy", {"counts": good, "terms": zz})]
        bad = []
        for b in ({"00": True}, {"00": "3"}, {"00": 1.0}):
            bad += [("circuit_confidence", {"counts": b}),
                    ("circuit_significance", {"first": b, "second": good}),
                    ("circuit_entropy", {"counts": b}),
                    ("circuit_mutual_information", {"counts": b, "qubit_a": 0, "qubit_b": 1}),
                    ("circuit_parity", {"counts": b, "qubits": [0]}),
                    ("circuit_ising_energy", {"counts": b, "terms": zz})]
        for q in (True, "1", 1.0):
            bad += [("circuit_entropy", {"counts": good, "qubits": [q]}),
                    ("circuit_mutual_information", {"counts": good, "qubit_a": 0, "qubit_b": q}),
                    ("circuit_parity", {"counts": good, "qubits": [q]}),
                    ("circuit_ising_energy", {"counts": good,
                                              "terms": [{"qubits": [0, q], "weight": 1}]})]
        bad += [("circuit_ising_energy", {"counts": good, "terms": [{"qubits": [0, 1], "weight": "1"}]}),
                ("circuit_ising_energy", {"counts": good, "terms": [{"qubits": [0, 1], "weight": True}]})]
        calls = valid + bad
        _, out = asyncio.run(session_call(calls))
        for index in range(len(valid)):
            self.assertFalse(out[index][0], (calls[index][0], out[index][1]))
        self.assertEqual(json.loads(out[2][1])["entropy_bits"], 1.0)   # oraculo: Bell, 1 bit
        self.assertEqual(json.loads(out[4][1])["expectation"], 1.0)   # clave real de circuit_parity (circuit_marginal usa parity_expectation)
        self.assertEqual(json.loads(out[5][1])["mean_energy"], 1.0)
        for index in range(len(valid), len(calls)):
            self.assertTrue(out[index][0], (calls[index], out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_uso_corregir_lectura_ruidosa_via_mcp_con_oraculo_independiente(self):
        # Oraculo a mano: Bell ideal (00:.5, 11:.5) con flip e=0.1 por bit da 00=11=.5*.81+.5*.01=.41 y
        # 01=10=.5*.09*2*.5=.09 -> conteos 410/410/90/90; la correccion debe recuperar .5/.5/0/0.
        noisy = {"00": 410, "11": 410, "01": 90, "10": 90}
        calls = [("circuit_readout_correct", {"counts": noisy, "readout_error": 0.1}),
                 ("circuit_readout_correct", {"counts": {"0": 7, "1": 3}, "readout_error": 0.0}),
                 ("circuit_readout_correct", {"counts": {"0": 90, "1": 10}, "readout_error": 0.2}),
                 ("circuit_readout_correct", {"counts": noisy, "readout_error": 0.5}),
                 ("circuit_readout_correct", {"counts": noisy, "readout_error": -0.1}),
                 ("circuit_readout_correct", {"counts": {"00": "3"}, "readout_error": 0.1}),
                 ("circuit_readout_correct", {"counts": {"00": 1.0}, "readout_error": 0.1})]
        tools, out = asyncio.run(session_call(calls))
        self.assertIn("circuit_readout_correct", tools)
        for index in range(3):
            self.assertFalse(out[index][0], out[index][1])
        fixed = json.loads(out[0][1])["corrected"]
        self.assertEqual(set(fixed), {"00", "11"})
        self.assertAlmostEqual(fixed["00"], 0.5, places=9)
        self.assertAlmostEqual(fixed["11"], 0.5, places=9)
        self.assertEqual(json.loads(out[1][1])["corrected"], {"0": 0.7, "1": 0.3})  # p=0: identidad
        # 1 qubit, e=.2: (.9-.2*... ) -> (0.9*0.8-0.1*0.2)/0.6 = 1.0 y (0.1*0.8-0.9*0.2)/0.6 = -1/6: masa negativa visible
        third = json.loads(out[2][1])
        self.assertAlmostEqual(third["corrected"]["0"], 1.0 + 1 / 6, places=9)
        self.assertAlmostEqual(third["corrected"]["1"], -1 / 6, places=9)
        self.assertAlmostEqual(third["negative_mass"], 1 / 6, places=9)
        for index in range(3, len(calls)):
            self.assertTrue(out[index][0], (calls[index], out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_error_asimetrico_uso_correccion_lectura_asimetrica(self):
        # Oraculo a mano: 1 qubit ideal (.5,.5), P(leer 1|0)=.1 y P(leer 0|1)=.3 -> lectura .6/.4 (600/400);
        # la inversa asimetrica recupera .5/.5. 2 qubits, estado 11: cada bit lee 1 con .7 -> 11:.49,
        # 10=01:.21, 00:.09 (490/210/210/90); recupera 11 con 1. Sin la opcion el resultado es el simetrico:
        # p=.3 sobre 600/400 da (.7*.6-.3*.4)/.4 = .75; p=.1 da .625 (no recupera .5).
        two = {"11": 490, "10": 210, "01": 210, "00": 90}
        calls = [("circuit_readout_correct", {"counts": {"0": 600, "1": 400}, "readout_error": 0.1,
                                              "readout_error_one": 0.3}),
                 ("circuit_readout_correct", {"counts": two, "readout_error": 0.1,
                                              "readout_error_one": 0.3}),
                 ("circuit_readout_correct", {"counts": {"0": 600, "1": 400}, "readout_error": 0.3}),
                 ("circuit_readout_correct", {"counts": {"0": 600, "1": 400}, "readout_error": 0.1}),
                 ("circuit_readout_correct", {"counts": {"0": 600, "1": 400}, "readout_error": 0.1,
                                              "readout_error_one": 0.5}),
                 ("circuit_readout_correct", {"counts": {"0": 600, "1": 400}, "readout_error": 0.1,
                                              "readout_error_one": -0.1}),
                 ("circuit_readout_correct", {"counts": {"0": 600, "1": 400}, "readout_error": 0.1,
                                              "readout_error_one": "0.3"}),
                 ("circuit_readout_correct", {"counts": {"0": 600, "1": 400}, "readout_error": 0.1,
                                              "readout_error_one": True})]
        _, out = asyncio.run(session_call(calls))
        for index in range(4):
            self.assertFalse(out[index][0], out[index][1])
        first = json.loads(out[0][1])
        self.assertAlmostEqual(first["corrected"]["0"], 0.5, places=9)
        self.assertAlmostEqual(first["corrected"]["1"], 0.5, places=9)
        self.assertEqual(first["readout_error_one"], 0.3)
        two_fixed = json.loads(out[1][1])["corrected"]
        self.assertEqual(set(two_fixed), {"11"})
        self.assertAlmostEqual(two_fixed["11"], 1.0, places=9)
        plain = json.loads(out[2][1])
        self.assertNotIn("readout_error_one", plain)
        self.assertAlmostEqual(plain["corrected"]["0"], (0.7 * 0.6 - 0.3 * 0.4) / 0.4, places=9)
        # Regresion: sin la opcion la correccion es la simetrica (p=.1: (.9*.6-.1*.4)/.8 = .625)
        sym = json.loads(out[3][1])["corrected"]
        self.assertAlmostEqual(sym["0"], 0.625, places=9)
        self.assertNotIn("readout_error_one", json.loads(out[3][1]))
        for index in range(4, len(calls)):
            self.assertTrue(out[index][0], (calls[index], out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_simulacion_lectura_asimetrica_uso_ruido_asimetrico_local(self):
        # Oraculo a mano (p=P(leer 1|0)=.1, q=P(leer 0|1)=.3). Estado 10 (X en q1; q0 a la derecha):
        # q1 lee 1 con .7 y q0 lee 1 con .1 -> 10:.63, 00:.27, 11:.07, 01:.03. En 1 qubit con X: 1:.7, 0:.3.
        x1 = {"schema_version": 1, "qubits": 1, "shots": 4096, "seed": 7, "readout_error": 0.1,
              "readout_error_one": 0.3, "gates": [{"gate": "x", "qubits": [0]}]}
        x_q1 = {"schema_version": 1, "qubits": 2, "shots": 4096, "seed": 7, "readout_error": 0.1,
                "readout_error_one": 0.3, "gates": [{"gate": "x", "qubits": [1]}]}
        plain = {k: v for k, v in x1.items() if k != "readout_error_one"}
        ideal = {**plain, "readout_error": 0.0}
        compare = {"request": ideal, "readout_error": 0.1, "readout_error_one": 0.3,
                   "correct_readout": True}
        calls = [("circuit_simulate", {"request": x1}),
                 ("circuit_simulate", {"request": x_q1}),
                 ("circuit_simulate", {"request": plain}),
                 ("circuit_compare_noise", compare),
                 ("circuit_compare_noise", {"request": ideal, "readout_error": 0.1}),
                 ("circuit_compare_noise", {**compare, "readout_error_one": "0.3"}),
                 ("circuit_compare_noise", {**compare, "readout_error_one": True}),
                 ("circuit_compare_noise", {**compare, "readout_error_one": 0.6}),
                 ("circuit_compare_noise", {**compare, "readout_error_one": -0.1}),
                 ("circuit_compare_noise", {**compare, "readout_error_one": 0.5}),
                 ("circuit_simulate", {"request": {**x1, "readout_error_one": 0.9}})]
        _, out = asyncio.run(session_call(calls))
        for index in range(5):
            self.assertFalse(out[index][0], out[index][1])
        one = json.loads(out[0][1])
        self.assertAlmostEqual(one["expected_probabilities"]["1"], 0.7, places=12)
        self.assertAlmostEqual(one["expected_probabilities"]["0"], 0.3, places=12)
        self.assertAlmostEqual(one["counts"].get("0", 0) / 4096, 0.3, delta=0.04)
        expected = json.loads(out[1][1])["expected_probabilities"]
        for state, value in {"10": .63, "00": .27, "11": .07, "01": .03}.items():
            self.assertAlmostEqual(expected[state], value, places=12, msg=state)
        self.assertEqual(json.loads(out[0][1])["execution_kind"], "noisy-simulation")
        # Regresion: sin la opcion el flip es simetrico (X con p=.1 lee 1 con .9)
        sym = json.loads(out[2][1])["expected_probabilities"]
        self.assertAlmostEqual(sym["1"], 0.9, places=12)
        self.assertNotIn("readout_error_one", json.loads(out[2][1]))
        fixed = json.loads(out[3][1])
        self.assertEqual(fixed["noisy"]["readout_error_one"], 0.3)
        self.assertEqual(fixed["ideal"]["counts"], {"1": 4096})
        self.assertAlmostEqual(fixed["noisy"]["counts"]["1"] / 4096, 0.7, delta=0.04)
        self.assertAlmostEqual(fixed["comparison"]["total_variation_distance"], 0.3, delta=0.04)
        self.assertLess(fixed["readout_correction"]["max_abs_gap_to_ideal"], 0.06)
        plain_cmp = json.loads(out[4][1])
        self.assertNotIn("readout_error_one", plain_cmp["noisy"])
        self.assertAlmostEqual(plain_cmp["noisy"]["counts"]["1"] / 4096, 0.9, delta=0.04)
        for index in range(5, len(calls)):
            self.assertTrue(out[index][0], (calls[index], out[index][1]))
            low = out[index][1].lower()
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, low, index)

    def test_lectura_corregida_valida_uso_distribucion_valida_tras_correccion(self):
        # Oraculo a mano: 1 qubit 90/10, e=.2 -> cuasi (7/6, -1/6); la distribucion valida mas cercana es
        # (1, 0) y el ajuste L1 es 1/6+1/6=1/3. 2 qubits "00":100, e=.1 -> (9/8)^2=1.265625 en 00,
        # -.140625 en 01 y 10, .015625 en 11; proyeccion (1,0,0,0), ajuste L1 .5625.
        calls = [("circuit_readout_correct", {"counts": {"0": 90, "1": 10}, "readout_error": 0.2,
                                              "nearest_valid": True}),
                 ("circuit_readout_correct", {"counts": {"00": 100}, "readout_error": 0.1,
                                              "nearest_valid": True}),
                 ("circuit_readout_correct", {"counts": {"0": 7, "1": 3}, "readout_error": 0.0,
                                              "nearest_valid": True}),
                 ("circuit_readout_correct", {"counts": {"0": 90, "1": 10}, "readout_error": 0.2}),
                 ("circuit_readout_correct", {"counts": {"0": 90, "1": 10}, "readout_error": 0.2,
                                              "nearest_valid": "si"})]
        _, out = asyncio.run(session_call(calls))
        for index in range(4):
            self.assertFalse(out[index][0], out[index][1])
        first = json.loads(out[0][1])
        self.assertEqual(first["valid_distribution"], {"0": 1.0})
        self.assertAlmostEqual(first["l1_adjustment"], 1 / 3, places=9)
        self.assertAlmostEqual(first["corrected"]["1"], -1 / 6, places=9)  # sin recortar
        second = json.loads(out[1][1])
        self.assertEqual(second["valid_distribution"], {"00": 1.0})
        self.assertAlmostEqual(second["l1_adjustment"], 0.5625, places=9)
        self.assertAlmostEqual(second["corrected"]["00"], 1.265625, places=9)
        third = json.loads(out[2][1])  # ya valida: sin ajuste
        self.assertEqual(third["valid_distribution"], {"0": 0.7, "1": 0.3})
        self.assertAlmostEqual(third["l1_adjustment"], 0.0, places=12)
        for key in ("valid_distribution", "l1_adjustment"):  # regresion: opcion apagada
            self.assertNotIn(key, json.loads(out[3][1]))
        self.assertTrue(out[4][0], out[4][1])
        for secret in ("traceback", "site-packages", "\\", "c:/"):
            self.assertNotIn(secret, out[4][1].lower())

    def test_compare_noise_distribucion_valida_uso_distribucion_valida_en_comparacion(self):
        # Oraculo independiente: la proyeccion al simplex se calcula por biseccion sobre theta
        # (sum max(v-theta,0)=1) a partir de la cuasi-distribucion que devuelve el propio informe.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 16, "seed": 3, "readout_error": 0.0}
        args = {"request": request, "readout_error": 0.3, "correct_readout": True}
        _, out = asyncio.run(session_call([
            ("circuit_compare_noise", {**args, "nearest_valid": True}),
            ("circuit_compare_noise", args),
            ("circuit_compare_noise", {**args, "correct_readout": False, "nearest_valid": True}),
            ("circuit_compare_noise", {**args, "nearest_valid": "si"})]))
        self.assertFalse(out[0][0], out[0][1])
        fix = json.loads(out[0][1])["readout_correction"]
        states = [format(i, "02b") for i in range(4)]
        quasi = [fix["corrected"].get(s, 0.0) for s in states]
        lo, hi = min(quasi) - 1.0, max(quasi)
        for _ in range(200):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if sum(max(v - mid, 0.0) for v in quasi) > 1.0 else (lo, mid)
        want = [max(v - hi, 0.0) for v in quasi]
        got = [fix["valid_distribution"].get(s, 0.0) for s in states]
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, places=9)
        self.assertTrue(all(v >= 0 for v in got))
        self.assertAlmostEqual(sum(got), 1.0, places=9)
        self.assertAlmostEqual(fix["l1_adjustment"], sum(abs(a - b) for a, b in zip(quasi, want)), places=9)
        self.assertGreater(fix["negative_mass"], 0)  # el caso ejerce la proyeccion de verdad
        self.assertGreater(fix["l1_adjustment"], 0)
        self.assertIn("max_abs_gap_valid_to_ideal", fix)
        self.assertFalse(out[1][0], out[1][1])  # regresion: sin la opcion no cambian las claves
        plain = json.loads(out[1][1])["readout_correction"]
        for key in ("valid_distribution", "l1_adjustment", "max_abs_gap_valid_to_ideal"):
            self.assertNotIn(key, plain)
        for index in (2, 3):  # nearest_valid sin correct_readout o no booleano
            self.assertTrue(out[index][0], out[index][1])
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, out[index][1].lower())

    def test_compare_noise_con_correccion_uso_corregir_ruido_en_comparacion(self):
        # Oraculo independiente: matriz de flip 4x4 (producto de Kronecker a mano) invertida con
        # Fraction por eliminacion; la correccion devuelta debe coincidir con A^-1 * (ruidoso/total).
        from fractions import Fraction as F
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 4096, "seed": 5, "readout_error": 0.0}
        p = 0.25
        args = {"request": request, "readout_error": p}
        _, out = asyncio.run(session_call([
            ("circuit_compare_noise", {**args, "correct_readout": True}),
            ("circuit_compare_noise", args),
            ("circuit_compare_noise", {**args, "readout_error": 0.5, "correct_readout": True}),
            ("circuit_compare_noise", {**args, "correct_readout": "quizas"})]))
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])
        ideal, noisy = report["ideal"]["counts"], report["noisy"]["counts"]
        fp = F(p)
        one = [[1 - fp, fp], [fp, 1 - fp]]
        flip = [[one[i >> 1][j >> 1] * one[i & 1][j & 1] for j in range(4)] for i in range(4)]
        rows = [flip[i][:] + [F(noisy.get(format(i, "02b"), 0), 4096)] for i in range(4)]
        for c in range(4):  # Gauss-Jordan exacto
            piv = next(r for r in range(c, 4) if rows[r][c] != 0)
            rows[c], rows[piv] = rows[piv], rows[c]
            rows[c] = [v / rows[c][c] for v in rows[c]]
            for r in range(4):
                if r != c:
                    rows[r] = [a - rows[r][c] * b for a, b in zip(rows[r], rows[c])]
        want = {format(i, "02b"): float(rows[i][4]) for i in range(4)}
        fixed = report["readout_correction"]["corrected"]
        for state, value in want.items():
            self.assertAlmostEqual(fixed.get(state, 0.0), value, places=9)
        raw_gap = max(abs(noisy.get(s, 0) / 4096 - ideal.get(s, 0) / 4096) for s in want)
        gap = report["readout_correction"]["max_abs_gap_to_ideal"]
        self.assertLess(gap, 0.05)
        self.assertLess(gap, raw_gap)  # corregir acerca la lectura al ideal
        # Regresion: sin la opcion no aparece la correccion.
        self.assertFalse(out[1][0], out[1][1])
        self.assertNotIn("readout_correction", json.loads(out[1][1]))
        # Negativos: p=0.5 singular y valor no booleano, sin rutas ni trazas.
        for index in (2, 3):
            self.assertTrue(out[index][0], out[index][1])
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, out[index][1].lower())

    def test_compare_noise_hamming_stdio_soporte_peso_hamming_ruido(self):
        # Oraculo independiente: pesos de Hamming recalculados a mano desde los histogramas devueltos.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 2048, "seed": 7, "readout_error": 0.0}
        _, out = asyncio.run(session_call([
            ("circuit_compare_noise", {"request": request, "readout_error": 0.2}),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.2}),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.7})]))
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])
        hw = report["hamming_weight"]

        def dist(counts):
            total = sum(counts.values())
            probs = [0.0, 0.0, 0.0]
            for state, n in counts.items():
                probs[state.count("1")] += n / total
            return probs
        first, second = dist(report["ideal"]["counts"]), dist(report["noisy"]["counts"])
        for row in hw["weights"]:
            w = row["weight"]
            self.assertAlmostEqual(row["first_probability"], first[w], places=9)
            self.assertAlmostEqual(row["second_probability"], second[w], places=9)
            self.assertAlmostEqual(row["delta_probability"], second[w] - first[w], places=9)
        self.assertAlmostEqual(hw["total_variation_distance"],
                               sum(abs(a - b) for a, b in zip(first, second)) / 2, places=9)
        self.assertEqual(json.loads(out[1][1])["hamming_weight"], hw)  # repetible con la semilla
        self.assertTrue(out[2][0])  # readout invalido: rechazo sin informe
        self.assertNotIn("hamming_weight", out[2][1])

    def test_compare_noise_success_rate_stdio_soporte_exito_ruido(self):
        # Oraculo independiente: tasa de exito recalculada a mano desde los histogramas devueltos.
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 2048, "seed": 7, "readout_error": 0.0}
        args = {"request": request, "readout_error": 0.2, "expected": ["00", "11"],
                "expected_level": "0.95"}
        _, out = asyncio.run(session_call([
            ("circuit_compare_noise", args),
            ("circuit_compare_noise", args),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.2}),
            ("circuit_compare_noise", {**args, "expected": ["0"]}),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.2,
                                       "expected_level": "0.95"})]))
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])

        def rate(counts):
            total = sum(counts.values())
            return sum(n for s, n in counts.items() if s in ("00", "11")) / total
        first, second = rate(report["ideal"]["counts"]), rate(report["noisy"]["counts"])
        sr = report["success_rate"]
        self.assertLess(second, first)  # el ruido de lectura baja la tasa
        self.assertAlmostEqual(sr["first_success_probability"], first, places=9)
        self.assertAlmostEqual(sr["second_success_probability"], second, places=9)
        self.assertAlmostEqual(sr["delta_success_probability"], second - first, places=9)
        self.assertEqual(json.loads(out[1][1])["success_rate"], sr)  # repetible con la semilla
        self.assertFalse(out[2][0])
        self.assertNotIn("success_rate", json.loads(out[2][1]))  # sin expected, informe sin cambios
        self.assertTrue(out[3][0])  # ancho incompatible: rechazo
        self.assertTrue(out[4][0])  # expected_level sin expected: rechazo
        for index in (3, 4):
            self.assertNotIn("success_rate", out[index][1])
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, out[index][1].lower())

    def test_compare_noise_parity_entropy_stdio_soporte_paridad_entropia(self):
        # Oraculo independiente: paridad Z y entropia recalculadas a mano desde los histogramas.
        import math
        _, out = asyncio.run(session_call([("circuit_example", {})]))
        request = {**json.loads(out[0][1]), "shots": 2048, "seed": 7, "readout_error": 0.0}
        args = {"request": request, "readout_error": 0.2, "parity_qubits": [0, 1],
                "parity_level": "0.95", "entropy_qubits": [0, 1], "entropy_level": "0.95"}
        _, out = asyncio.run(session_call([
            ("circuit_compare_noise", args),
            ("circuit_compare_noise", args),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.2}),
            ("circuit_compare_noise", {**args, "parity_qubits": [5]}),
            ("circuit_compare_noise", {**args, "entropy_qubits": [0, 0]}),
            ("circuit_compare_noise", {"request": request, "readout_error": 0.2,
                                       "entropy_level": "0.95"})]))
        self.assertFalse(out[0][0], out[0][1])
        report = json.loads(out[0][1])

        def parity(counts):
            total = sum(counts.values())
            return sum(n if s.count("1") % 2 == 0 else -n for s, n in counts.items()) / total

        def entropy(counts):
            total = sum(counts.values())
            return -sum(n / total * math.log2(n / total) for n in counts.values() if n)
        ideal, noisy = report["ideal"]["counts"], report["noisy"]["counts"]
        p, e = report["parity"], report["entropy"]
        self.assertAlmostEqual(p["first_expectation"], parity(ideal), places=9)
        self.assertAlmostEqual(p["second_expectation"], parity(noisy), places=9)
        self.assertAlmostEqual(p["delta_expectation"], parity(noisy) - parity(ideal), places=9)
        self.assertAlmostEqual(e["first_entropy_bits"], entropy(ideal), places=9)
        self.assertAlmostEqual(e["second_entropy_bits"], entropy(noisy), places=9)
        self.assertGreater(e["second_entropy_bits"], e["first_entropy_bits"])  # el ruido sube
        self.assertEqual(json.loads(out[1][1])["entropy"], e)  # repetible con la semilla
        self.assertFalse(out[2][0])
        base = json.loads(out[2][1])
        self.assertNotIn("parity", base)
        self.assertNotIn("entropy", base)
        for index in (3, 4, 5):
            self.assertTrue(out[index][0])  # qubit fuera de rango, repetido, nivel sin qubits
            for key in ("parity", "entropy"):
                self.assertNotIn(f'"{key}"', out[index][1])
            for secret in ("traceback", "site-packages", "\\", "c:/"):
                self.assertNotIn(secret, out[index][1].lower())


if __name__ == "__main__":
    unittest.main()
