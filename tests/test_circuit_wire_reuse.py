"""circuit_wire_reuse: cuantas lineas fisicas necesita el circuito si se reutilizan qubits."""

import asyncio
import itertools
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


CHAIN = _req(("cx", [0, 1]), ("cx", [1, 2]), ("cx", [2, 3]))
SLIDE = _req(("cx", [0, 1]), ("h", [1]), ("h", [2]), qubits=3)
PARALLEL = _req(("cx", [0, 1]), ("cx", [2, 3]))


class WireReuseApiTests(unittest.TestCase):
    def test_cadena_a_mano(self):
        # capas: cx01 -> 0, cx12 -> 1, cx23 -> 2. Vidas: q0 [0,0], q1 [0,1], q2 [1,2], q3 [2,2].
        out = api.circuit_wire_reuse(CHAIN)
        self.assertEqual((out["min_width"], out["used"], out["saved"]), (2, 4, 2))
        self.assertEqual([w["qubits"] for w in out["wires"]], [[0, 2], [1, 3]])
        self.assertEqual([(r["qubit"], r["first"], r["last"]) for r in out["live"]],
                         [(0, 0, 0), (1, 0, 1), (2, 1, 2), (3, 2, 2)])
        self.assertEqual(out["unused"], [])

    def test_paralelas_no_se_pueden_reutilizar(self):
        out = api.circuit_wire_reuse(PARALLEL)
        self.assertEqual((out["min_width"], out["saved"]), (4, 0))

    def test_qubit_sin_puertas_no_ocupa_linea(self):
        out = api.circuit_wire_reuse(_req(("cx", [0, 2]), qubits=4))
        self.assertEqual((out["min_width"], out["unused"]), (2, [1, 3]))

    def test_sin_puertas(self):
        out = api.circuit_wire_reuse(_req(qubits=3))
        self.assertEqual((out["min_width"], out["used"], out["wires"], out["unused"]),
                         (0, 0, [], [0, 1, 2]))

    def test_coincide_con_maximo_solape_independiente(self):
        req = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), ("h", [4]), ("cx", [2, 3]),
                   ("cx", [3, 4]), ("cz", [4, 5]), qubits=6)
        layers = api.circuit_layers(req)["layers"]
        span = {}
        for n, layer in enumerate(layers):
            for item in layer:
                for w in item["qubits"]:
                    lo, _ = span.get(w, (n, n))
                    span[w] = (lo, n)
        overlap = max(sum(1 for lo, hi in span.values() if lo <= n <= hi)
                      for n in range(len(layers)))
        out = api.circuit_wire_reuse(req)
        self.assertEqual(out["min_width"], overlap)
        # Ninguna linea tiene dos qubits con vidas solapadas.
        for wire in out["wires"]:
            spans = [(span[q][0], span[q][1]) for q in wire["qubits"]]
            for (a, b), (c, d) in itertools.combinations(spans, 2):
                self.assertTrue(b < c or d < a, wire)

    def test_rechaza_entrada_invalida(self):
        bad = _req(("cx", [0, 9]), qubits=4)
        with self.assertRaises(ValueError):
            api.circuit_wire_reuse(bad)

    def test_alap_a_mano(self):
        # cx01 en capa 0, h1 en capa 1; h2 libre: ASAP en capa 0 (q0,q1,q2 vivos = 3),
        # ALAP en capa 1 (q1,q2 vivos; q0 ya termino) = 2.
        out = api.circuit_wire_reuse(SLIDE, schedule="alap")
        self.assertEqual((out["schedule"], out["min_width"]), ("alap", 2))
        self.assertEqual((out["asap_width"], out["alap_width"]), (3, 2))
        self.assertEqual([w["qubits"] for w in out["wires"]], [[0, 2], [1]])
        self.assertEqual({r["qubit"]: (r["first"], r["last"]) for r in out["live"]},
                         {0: (0, 0), 1: (0, 1), 2: (1, 1)})

    def test_defecto_sigue_siendo_asap(self):
        out = api.circuit_wire_reuse(SLIDE)
        self.assertEqual((out["schedule"], out["min_width"], out["alap_width"]), ("asap", 3, None))
        self.assertEqual(api.circuit_wire_reuse(CHAIN)["wires"],
                         api.circuit_wire_reuse(CHAIN, schedule="asap")["wires"])

    def test_best_elige_el_menor_y_empata_a_asap(self):
        self.assertEqual(api.circuit_wire_reuse(SLIDE, schedule="best")["schedule"], "alap")
        tie = api.circuit_wire_reuse(CHAIN, schedule="best")
        self.assertEqual((tie["schedule"], tie["asap_width"], tie["alap_width"]), ("asap", 2, 2))

    def test_alap_nunca_solapa_vidas_en_una_linea(self):
        out = api.circuit_wire_reuse(SLIDE, schedule="alap")
        live = {r["qubit"]: (r["first"], r["last"]) for r in out["live"]}
        for wire in out["wires"]:
            for a, b in itertools.combinations(wire["qubits"], 2):
                self.assertTrue(live[a][1] < live[b][0] or live[b][1] < live[a][0])

    def test_rechaza_schedule_desconocido(self):
        with self.assertRaises(ValueError):
            api.circuit_wire_reuse(CHAIN, schedule="medio")


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class WireReuseMcpTests(unittest.TestCase):
    def test_uso_reutilizar_lineas(self):
        tools, err, text = asyncio.run(_call("circuit_wire_reuse", {"request": CHAIN}))
        self.assertFalse(err, text)
        self.assertIn("circuit_wire_reuse", tools)
        out = json.loads(text)
        self.assertEqual((out["min_width"], out["saved"]), (2, 2))
        self.assertEqual([w["qubits"] for w in out["wires"]], [[0, 2], [1, 3]])
        _, err, _ = asyncio.run(_call("circuit_wire_reuse",
                                      {"request": _req(("cx", [0, 9]))}))
        self.assertTrue(err)

    def test_uso_reutilizar_lineas_alap(self):
        tools, err, text = asyncio.run(_call("circuit_wire_reuse",
                                             {"request": SLIDE, "schedule": "best"}))
        self.assertFalse(err, text)
        self.assertIn("circuit_wire_reuse", tools)
        out = json.loads(text)
        self.assertEqual((out["schedule"], out["asap_width"], out["alap_width"],
                          out["min_width"]), ("alap", 3, 2, 2))
        _, err, _ = asyncio.run(_call("circuit_wire_reuse",
                                      {"request": SLIDE, "schedule": "medio"}))
        self.assertTrue(err)
