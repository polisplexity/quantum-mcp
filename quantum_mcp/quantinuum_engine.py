"""Offline H2 profile. No workspace, authentication or external execution."""

from dataclasses import replace
from importlib.metadata import version

from .circuit_checks import unitary_error
from .quantinuum_api import SDK, SEED, SHOTS


def _restore_wires(source, compiled):
    """Give back the declared wires that the optimiser dropped because their gates cancel.

    The compiler also renumbers the surviving wires contiguously, so which declared wires
    survived is recovered by matching the unitary against the source (no guessing by name).
    """
    from itertools import combinations

    wanted = sorted(source.qubits)
    kept = sorted(compiled.qubits)
    target = source.get_unitary()
    for subset in combinations(range(len(wanted)), len(kept)):
        candidate = compiled.copy()
        candidate.rename_units({old: wanted[i] for old, i in zip(kept, subset)})
        for qubit in wanted:
            if qubit not in candidate.qubits:
                candidate.add_qubit(qubit)
        try:
            unitary_error(target, candidate.get_unitary(), len(wanted))
        except RuntimeError:
            continue
        return candidate
    return compiled


def _compile(request, *, sample=False):
    from pytket.circuit import Circuit, OpType
    from pytket.extensions.quantinuum import H2, QuantinuumAPIOffline, QuantinuumBackend

    n = request["qubits"]
    source = Circuit(n)
    for op in request["gates"]:
        if op["type"] == "cnot":
            source.CX(op["control"], op["target"])
        else:
            getattr(source, op["type"].upper())(op["target"])
    profile = H2
    if sample:
        profile = replace(H2, local_emulator=True, gate_set=H2.gate_set | {OpType.Measure})
        source.measure_all()
    backend = QuantinuumBackend("H2-offline-LE" if sample else "H2-offline",
                                data=profile, api_handler=QuantinuumAPIOffline())
    compiled = backend.get_compiled_circuit(source, optimisation_level=request["level"])
    if not sample and compiled.n_qubits < n:
        compiled = _restore_wires(source, compiled)
    if not backend.valid_circuit(compiled) or compiled.n_qubits != n:
        raise RuntimeError("Invalid offline H2 compilation")
    return backend, source, compiled


def compute(request):
    backend, source, compiled = _compile(request)
    n = request["qubits"]
    error = unitary_error(source.get_unitary(), compiled.get_unitary(), n)
    vector = compiled.get_statevector()
    return {"versions": {k: version(k) for k in SDK}, "compiled": compiled.to_dict(),
            "valid": backend.valid_circuit(compiled), "unitary_error": error,
            "probabilities": {format(i, f"0{n}b"): float(abs(v)**2) for i, v in enumerate(vector)}}


def emulate(request):
    backend, _, compiled = _compile(request, sample=True)
    if not backend.is_local_emulator:
        raise RuntimeError("Only a local PECOS emulator may run")
    handle = backend.process_circuit(compiled, n_shots=SHOTS, seed=SEED, multithreading=False)
    outcomes = backend.get_result(handle).get_counts()
    n = request["qubits"]
    counts = {format(i, f"0{n}b"): 0 for i in range(1 << n)}
    for bits, amount in outcomes.items():
        counts["".join(map(str, bits))] = int(amount)
    return {"versions": {k: version(k) for k in SDK}, "counts": counts,
            "shots": SHOTS, "seed": SEED, "engine": "PECOS"}
