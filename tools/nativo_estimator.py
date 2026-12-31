"""Run the Microsoft Learn adder study directly through the local QDK estimator."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from math import isclose
import os
from pathlib import Path
import sys
from time import perf_counter_ns


REFERENCE = "https://learn.microsoft.com/en-us/azure/quantum/qre-estimation-results"
ADDER = """import Std.Arithmetic.*;
import Std.Math.*;
import Std.Convert.*;

operation AdderStudy() : Unit {
    for _ in 1..8 {
        use x = Qubit[8];
        use y = Qubit[8];
        for j in 0..7 {
            Ry(PI() / IntAsDouble(j + 2), x[j]);
        }
        RippleCarryCGIncByLE(x, y);
    }
}"""
SLOWDOWN = (1.0, 1.5, 2.0, 3.0, 4.0)
MAX_ERROR = 0.01
REFERENCE_FRONTIER = [
    (8967, 9_200_000), (10927, 6_900_000), (14847, 4_600_000),
    (18767, 3_450_000), (22771, 3_220_000), (26607, 2_300_000),
]


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("The native estimator must run offline")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0]).casefold())
        if path.name in ("qiskit-ibm.json", "qiskitrc", ".env") or {".qiskit", ".azure"} & set(path.parts):
            raise RuntimeError("Provider profiles are out of scope")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def estimate_once(program, measurement_ns):
    from qdk import qsharp
    from qdk.qre import LatticeSurgery, PSSPC, estimate
    from qdk.qre.application import QSharpApplication
    from qdk.qre.models import GateBased, RoundBasedFactory, SurfaceCode

    start = perf_counter_ns()
    qsharp.init()
    qsharp.eval(program)
    from qdk.code import AdderStudy

    table = estimate(
        QSharpApplication(AdderStudy, use_cache=False),
        GateBased(error_rate=1e-4, gate_time=100, measurement_time=measurement_ns),
        SurfaceCode.q() * RoundBasedFactory.q(),
        trace_query=PSSPC.q() * LatticeSurgery.q(slow_down_factor=list(SLOWDOWN)),
        max_error=MAX_ERROR,
    )
    elapsed = perf_counter_ns() - start
    points = []
    for entry in sorted(table, key=lambda row: row.qubits):
        require(type(entry.qubits) is int and entry.qubits > 0, "Invalid physical qubit count")
        require(type(entry.runtime) is int and entry.runtime > 0, "Invalid estimated runtime")
        require(type(entry.error) is float and 0 <= entry.error <= MAX_ERROR, "Error budget exceeded")
        if points:
            require(entry.qubits > points[-1]["qubits"] and entry.runtime < points[-1]["runtime_ns"],
                    "Found a dominated or duplicate time-space point")
        points.append(dict(qubits=entry.qubits, runtime_ns=entry.runtime, error=entry.error))
    require(points, "Estimator returned no feasible points")
    return points, elapsed


def case(repetitions, measurement_ns):
    request = dict(schema_version=1, repetitions=repetitions, measurement_ns=measurement_ns)
    program = ADDER.replace("1..8", f"1..{repetitions}")
    points, elapsed = estimate_once(program, measurement_ns)
    repeat, repeat_ns = estimate_once(program, measurement_ns)
    require(points == repeat, "Reinitializing Q# changed the resource estimates")
    if repetitions == 8 and measurement_ns == 500:
        # Pinned local QDK 1.35.0 reference for the documented model.
        require([(p["qubits"], p["runtime_ns"]) for p in points] == REFERENCE_FRONTIER,
                "The eight-adder reference frontier changed")
    return dict(request=request, program=program, program_sha256=sha256(program.encode()).hexdigest(),
                points=points, wall_ns=elapsed, repeat_wall_ns=repeat_ns, repeat_identical=True)


def run():
    start = perf_counter_ns()
    os.environ["QDK_PYTHON_TELEMETRY"] = os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"
    versions = {"qdk": version("qdk")}
    require(versions["qdk"] == "1.35.0", "Unexpected SDK version")
    from qdk.telemetry import TELEMETRY_ENABLED

    require(not TELEMETRY_ENABLED, "Unexpected telemetry configuration")
    cases = []
    for repetitions in (8, 1):
        baseline, changed = (case(repetitions, ns) for ns in (500, 1000))
        require(baseline["program_sha256"] == changed["program_sha256"], "Workload changed")
        # Fixture-specific sensitivity check. This ratio is not a general hardware law.
        for a, b in zip(baseline["points"], changed["points"], strict=True):
            require(a["qubits"] == b["qubits"], "Unexpected qubit change")
            require(isclose(a["error"], b["error"], rel_tol=0, abs_tol=1e-14), "Error estimate changed")
            require(3 * a["runtime_ns"] == 2 * b["runtime_ns"], "Unexpected runtime sensitivity")
        cases.extend([baseline, changed])
    require(cases[0]["points"] != cases[2]["points"], "Distinct workloads yielded identical estimates")
    return dict(reference=REFERENCE, versions=versions, execution="direct-local",
                physical_device=False, provider_execution=False, telemetry_enabled=False,
                model=dict(application="QSharpApplication", width_bits=8, architecture="GateBased",
                           error_rate=1e-4, gate_ns=100, measurement_ns="request.measurement_ns",
                           isa=["SurfaceCode", "RoundBasedFactory"], trace=["PSSPC", "LatticeSurgery"],
                           slow_down_factor=list(SLOWDOWN), max_error=MAX_ERROR),
                units=dict(qubits="estimated physical qubits", runtime_ns="estimated nanoseconds",
                           error="estimated failure probability", wall_ns="local elapsed nanoseconds"),
                cases=cases, wall_ns=perf_counter_ns()-start)


if __name__ == "__main__":
    sys.addaudithook(offline)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    report = run()
    with args.output.open("x", encoding="utf8", newline="\n") as out:
        json.dump(report, out, allow_nan=False, indent=2)
        out.write("\n")
    print(len(report["cases"]), "repeated estimates,",
          sum(len(c["points"]) for c in report["cases"]), "frontier points,",
          report["wall_ns"], "ns in the local process")
