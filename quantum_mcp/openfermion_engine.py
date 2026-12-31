"""OpenFermion CPU comparison of the spinful Hubbard dimer in two qubit bases."""

from importlib.metadata import version


def compute(request):
    import numpy as np
    from openfermion import bravyi_kitaev, fermi_hubbard, get_sparse_operator, jordan_wigner
    from .openfermion_api import SDK, SECTOR, encode

    def matrix(op):
        h = get_sparse_operator(op, n_qubits=4).toarray()
        if (h.shape != (16, 16) or not np.isfinite(h).all() or np.max(abs(h.imag)) > 1e-12
                or np.max(abs(h-h.conj().T)) > 1e-12):
            raise RuntimeError("Expected a real Hermitian four-mode operator")
        return h.real

    t, u = request["hopping"], request["interaction"]
    fermion = fermi_hubbard(2, 1, t, u, periodic=False, spinless=False, particle_hole_symmetry=False)
    direct = matrix(fermion)
    block = direct[np.ix_(SECTOR, SECTOR)]
    outside = sorted(set(range(16))-set(SECTOR))
    if np.max(abs(direct[np.ix_(outside, SECTOR)])) > 1e-12:
        raise RuntimeError("Spin sector is not invariant")
    levels, states = np.linalg.eigh(block)
    # At t=0, U!=0 every ground vector has the same double occupation.
    occupancy = None if t == u == 0 else float(sum(states[i, 0]**2 for i in (0, 3)))
    mappings = {}
    for name, op in (("jordan_wigner", jordan_wigner(fermion)),
                     ("bravyi_kitaev", bravyi_kitaev(fermion, n_qubits=4))):
        encoded = matrix(op)
        order = [encode(name, i) for i in range(16)]
        if np.max(abs(direct-encoded[np.ix_(order, order)])) > 1e-12:
            raise RuntimeError("Encoding changed the occupation-basis matrix")
        indices = [order[i] for i in SECTOR]
        words = {}
        for term, coefficient in op.terms.items():
            if abs(coefficient.imag) > 1e-12:
                raise RuntimeError("Unexpected complex Pauli coefficient")
            label = ["I"]*4
            for qubit, axis in term:
                label[qubit] = axis
            if coefficient.real:
                words["".join(label)] = float(coefficient.real)
        mappings[name] = {"sector_indices": indices, "pauli_terms": dict(sorted(words.items())),
                          "full_energies": np.linalg.eigvalsh(encoded).tolist(),
                          "sector_energies": np.linalg.eigvalsh(encoded[np.ix_(indices, indices)]).tolist()}
    return {"versions": {k: version(k) for k in SDK}, "sector_indices": list(SECTOR),
            "qubits": 4, "energy_unit": "model", "sector_energies": levels.tolist(),
            "full_energies": np.linalg.eigvalsh(direct).tolist(), "double_occupancy": occupancy,
            "mappings": mappings}
