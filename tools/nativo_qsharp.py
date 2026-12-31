"""Original MIT CHSH fixtures for local QDK sparse simulation and Qiskit Aer."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from math import cos, isclose, pi, sin, sqrt
import os
from pathlib import Path
import sys
from time import perf_counter


STATES = ("bell", "product", "singlet")
PAIRS = ((0, 1), (0, -1), (2, 1), (2, -1), (0, 0), (2, 2), (2, 0))
SHOTS = 4096
WORDS = ("00", "01", "10", "11")
TOLERANCE = .05
PROGRAM = """operation Pair(aAngle : Double, bAngle : Double, state : Int) : (Result, Result) {
    use (a, b) = (Qubit(), Qubit());
    H(a);
    if state != 1 { CNOT(a, b); }
    if state == 2 { X(b); Z(a); }
    Ry(-aAngle, a);
    Ry(-bAngle, b);
    let aBit = MResetZ(a);
    let bBit = MResetZ(b);
    return (aBit, bBit);
}"""


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("The native control is offline")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0]))
        if path.name in ("qiskit-ibm.json", "qiskitrc", ".env") or {".qiskit", ".azure"} & set(path.parts):
            raise RuntimeError("Provider profiles are outside this experiment")


def reference(state, a, b):
    """Calculate P(x,y) from the two local expectations and the correlator."""
    if state == "product":
        ma, mb = sin(a), cos(b)
        correlation = ma * mb
    else:
        ma = mb = 0.
        correlation = cos(a-b) * (1 if state == "bell" else -1)
    result = {}
    for word in WORDS:
        x, y = (1 if bit == "0" else -1 for bit in word)
        p = (1 + x*ma + y*mb + x*y*correlation)/4
        result[word] = 0. if abs(p) < 1e-14 else p
    if any(not 0 <= p <= 1 for p in result.values()) or abs(sum(result.values())-1) > 1e-14:
        raise RuntimeError("Invalid analytic distribution")
    return result


def qsharp_words(entry, seed):
    from qdk import Context, Result

    context = Context()
    context.eval(PROGRAM)
    samples = context.run(entry, SHOTS, seed=seed, type="sparse")
    if len(samples) != SHOTS:
        raise RuntimeError("Incomplete Q# sample")
    words = []
    for pair in samples:
        if (type(pair) is not tuple or len(pair) != 2
                or any(bit not in (Result.Zero, Result.One) for bit in pair)):
            raise RuntimeError("Invalid Q# measurement")
        words.append("".join("1" if bit == Result.One else "0" for bit in pair))
    return words


def aer_counts(simulator, state, a, b, seed):
    from qiskit import QuantumCircuit

    circuit = QuantumCircuit(2, 2)
    circuit.h(0)
    if state != "product":
        circuit.cx(0, 1)
    if state == "singlet":
        circuit.x(1)
        circuit.z(0)
    circuit.ry(-a, 0)
    circuit.ry(-b, 1)
    # Qiskit renders the most significant classical bit on the left.
    circuit.measure(0, 1)
    circuit.measure(1, 0)
    result = simulator.run(circuit, shots=SHOTS, seed_simulator=seed).result()
    if not result.success:
        raise RuntimeError("Local Aer run failed")
    counts = result.get_counts()
    if not counts.keys() <= set(WORDS):
        raise RuntimeError("Unexpected Aer bits")
    return {word: counts.get(word, 0) for word in WORDS}


def error(counts, probabilities):
    if sum(counts.values()) != SHOTS or any(type(n) is not int or n < 0 for n in counts.values()):
        raise RuntimeError("Invalid measurement count")
    if any(counts[key] and p == 0 for key, p in probabilities.items()):
        raise RuntimeError("Impossible measurement")
    delta = max(abs(counts[key]/SHOTS-p) for key, p in probabilities.items())
    if delta > TOLERANCE:
        raise RuntimeError("Sample outside analytic tolerance")
    return delta


def seed_check(entry, words):
    """Check both deterministic replay and the one-shot shift for adjacent seeds."""
    first = qsharp_words(entry, 131)
    adjacent = qsharp_words(entry, 132)
    if words != first or first[1:] != adjacent[:-1]:
        raise RuntimeError("Unexpected QDK seed stream behavior")
    return dict(seeds=[131, 132], repeated_seed_matches=SHOTS, matching_shifted_shots=SHOTS-1,
                schedule_stride=SHOTS, scope="Same Bell circuit, first sample and two auxiliary runs",
                first_sha256=sha256("".join(first).encode("ascii")).hexdigest(),
                adjacent_sha256=sha256("".join(adjacent).encode("ascii")).hexdigest())


def chsh(rows):
    """Use the first four settings in the declared order for S."""
    totals = {}
    for state in STATES:
        cases = [case for case in rows if case["request"]["state"] == state][:4]
        values = {}
        for key in ("probabilities", "counts", "aer_counts"):
            scale = 1 if key == "probabilities" else SHOTS
            correlations = [(c[key]["00"]+c[key]["11"]-c[key]["01"]-c[key]["10"])/scale for c in cases]
            values[key] = sum(correlations[:3])-correlations[3]
        ideal = {"bell": 2*sqrt(2), "product": 0., "singlet": -2*sqrt(2)}[state]
        if not isclose(values["probabilities"], ideal, abs_tol=1e-12, rel_tol=0):
            raise RuntimeError("Inconsistent analytic CHSH value")
        totals[state] = dict(analytic=ideal, qsharp=values["counts"], aer=values["aer_counts"])
    return totals


def run():
    start = perf_counter()
    os.environ["QDK_PYTHON_TELEMETRY"] = os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"
    from qdk.telemetry import TELEMETRY_ENABLED
    from qiskit_aer import AerSimulator

    versions = {k: version(k) for k in ("qdk", "qiskit", "qiskit-aer")}
    if TELEMETRY_ENABLED or versions != {"qdk": "1.35.0", "qiskit": "2.6.2", "qiskit-aer": "0.18.4"}:
        raise RuntimeError("Unexpected QDK telemetry or SDK version")
    simulator = AerSimulator(method="statevector", device="CPU", max_parallel_threads=1)
    cases = []
    for state_index, state in enumerate(STATES):
        for i, (a_units, b_units) in enumerate(PAIRS):
            begin = perf_counter()
            seed = 131 + SHOTS*(len(PAIRS)*state_index + i)
            request = dict(schema_version=1, state=state, a_pi_over_4=a_units, b_pi_over_4=b_units,
                           shots=SHOTS, seed=seed)
            a, b = a_units*pi/4, b_units*pi/4
            entry = f"Pair({a!r}, {b!r}, {state_index})"
            words = qsharp_words(entry, seed)
            if not cases:
                check = seed_check(entry, words)
            measured = Counter(words)
            counts = {word: measured[word] for word in WORDS}
            aer = aer_counts(simulator, state, a, b, seed)
            theory = reference(state, a, b)
            cases.append(dict(request=request, entry=entry, counts=counts, aer_counts=aer,
                              probabilities=theory, qsharp_error=error(counts, theory),
                              aer_error=error(aer, theory), seconds=perf_counter()-begin))
    return dict(versions=versions, execution="direct-local", physical_device=False, provider_execution=False,
                sampling=True, telemetry_enabled=TELEMETRY_ENABLED, qsharp_simulator="sparse",
                aer_simulator="statevector CPU", bit_order="ab", angle_units="pi/4", shots_per_case=SHOTS,
                shots_per_simulator=len(cases)*SHOTS, auxiliary_qsharp_shots=2*SHOTS, seed_check=check,
                program=PROGRAM, program_sha256=sha256(PROGRAM.encode("utf8")).hexdigest(),
                setting_order=PAIRS, state_order=STATES, tolerance=TOLERANCE, chsh=chsh(cases),
                max_qsharp_error=max(c["qsharp_error"] for c in cases),
                max_aer_error=max(c["aer_error"] for c in cases),
                scope="Ideal CPU simulations of correlations only. No physical Bell test.",
                cases=cases, seconds=perf_counter()-start)


if __name__ == "__main__":
    sys.addaudithook(offline)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output file")
    report = run()
    with args.output.open("x", encoding="utf8") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    print(len(report["cases"]), report["chsh"], report["max_qsharp_error"], report["max_aer_error"],
          report["seconds"], "seconds")
