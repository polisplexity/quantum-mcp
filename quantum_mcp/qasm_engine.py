"""Strict OpenQASM 3.0 exchange through the native, in-memory Qiskit API."""

from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version

from . import circuits, qasm_subset
from .circuit_checks import TOLERANCE, digest, unitary_error


VERSIONS = {"qiskit": "2.6.2", "qiskit_qasm3_import": "0.6.0",
            "openqasm3": "1.0.2", "antlr4_python3_runtime": "4.13.2"}
DIALECT = "3.0"


def installed():
    packages = {}
    for name in VERSIONS:
        try:
            packages[name] = version(name.replace("_", "-"))
        except PackageNotFoundError:
            packages[name] = None
    return packages


def require_sdk():
    if installed() != VERSIONS:
        raise RuntimeError("Install the qasm-local extra with the pinned Qiskit and parser versions")


def prepare(operation, request):
    """Validate all tokens and fields before starting a worker or loading an SDK."""
    if operation == "qasm_export":
        circuit = qasm_subset.validate(request)
    elif operation == "qasm_import":
        if type(request) is not dict or request.keys() != {"schema_version", "program", "bit_order"}:
            raise ValueError("Expected exactly schema_version, program and bit_order")
        circuits._integer(request["schema_version"], "schema_version", 1, 1)
        if request["bit_order"] != qasm_subset.BIT_ORDER:
            raise ValueError("Expected bit_order q[n-1]...q[0] with q[0] on the right")
        circuit = qasm_subset.parse(request["program"])
    else:
        raise ValueError("Unknown OpenQASM operation")
    return {"schema_version": 1, "operation": operation, "execution_kind": "local-interchange",
            "input_sha256": digest(request), "circuit": circuit, "circuit_sha256": digest(circuit),
            "bit_order": qasm_subset.BIT_ORDER, "qubits": circuit["qubits"],
            "gate_count": len(circuit["gates"]), "dialect": DIALECT, "versions": dict(VERSIONS)}


def _verify_register(program, circuit):
    n = circuit["qubits"]
    if (program.num_qubits != n or program.num_clbits or len(program.qregs) != 1
            or program.qregs[0].name != "q" or list(program.qregs[0]) != list(program.qubits)):
        raise RuntimeError("OpenQASM changed the logical register")
    commands = [{"gate": inst.operation.name,
                 "qubits": [program.find_bit(w).index for w in inst.qubits]}
                for inst in program.data]
    if commands != circuit["gates"]:
        raise RuntimeError("OpenQASM changed a gate or operand order")


def exchange(operation, request):
    """Use only the closed circuit subset and the original Qiskit loads/dumps pair."""
    metadata = prepare(operation, request)
    require_sdk()
    from qiskit import QuantumCircuit, qasm3
    from qiskit.quantum_info import Operator

    n = metadata["qubits"]
    circuit = metadata["circuit"]
    reference = QuantumCircuit(n)
    gates = {name: getattr(reference, name) for name in circuits.GATE_ARITY}
    for step in circuit["gates"]:
        gates[step["gate"]](*step["qubits"])
    original = Operator(reference).data
    errors = []
    if operation == "qasm_import":
        supplied = qasm3.loads(request["program"])
        _verify_register(supplied, circuit)
        errors.append(unitary_error(original, Operator(supplied).data, n))
        program = qasm3.dumps(supplied)
    else:
        program = qasm3.dumps(reference)
    if qasm_subset.parse(program) != circuit:
        raise RuntimeError("Exported program changed the input circuit")
    restored = qasm3.loads(program)
    _verify_register(restored, circuit)
    errors.append(unitary_error(original, Operator(restored).data, n))
    if qasm3.dumps(restored) != program:
        raise RuntimeError("OpenQASM round trip changed the canonical text")
    return {**metadata, "program": program, "program_sha256": sha256(program.encode("ascii")).hexdigest(),
            "equivalent": True, "max_abs_unitary_error": max(errors)}


def check_result(metadata, result):
    """Verify returned text and metadata without invoking the SDK in the parent."""
    fields = {"program", "program_sha256", "equivalent", "max_abs_unitary_error"}
    error = result.get("max_abs_unitary_error")
    if (result.keys() != metadata.keys() | fields or result.get("equivalent") is not True
            or type(error) not in (int, float) or not 0 <= error <= TOLERANCE
            or digest({k: result[k] for k in metadata}) != digest(metadata)):
        raise RuntimeError("Invalid OpenQASM result")
    program = result["program"]
    try:
        decoded = qasm_subset.parse(program)
    except ValueError as exc:
        raise RuntimeError("Invalid OpenQASM output") from exc
    if (digest(decoded) != metadata["circuit_sha256"]
            or sha256(program.encode("ascii")).hexdigest() != result["program_sha256"]):
        raise RuntimeError("OpenQASM output or digest mismatch")
    return result
