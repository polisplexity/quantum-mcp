"""circuit_ancilla_check: el ancilla vuelve a cero para toda entrada de datos, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


LIMPIO = (("cx", [0, 2]), ("cx", [2, 1]), ("cx", [0, 2]))
SUCIO = LIMPIO[:2]


class AncillaApiTests(unittest.TestCase):
    def test_calcular_y_deshacer_es_limpio(self):
        out = api.circuit_ancilla_check(_req(*LIMPIO), [2])
        self.assertTrue(out["clean"])
        self.assertEqual(out["max_leak"], 0.0)
        self.assertNotIn("first_dirty_input", out)

    def test_sin_deshacer_deja_basura(self):
        out = api.circuit_ancilla_check(_req(*SUCIO), [2])
        self.assertFalse(out["clean"])
        self.assertEqual((out["first_dirty_input"], out["max_leak"]), ("001", 1.0))

    def test_toffoli_sobre_ancilla_es_sucio_en_11(self):
        out = api.circuit_ancilla_check(_req(("ccx", [0, 1, 2])), [2])
        self.assertEqual(out["first_dirty_input"], "011")

    def test_fuga_parcial(self):
        out = api.circuit_ancilla_check(_req(("h", [2])), [2], )
        self.assertEqual(out["max_leak"], 0.5)

    def test_entradas_invalidas(self):
        req = _req(*LIMPIO)
        for bad in ([], [3], [-1], [2, 2], [True], ["2"], [0, 1, 2], 2):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_ancilla_check(req, bad)


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class AncillaMcpTests(unittest.TestCase):
    def test_uso_ancilla_limpia(self):
        limpio = _ok("circuit_ancilla_check", {"request": _req(*LIMPIO), "ancillas": [2]})
        self.assertTrue(limpio["clean"])
        sucio = _ok("circuit_ancilla_check", {"request": _req(*SUCIO), "ancillas": [2]})
        self.assertFalse(sucio["clean"])
        self.assertEqual(sucio["first_dirty_input"], "001")
        self.assertIn("circuit_ancilla_check", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_ancilla_check",
                                      {"request": _req(*LIMPIO), "ancillas": [7]}))
        self.assertTrue(err)

    def test_uso_ancilla_datos_intactos(self):
        # compute-uncompute que de verdad no toca los datos
        igual = _ok("circuit_ancilla_check",
                    {"request": _req(("cx", [0, 2]), ("cx", [0, 2])), "ancillas": [2]})
        self.assertTrue(igual["clean"])
        self.assertTrue(igual["data_unchanged"])
        self.assertNotIn("first_changed_input", igual)
        # limpio pero cambia los datos: cx(0,2) cx(2,1) cx(0,2) equivale a cx(0,1)
        cambia = _ok("circuit_ancilla_check", {"request": _req(*LIMPIO), "ancillas": [2]})
        self.assertTrue(cambia["clean"])
        self.assertFalse(cambia["data_unchanged"])
        self.assertEqual(cambia["first_changed_input"], "001")
        # fase relativa entre entradas de datos (z sobre el ancilla calculado)
        fase = _ok("circuit_ancilla_check", {
            "request": _req(("cx", [0, 2]), ("z", [2]), ("cx", [0, 2])), "ancillas": [2]})
        self.assertTrue(fase["clean"])
        self.assertFalse(fase["data_unchanged"])
        self.assertEqual(fase["first_changed_input"], "001")
        # el circuito vacio de datos no cambia nada; el sucio tambien reporta datos
        sucio = _ok("circuit_ancilla_check", {"request": _req(*SUCIO), "ancillas": [2]})
        self.assertFalse(sucio["clean"])
        self.assertIn("data_unchanged", sucio)

    def test_uso_ancilla_cual_ensucia(self):
        # 4 qubits, ancillas 2 y 3: solo el 2 recibe basura (cx 0->2); el 3 no se toca
        dos = _ok("circuit_ancilla_check", {
            "request": _req(("cx", [0, 2]), ("x", [1]), qubits=4), "ancillas": [2, 3]})
        self.assertFalse(dos["clean"])
        self.assertEqual(dos["dirty_ancillas"], [2])
        # ambos ensucian
        ambos = _ok("circuit_ancilla_check", {
            "request": _req(("cx", [0, 2]), ("cx", [1, 3]), qubits=4), "ancillas": [3, 2]})
        self.assertEqual(ambos["dirty_ancillas"], [2, 3])
        # limpio: lista vacia; ancilla invalido sigue rechazandose
        limpio = _ok("circuit_ancilla_check", {"request": _req(*LIMPIO), "ancillas": [2]})
        self.assertEqual(limpio["dirty_ancillas"], [])
        _, err, _ = asyncio.run(_call("circuit_ancilla_check",
                                      {"request": _req(*LIMPIO), "ancillas": [9]}))
        self.assertTrue(err)

    def test_uso_ancilla_que_hace_con_datos(self):
        # limpio: cx(0,2) cx(2,1) cx(0,2) equivale a cx(0,1): 001<->011 (qubit 0 a la derecha)
        mov = _ok("circuit_ancilla_check", {"request": _req(*LIMPIO), "ancillas": [2]})
        self.assertTrue(mov["clean"])
        self.assertEqual(mov["data_moves"], [{"from": "001", "to": "011"},
                                             {"from": "011", "to": "001"}])
        # datos intactos: lista vacia
        quieto = _ok("circuit_ancilla_check", {
            "request": _req(("x", [0]), ("x", [0])), "ancillas": [2]})
        self.assertEqual(quieto["data_moves"], [])
        # superposicion (h): no es permutacion de la base -> null
        sup = _ok("circuit_ancilla_check", {"request": _req(("h", [0])), "ancillas": [2]})
        self.assertIsNone(sup["data_moves"])
        _, err, _ = asyncio.run(_call("circuit_ancilla_check",
                                      {"request": _req(*LIMPIO), "ancillas": [2, 2]}))
        self.assertTrue(err)

    def test_uso_deshacer_bloque_calculo(self):
        # SUCIO = cx(0,2) cx(2,1) deja basura; deshacer el bloque [0,1) anade cx(0,2) al final
        antes = _ok("circuit_ancilla_check", {"request": _req(*SUCIO), "ancillas": [2]})
        self.assertFalse(antes["clean"])
        out = _ok("circuit_uncompute", {"request": _req(*SUCIO), "start": 0, "stop": 1,
                                        "ancillas": [2]})
        self.assertEqual(out["appended"], 1)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["cx", "cx", "cx"])
        self.assertEqual(out["request"]["gates"][2]["qubits"], [0, 2])
        self.assertTrue(out["ancilla_check"]["clean"])
        self.assertEqual(out["ancilla_check"]["dirty_ancillas"], [])
        # s/t pasan a su dagger y el orden se invierte; sin ancillas no hay comprobacion
        td = _ok("circuit_uncompute", {"request": _req(("t", [0]), ("h", [0])),
                                       "start": 0, "stop": 2})
        self.assertEqual([g["gate"] for g in td["request"]["gates"][2:]], ["h", "tdg"])
        self.assertNotIn("ancilla_check", td)
        # bloque vacio, fuera de rango y bool se rechazan
        for args in ({"start": 1, "stop": 1}, {"start": 0, "stop": 9},
                     {"start": True, "stop": 2}):
            _, err, _ = asyncio.run(_call("circuit_uncompute",
                                          {"request": _req(*SUCIO), **args}))
            self.assertTrue(err, args)

    def test_uso_buscar_ancillas_limpios(self):
        # LIMPIO en 4 qubits: el 2 es scratch que vuelve a cero, el 1 recibe el resultado,
        # el 0 solo controla (vuelve intacto) y el 3 no se toca
        out = _ok("circuit_find_ancillas", {"request": _req(*LIMPIO, qubits=4)})
        self.assertEqual(out["clean_ancillas"], [0, 2])
        self.assertEqual(out["dirty_qubits"], [1])
        self.assertEqual(out["idle_qubits"], [3])
        # SUCIO: el 2 ya no vuelve a cero
        sucio = _ok("circuit_find_ancillas", {"request": _req(*SUCIO)})
        self.assertEqual(sucio["clean_ancillas"], [0])
        self.assertEqual(sucio["dirty_qubits"], [1, 2])
        # coincide con la comprobacion individual de circuit_ancilla_check
        for q in (0, 1, 2):
            uno = _ok("circuit_ancilla_check", {"request": _req(*SUCIO), "ancillas": [q]})
            self.assertEqual(uno["clean"], q in sucio["clean_ancillas"])
        # un solo qubit y mas de 6 qubits se rechazan
        for req in (_req(("x", [0]), qubits=1), _req(("x", [0]), qubits=7)):
            _, err, _ = asyncio.run(_call("circuit_find_ancillas", {"request": req}))
            self.assertTrue(err)

    def test_uso_equivalencia_con_ancillas(self):
        # el bloque calcular-usar-deshacer equivale a cx(0,1) solo si el ancilla 2 parte en cero
        corto = _req(("cx", [0, 1]))
        largo = _req(*LIMPIO)
        ok = _ok("circuit_equivalent_with_ancillas",
                 {"first": largo, "second": corto, "ancillas": [2]})
        self.assertTrue(ok["equivalent"])
        self.assertEqual(ok["max_deviation"], 0.0)
        # la equivalencia completa dice que no: difieren con el ancilla en uno
        total = _ok("circuit_equivalent", {"first": largo, "second": corto})
        self.assertFalse(total["equivalent"])
        # sin deshacer deja basura en el ancilla: no equivale
        mal = _ok("circuit_equivalent_with_ancillas",
                  {"first": _req(*SUCIO), "second": corto, "ancillas": [2]})
        self.assertFalse(mal["equivalent"])
        self.assertEqual(mal["first_differing_input"], "001")
        # rechazos: ancillas repetidos, fuera de rango, todos, anchos distintos
        for args in ({"ancillas": [2, 2]}, {"ancillas": [3]}, {"ancillas": [0, 1, 2]},
                     {"ancillas": [2], "second": _req(("x", [0]), qubits=2)}):
            _, err, _ = asyncio.run(_call("circuit_equivalent_with_ancillas",
                                          {"first": largo, "second": corto,
                                           "ancillas": [2], **args}))
            self.assertTrue(err, args)

    def test_uso_sugerir_deshacer(self):
        # cx(0,2) cx(2,1) deja basura en el ancilla 2: que bloque hay que deshacer
        out = _ok("circuit_suggest_uncompute", {"request": _req(*SUCIO), "ancillas": [2]})
        self.assertFalse(out["already_clean"])
        bloques = [s["block"] for s in out["suggestions"]]
        self.assertEqual(bloques, [[0, 1], [0, 2]])
        self.assertEqual(out["total_clean_blocks"], 2)
        # el bloque corto deja datos cambiados (es cx(0,1)); el largo es la identidad
        self.assertEqual([s["data_unchanged"] for s in out["suggestions"]], [False, True])
        # la sugerencia se aplica con circuit_uncompute y queda limpia
        fijo = _ok("circuit_uncompute", {"request": _req(*SUCIO), "start": 0, "stop": 1,
                                         "ancillas": [2]})
        self.assertTrue(fijo["ancilla_check"]["clean"])
        # ya limpio: nada que sugerir
        limpio = _ok("circuit_suggest_uncompute", {"request": _req(*LIMPIO), "ancillas": [2]})
        self.assertTrue(limpio["already_clean"])
        self.assertEqual(limpio["suggestions"], [])
        # rechazos: ancillas repetidos, fuera de rango, todos los qubits
        for args in ({"ancillas": [2, 2]}, {"ancillas": [5]}, {"ancillas": [0, 1, 2]}):
            _, err, _ = asyncio.run(_call("circuit_suggest_uncompute",
                                          {"request": _req(*SUCIO), **args}))
            self.assertTrue(err, args)

    def test_uso_verificar_permutacion(self):
        # cx(0,1): 01 -> 11 y 11 -> 01; 00 y 10 quedan igual
        req = _req(("cx", [0, 1]), qubits=2)
        tabla = [{"input": "01", "output": "11"}, {"input": "11", "output": "01"}]
        out = _ok("circuit_check_permutation", {"request": req, "mapping": tabla})
        self.assertTrue(out["matches"])
        self.assertEqual((out["checked"], out["unlisted"], out["mismatches"]), (2, 2, []))
        # tabla equivocada: se informa el estado real
        mala = [{"input": "01", "output": "10"}]
        out = _ok("circuit_check_permutation", {"request": req, "mapping": mala})
        self.assertFalse(out["matches"])
        self.assertEqual(out["mismatches"],
                         [{"input": "01", "expected": "10", "actual": "11"}])
        # una superposicion nunca cumple
        h = _ok("circuit_check_permutation", {"request": _req(("h", [0]), qubits=2),
                                              "mapping": [{"input": "00", "output": "01"}]})
        self.assertEqual(h["mismatches"][0]["actual"], "superposition")
        # rechazos: vacio, etiqueta corta, no binaria, entrada repetida, claves extra
        for bad in ([], [{"input": "0", "output": "01"}], [{"input": "0a", "output": "01"}],
                    [{"input": "00", "output": "00"}] * 2,
                    [{"input": "00", "output": "00", "x": 1}]):
            _, err, _ = asyncio.run(_call("circuit_check_permutation",
                                          {"request": req, "mapping": bad}))
            self.assertTrue(err, bad)

    def test_uso_estados_fijos(self):
        req = _req(("cx", [0, 1]), qubits=2)
        out = _ok("circuit_fixed_states", {"request": req})
        self.assertEqual(out["fixed"], ["00", "10"])
        self.assertFalse(out["preserved"])
        self.assertEqual(out["moved"], [{"input": "01", "output": "11"},
                                        {"input": "11", "output": "01"}])
        self.assertEqual(out["total_moved"], 2)
        # restringido a estados que si se conservan
        sub = _ok("circuit_fixed_states", {"request": req, "states": ["10", "00"]})
        self.assertTrue(sub["preserved"])
        self.assertEqual((sub["examined"], sub["moved"]), (2, []))
        # superposicion: h mueve a un estado no base
        h = _ok("circuit_fixed_states", {"request": _req(("h", [0]), qubits=2),
                                         "states": ["00"]})
        self.assertEqual(h["moved"], [{"input": "00", "output": "superposition"}])
        # rechazos: vacio, etiqueta corta, no binaria, repetido, no lista
        for bad in ([], ["0"], ["0a"], ["00", "00"], "00"):
            _, err, _ = asyncio.run(_call("circuit_fixed_states",
                                          {"request": req, "states": bad}))
            self.assertTrue(err, bad)

    def test_uso_control_real(self):
        req = _req(("cx", [0, 1]), qubits=2)
        yes = _ok("circuit_control_check", {"request": req, "control": 0})
        self.assertTrue(yes["controlled"])
        self.assertTrue(yes["acts_when_one"])
        # el objetivo del cx no es control: 01 cambia a 11
        no = _ok("circuit_control_check", {"request": req, "control": 1})
        self.assertFalse(no["controlled"])
        self.assertEqual(no["first_violating_input"], "01")
        self.assertFalse(no["phase_only"])
        # z(0): como control de qubit 1 solo hay cambio de fase
        ph = _ok("circuit_control_check",
                 {"request": _req(("z", [0]), qubits=2), "control": 1})
        self.assertEqual((ph["controlled"], ph["phase_only"]), (False, True))
        # circuito vacio: control valido pero no hace nada
        vac = _ok("circuit_control_check", {"request": _req(qubits=2), "control": 0})
        self.assertEqual((vac["controlled"], vac["acts_when_one"]), (True, False))
        # rechazos: indice fuera de rango, negativo, booleano, texto, 1 qubit
        for bad in (2, -1, True, "0"):
            _, err, _ = asyncio.run(_call("circuit_control_check",
                                          {"request": req, "control": bad}))
            self.assertTrue(err, bad)
        _, err, _ = asyncio.run(_call("circuit_control_check",
                                      {"request": _req(("x", [0]), qubits=1), "control": 0}))
        self.assertTrue(err)

    def test_uso_controlada_de(self):
        cx = _req(("cx", [0, 1]), qubits=2)
        x1 = _req(("x", [1]), qubits=2)
        yes = _ok("circuit_is_controlled_version",
                  {"controlled": cx, "base": x1, "control": 0})
        self.assertTrue(yes["is_controlled_version"])
        # Toffoli es el CX controlado por el qubit 1 (control 1, base cx(0,2))
        tof = _req(("ccx", [0, 1, 2]), qubits=3)
        self.assertTrue(_ok("circuit_is_controlled_version",
                            {"controlled": tof, "base": _req(("cx", [0, 2]), qubits=3),
                             "control": 1})["is_controlled_version"])
        # la base con otra puerta: difiere cuando el control vale 1
        no = _ok("circuit_is_controlled_version",
                 {"controlled": cx, "base": _req(("z", [1]), qubits=2), "control": 0})
        self.assertFalse(no["is_controlled_version"])
        self.assertEqual(no["reason"], "differs_when_one")
        # sin control: x(1) actua tambien con el control en 0
        no = _ok("circuit_is_controlled_version",
                 {"controlled": x1, "base": x1, "control": 0})
        self.assertEqual(no["reason"], "controlled_acts_on_zero")
        self.assertEqual(no["first_differing_input"], "00")
        # la base mueve el control
        no = _ok("circuit_is_controlled_version",
                 {"controlled": cx, "base": _req(("x", [0]), qubits=2), "control": 0})
        self.assertEqual(no["reason"], "base_moves_control")
        # rechazos: indice invalido, booleano, qubits distintos
        for bad in (2, -1, True):
            _, err, _ = asyncio.run(_call("circuit_is_controlled_version",
                                          {"controlled": cx, "base": x1, "control": bad}))
            self.assertTrue(err, bad)
        _, err, _ = asyncio.run(_call("circuit_is_controlled_version",
                                      {"controlled": cx, "base": _req(("x", [1]), qubits=3),
                                       "control": 0}))
        self.assertTrue(err)

    def test_api_controlada_de_regresion_fase_relativa(self):
        # z(1) y cz(0,1) por el control 0: coinciden; fase global -1 de la base (z z... no): x y
        # cx difieren de un control con fase; el control con fase relativa se detecta
        cz = _req(("cz", [0, 1]), qubits=2)
        self.assertTrue(api.circuit_is_controlled_version(
            cz, _req(("z", [1]), qubits=2), 0)["is_controlled_version"])
        self.assertTrue(api.circuit_is_controlled_version(
            cz, _req(("z", [1]), qubits=2), 1)["is_controlled_version"] is False)

    def test_uso_potencia_de(self):
        t1 = _req(("t", [0]),  qubits=1)
        z1 = _req(("z", [0]), qubits=1)
        s1 = _req(("s", [0]), qubits=1)
        # T^4 = Z y T^2 = S, con fase exacta
        out = _ok("circuit_is_power_of", {"circuit": z1, "base": t1, "power": 4})
        self.assertTrue(out["is_power"])
        self.assertTrue(out["exact_phase"])
        self.assertTrue(_ok("circuit_is_power_of",
                            {"circuit": s1, "base": t1, "power": 2})["is_power"])
        # T^3 no es Z
        no = _ok("circuit_is_power_of", {"circuit": z1, "base": t1, "power": 3})
        self.assertFalse(no["is_power"])
        self.assertGreater(no["max_deviation"], 0.1)
        # (ZX)^2 = -I: la identidad es potencia salvo fase global pi
        zx = _req(("z", [0]), ("x", [0]), qubits=1)
        glob = _ok("circuit_is_power_of",
                   {"circuit": _req(qubits=1), "base": zx, "power": 2})
        self.assertTrue(glob["is_power"])
        self.assertFalse(glob["exact_phase"])
        self.assertAlmostEqual(glob["global_phase_radians"], 3.141592653589793)
        # rechazos: potencia invalida, booleana, qubits distintos, demasiados qubits
        for bad in (0, 65, True, 2.0, "2"):
            _, err, _ = asyncio.run(_call("circuit_is_power_of",
                                          {"circuit": z1, "base": t1, "power": bad}))
            self.assertTrue(err, bad)
        _, err, _ = asyncio.run(_call("circuit_is_power_of",
                                      {"circuit": z1, "base": _req(qubits=2), "power": 1}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_is_power_of",
                                      {"circuit": _req(qubits=5), "base": _req(qubits=5),
                                       "power": 1}))
        self.assertTrue(err)

    def test_uso_unitaria_real(self):
        # H y CX son reales; S y T no; S dos veces (Z) si; fase global i sobre X sigue siendo real
        self.assertTrue(_ok("circuit_is_real", {"request": _req(("h", [0]), qubits=1)})["real"])
        self.assertTrue(_ok("circuit_is_real",
                            {"request": _req(("cx", [0, 1]), qubits=2)})["real"])
        s = _ok("circuit_is_real", {"request": _req(("s", [0]), qubits=1)})
        self.assertFalse(s["real"])
        self.assertAlmostEqual(s["max_imaginary"], 1.0)
        self.assertFalse(_ok("circuit_is_real", {"request": _req(("t", [0]), qubits=1)})["real"])
        self.assertTrue(_ok("circuit_is_real",
                            {"request": _req(("s", [0]), ("s", [0]), qubits=1)})["real"])
        # Y = i*X*Z es real salvo fase global
        y = _ok("circuit_is_real", {"request": _req(("y", [0]), qubits=1)})
        self.assertTrue(y["real"])
        self.assertNotAlmostEqual(y["global_phase_radians"], 0.0)
        # rechazo: demasiados qubits
        _, err, _ = asyncio.run(_call("circuit_is_real", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_unitaria_real_regresion_t_cuatro_y_hadamard_con_fase(self):
        self.assertTrue(api.circuit_is_real(_req(*[("t", [0])] * 4, qubits=1))["real"])
        self.assertFalse(api.circuit_is_real(_req(*[("t", [0])] * 2, qubits=1))["real"])
        # H S H no es real; H Z H = X si
        self.assertFalse(api.circuit_is_real(
            _req(("h", [0]), ("s", [0]), ("h", [0]), qubits=1))["real"])
        self.assertTrue(api.circuit_is_real(
            _req(("h", [0]), ("z", [0]), ("h", [0]), qubits=1))["real"])

    def test_uso_fidelidad_proceso(self):
        # T frente a la identidad: |1+e^{i pi/4}|^2 / 4 = 0.853553; Z frente a identidad: 0
        t = _ok("circuit_process_fidelity", {"first": _req(("t", [0]), qubits=1),
                                              "second": _req(qubits=1)})
        self.assertAlmostEqual(t["process_fidelity"], 0.853553390593, places=9)
        self.assertAlmostEqual(t["average_gate_fidelity"], (2 * 0.853553390593 + 1) / 3, places=9)
        z = _ok("circuit_process_fidelity", {"first": _req(("z", [0]), qubits=1),
                                              "second": _req(qubits=1)})
        self.assertEqual(z["process_fidelity"], 0.0)
        # S;S es Z (fidelidad 1) y T frente a Tdg vale 0.5
        szz = _ok("circuit_process_fidelity", {"first": _req(("s", [0]), ("s", [0]), qubits=1),
                                                "second": _req(("z", [0]), qubits=1)})
        self.assertEqual(szz["process_fidelity"], 1.0)
        td = _ok("circuit_process_fidelity", {"first": _req(("t", [0]), qubits=1),
                                               "second": _req(("tdg", [0]), qubits=1)})
        self.assertAlmostEqual(td["process_fidelity"], 0.5, places=9)
        # rechazos: anchos distintos y mas de 4 qubits
        _, err, _ = asyncio.run(_call("circuit_process_fidelity",
                                      {"first": _req(qubits=1), "second": _req(qubits=2)}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_process_fidelity",
                                      {"first": _req(qubits=5), "second": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_fidelidad_proceso_regresion_fase_global_y_simetria(self):
        # fase global irrelevante: Y frente a (Z;X) vale 1; la fidelidad es simetrica
        zx = _req(("z", [0]), ("x", [0]), qubits=1)
        y = _req(("y", [0]), qubits=1)
        self.assertEqual(api.circuit_process_fidelity(y, zx)["process_fidelity"], 1.0)
        a = api.circuit_process_fidelity(_req(("cx", [0, 1]), qubits=2), _req(qubits=2))
        b = api.circuit_process_fidelity(_req(qubits=2), _req(("cx", [0, 1]), qubits=2))
        self.assertEqual(a["process_fidelity"], b["process_fidelity"])
        self.assertAlmostEqual(a["process_fidelity"], 4 / 16, places=9)  # tr(CX)=2

    def test_api_potencia_regresion_orden_y_potencia_uno(self):
        # potencia 1 es equivalencia salvo fase; CX no es potencia de H(1)
        cx = _req(("cx", [0, 1]), qubits=2)
        self.assertTrue(api.circuit_is_power_of(cx, cx, 1)["is_power"])
        self.assertFalse(api.circuit_is_power_of(cx, _req(("h", [1]), qubits=2), 1)["is_power"])
        # CX^2 = identidad de dos qubits
        self.assertTrue(api.circuit_is_power_of(_req(qubits=2), cx, 2)["is_power"])

    def test_api_control_regresion_toffoli_y_no_control(self):
        tof = _req(("ccx", [0, 1, 2]), qubits=3)
        self.assertTrue(api.circuit_control_check(tof, 0)["controlled"])
        self.assertTrue(api.circuit_control_check(tof, 1)["controlled"])
        self.assertFalse(api.circuit_control_check(tof, 2)["controlled"])
        # x(0) con control 0 cambia la mitad de control=0
        self.assertFalse(api.circuit_control_check(_req(("x", [0]), qubits=2), 0)["controlled"])

    def test_api_estados_fijos_regresion_fase_y_orden(self):
        # z solo anade fase: todo estado base sigue fijo; x(1) mueve 00 a 10 (qubit 0 a la derecha)
        self.assertTrue(api.circuit_fixed_states(_req(("z", [0]), qubits=2))["preserved"])
        out = api.circuit_fixed_states(_req(("x", [1]), qubits=2), ["00"])
        self.assertEqual(out["moved"], [{"input": "00", "output": "10"}])

    def test_api_verificar_permutacion_regresion_fase_y_orden(self):
        # z solo anade fase: sigue cumpliendo la tabla identidad; qubit 0 va a la derecha
        out = api.circuit_check_permutation(_req(("z", [0]), qubits=2),
                                            [{"input": "01", "output": "01"}])
        self.assertTrue(out["matches"])
        out = api.circuit_check_permutation(_req(("x", [1]), qubits=2),
                                            [{"input": "00", "output": "10"}])
        self.assertTrue(out["matches"])

    def test_api_sugerir_deshacer_regresion_bloque_de_uso(self):
        # el uso (x sobre el dato 1) queda fuera del bloque: solo calcular cx(0,2)
        req = _req(("cx", [0, 2]), ("x", [1]))
        out = api.circuit_suggest_uncompute(req, [2])
        self.assertEqual(out["suggestions"][0]["block"], [0, 1])
        self.assertEqual(len(req["gates"]), 2)
        with self.assertRaises(ValueError):
            api.circuit_suggest_uncompute(_req(*[("x", [0])] * 17), [2])

    def test_api_equivalencia_ancillas_regresion_fase_global(self):
        # z z = identidad; con fase global distinta sigue equivaliendo
        out = api.circuit_equivalent_with_ancillas(
            _req(("x", [0]), ("z", [0]), ("x", [0]), ("z", [0])), _req(), [2])
        self.assertTrue(out["equivalent"])

    def test_api_find_ancillas_regresion_sin_gates(self):
        out = api.circuit_find_ancillas(_req(qubits=2))
        self.assertEqual((out["clean_ancillas"], out["dirty_qubits"], out["idle_qubits"]),
                         ([], [], [0, 1]))

    def test_api_uncompute_regresion_sin_tocar_original(self):
        req = _req(*SUCIO)
        api.circuit_uncompute(req, 0, 2)
        self.assertEqual(len(req["gates"]), 2)

    def test_api_datos_intactos_regresion(self):
        out = api.circuit_ancilla_check(_req(("x", [0]), ("x", [0])), [2])
        self.assertTrue(out["clean"] and out["data_unchanged"])


if __name__ == "__main__":
    unittest.main()
