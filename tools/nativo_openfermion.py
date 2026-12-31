"""Original MIT control for a spinful two-site Hubbard model in model energy units."""

import argparse
from importlib.metadata import version
import json
from math import hypot
import os
from pathlib import Path
import sys
from time import perf_counter


SECTOR = [3, 6, 9, 12]
TOLERANCE = 1e-11


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("This control runs offline")
    if event == "open" and isinstance(args[0], (str, bytes)):
        name = Path(os.fsdecode(args[0]))
        if name.name in ("qiskit-ibm.json", "qiskitrc", ".env") or ".qiskit" in name.parts:
            raise RuntimeError("Provider profiles are outside this control")


def analytical(t, u):
    """Sort all levels with multiplicity, retaining the degenerate t = U = 0 case."""
    gap = hypot(u, 4*t)
    sector = sorted([0., float(u), (u-gap)/2, (u+gap)/2])
    # N = 2 has two additional parallel-spin states. N = 3 has one doubly occupied site.
    full = [0.] + [-t, t]*2 + sector + [0., 0.] + [u-t, u+t]*2 + [2*u]
    return sector, sorted(map(float, full))


def fock(t, u):
    """Move an electron in the occupation basis and count crossed occupied modes."""
    import numpy as np

    result = np.zeros((16, 16))
    for column in range(16):
        n = [int(bit) for bit in f"{column:04b}"]
        result[column, column] = u*(n[0]*n[1]+n[2]*n[3])
        for source in range(4):
            destination = source ^ 2
            if n[source] and not n[destination]:
                row = column ^ (8 >> source) ^ (8 >> destination)
                result[row, column] = -t*(-1)**n[min(source, destination)+1]
    return result


def parity_index(state):
    """Four-mode Fenwick code, most significant qubit first."""
    a, b, c, d = (int(bit) for bit in f"{state:04b}")
    return 8*a + 4*(a ^ b) + 2*c + (a ^ b ^ c ^ d)


def openfermion_matrices(t, u):
    import numpy as np
    from openfermion import FermionOperator, bravyi_kitaev, get_sparse_operator, jordan_wigner

    h = FermionOperator()
    for i in (0, 1):
        h += FermionOperator(((i, 1), (i+2, 0)), -t)
        h += FermionOperator(((i+2, 1), (i, 0)), -t)
    for i in (0, 2):
        h += FermionOperator(((i, 1), (i, 0), (i+1, 1), (i+1, 0)), u)
    h.compress()

    def dense(operator):
        return get_sparse_operator(operator, n_qubits=4).toarray()

    permutation = [parity_index(i) for i in range(16)]
    if sorted(permutation) != list(range(16)):
        raise RuntimeError("Invalid parity code")
    bk = dense(bravyi_kitaev(h, n_qubits=4))
    return {"openfermion_sparse": dense(h), "jordan_wigner": dense(jordan_wigner(h)),
            "bravyi_kitaev": bk[np.ix_(permutation, permutation)]}


def qiskit_matrix(t, u):
    """Build the interactions in normal order, then reverse Qiskit's bit order."""
    import numpy as np
    from qiskit_nature.second_q.mappers import JordanWignerMapper
    from qiskit_nature.second_q.operators import FermionicOp

    terms = {"+_0 +_1 -_1 -_0": u, "+_2 +_3 -_3 -_2": u,
             "+_0 -_2": -t, "+_2 -_0": -t, "+_1 -_3": -t, "+_3 -_1": -t}
    op = FermionicOp(terms, num_spin_orbitals=4)
    matrix = JordanWignerMapper().map(op, register_length=4).to_matrix()
    indices = [int(f"{i:04b}"[::-1], 2) for i in range(16)]
    return matrix[np.ix_(indices, indices)]


def calculate(t, u):
    import numpy as np

    start = perf_counter()
    sector, full = analytical(t, u)
    direct = fock(t, u)
    matrices = {"occupation": direct, **openfermion_matrices(t, u), "qiskit_nature": qiskit_matrix(t, u)}
    other = sorted(set(range(16))-set(SECTOR))
    errors = {}
    for name, matrix in matrices.items():
        if matrix.shape != (16, 16) or not np.isfinite(matrix).all():
            raise RuntimeError(f"Invalid matrix from {name}")
        levels = np.linalg.eigvalsh(matrix[np.ix_(SECTOR, SECTOR)])
        differences = {"full_matrix": matrix-direct, "hermiticity": matrix-matrix.conj().T,
                       "leakage": matrix[np.ix_(other, SECTOR)], "sector_spectrum": levels-sector,
                       "full_spectrum": np.linalg.eigvalsh(matrix)-full}
        errors[name] = {key: float(np.max(np.abs(val))) for key, val in differences.items()}
        if any(not np.isfinite(error) or error > TOLERANCE for error in errors[name].values()):
            raise RuntimeError(f"Mismatch for {name} at t={t}, U={u}: {errors[name]}")
    request = dict(schema_version=1, model="hubbard_dimer", hopping=t, interaction=u,
                   particles=[1, 1], energy_unit="model")
    return dict(request=request, sector_energies=sector, full_energies=full,
                sector_matrix=direct[np.ix_(SECTOR, SECTOR)].tolist(),
                errors=errors, seconds=perf_counter()-start)


def run():
    start = perf_counter()
    versions = {name: version(name) for name in ("openfermion", "numpy", "scipy", "qiskit", "qiskit-nature")}
    if versions["openfermion"] != "1.8.1":
        raise RuntimeError("Expected OpenFermion 1.8.1")
    cases = [calculate(t, u) for t in (0, 1, 2) for u in (-4, -2, 0, 2, 4, 8)]
    errors = {key: max(method[key] for case in cases for method in case["errors"].values())
              for key in cases[0]["errors"]["occupation"]}
    return dict(versions=versions, execution="direct-local", provider_execution=False,
                physical_device=False, sampling=False, energy_unit="model",
                geometry="Two sites, one open bond, spinful hopping -t in both directions",
                interaction="U times the number of doubly occupied sites",
                offset="Zero chemical potential, field and constant. No particle-hole shift.",
                ordering="L up, L down, R up, R down. Mode 0 is the most significant occupation bit.",
                sector_indices=SECTOR, bravyi_kitaev_indices=[parity_index(i) for i in SECTOR],
                classical="Occupation matrix and closed-form spectrum including multiplicities",
                native="Manual FermionOperator, sparse operator, Jordan-Wigner and Bravyi-Kitaev",
                independent="Normal-ordered Qiskit Nature FermionicOp with Jordan-Wigner and bit reversal",
                cases=cases, tolerance=TOLERANCE, max_errors=errors, seconds=perf_counter()-start)


def main():
    sys.addaudithook(offline)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path")
    report = run()
    with args.output.open("x", encoding="utf8", newline="\n") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    print(len(report["cases"]), "cases,", report["max_errors"], report["seconds"], "seconds")


if __name__ == "__main__":
    main()
