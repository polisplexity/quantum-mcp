"""Bounded, target-checked local compilation with the optional pytket SDK."""

from importlib.metadata import PackageNotFoundError, version

from . import circuits
from .circuit_checks import TOLERANCE, digest, unitary_error as _unitary_error


SDK = "2.18.6"
TARGETS = {
    "cx-rz-rx": ("CX", "Rz", "Rx"),
    "clifford": ("X", "Y", "Z", "H", "S", "Sdg", "CX", "CZ", "SWAP"),
}
_OPERATIONS = {name.lower(): name for name in (*TARGETS["clifford"], "T", "Tdg", "CCX")}
SOURCE_GATES = tuple(_OPERATIONS.values())


def _installed():
    try:
        return version("pytket")
    except PackageNotFoundError:
        return None


def require_sdk():
    installed = _installed()
    if installed != SDK:
        raise RuntimeError(f"Local compilation requires pytket=={SDK} (tket-local extra)")
    return installed


def _plan(request):
    if type(request) is not dict or request.keys() != {"schema_version", "qubits", "gates", "target"}:
        raise ValueError("Expected exactly schema_version, qubits, gates, target")
    target = request["target"]
    if type(target) is not str or target not in TARGETS:
        raise ValueError("Expected target cx-rz-rx or clifford")
    n = circuits._integer(request["qubits"], "qubits", 1, 6)
    # The circuit grammar is shared. Sampling settings never enter the
    # compiler input digest, the compiled program or its metadata.
    _, instructions = circuits._plan({
        "schema_version": request["schema_version"], "qubits": n, "gates": request["gates"],
        "shots": 1, "seed": 0, "readout_error": 0,
    })
    passes = ["RemoveRedundancies"]
    if target == "clifford":
        for i, (gate, _) in enumerate(instructions):
            if _OPERATIONS[gate] not in TARGETS[target]:
                raise ValueError(f"Target clifford does not support gates[{i}] ({gate})")
    else:
        passes.append("AutoRebase")
    return {
        "schema_version": 1, "qubits": n, "gate_count": len(instructions), "target": target,
        "input_sha256": digest(request), "layout": list(range(n)), "passes": passes,
        "allow_swaps": False,
    }, instructions


def prepare(request: dict) -> dict:
    """Validate a compiler request without importing pytket."""
    return _plan(request)[0]


def compile_circuit(request: dict) -> dict:
    """Compile, check the gate set and verify the full unitary without measurement."""
    metadata, instructions = _plan(request)
    installed = require_sdk()
    from pytket import Circuit, OpType
    from pytket.passes import AutoRebase, RemoveRedundancies
    from pytket.predicates import GateSetPredicate

    n, target = metadata["qubits"], metadata["target"]
    source = Circuit(n)
    for gate, wires in instructions:
        source.add_gate(getattr(OpType, _OPERATIONS[gate]), list(wires))

    allowed = {getattr(OpType, name) for name in TARGETS[target]}
    compiled = source.copy()
    RemoveRedundancies().apply(compiled)
    if target == "cx-rz-rx":
        AutoRebase(allowed, allow_swaps=False).apply(compiled)
    if compiled.has_implicit_wireswaps or compiled.qubits != source.qubits:
        raise RuntimeError("Compilation changed the logical layout")
    if (not GateSetPredicate(allowed).verify(compiled)
            or any(command.op.type not in allowed for command in compiled.get_commands())):
        raise RuntimeError("Compiled circuit failed the target gate-set predicate")

    error = _unitary_error(source.get_unitary(), compiled.get_unitary(), n)
    before, after = source.to_dict(), compiled.to_dict()
    return {
        **metadata, "execution_kind": "local-compilation", "versions": {"pytket": installed},
        "source_circuit": before, "compiled_circuit": after,
        "source_sha256": digest(before), "compiled_sha256": digest(after),
        "compiled_gate_count": compiled.n_gates, "max_abs_unitary_error": error, "equivalent": True,
    }
