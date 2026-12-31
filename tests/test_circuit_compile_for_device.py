"""circuit_compile_for_device: ruta + base + orientacion en una llamada (estatico, local)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class CompileForDeviceTests(unittest.TestCase):
    def test_recorrido_completo_uso_compile_for_device(self):
        # linea 0-1-2 dirigida 1->0 y 1->2; el circuito pide cx(0,2) (no conectados) y un swap
        circuit = _req(("h", [0]), ("cx", [0, 2]), ("swap", [0, 1]))
        directed = [[1, 0], [1, 2]]
        out = api.circuit_compile_for_device(circuit, directed, basis=["h", "cx"], verify=True)
        gates = out["request"]["gates"]
        self.assertTrue(all(g["gate"] in ("h", "cx") for g in gates))
        # toda cx sigue una direccion permitida y toda pareja esta conectada
        for g in gates:
            if g["gate"] == "cx":
                self.assertIn(g["qubits"], directed)
        self.assertTrue(out["compatible"])
        self.assertGreater(out["steps"]["route"]["swaps_inserted"], 0)
        self.assertGreater(out["steps"]["orient"]["flipped_gates"], 0)
        self.assertTrue(out["verified"]["equivalent"])
        # la entrada no cambia y las probabilidades exactas coinciden
        before = api.circuit_exact_probabilities(circuit)["probabilities"]
        after = api.circuit_exact_probabilities(out["request"])["probabilities"]
        for state, p in before.items():
            self.assertAlmostEqual(p, after.get(state, 0.0), places=12)

    def test_sin_base_y_circuito_ya_compatible(self):
        circuit = _req(("h", [1]), ("cx", [1, 0]))
        out = api.circuit_compile_for_device(circuit, [[1, 0], [1, 2]], verify=True)
        self.assertEqual(out["request"]["gates"], circuit["gates"])
        self.assertEqual(out["steps"]["route"]["swaps_inserted"], 0)
        self.assertEqual(out["steps"]["orient"]["flipped_gates"], 0)
        self.assertNotIn("rebase", out["steps"])

    def test_negativos(self):
        circuit = _req(("cx", [0, 1]))
        with self.assertRaises(ValueError):  # la orientacion necesita h y la base no lo tiene
            api.circuit_compile_for_device(circuit, [[1, 0]], basis=["cx"])
        with self.assertRaises(ValueError):  # ccx sin tripleta conectada
            api.circuit_compile_for_device(_req(("ccx", [0, 1, 2])), [[0, 1], [1, 2]])
        for bad in ([], [[0, 0]], [[0, 5]], [[0, True]], "01", [[0, 1, 2]]):
            with self.assertRaises(ValueError):
                api.circuit_compile_for_device(circuit, bad)
        with self.assertRaises(ValueError):
            api.circuit_compile_for_device(circuit, [[0, 1]], verify="si")

    def test_limpieza_compilacion_uso_compile_cleanup(self):
        # estrella con destino 0 (1->0, 2->0): cx(0,1) y cx(0,2) se invierten y dejan h0 h0 juntas
        circuit = _req(("cx", [0, 1]), ("cx", [0, 2]))
        directed = [[1, 0], [2, 0]]
        plain = api.circuit_compile_for_device(circuit, directed, basis=["h", "cx"], verify=True)
        clean = api.circuit_compile_for_device(circuit, directed, basis=["h", "cx"], verify=True,
                                               cleanup=True)
        self.assertEqual(plain["gate_count"]["after"], 10)
        self.assertEqual(clean["gate_count"]["after"], 8)
        self.assertEqual(clean["steps"]["cleanup"]["removed_gates"], 2)
        self.assertNotIn("cleanup", plain["steps"])
        self.assertTrue(clean["verified"]["equivalent"])
        self.assertTrue(clean["compatible"])
        for g in clean["request"]["gates"]:
            self.assertIn(g["gate"], ("h", "cx"))
            if g["gate"] == "cx":
                self.assertIn(g["qubits"], directed)
        for bad in ("si", 1, None):
            with self.assertRaises(ValueError):
                api.circuit_compile_for_device(circuit, directed, cleanup=bad)

    def test_compilar_toffoli_uso_compilar_ccx_dispositivo(self):
        circuit = _req(("x", [0]), ("x", [1]), ("ccx", [0, 1, 2]))
        directed = [[0, 1], [2, 1]]  # linea 0-1-2: 0 y 2 no estan conectados
        # antes: el ccx era un error y habia que encadenar decompose, route y orient a mano
        with self.assertRaises(ValueError):
            api.circuit_compile_for_device(circuit, directed)
        out = api.circuit_compile_for_device(circuit, directed, decompose_ccx=True, verify=True,
                                             basis=["x", "h", "t", "tdg", "cx"])
        self.assertEqual(out["steps"]["decompose"], {"ccx_rewritten": 1})
        self.assertTrue(out["compatible"])
        self.assertTrue(out["verified"]["equivalent"])
        for g in out["request"]["gates"]:
            self.assertIn(g["gate"], ("x", "h", "t", "tdg", "cx"))
            if g["gate"] == "cx":
                self.assertIn(g["qubits"], directed)
        self.assertTrue(api.circuit_directed_check(out["request"], directed)["compatible"])
        # oraculo: x0 x1 y Toffoli dan 111 con probabilidad 1
        probs = api.circuit_exact_probabilities(out["request"])["probabilities"]
        self.assertAlmostEqual(probs["111"], 1.0, places=12)
        # sin ccx, la opcion no cambia el resultado salvo el paso anotado
        plain = _req(("h", [1]), ("cx", [1, 0]))
        same = api.circuit_compile_for_device(plain, [[1, 0], [1, 2]], decompose_ccx=True)
        self.assertEqual(same["request"]["gates"], plain["gates"])
        self.assertEqual(same["steps"]["decompose"], {"ccx_rewritten": 0})
        for bad in ("si", 1, None):
            with self.assertRaises(ValueError):
                api.circuit_compile_for_device(circuit, directed, decompose_ccx=bad)

    def test_error_con_paso_uso_error_paso_compilacion(self):
        # antes: 8 ccx desbordaban el limite de 128 puertas con un mensaje sin paso
        big = _req(*[("ccx", [0, 1, 2])] * 8)
        directed = [[0, 1], [1, 2]]
        with self.assertRaises(ValueError) as caught:
            api.circuit_compile_for_device(big, directed, decompose_ccx=True)
        message = str(caught.exception)
        self.assertIn("compile step '", message)
        self.assertIn("128", message)
        # ccx sin decomponer: falla en la ruta y lo dice
        with self.assertRaises(ValueError) as caught:
            api.circuit_compile_for_device(_req(("ccx", [0, 1, 2])), directed)
        self.assertIn("compile step 'route' failed", str(caught.exception))
        # base sin h: falla en la orientacion o el rebase, con paso nombrado
        with self.assertRaises(ValueError) as caught:
            api.circuit_compile_for_device(_req(("cx", [1, 0])), [[0, 1], [1, 2]], basis=["cx"])
        self.assertIn("compile step", str(caught.exception))
        # regresion: un circuito valido sigue compilando igual
        ok = api.circuit_compile_for_device(_req(("x", [0]), ("ccx", [0, 1, 2])), directed,
                                            decompose_ccx=True)
        self.assertTrue(ok["compatible"])

    def test_coste_dos_qubits_uso_coste_dos_qubits_compilacion(self):
        # cx(0,2) en linea 0-1-2 dirigida 1->0, 1->2: un swap (3 cx) + cx orientado
        circuit = _req(("h", [0]), ("cx", [0, 2]))
        out = api.circuit_compile_for_device(circuit, [[1, 0], [1, 2]], basis=["h", "cx"])
        self.assertEqual(out["two_qubit_gates"]["before"], 1)
        recount = api.circuit_resources(out["request"])["two_qubit"]
        self.assertEqual(out["two_qubit_gates"]["after"], recount)
        self.assertGreater(out["two_qubit_gates"]["after"], 1)
        # oraculo: cada swap insertado (el router entra y deshace) pasa a 3 cx, mas el cx original
        swaps = out["steps"]["route"]["swaps_inserted"]
        self.assertEqual(swaps, 2)
        self.assertEqual(out["two_qubit_gates"]["after"], 1 + 3 * swaps)
        # control: circuito sin puertas de dos qubits
        solo = api.circuit_compile_for_device(_req(("h", [0])), [[1, 0]])
        self.assertEqual(solo["two_qubit_gates"], {"before": 0, "after": 0})
        # circuito ya compatible no cambia el coste
        igual = api.circuit_compile_for_device(_req(("cx", [1, 0])), [[1, 0]])
        self.assertEqual(igual["two_qubit_gates"], {"before": 1, "after": 1})

    def test_verify_circuito_grande_uso_compilar_verify_grande(self):
        # 8 qubits: antes verify=True abortaba toda la compilacion con "at most 6 qubits"
        big = _req(("h", [0]), ("cx", [0, 2]), *[("h", [q]) for q in range(3, 8)], qubits=8)
        out = api.circuit_compile_for_device(big, [[0, 1], [1, 2]], verify=True)
        self.assertIsNone(out["verified"]["equivalent"])
        self.assertIn("at most 6", out["verified"]["skipped"])
        self.assertTrue(out["compatible"])
        self.assertEqual(out["two_qubit_gates"]["before"], 1)
        # sin verify no hay campo; regresion: 3 qubits sigue verificando exacto
        self.assertNotIn("verified", api.circuit_compile_for_device(big, [[0, 1], [1, 2]]))
        small = api.circuit_compile_for_device(_req(("cx", [0, 2])), [[0, 1], [1, 2]], verify=True)
        self.assertIs(small["verified"]["equivalent"], True)
        self.assertNotIn("skipped", small["verified"])
        # negativo: verify no booleano sigue rechazado
        with self.assertRaises(ValueError):
            api.circuit_compile_for_device(big, [[0, 1]], verify="si")

    def test_anunciada(self):
        self.assertIn("circuit_compile_for_device", api.circuit_capabilities()["operations"])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompileForDeviceMcpTests(unittest.TestCase):
    def test_presupuesto_dispositivo_uso_compilar_con_presupuesto(self):
        circuit = _req(("h", [0]), ("cx", [0, 2]))
        args = {"request": circuit, "directed_map": [[1, 0], [1, 2]], "basis": ["h", "cx"]}
        # antes: la compilacion no decia si el enrutado cabia en el dispositivo
        _, err, text = asyncio.run(_call("circuit_compile_for_device", args))
        self.assertFalse(err, text)
        base = json.loads(text)
        self.assertNotIn("budget", base)
        # oraculo independiente: puertas de dos qubits y profundidad del circuito entregado
        dos = sum(1 for g in base["request"]["gates"] if len(g["qubits"]) == 2)
        capas = {}
        for g in base["request"]["gates"]:
            capa = 1 + max(capas.get(q, 0) for q in g["qubits"])
            for q in g["qubits"]:
                capas[q] = capa
        prof = max(capas.values())
        self.assertEqual(dos, 7)
        _, err, text = asyncio.run(_call(
            "circuit_compile_for_device", {**args, "max_two_qubit_gates": dos, "max_depth": prof}))
        self.assertFalse(err, text)
        justo = json.loads(text)
        self.assertEqual(justo["budget"]["two_qubit_gates"], {"limit": 7, "actual": 7, "ok": True})
        self.assertEqual(justo["budget"]["depth"]["actual"], prof)
        self.assertTrue(justo["budget"]["within_budget"])
        self.assertEqual(justo["request"], base["request"])  # el presupuesto no cambia el circuito
        # control negativo: una puerta menos y el enrutado queda marcado, sin error
        _, err, text = asyncio.run(_call(
            "circuit_compile_for_device", {**args, "max_two_qubit_gates": dos - 1}))
        self.assertFalse(err, text)
        corto = json.loads(text)
        self.assertFalse(corto["budget"]["two_qubit_gates"]["ok"])
        self.assertFalse(corto["budget"]["within_budget"])
        self.assertNotIn("depth", corto["budget"])
        # profundidad insuficiente tambien lo marca
        _, err, text = asyncio.run(_call("circuit_compile_for_device", {**args, "max_depth": 1}))
        self.assertFalse(json.loads(text)["budget"]["within_budget"])
        # negativos de entrada
        for malo in (-1, True, "9", 1.5):
            for campo in ("max_two_qubit_gates", "max_depth"):
                _, err, _ = asyncio.run(_call("circuit_compile_for_device", {**args, campo: malo}))
                self.assertTrue(err, (campo, malo))

    def test_recorrido_mcp_toffoli_uso_compilar_ccx_mcp(self):
        circuit = _req(("x", [0]), ("x", [1]), ("ccx", [0, 1, 2]))
        directed = [[0, 1], [2, 1]]
        # paso 1: el diagnostico dirigido ve el ccx sin soporte
        _, err, text = asyncio.run(_call(
            "circuit_directed_check", {"request": circuit, "directed_map": directed}))
        self.assertFalse(err, text)
        self.assertFalse(json.loads(text)["compatible"])
        # paso 2: compilar con decompose_ccx
        args = {"request": circuit, "directed_map": directed, "decompose_ccx": True,
                "verify": True, "basis": ["x", "h", "t", "tdg", "cx"]}
        _, err, text = asyncio.run(_call("circuit_compile_for_device", args))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["compatible"])
        self.assertTrue(out["verified"]["equivalent"])
        # paso 3: oraculo independiente, x0 x1 y Toffoli dan 111 siempre
        _, err, text = asyncio.run(_call("circuit_simulate", {"request": out["request"]}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["counts"], {"111": json.loads(text)["shots"]})
        # negativo: sin decompose_ccx falla y el mensaje nombra el paso
        _, err, text = asyncio.run(_call(
            "circuit_compile_for_device", {"request": circuit, "directed_map": directed}))
        self.assertTrue(err)
        # negativo: bandera no booleana rechazada
        _, err, _ = asyncio.run(_call("circuit_compile_for_device", {**args, "decompose_ccx": "si"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
