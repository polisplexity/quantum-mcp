"""coverage.greedy y exact frente a un oráculo independiente sobre casos sintéticos con empates."""
import random
import unittest
from itertools import combinations

from quantum_mcp.coverage import CoverageProblem, exact, greedy


def problema(grupos, origenes):
    sitios = tuple(f"S{i}" for i in range(len(grupos)))
    return CoverageProblem(sitios, tuple(origenes), tuple(frozenset(g) for g in grupos))


def oraculo_voraz(grupos):
    """Escritura distinta: primer sitio de mayor ganancia (índice menor en empate), dos veces."""
    cubiertos, elegidos = set(), []
    for _ in range(2):
        mejor, ganancia = None, -1
        for i, g in enumerate(grupos):
            if i in elegidos:
                continue
            nueva = len(set(g) - cubiertos)
            if nueva > ganancia:
                mejor, ganancia = i, nueva
        elegidos.append(mejor)
        cubiertos |= set(grupos[mejor])
    return tuple(sorted(elegidos))


def oraculo_exacto(grupos):
    puntajes = {(i, j): len(set(grupos[i]) | set(grupos[j]))
                for i, j in combinations(range(len(grupos)), 2)}
    mejor = max(puntajes.values())
    return tuple(sorted(p for p, v in puntajes.items() if v == mejor)), mejor


class GreedyOracleTest(unittest.TestCase):
    def test_empate_total_elige_los_dos_primeros(self):
        p = problema([{"a"}, {"b"}, {"c"}], "abc")
        self.assertEqual(greedy(p), (0, 1))
        self.assertEqual(exact(p), ((0, 1), (0, 2), (1, 2)))

    def test_empate_en_segunda_ronda_prefiere_indice_menor(self):
        # S0 cubre a,b; S1 y S2 aportan solo c; S3 aporta c también: gana el menor índice.
        p = problema([{"a", "b"}, {"c"}, {"c"}, {"c"}], "abc")
        self.assertEqual(greedy(p), (0, 1))

    def test_sitios_sin_alcance(self):
        p = problema([set(), set(), set()], "a")
        self.assertEqual(greedy(p), (0, 1))
        self.assertEqual(exact(p), ((0, 1), (0, 2), (1, 2)))

    def test_aleatorios_con_semilla_fija(self):
        rng = random.Random(20261220)
        trampas = 0
        for _ in range(400):
            n = rng.randint(2, 8)
            origenes = [f"o{k}" for k in range(rng.randint(1, 9))]
            grupos = [{o for o in origenes if rng.random() < 0.4} for _ in range(n)]
            p = problema(grupos, origenes)
            with self.subTest(grupos=[sorted(g) for g in grupos]):
                voraz = greedy(p)
                self.assertEqual(voraz, oraculo_voraz(grupos))
                self.assertEqual(len(set(voraz)), 2)
                esperado, optimo = oraculo_exacto(grupos)
                self.assertEqual(exact(p), esperado)
                self.assertLessEqual(len(p.covered(voraz)), optimo)
                trampas += len(p.covered(voraz)) < optimo
        self.assertGreater(trampas, 0, "la muestra debe incluir casos donde el voraz no es óptimo")


if __name__ == "__main__":
    unittest.main()
