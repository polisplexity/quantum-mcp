"""circuit_critical_path: cadena de dependencias que fija la profundidad, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano. Capas ASAP: h0=0, h1=0, cx01=1, x0=2, x0=3, cx01=4.
# Cadena critica (empate en capa 0 -> indice menor): puertas 0,2,3,4,5.
_GATES = (("h", [0]), ("h", [1]), ("cx", [0, 1]), ("x", [0]), ("x", [0]), ("cx", [0, 1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CriticalPathMcpTests(unittest.TestCase):
    def test_mcp_cadena_critica_uso_circuit_critical_path(self):
        tools, err, text = asyncio.run(_call("circuit_critical_path", {"request": _req(*_GATES)}))
        self.assertIn("circuit_critical_path", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([p["index"] for p in out["path"]], [0, 2, 3, 4, 5])
        self.assertEqual([p["layer"] for p in out["path"]], [0, 1, 2, 3, 4])
        self.assertEqual((out["length"], out["depth"], out["two_qubit"]), (5, 5, 2))

    def test_mcp_rechaza_circuito_invalido(self):
        _, err, _ = asyncio.run(_call("circuit_critical_path", {"request": _req(("cx", [0, 5]))}))
        self.assertTrue(err)


class CriticalPathUnitTests(unittest.TestCase):
    def test_solo_cuentan_las_puertas_encadenadas(self):
        # x2 y h0 comparten capa 0; solo h0 enlaza con cx(0,1): la cadena es [1, 2].
        out = api.circuit_critical_path(_req(("x", [2]), ("h", [0]), ("cx", [0, 1])))
        self.assertEqual([p["index"] for p in out["path"]], [1, 2])
        self.assertEqual(out["two_qubit"], 1)

    def test_longitud_igual_a_profundidad_y_cada_eslabon_comparte_qubit(self):
        out = api.circuit_critical_path(_req(("cx", [0, 1]), ("cx", [1, 2]), ("h", [0]),
                                             ("cx", [0, 1])))
        path = out["path"]
        self.assertEqual(out["length"], api.circuit_layers(_req(
            ("cx", [0, 1]), ("cx", [1, 2]), ("h", [0]), ("cx", [0, 1])))["depth"])
        for before, after in zip(path, path[1:]):
            self.assertTrue(set(before["qubits"]) & set(after["qubits"]))

    def test_circuito_vacio_y_entrada_intacta(self):
        a = _req()
        before = json.dumps(a)
        out = api.circuit_critical_path(a)
        self.assertEqual((out["path"], out["length"], out["depth"]), ([], 0, 0))
        self.assertEqual(json.dumps(a), before)

    def test_anunciada_en_capacidades(self):
        self.assertIn("circuit_critical_path", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
