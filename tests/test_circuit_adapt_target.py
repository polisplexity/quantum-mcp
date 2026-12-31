"""circuit_adapt_target: devuelve el circuito ya adaptado a una base y un mapa de acoplamiento."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client

TRIANGULO = (("cx", [0, 2]), ("cx", [0, 1]), ("cx", [1, 2]))


def _pares_linea(request):
    return [sorted(g["qubits"]) for g in request["gates"] if len(g["qubits"]) == 2]


class AdaptarDestinoTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_adaptar_destino_uso_adaptar_destino(self):
        out = _ok("circuit_adapt_target", {"request": _req(*TRIANGULO, qubits=3),
                                           "basis": ["h", "cz"], "topology": "line"})
        adaptado = out["request"]
        # oraculo independiente: solo puertas de la base y pares vecinos de la linea
        self.assertTrue({g["gate"] for g in adaptado["gates"]} <= {"h", "cz"})
        for a, b in _pares_linea(adaptado):
            self.assertEqual(b - a, 1)
        self.assertTrue(out["in_basis"] and out["coupled"])
        self.assertGreater(out["swaps_inserted"], 0)
        self.assertEqual(out["gate_count"], len(adaptado["gates"]))
        # control negativo: base inviable y falta de conectividad dan error
        _, err, _ = asyncio.run(_call("circuit_adapt_target",
                                      {"request": _req(*TRIANGULO, qubits=3),
                                       "basis": ["t"], "topology": "line"}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_adapt_target",
                                      {"request": _req(*TRIANGULO, qubits=3),
                                       "basis": ["h", "cz"]}))
        self.assertTrue(err)

    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_adaptar_verificado_uso_adaptar_verificado(self):
        req = _req(*TRIANGULO, qubits=3)
        out = _ok("circuit_adapt_target", {"request": req, "basis": ["h", "cz"],
                                           "topology": "line", "verify": True})
        self.assertIs(out["verified"]["equivalent"], True)
        # oraculo independiente: equivalencia exacta con el original reetiquetado
        original = api.circuit_relabel(req, out["mapping"])["request"]
        self.assertTrue(api.circuit_equivalent(original, out["request"])["equivalent"])
        # sin verify no hay bloque; control negativo: un circuito alterado no es equivalente
        self.assertNotIn("verified", _ok("circuit_adapt_target", {
            "request": req, "basis": ["h", "cz"], "topology": "line"}))
        roto = {**out["request"], "gates": out["request"]["gates"][:-1]}
        self.assertFalse(api.circuit_equivalent(original, roto)["equivalent"])
        _, err, _ = asyncio.run(_call("circuit_adapt_target", {
            "request": req, "basis": ["h", "cz"], "topology": "line", "verify": "si"}))
        self.assertTrue(err)

    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_adaptar_simplificado_uso_adaptar_simplificado(self):
        req = _req(*TRIANGULO, qubits=3)
        args = {"request": req, "basis": ["h", "cz"], "topology": "line"}
        base = _ok("circuit_adapt_target", args)
        out = _ok("circuit_adapt_target", {**args, "simplify": True, "verify": True})
        # el recorrido por MCP acorta el circuito y declara cuanto
        self.assertGreater(out["simplified"]["removed_gates"], 0)
        self.assertEqual(out["simplified"]["gate_count_before"], base["gate_count"])
        self.assertEqual(out["gate_count"],
                         base["gate_count"] - out["simplified"]["removed_gates"])
        self.assertEqual(out["gate_count"], len(out["request"]["gates"]))
        # oraculo independiente: base, acoplamiento y equivalencia exacta se conservan
        self.assertTrue({g["gate"] for g in out["request"]["gates"]} <= {"h", "cz"})
        for a, b in _pares_linea(out["request"]):
            self.assertEqual(b - a, 1)
        original = api.circuit_relabel(req, out["mapping"])["request"]
        self.assertTrue(api.circuit_equivalent(original, out["request"])["equivalent"])
        self.assertIs(out["verified"]["equivalent"], True)
        # sin simplify no hay bloque; control negativo: valor no booleano se rechaza
        self.assertNotIn("simplified", base)
        _, err, _ = asyncio.run(_call("circuit_adapt_target", {**args, "simplify": 1}))
        self.assertTrue(err)

    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_elegir_y_adaptar_uso_elegir_y_adaptar(self):
        req = _req(*TRIANGULO, qubits=3)
        args = {"request": req, "bases": [["h", "cz"], ["h", "cx"]], "topology": "line"}
        base = _ok("circuit_choose_target", args)
        out = _ok("circuit_choose_target", {**args, "adapt": True, "simplify": True})
        mejor = out["best"]
        self.assertIsNotNone(mejor)
        # oraculo independiente: es lo que entrega circuit_adapt_target para la base elegida
        directo = _ok("circuit_adapt_target", {"request": req, "basis": args["bases"][mejor],
                                               "topology": "line", "simplify": True})
        self.assertEqual(out["adapted"]["request"], directo["request"])
        self.assertEqual(out["adapted"]["gate_count"], out["options"][mejor]["gate_count"])
        self.assertTrue(out["adapted"]["in_basis"] and out["adapted"]["coupled"])
        # sin adapt no hay bloque; base inviable da adapted nulo; no booleano se rechaza
        self.assertNotIn("adapted", base)
        nada = _ok("circuit_choose_target", {**args, "bases": [["t"]], "adapt": True})
        self.assertIsNone(nada["best"])
        self.assertIsNone(nada["adapted"])
        _, err, _ = asyncio.run(_call("circuit_choose_target", {**args, "adapt": 1}))
        self.assertTrue(err)

    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_elegir_adaptar_verificado_uso_elegir_adaptar_verificado(self):
        req = _req(*TRIANGULO, qubits=3)
        args = {"request": req, "bases": [["h", "cz"], ["h", "cx"]], "topology": "line",
                "adapt": True}
        out = _ok("circuit_choose_target", {**args, "verify": True, "simplify": True})
        mejor = out["best"]
        # oraculo independiente: el bloque verificado coincide con adapt_target verify
        directo = _ok("circuit_adapt_target", {"request": req, "basis": args["bases"][mejor],
                                               "topology": "line", "simplify": True,
                                               "verify": True})
        self.assertEqual(out["adapted"]["verified"], directo["verified"])
        self.assertTrue(out["adapted"]["verified"]["equivalent"])
        # sin verify no hay bloque; verify sin adapt y no booleano se rechazan
        self.assertNotIn("verified", _ok("circuit_choose_target", args)["adapted"])
        _, err, _ = asyncio.run(_call("circuit_choose_target",
                                      {**args, "adapt": False, "verify": True}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_choose_target", {**args, "verify": 1}))
        self.assertTrue(err)

    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_elegir_con_presupuesto_uso_elegir_con_presupuesto(self):
        req = _req(*TRIANGULO, qubits=3)
        args = {"request": req, "bases": [["h", "cz"], ["h", "cx"]], "topology": "line",
                "adapt": True}
        base = _ok("circuit_choose_target", args)
        dos = base["options"][1]["two_qubit_gates"]
        self.assertGreater(dos, 0)
        # oraculo independiente: dos qubits contados en el circuito adaptado entregado
        self.assertEqual(dos, len(_pares_linea(base["adapted"]["request"])))
        # presupuesto justo: igual que sin presupuesto, y cada opcion lo declara
        justo = _ok("circuit_choose_target", {**args, "max_two_qubit_gates": dos})
        self.assertEqual(justo["best"], base["best"])
        self.assertTrue(all(o["within_budget"] for o in justo["options"]))
        self.assertNotIn("within_budget", base["options"][0])
        # un presupuesto menor deja sin base elegida ni circuito adaptado
        corto = _ok("circuit_choose_target", {**args, "max_two_qubit_gates": dos - 1})
        self.assertIsNone(corto["best"])
        self.assertIsNone(corto["adapted"])
        self.assertFalse(any(o["within_budget"] for o in corto["options"]))
        # negativos: negativo, booleano y texto se rechazan
        for malo in (-1, True, "9"):
            _, err, _ = asyncio.run(_call("circuit_choose_target",
                                          {**args, "max_two_qubit_gates": malo}))
            self.assertTrue(err, malo)

    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_elegir_con_profundidad_uso_elegir_con_profundidad(self):
        req = _req(*TRIANGULO, qubits=3)
        args = {"request": req, "bases": [["h", "cz"], ["h", "cx"]], "topology": "line",
                "adapt": True}
        base = _ok("circuit_choose_target", args)
        mejor = base["best"]
        prof = base["options"][mejor]["depth"]
        self.assertGreater(prof, 0)
        # oraculo independiente: la profundidad pedida es la del circuito adaptado entregado
        capas = {}
        for g in base["adapted"]["request"]["gates"]:
            capa = 1 + max(capas.get(q, 0) for q in g["qubits"])
            for q in g["qubits"]:
                capas[q] = capa
        self.assertEqual(prof, max(capas.values()))
        # presupuesto justo: igual que sin presupuesto; menor: ninguna base ni circuito
        justo = _ok("circuit_choose_target", {**args, "max_depth": prof})
        self.assertEqual(justo["best"], mejor)
        self.assertTrue(justo["options"][mejor]["within_budget"])
        self.assertNotIn("within_budget", base["options"][0])
        corto = _ok("circuit_choose_target", {**args, "max_depth": prof - 1})
        self.assertFalse(corto["options"][mejor]["within_budget"])
        self.assertNotEqual(corto["best"], mejor)
        # los dos presupuestos se combinan: basta que uno falle para quedar fuera
        mixto = _ok("circuit_choose_target", {**args, "max_depth": prof,
                                              "max_two_qubit_gates": 0})
        self.assertIsNone(mixto["best"])
        self.assertIsNone(mixto["adapted"])
        for malo in (-1, True, "9"):
            _, err, _ = asyncio.run(_call("circuit_choose_target",
                                          {**args, "max_depth": malo}))
            self.assertTrue(err, malo)

    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_elegir_simplificado_uso_elegir_simplificado(self):
        req = _req(*TRIANGULO, qubits=3)
        args = {"request": req, "bases": [["h", "cz"], ["h", "cx"]], "topology": "line"}
        base = _ok("circuit_choose_target", args)
        out = _ok("circuit_choose_target", {**args, "simplify": True})
        # la base h,cz deja pares h h que se cancelan: el coste baja y lo declara
        cz = out["options"][0]
        self.assertGreater(cz["removed_gates"], 0)
        self.assertEqual(cz["gate_count"], base["options"][0]["gate_count"] - cz["removed_gates"])
        # oraculo independiente: coincide con lo que entrega circuit_adapt_target simplificado
        adaptado = _ok("circuit_adapt_target", {"request": req, "basis": ["h", "cz"],
                                                "topology": "line", "simplify": True})
        self.assertEqual(cz["gate_count"], adaptado["gate_count"])
        self.assertEqual(cz["two_qubit_gates"], adaptado["two_qubit_gates"])
        # sin simplify no hay campo; control negativo: no booleano se rechaza
        self.assertNotIn("removed_gates", base["options"][0])
        _, err, _ = asyncio.run(_call("circuit_choose_target", {**args, "simplify": 1}))
        self.assertTrue(err)

    def test_api_adaptar_destino_regresion(self):
        req = _req(*TRIANGULO, qubits=3)
        salida = api.circuit_adapt_target(req, ["h", "cx"], topology="line")
        elegido = api.circuit_choose_target(req, [["h", "cx"]], topology="line")["options"][0]
        for clave in ("swaps_inserted", "gate_count", "two_qubit_gates", "depth", "mapping"):
            self.assertEqual(salida[clave], elegido[clave])
        # un circuito ya compatible no gana SWAPs
        simple = api.circuit_adapt_target(_req(("cx", [0, 1]), qubits=2), ["cx"],
                                          topology="line")
        self.assertEqual(simple["swaps_inserted"], 0)
        with self.assertRaises(ValueError):
            api.circuit_adapt_target(req, ["t"], topology="line")
        self.assertIn("circuit_adapt_target", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
