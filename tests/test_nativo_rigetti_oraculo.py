# test_nativo_rigetti_oraculo.py
# Oraculo independiente para tools/nativo_rigetti.py SIN pyquil: un interprete minimo de vector de
# estado (NumPy) ejecuta el texto Quil que genera source() y calcula la distribucion exacta de
# ro[0] ro[1] ro[2]; se compara con la tabla "predicha" de fixtures(). Simulacion local exacta
# (sin muestreo, sin red, sin hardware ni proveedor).
import os, sys, unittest
import numpy as np

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_rigetti as nr

R2 = 1 / np.sqrt(2)
SINGLE = {
    "X": np.array([[0, 1], [1, 0]], complex),
    "Z": np.array([[1, 0], [0, -1]], complex),
    "H": np.array([[1, 1], [1, -1]], complex) * R2,
    "S": np.array([[1, 0], [0, 1j]], complex),
}


def apply1(state, gate, q, n=3):
    t = state.reshape([2] * n)  # eje 0 = qubit 0
    t = np.moveaxis(np.tensordot(gate, t, axes=([1], [q])), 0, q)
    return t.reshape(-1)


def apply_cnot(state, c, x, n=3):
    t = state.reshape([2] * n).copy()
    idx = [slice(None)] * n
    idx[c] = 1
    sub = t[tuple(idx)]
    axis = x if x < c else x - 1
    t[tuple(idx)] = np.flip(sub, axis=axis)
    return t.reshape(-1)


def distribucion(texto):
    """Distribucion exacta {palabra ro[0]ro[1]ro[2]: prob} del programa Quil (subconjunto usado)."""
    prog = [l.split() for l in texto.strip().splitlines()]
    labels = {l[1]: i for i, l in enumerate(prog) if l[0] == "LABEL"}
    out = {}

    # La rama termina en el ultimo MEASURE del programa y ahi se acumula su probabilidad.
    ultimo = max(i for i, l in enumerate(prog) if l[0] == "MEASURE")

    def run(pc, state, ro, p):
        while pc < len(prog):
            op, *a = prog[pc]
            if op in SINGLE:
                state = apply1(state, SINGLE[op], int(a[0]))
            elif op == "CNOT":
                state = apply_cnot(state, int(a[0]), int(a[1]))
            elif op == "JUMP-UNLESS":
                if ro[int(a[1][3])] == 0:
                    pc = labels[a[0]]
            elif op == "MEASURE":
                q, bit = int(a[0]), int(a[1][3])
                for v in (0, 1):
                    t = state.reshape([2] * 3).copy()
                    idx = [slice(None)] * 3
                    idx[q] = 1 - v
                    t[tuple(idx)] = 0
                    pv = float(np.vdot(t, t).real)
                    if pv > 1e-12:
                        r = list(ro)
                        r[bit] = v
                        if pc == ultimo:
                            w = "".join(map(str, r))
                            out[w] = out.get(w, 0.0) + p * pv
                        else:
                            run(pc + 1, t.reshape(-1) / np.sqrt(pv), r, p * pv)
                return
            elif op not in ("DECLARE", "LABEL"):
                raise AssertionError(f"instruccion no soportada por el oraculo: {op}")
            pc += 1

    psi = np.zeros(8, complex)
    psi[0] = 1
    run(0, psi, [0, 0, 0], 1.0)
    return out


class TestOraculoTeleportacion(unittest.TestCase):
    def test_tabla_predicha_coincide_con_estado_exacto(self):
        for name, state, corr, predicted in nr.fixtures():
            with self.subTest(name):
                dist = distribucion(nr.source(state, corr))
                self.assertAlmostEqual(sum(dist.values()), 1.0, places=9)
                for word in nr.WORDS:
                    esperado = .25 if predicted[int(word[:2], 2)] == word[2] else 0.
                    self.assertAlmostEqual(dist.get(word, 0.0), esperado, places=9, msg=word)

    def test_oraculo_detecta_tabla_corrupta(self):
        # Control negativo: con una prediccion invertida el oraculo NO coincide.
        dist = distribucion(nr.source("one", "both"))
        invertida = {w: .25 if "0000"[int(w[:2], 2)] == w[2] else 0. for w in nr.WORDS}
        self.assertTrue(any(abs(dist.get(w, 0.0) - invertida[w]) > 0.1 for w in nr.WORDS))

    def test_correccion_omitida_rompe_fidelidad(self):
        # Sin correcciones, 'one' deja de dar siempre 1 en el receptor: aparece masa en ro[2]=0.
        dist = distribucion(nr.source("one", "none"))
        self.assertGreater(sum(p for w, p in dist.items() if w[2] == "0"), 0.4)
        completo = distribucion(nr.source("one", "both"))
        self.assertEqual(sum(1 for w, p in completo.items() if w[2] == "0" and p > 1e-9), 0)


if __name__ == "__main__":
    unittest.main()
