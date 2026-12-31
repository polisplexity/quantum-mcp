"""circuit_simplify(all_rules): una sola opcion activa todas las reescrituras."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class SimplifyAllRulesTests(unittest.TestCase):
    def test_todas_las_reglas_en_una_llamada_uso_simplificar_todo(self):
        request = _req(("z", [0]), ("swap", [0, 1]), ("z", [1]),
                       ("h", [0]), ("z", [0]), ("h", [0]),
                       ("t", [1]), ("t", [1]),
                       ("cx", [0, 1]), ("cx", [1, 0]), ("cx", [0, 1]))
        base = api.circuit_simplify(request)
        out = api.circuit_simplify(request, all_rules=True, verify=True)
        self.assertEqual(base["gate_count"], 11)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("swap", [0, 1]), ("x", [0]), ("s", [1]), ("swap", [0, 1])])
        self.assertTrue(out["verified"]["equivalent"], out["verified"])
        for key in ("folded", "fused", "swapped"):
            self.assertIn(key, out)

    def test_punto_fijo_en_una_llamada_uso_simplificar_punto_fijo(self):
        request = _req(("h", [0]), ("sdg", [2]), ("tdg", [2]), ("tdg", [2]),
                       ("swap", [0, 1]), qubits=3)
        out = api.circuit_simplify(request, all_rules=True, verify=True)
        self.assertEqual([(g["gate"], g["qubits"]) for g in out["request"]["gates"]],
                         [("h", [0]), ("z", [2]), ("swap", [0, 1])])
        self.assertEqual(out["gate_count"], 3)
        self.assertEqual(out["passes"], 2)
        self.assertEqual(out["extra_pass_removed_gates"], 1)
        self.assertTrue(out["verified"]["equivalent"], out["verified"])
        # una segunda llamada ya no encuentra nada que quitar
        again = api.circuit_simplify(out["request"], all_rules=True)
        self.assertEqual(again["gate_count"], 3)
        self.assertEqual(again["passes"], 1)
        # sin all_rules el comportamiento anterior no cambia: sin claves nuevas
        plain = api.circuit_simplify(request, merge_phases=True)
        self.assertNotIn("passes", plain)

    def test_igual_a_activar_cada_regla(self):
        request = _req(("h", [0]), ("x", [0]), ("h", [0]), ("z", [1]), ("swap", [0, 1]), ("z", [0]))
        manual = api.circuit_simplify(request, merge_phases=True, fold_hadamards=True,
                                      fuse_swaps=True, flip_cx=True, through_swaps=True,
                                      x_control=True)
        out = api.circuit_simplify(request, all_rules=True)
        self.assertEqual(out.pop("passes"), 1)  # ya estable en una ronda: mismo resultado
        self.assertEqual(out, manual)

    def test_negativos(self):
        request = _req(("z", [0]), ("swap", [0, 1]), ("z", [1]))
        for bad in (1, "true", None):
            with self.assertRaises(ValueError):
                api.circuit_simplify(request, all_rules=bad)
        # por defecto no cambia nada respecto a antes
        self.assertEqual(api.circuit_simplify(request)["gate_count"], 3)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SimplifyAllRulesMcpTests(unittest.TestCase):
    def test_recorrido_mcp_punto_fijo_uso_simplificar_punto_fijo_mcp(self):
        # h; sdg tdg tdg; swap: una ronda deja 3 puertas en la rotacion, el punto fijo da z
        request = _req(("h", [0]), ("sdg", [1]), ("tdg", [1]), ("tdg", [1]),
                       ("swap", [0, 1]))
        _, err, text = asyncio.run(_call(
            "circuit_simplify", {"request": request, "all_rules": True, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([g["gate"] for g in out["request"]["gates"]], ["h", "z", "swap"])
        self.assertEqual(out["passes"], 2)
        self.assertTrue(out["verified"]["equivalent"], out["verified"])
        # oraculo independiente: mismo histograma antes y despues
        _, e1, t1 = asyncio.run(_call("circuit_simulate", {"request": request}))
        _, e2, t2 = asyncio.run(_call("circuit_simulate", {"request": out["request"]}))
        self.assertFalse(e1 or e2)
        self.assertEqual(json.loads(t1)["counts"], json.loads(t2)["counts"])
        # control negativo: all_rules no booleano se rechaza por MCP
        _, err, _ = asyncio.run(_call(
            "circuit_simplify", {"request": request, "all_rules": "true"}))
        self.assertTrue(err)
        # sin all_rules no aparece passes
        _, err, text = asyncio.run(_call("circuit_simplify", {"request": request}))
        self.assertFalse(err, text)
        self.assertNotIn("passes", json.loads(text))

    def test_banderas_booleanas_estrictas_en_otras_herramientas_uso_banderas_estrictas_mcp(self):
        request = _req(("h", [0]), ("cx", [0, 1]))
        casos = {
            "circuit_inverse": {"request": request},
            "circuit_rebase_cz": {"request": request},
            "circuit_compare_noise": {"request": request, "readout_error": 0.05},
        }
        flags = {"circuit_inverse": "verify", "circuit_rebase_cz": "verify",
                 "circuit_compare_noise": "benchmark"}
        for name, args in casos.items():
            flag = flags[name]
            # positivo: booleano real aceptado
            _, err, text = asyncio.run(_call(name, {**args, flag: True}))
            self.assertFalse(err, f"{name}: {text}")
            # negativo: cadena y entero se rechazaban en silencio antes del cambio
            for bad in ("true", 1):
                _, err, _ = asyncio.run(_call(name, {**args, flag: bad}))
                self.assertTrue(err, f"{name} acepto {flag}={bad!r}")


if __name__ == "__main__":
    unittest.main()
