"""Original MIT Q# profile fixtures. Verify QIR interchange and simulate the sources separately."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
from time import perf_counter


BODIES = {
    "bell": "H(a); CNOT(a,b); let m = M(a);",
    "opposite": "H(a); CNOT(a,b); X(b); let m = M(a);",
    "fixed": "X(a); let m = M(a);",
    "feedback": "H(a); let m = M(a); if m == One { X(b); }",
}
QIS = {
    "bell": [("h", 0), ("cx", 0, 1), ("m", 0, 0), ("m", 1, 1)],
    "opposite": [("h", 0), ("cx", 0, 1), ("x", 1), ("m", 0, 0), ("m", 1, 1)],
    "fixed": [("x", 0), ("m", 0, 0), ("m", 1, 1)],
    "feedback": [("h", 0), ("m", 0, 0), ("x", 1), ("m", 1, 1)],
}
TAGS = {"base": "base_profile", "adaptive_ri": "adaptive_profile"}
DIAGNOSTIC = "Qdk.Qsc.CapabilitiesCk.UseOfDynamicBool"
SHOTS = 4096
LIMIT = .05


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("This control must run offline")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0]))
        if path.name in ("qiskit-ibm.json", "qiskitrc", ".env") or {".qiskit", ".azure"} & set(path.parts):
            raise RuntimeError("Provider profiles are out of scope")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def inspect_module(module, fixture, profile):
    import pyqir as q

    require(module.verify() is None, "LLVM verification failed")
    require((q.qir_major_version(module), q.qir_minor_version(module)) == (1, 0), "Expected QIR 1.0")
    require(q.dynamic_qubit_management(module) is False and q.dynamic_result_management(module) is False,
            "Unexpected dynamic allocation")
    entries = [f for f in module.functions if q.is_entry_point(f)]
    require(len(entries) == 1 and entries[0].name == "ENTRYPOINT__main", "Unexpected entry point")
    entry = entries[0]
    attrs = {a.string_kind: a.string_value for a in entry.attributes.func}
    require(attrs["qir_profiles"] == TAGS[profile], "Unexpected profile declaration")
    require(q.required_num_qubits(entry) == q.required_num_results(entry) == 2, "Unexpected allocation")
    gates, reads, outputs, branches = [], [], [], []
    for block in entry.basic_blocks:
        for inst in block.instructions:
            if inst.opcode == q.Opcode.BR:
                branches.append([operand.name for operand in inst.operands])
            if not isinstance(inst, q.Call):
                continue
            name = inst.callee.name
            if name.startswith("__quantum__qis__"):
                gate = name.removeprefix("__quantum__qis__").removesuffix("__body")
                gates.append((gate, *(q.ptr_id(value) for value in inst.args)))
            elif name == "__quantum__rt__read_result":
                reads.append(q.ptr_id(inst.args[0]))
            elif name == "__quantum__rt__result_record_output":
                outputs.append(q.ptr_id(inst.args[0]))
    require(gates == QIS[fixture] and outputs == [0, 1], "Gate or output order mismatch")
    if fixture == "feedback":
        require(reads == [0] and [len(row) for row in branches] == [3, 1], "Expected measurement control")
    else:
        require(not reads and not branches, "Unexpected measurement control")
    return dict(entry_point=entry.name, profile_tag=attrs["qir_profiles"], qir_version="1.0",
                qubits=2, results=2, gates=gates, read_results=reads, branches=branches,
                output_indices=outputs, dynamic_qubits=False, dynamic_results=False)


def compile_case(fixture, source, profile, target):
    from qdk import Context
    from qdk.qsharp import QSharpError
    import pyqir as q

    start = perf_counter()
    request = dict(schema_version=1, fixture=fixture, profile=profile)
    base = dict(request=request, source=source, source_sha256=sha256(source.encode()).hexdigest())
    negative = fixture == "feedback" and profile == "base"
    ctx = Context(target_profile=target)
    try:
        ctx.eval(source)
        raw = str(ctx.compile("Pair()"))
    except QSharpError as error:
        if not negative or not str(error).startswith(DIAGNOSTIC):
            raise
        return dict(**base, status="unsupported_profile", diagnostic_code=DIAGNOSTIC, profile_tag=None,
                    qir_sha256=None, bitcode_sha256=None, seconds=perf_counter()-start)
    require(not negative, "Base unexpectedly accepted measurement-dependent control")
    module = q.Module.from_ir(q.Context(), raw)
    details = inspect_module(module, fixture, profile)
    binary = module.bitcode
    copy = q.Module.from_bitcode(q.Context(), binary)
    require(inspect_module(copy, fixture, profile) == details, "IR metadata changed in transit")
    require(copy.bitcode == binary and str(copy) == str(module), "Bitcode round trip changed the module")
    return dict(**base, **details, status="compiled", diagnostic_code=None,
                qir_sha256=sha256(raw.encode("utf8")).hexdigest(), qir_bytes=len(raw.encode("utf8")),
                bitcode_sha256=sha256(binary).hexdigest(), bitcode_bytes=len(binary),
                llvm_verified=True, round_trip=True, seconds=perf_counter()-start)


def simulate(fixture, source, seed):
    from qdk import Context, Result, TargetProfile

    start = perf_counter()
    # Unrestricted simulation requires returning measured qubits to zero before release.
    # The two results have already been captured. Compilation uses the unmodified source.
    simulation = source.replace("return (m,n);", "Reset(a); Reset(b); return (m,n);")
    ctx = Context(target_profile=TargetProfile.Unrestricted)
    ctx.eval(simulation)
    rows = ctx.run("Pair()", SHOTS, seed=seed, type="sparse")
    require(len(rows) == SHOTS, "Incomplete source simulation")
    counts = dict.fromkeys(("00", "01", "10", "11"), 0)
    for pair in rows:
        require(type(pair) is tuple and len(pair) == 2 and all(isinstance(bit, Result) for bit in pair),
                "Invalid Q# result")
        counts["".join("1" if bit == Result.One else "0" for bit in pair)] += 1
    allowed = {"fixed": ("10",), "opposite": ("01", "10")}.get(fixture, ("00", "11"))
    probs = {word: 1/len(allowed) if word in allowed else 0. for word in counts}
    delta = max(abs(counts[word]/SHOTS - p) for word, p in probs.items())
    require(delta <= LIMIT and not any(counts[w] for w in counts if w not in allowed),
            "Source simulation differs from the analytic distribution")
    return dict(fixture=fixture, seed=seed, shots=SHOTS, counts=counts, probabilities=probs,
                simulation_source=simulation, max_abs_error=delta, seconds=perf_counter()-start)


def run():
    start = perf_counter()
    os.environ["QDK_PYTHON_TELEMETRY"] = os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"
    from qdk import TargetProfile
    from qdk.telemetry import TELEMETRY_ENABLED

    versions = {k: version(k) for k in ("qdk", "pyqir")}
    require(not TELEMETRY_ENABLED and versions == {"qdk": "1.35.0", "pyqir": "0.12.9"},
            "Unexpected SDK or telemetry configuration")
    cases, simulations = [], []
    for i, (fixture, body) in enumerate(BODIES.items()):
        source = ("operation Pair() : (Result, Result) { use (a,b) = (Qubit(), Qubit()); "
                  + body + " let n = M(b); return (m,n); }")
        for profile, target in (("base", TargetProfile.Base), ("adaptive_ri", TargetProfile.Adaptive_RI)):
            cases.append(compile_case(fixture, source, profile, target))
        simulations.append(simulate(fixture, source, 132+i*SHOTS))
    return dict(versions=versions, execution="direct-local", physical_device=False, provider_execution=False,
                telemetry_enabled=False, qir_executed=False, cases=cases, simulations=simulations,
                simulation_scope="Q# sparse simulator only, Unrestricted, with resets after both measurements",
                bit_order="ab", total_shots=SHOTS*len(simulations), tolerance=LIMIT,
                max_abs_error=max(row["max_abs_error"] for row in simulations), seconds=perf_counter()-start)


if __name__ == "__main__":
    sys.addaudithook(offline)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run()
    with args.output.open("x", encoding="utf8", newline="\n") as out:
        json.dump(report, out, allow_nan=False, indent=2)
        out.write("\n")
    print(len(report["cases"]), "profile checks,", report["total_shots"], "Q# shots,",
          report["max_abs_error"], "maximum error,", report["seconds"], "seconds")
