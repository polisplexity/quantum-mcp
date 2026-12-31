"""Reproducible local MQT Bench circuits at algorithm and independent levels."""

from importlib.metadata import PackageNotFoundError, version

from . import circuits
from .circuit_checks import digest, unitary_error


SDK = {"mqt-bench": "2.4.0", "mqt-core": "4.2.1", "qiskit": "2.6.2"}
FAMILIES = ("ghz", "qft")


def _installed():
    versions = {}
    for package in SDK:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def require_sdk():
    installed = _installed()
    if installed != SDK:
        pins = ", ".join(f"{name}=={value}" for name, value in SDK.items())
        raise RuntimeError(f"Local benchmark generation requires {pins}")
    return installed


def prepare(request: dict) -> dict:
    """Check the closed benchmark vocabulary without loading either SDK."""
    if type(request) is not dict or request.keys() != {"schema_version", "benchmark", "qubits"}:
        raise ValueError("Expected exactly schema_version, benchmark and qubits")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    circuits._integer(request["qubits"], "qubits", 2, 6)
    if type(request["benchmark"]) is not str or request["benchmark"] not in FAMILIES:
        raise ValueError("Expected benchmark ghz or qft")
    return {**request, "input_sha256": digest(request), "opt_level": 1, "seed_transpiler": 10}


def _record(qc, level, n):
    if qc.num_qubits != n or qc.num_clbits != n:
        raise RuntimeError("Benchmark register width changed")
    layout = qc.layout
    identity = list(range(n))
    if layout is not None and (layout.initial_index_layout(filter_ancillas=True) != identity
                               or layout.final_index_layout(filter_ancillas=True) != identity):
        raise RuntimeError("Benchmark changed the logical layout")

    operations = []
    measured = set()
    for instruction in qc.data:
        op = instruction.operation
        qubits = [qc.find_bit(q).index for q in instruction.qubits]
        clbits = [qc.find_bit(c).index for c in instruction.clbits]
        if op.name == "measure":
            if len(qubits) != 1 or clbits != qubits or qubits[0] in measured:
                raise RuntimeError("Expected one measurement per wire into its matching bit")
            measured.add(qubits[0])
        elif measured or clbits:
            raise RuntimeError("Measurements must form the terminal operation block")
        operations.append({"name": op.name, "qubits": qubits, "clbits": clbits,
                           "params": [float(p) for p in op.params]})
    if measured != set(identity):
        raise RuntimeError("Incomplete final measurements")

    program = {"global_phase": float(qc.global_phase), "operations": operations}
    metrics = {"size": qc.size(), "depth": qc.depth(), "count_ops": dict(qc.count_ops()),
               "nonlocal_gates": qc.num_nonlocal_gates()}
    return {"level": level, "program": program, "sha256": digest(program), "metrics": metrics}


def _pair(metadata):
    from mqt.bench import get_benchmark_alg, get_benchmark_indep
    from qiskit.quantum_info import Operator

    name, n = metadata["benchmark"], metadata["qubits"]
    source = get_benchmark_alg(name, n, random_parameters=False)
    # The pinned independent Qiskit path fixes seed_transpiler=10 and disables routing.
    compiled = get_benchmark_indep(name, n, opt_level=metadata["opt_level"],
                                   compiler="qiskit", random_parameters=False)
    before = _record(source, "alg", n)
    after = _record(compiled, "indep", n)
    error = unitary_error(
        Operator(source.remove_final_measurements(inplace=False)).data,
        Operator(compiled.remove_final_measurements(inplace=False)).data, n,
    )
    return {"source": before, "compiled": after, "max_abs_unitary_error": error}


def generate(request: dict) -> dict:
    """Generate twice, preserving measurements in both records and checking all basis columns."""
    metadata = prepare(request)
    installed = require_sdk()
    first = _pair(metadata)
    if digest(first) != digest(_pair(metadata)):
        raise RuntimeError("Repeated MQT benchmark generation disagreed")
    return {**metadata, "execution_kind": "local-benchmark", "versions": installed,
            **first, "equivalent": True, "repetitions": 2}
