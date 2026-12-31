"""Original minimal H2 integrals in atomic units and local Jordan-Wigner mapping."""

from importlib.metadata import version
from math import erf, exp, pi, sqrt


def _boys(t):
    return .5 * sqrt(pi / t) * erf(sqrt(t)) if t else 1.


def integrals(distance, alpha):
    """Transform two equal normalized s primitives into even and odd orbitals."""
    import numpy as np

    centers = np.array([0., distance])
    h = np.zeros((2, 2))
    overlap = np.zeros_like(h)
    mid = np.zeros_like(h)
    eri = np.zeros((2, 2, 2, 2))
    for i, j in np.ndindex(h.shape):
        d2 = (centers[i]-centers[j])**2
        overlap[i, j] = exp(-alpha*d2/2)
        mid[i, j] = (centers[i]+centers[j])/2
        kinetic = alpha*(3-alpha*d2)/2
        attraction = 2*sqrt(2*alpha/pi)*sum(_boys(2*alpha*(mid[i, j]-c)**2) for c in centers)
        h[i, j] = overlap[i, j]*(kinetic-attraction)
    for i, j, k, l in np.ndindex(eri.shape):
        eri[i, j, k, l] = (overlap[i, j]*overlap[k, l]*2*sqrt(alpha/pi)
                           * _boys(alpha*(mid[i, j]-mid[k, l])**2))
    u = np.array([[1., 1.], [1., -1.]]) / np.sqrt(2*np.array([1+overlap[0, 1], 1-overlap[0, 1]]))
    if np.max(abs(u.T @ overlap @ u - np.eye(2))) > 1e-12:
        raise RuntimeError("Invalid molecular basis")
    return u.T @ h @ u, np.einsum("ip,jq,kr,ls,ijkl->pqrs", u, u, u, u, eri)


def compute(request):
    import numpy as np
    from qiskit_nature.second_q.hamiltonians import ElectronicEnergy
    from qiskit_nature.second_q.mappers import JordanWignerMapper
    from .nature_api import SDK

    r, alpha = request["distance_tenths_bohr"]/10, request["exponent_half_units"]/2
    h, eri = integrals(r, alpha)
    # Switch from chemists' (ij|kl) to the SDK's (i,k,l,j) coefficient order.
    ham = ElectronicEnergy.from_raw_integrals(h, eri.transpose(0, 2, 3, 1), auto_index_order=False)
    ham.nuclear_repulsion_energy = 1/r
    paulis = JordanWignerMapper().map(ham.second_q_op()).simplify(atol=1e-13)
    matrix = paulis.to_matrix()
    if (paulis.num_qubits != 4 or not np.isfinite(matrix).all()
            or np.max(abs(matrix-matrix.conj().T)) > 1e-11 or np.max(abs(matrix.imag)) > 1e-11):
        raise RuntimeError("Expected a real Hermitian four-qubit operator")
    sector = [word for word in range(16) if (word & 3).bit_count() == (word >> 2).bit_count() == 1]
    outside = sorted(set(range(16))-set(sector))
    if np.max(abs(matrix[np.ix_(outside, sector)])) > 1e-11:
        raise RuntimeError("The mapped Hamiltonian does not preserve the selected sector")
    block = matrix.real[np.ix_(sector, sector)]
    energies = np.linalg.eigvalsh(block)
    offset = ham.nuclear_repulsion_energy
    return {"versions": {key: version(key) for key in SDK}, "qubits": paulis.num_qubits,
            "sector_indices": sector, "mapping": "jordan_wigner", "energy_unit": "hartree",
            "distance_bohr": r, "exponent_bohr_minus_two": alpha, "nuclear_repulsion": offset,
            "sector_matrix": block.tolist(), "electronic_energies": energies.tolist(),
            "total_energies": (energies+offset).tolist()}
