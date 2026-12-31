"""Independent local H2 reference in a two-function primitive Gaussian basis.

Original MIT fixture. All calculations use atomic units. The classical path
diagonalizes the nonorthogonal spatial product Hamiltonian before any mapping.
"""

import argparse
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
from time import perf_counter


DISTANCES = (6, 8, 10, 12, 14, 16, 18, 20, 24, 30, 40)
TOLERANCE = 1e-10
COEFFICIENT_CUTOFF = 1e-14
SECTOR = [5, 9, 6, 10]


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("This calculation runs offline")
    if event == "open" and isinstance(args[0], (str, bytes)):
        name = Path(os.fsdecode(args[0]))
        if name.name in ("qiskit-ibm.json", "qiskitrc", ".env") or ".qiskit" in name.parts:
            raise RuntimeError("Provider credentials are outside this calculation")


def integrals(r, a, order):
    """Integrate the Coulomb kernel via F0(x) = integral_0^1 exp(-x t^2) dt."""
    import numpy as np
    from scipy.special import roots_legendre

    nodes, weights = roots_legendre(order)
    t2 = ((nodes + 1) / 2)**2

    def f0(x):
        return np.exp(-x[..., None] * t2) @ (weights / 2)

    sites = np.array([0., r])
    d2 = (sites[:, None] - sites)**2
    mid = (sites[:, None] + sites) / 2
    overlap = np.exp(-a * d2 / 2)
    kinetic = a / 2 * (3 - a * d2) * overlap
    attraction = -2 * np.sqrt(2*a/np.pi) * overlap * sum(f0(2*a*(mid-z)**2) for z in sites)
    # eri[i,k,j,l] = (ik|jl) with orbital products in chemists' order.
    eri = (2 * np.sqrt(a/np.pi) * overlap[:, :, None, None] * overlap
           * f0(a * (mid[:, :, None, None] - mid)**2))
    return overlap, kinetic + attraction, eri


def check_norm(delta, name):
    import numpy as np

    error = float(np.max(np.abs(delta)))
    if not np.isfinite(error) or error > TOLERANCE:
        raise RuntimeError(f"{name} residual {error} exceeds the tolerance")
    return error


def mapped_matrix(s, h, v):
    """Use a Cholesky orthogonalization, then the native four-mode mapping."""
    import numpy as np
    from qiskit.quantum_info import SparsePauliOp
    from qiskit_nature.second_q.hamiltonians import ElectronicEnergy
    from qiskit_nature.second_q.mappers import JordanWignerMapper
    from qiskit_nature.second_q.operators import FermionicOp

    c = np.linalg.solve(np.linalg.cholesky(s).T, np.eye(2))
    check_norm(c.T @ s @ c - np.eye(2), "orthogonalization")
    # Transform directly to physicists' indices (p,r,s,q).
    g = np.einsum("ijkl,ip,jq,kr,ls->prsq", v, c, c, c, c)
    # Preserve the small interaction terms at R = 4 bohr with a = 1.
    saved = FermionicOp.atol, SparsePauliOp.atol
    try:
        FermionicOp.atol = SparsePauliOp.atol = COEFFICIENT_CUTOFF
        operator = ElectronicEnergy.from_raw_integrals(c.T @ h @ c, g, auto_index_order=False)
        qubits = JordanWignerMapper().map(operator.second_q_op())
    finally:
        FermionicOp.atol, SparsePauliOp.atol = saved
    matrix = qubits.to_matrix()
    if matrix.shape != (16, 16):
        raise RuntimeError("Expected four qubits")
    check_norm(matrix - matrix.conj().T, "Hermiticity")
    other = sorted(set(range(16)) - set(SECTOR))
    leakage = check_norm(matrix[np.ix_(other, SECTOR)], "particle-sector coupling")
    return matrix[np.ix_(SECTOR, SECTOR)], np.kron(c, c), leakage


def calculate(distance, exponent):
    import numpy as np
    from scipy.linalg import eigh

    start = perf_counter()
    r, a = distance / 10, exponent / 2
    s, h, v = integrals(r, a, 64)
    _, h32, v32 = integrals(r, a, 32)
    quadrature = max(check_norm(h - h32, "one-body quadrature"),
                     check_norm(v - v32, "two-body quadrature"))
    check_norm(v[0, 0, 0, 0] - 2*np.sqrt(a/np.pi), "single-center repulsion")
    # Fixed N_alpha = N_beta = 1. Opposite spins remove exchange in this
    # ordered product representation. The M_s = 0 triplet remains present.
    metric = np.kron(s, s)
    electronic = np.kron(h, s) + np.kron(s, h) + v.transpose(0, 2, 1, 3).reshape(4, 4)
    energies, states = eigh(electronic, metric)
    residual = check_norm(electronic @ states - (metric @ states)*energies, "generalized eigenproblem")
    check_norm(states.T @ metric @ states - np.eye(4), "metric normalization")
    block, transform, leakage = mapped_matrix(s, h, v)
    difference = check_norm(block - transform.T @ electronic @ transform, "sector matrix")
    mapped = np.linalg.eigvalsh(block)
    spectrum = check_norm(mapped - energies, "electronic spectrum")
    offset = 1/r
    request = dict(schema_version=1, molecule="H2", distance_tenths_bohr=distance,
                   exponent_half_units=exponent, particles=[1, 1], energy_unit="hartree",
                   mapper="jordan_wigner")
    return dict(request=request, nuclear_repulsion=offset,
                total_energies=(energies + offset).tolist(), electronic_energies=energies.tolist(),
                mapped_total_energies=(mapped + offset).tolist(),
                errors=dict(quadrature=quadrature, eigenproblem=residual, leakage=leakage,
                            sector_matrix=difference, spectrum=spectrum),
                seconds=perf_counter() - start)


def run():
    start = perf_counter()
    versions = {k: version(k) for k in ("qiskit-nature", "qiskit", "numpy", "scipy")}
    cases = [calculate(r, a) for a in (1, 2) for r in DISTANCES]
    errors = {k: max(c["errors"][k] for c in cases) for k in cases[0]["errors"]}
    return dict(versions=versions, execution="direct-local", provider_execution=False,
                sampling=False, physical_device=False, energy_unit="hartree",
                basis="One (2a/pi)^(3/4) exp(-a |x-A|^2) per nucleus, a = exponent_half_units/2 bohr^-2",
                geometry="Fixed unit charges at z=0 and z=distance_tenths_bohr/10 in bohr",
                spin="One alpha, one beta, Ms=0 including singlet and triplet sectors",
                classical="64-point Gauss-Legendre F0 and scipy.linalg.eigh(H, S tensor S)",
                native="Cholesky spatial basis, ElectronicEnergy, JordanWignerMapper, eigvalsh",
                coefficient_cutoff=COEFFICIENT_CUTOFF,
                ordering="alpha0 alpha1 beta0 beta1, mode 0 on least significant bit",
                sector_indices=SECTOR, offset="Add 1/R once after electronic diagonalization",
                scope="Exact within this finite basis only, no experimental or hardware data",
                cases=cases, tolerance=TOLERANCE, max_errors=errors, seconds=perf_counter() - start)


def main():
    sys.addaudithook(offline)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output path")
    result = run()
    with args.output.open("x", encoding="utf8", newline="\n") as output:
        json.dump(result, output, indent=2, allow_nan=False)
        output.write("\n")
    print(len(result["cases"]), "cases,", result["max_errors"], result["seconds"], "seconds")


if __name__ == "__main__":
    main()
