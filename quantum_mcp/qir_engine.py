"""Compile trusted Q# fixtures and verify locally generated LLVM modules with PyQIR."""

from hashlib import sha256
from importlib.metadata import version
import os


def inspect_module(q, module):
    if module.verify() is not None:
        raise RuntimeError("LLVM module verification failed")
    entry, = [f for f in module.functions if q.is_entry_point(f)]
    attributes = {attr.string_kind: attr.string_value for attr in entry.attributes.func}
    trace = []
    for block in entry.basic_blocks:
        instructions = []
        for item in block.instructions:
            if not isinstance(item, q.Call):
                instructions.append(str(item.opcode).removeprefix("Opcode.").lower())
                continue
            name = item.callee.name.removeprefix("__quantum__").removesuffix("__body")
            if name.startswith("qis__"):
                ids = [q.ptr_id(arg) for arg in item.args]
            elif name in ("rt__read_result", "rt__result_record_output"):
                ids = [q.ptr_id(item.args[0])]
            elif name == "rt__tuple_record_output":
                ids = [item.args[0].value]
            else:
                ids = []
            instructions.append([name, *ids])
        trace.append(instructions)
    return dict(profile_tag=attributes["qir_profiles"], entry_point=entry.name,
                qubits=q.required_num_qubits(entry), results=q.required_num_results(entry),
                qir_version=f"{q.qir_major_version(module)}.{q.qir_minor_version(module)}",
                dynamic_qubits=q.dynamic_qubit_management(module),
                dynamic_results=q.dynamic_result_management(module), blocks=trace)


def _compile(request):
    os.environ["QDK_PYTHON_TELEMETRY"] = os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"
    from qdk import Context, TargetProfile, telemetry
    from qdk.qsharp import QSharpError
    import pyqir as q
    from .qir_api import SDK, DIAGNOSTIC, program_for

    if telemetry.TELEMETRY_ENABLED:
        raise RuntimeError("Expected QDK telemetry to be disabled")
    target = TargetProfile.Base if request["profile"] == "base" else TargetProfile.Adaptive_RI
    program = program_for(request)
    info = dict(program=program, versions={k: version(k) for k in SDK})
    ctx = Context(target_profile=target)
    try:
        ctx.eval(program)
        text = str(ctx.compile("Pair()"))
    except QSharpError as exc:
        if not str(exc).startswith(DIAGNOSTIC):
            raise
        return dict(**info, status="unsupported_profile", diagnostic=DIAGNOSTIC,
                    qir=None, bitcode_sha256=None, profile_tag=None, qubits=None, results=None,
                    qir_version=None, entry_point=None, dynamic_qubits=None, dynamic_results=None,
                    blocks=None), None
    module = q.Module.from_ir(q.Context(), text)
    summary = inspect_module(q, module)
    binary = module.bitcode
    restored = q.Module.from_bitcode(q.Context(), binary)
    if inspect_module(q, restored) != summary or restored.bitcode != binary:
        raise RuntimeError("PyQIR round trip changed the program")
    return dict(**info, **summary, status="compiled", diagnostic=None,
                qir=text, bitcode_sha256=sha256(binary).hexdigest()), binary


def compile_fixture(request):
    return _compile(request)[0]


def simulate(request):
    from .qir_api import SHOTS, seed_for
    record, binary = _compile(request)
    if binary is None:
        raise ValueError("Cannot simulate an unsupported profile")
    from qdk import Result
    from qdk.simulation import run_qir

    seed = seed_for(request)
    rows = run_qir(binary, shots=SHOTS, seed=seed, type="cpu")
    counts = {"00": 0, "01": 0, "10": 0, "11": 0}
    for row in rows:
        if len(row) != 2 or any(bit not in (Result.One, Result.Zero) for bit in row):
            raise RuntimeError("Expected two readout bits")
        counts["".join("1" if bit == Result.One else "0" for bit in row)] += 1
    return dict(record=record, counts=counts, seed=seed, shots=SHOTS, engine="cpu")
