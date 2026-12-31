"""circuit_prune: aproximar un circuito quitando las puertas que menos pesan. Local."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# H T H en q0: P(1) = sin^2(pi/8) = (1 - cos(pi/4)) / 2. Sin T queda H H = identidad.
HTH = _req(1, [("h", (0,)), ("t", (0,)), ("h", (0,))])
SIN_T = (1 - math.cos(math.pi / 4)) / 2
# Bell + Z(0) + S(1): Z y S solo cambian fases.
BELL_FASES = _req(2, [("h", (0,)), ("cx", (0, 1)), ("z", (0,)), ("s", (1,))])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class PruneMcpTests(unittest.TestCase):
    def test_mcp_aproxima_quitando_t_uso_podar_circuito(self):
        # Oraculo a mano: quitar T da TV sin^2(pi/8) = 0.146447; quitar una H da 0.353553.
        _, err, text = asyncio.run(_call("circuit_prune",
                                         {"request": HTH, "tolerance": 0.15}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["removed"], [{"index": 1, "gate": {"gate": "t", "qubits": [0]}}])
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "h"])
        self.assertAlmostEqual(out["total_variation"], SIN_T, places=9)
        self.assertEqual((out["gates_before"], out["gates_after"]), (3, 2))

    def test_mcp_dice_que_tolerancia_haria_falta_uso_poda_siguiente(self):
        # Oraculo a mano: con 0.1 no se quita nada y lo mas barato (T, indice 1) cuesta sin^2(pi/8).
        _, err, text = asyncio.run(_call("circuit_prune", {"request": HTH, "tolerance": 0.1}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["steps"], [])
        self.assertEqual(out["next_removal"]["index"], 1)
        self.assertAlmostEqual(out["next_removal"]["total_variation"], SIN_T, places=9)
        # Con tolerancia 0.15 se quita T (coste acumulado 0.146447) y lo siguiente cuesta mas.
        _, err, text = asyncio.run(_call("circuit_prune", {"request": HTH, "tolerance": 0.15}))
        out = json.loads(text)
        self.assertEqual(len(out["steps"]), 1)
        self.assertAlmostEqual(out["steps"][0], SIN_T, places=9)
        self.assertGreater(out["next_removal"]["total_variation"], 0.15)

    def test_mcp_muestra_distribucion_antes_y_despues_uso_poda_distribucion(self):
        # Oraculo a mano: H T H da P(1)=sin^2(pi/8); sin T (H H) da P(0)=1.
        _, err, text = asyncio.run(_call("circuit_prune",
                                         {"request": HTH, "tolerance": 0.15}))
        self.assertFalse(err, text)
        probs = json.loads(text)["probabilities"]
        self.assertAlmostEqual(probs["original"]["1"], SIN_T, places=9)
        self.assertAlmostEqual(probs["original"]["0"], 1 - SIN_T, places=9)
        self.assertEqual(list(probs["pruned"]), ["0"])
        self.assertAlmostEqual(probs["pruned"]["0"], 1.0, places=9)
        # Sin poda (tolerancia corta) ambas distribuciones coinciden.
        _, err, text = asyncio.run(_call("circuit_prune", {"request": HTH, "tolerance": 0.1}))
        same = json.loads(text)["probabilities"]
        self.assertEqual(same["original"], same["pruned"])
        # Control negativo: tolerancia invalida sigue rechazada sin distribucion.
        _, err, _ = asyncio.run(_call("circuit_prune", {"request": HTH, "tolerance": 2}))
        self.assertTrue(err)

    def test_next_removal_nulo_si_se_vacia_y_pasos_coinciden(self):
        out = api.circuit_prune(HTH, 1)
        self.assertIsNone(out["next_removal"])
        self.assertEqual(len(out["steps"]), 3)
        self.assertEqual(out["steps"][-1], out["total_variation"])
        self.assertAlmostEqual(out["steps"][0], SIN_T, places=9)

    def test_mcp_rechaza_tolerancia_invalida(self):
        for bad in (1.5, -0.1, "0.1", True):
            _, err, _ = asyncio.run(_call("circuit_prune", {"request": HTH, "tolerance": bad}))
            self.assertTrue(err, bad)


class PruneUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_prune", api.circuit_capabilities()["operations"])

    def test_tolerancia_corta_no_quita_nada(self):
        out = api.circuit_prune(HTH, 0.1)
        self.assertEqual(out["removed"], [])
        self.assertEqual(out["request"]["gates"], HTH["gates"])
        self.assertEqual(out["total_variation"], 0.0)

    def test_tolerancia_cero_quita_solo_las_inertes(self):
        out = api.circuit_prune(BELL_FASES, 0)
        self.assertEqual(sorted(r["index"] for r in out["removed"]), [2, 3])
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "cx"])
        self.assertEqual(out["total_variation"], 0.0)

    def test_tolerancia_uno_vacia_el_circuito(self):
        out = api.circuit_prune(HTH, 1)
        self.assertEqual(out["gates_after"], 0)
        self.assertLessEqual(out["total_variation"], 1.0)

    def test_limite_de_puertas_y_entrada_intacta(self):
        big = _req(1, [("x", (0,))] * (api.MAX_PRUNE_GATES + 1))
        with self.assertRaises(ValueError):
            api.circuit_prune(big, 0.5)
        before = json.dumps(HTH, sort_keys=True)
        api.circuit_prune(HTH, 0.2)
        self.assertEqual(json.dumps(HTH, sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
