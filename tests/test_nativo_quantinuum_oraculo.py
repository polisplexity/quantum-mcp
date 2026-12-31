# test_nativo_quantinuum_oraculo.py
# Oraculo independiente para tools/nativo_quantinuum.py SIN pytket: un simulador minimo de vector de
# estado (NumPy, qubit 0 = bit mas significativo, como "q0 left") ejecuta las puertas de fixtures() y
# compara con la distribucion "predicha" escrita a mano. Simulacion local exacta; sin red, hardware ni
# proveedores.
import os, sys, unittest
import numpy as np

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_quantinuum as nq

R2 = 1 / np.sqrt(2)
SINGLE = {
    "x": np.array([[0, 1], [1, 0]], complex),
    "z": np.array([[1, 0], [0, -1]], complex),
    "h": np.array([[1, 1], [1, -1]], complex) * R2,
}


def simular(n, gates):
    """Distribucion exacta (indice con qubit 0 a la izquierda) tras aplicar las puertas."""
    psi = np.zeros(1 << n, complex)
    psi[0] = 1
    for g in gates:
        t = psi.reshape([2] * n)
        if g["type"] == "cnot":
            c, x = g["control"], g["target"]
            t = t.copy()
            idx = [slice(None)] * n
            idx[c] = 1
            axis = x if x < c else x - 1
            t[tuple(idx)] = np.flip(t[tuple(idx)], axis=axis)
        else:
            q = g["target"]
            t = np.moveaxis(np.tensordot(SINGLE[g["type"]], t, axes=([1], [q])), 0, q)
        psi = t.reshape(-1)
    return np.abs(psi) ** 2


class OraculoFixtures(unittest.TestCase):
    def test_fixtures_coinciden_con_el_vector_de_estado(self):
        rows = list(nq.fixtures())
        self.assertEqual(len(rows), 9)
        for name, n, gates, level, expected in rows:
            with self.subTest(name=name):
                np.testing.assert_allclose(simular(n, gates), expected, atol=1e-12)

    def test_cancelaciones_equivalen_a_bell(self):
        # cnot x3 = cnot y x1 x1 = identidad: los tres niveles dan la misma distribucion que "bell".
        por_nombre = {r[0]: r for r in nq.fixtures()}
        bell = simular(2, por_nombre["bell"][2])
        for level in (0, 1, 2):
            _, n, gates, _, expected = por_nombre[f"cancel_{level}"]
            np.testing.assert_allclose(simular(n, gates), bell, atol=1e-12)
            self.assertEqual(list(expected), list(por_nombre["bell"][4]))

    def test_orden_de_bits_q0_izquierda(self):
        # X en el qubit 0 de 2 qubits -> estado "10" (indice 2), no "01".
        np.testing.assert_allclose(simular(2, [dict(type="x", target=0)]), [0, 0, 1, 0])

    def test_control_negativo_tabla_alterada_se_detecta(self):
        # Una tabla con el orden de bits invertido (q0 a la derecha) debe diferir del oraculo.
        _, n, gates, _, expected = next(r for r in nq.fixtures() if r[0] == "asymmetric")
        invertida = [expected[int(format(i, "02b")[::-1], 2)] for i in range(4)]
        self.assertNotEqual(invertida, list(expected))
        self.assertFalse(np.allclose(simular(n, gates), invertida, atol=1e-12))

    def test_control_negativo_puerta_omitida_se_detecta(self):
        # Quitar la H final de "phase" cambia el resultado (HZH=X vs HZ): el oraculo lo distingue.
        _, n, gates, _, expected = next(r for r in nq.fixtures() if r[0] == "phase")
        self.assertFalse(np.allclose(simular(n, gates[:-1]), expected, atol=1e-12))


if __name__ == "__main__":
    unittest.main()
