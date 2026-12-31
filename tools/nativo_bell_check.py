"""Check the local Bell archive against fresh Aer CPU counts and all proper events."""

import argparse
from hashlib import sha256
from importlib.metadata import version
from itertools import combinations
import json
from math import log, sqrt
import os
from pathlib import Path
import sys


ARCHIVE = Path(__file__).resolve().parent / "integraciones/02/sampler-instalado.json"
ARCHIVE_SHA256 = "7046de3002614e45bb9185640695550f62a6bfe566e5d23339e7358b5c88544e"
PINS = {"qiskit": "2.6.2", "qiskit-aer": "0.18.4"}
SEED, SHOTS = 8142, 1024
LABELS = ("00", "01", "10", "11")
IDEAL = dict(zip(LABELS, (0.5, 0.0, 0.0, 0.5), strict=True))
ALPHA = 0.05
RADIUS = sqrt(log(14 / ALPHA) / (2 * SHOTS))


def offline(event, args):
    if (event.startswith(("socket.connect", "socket.get", "socket.send", "socket.bind",
                          "http.client.", "os.exec", "os.spawn", "os.posix_spawn"))
            or event in {"subprocess.Popen", "os.system", "os.fork", "os.startfile"}):
        raise PermissionError("Only isolated CPU evaluation is allowed")
    if event == "open" and isinstance(args[0], (str, bytes)):
        parts = Path(os.fsdecode(args[0]).lower()).parts
        if any(part in {".qiskit", ".aws", ".azure", ".netrc", "qiskit-ibm.json"}
               for part in parts):
            raise PermissionError("Provider profiles are unavailable")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(obj):
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode("ascii")).hexdigest()


def archive():
    payload = ARCHIVE.read_bytes()
    require(sha256(payload).hexdigest() == ARCHIVE_SHA256, "Unexpected stage 02 archive")
    report = json.loads(payload)
    require(report["launch"] == "installed" and report["direct_aer_equal"] is True
            and report["capabilities"]["execution"] == "local-only", "Unexpected archive origin")
    case, = [row for row in report["cases"] if row["case"] == "bell"]
    result = case["result"]
    spec = dict(schema_version=1, gates=[dict(gate="h", qubits=[0]), dict(gate="cx", qubits=[0, 1])],
                qubits=2, shots=SHOTS, seed=SEED, readout_error=0.0)
    require(digest(spec) == digest(case["request"]) == result["input_sha256"]
            and digest(result) == case["runtime_mcp_sha256"], "Invalid Bell receipt digest")
    local = dict(primitive="SamplerV2", execution_mode="local-testing", physical_device=False)
    expected = dict(backend="aer_simulator", device="CPU", method="statevector",
                    execution_kind="ideal-simulation", max_parallel_threads=1,
                    bit_order="q[n-1]...q[0]", seed=SEED, shots=SHOTS, qubits=2,
                    schema_version=1, gate_count=2, readout_error=0.0,
                    counts={"00": 507, "11": 517}, ideal_probabilities=IDEAL,
                    expected_probabilities=IDEAL, input_sha256=digest(spec),
                    versions=dict(qiskit="2.6.2", qiskit_aer="0.18.4", qiskit_ibm_runtime="0.52.1"),
                    **local)
    require(digest(result) == digest(expected), "Unexpected archived Bell result")
    common = {key: value for key, value in result.items() if key not in local}
    common["versions"] = {k: v for k, v in result["versions"].items() if k != "qiskit_ibm_runtime"}
    require(digest(common) == case["direct_sha256"] == case["common_sha256"],
            "Archived direct reference is inconsistent")
    return result


def direct():
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    from qiskit_aer import AerSimulator

    circuit = QuantumCircuit(2)
    circuit.h(0)
    circuit.cx(0, 1)
    raw = Statevector.from_instruction(circuit).probabilities()
    probs = dict(zip(LABELS, map(float, raw), strict=True))
    require(all(abs(probs[k] - IDEAL[k]) <= 1e-12 for k in LABELS),
            "Statevector disagrees with the analytic distribution")
    circuit.measure_all()
    backend = AerSimulator(method="statevector", device="CPU", max_parallel_threads=1,
                           precision="double", cuStateVec_enable=False)
    require(list(backend.available_devices()) == ["CPU"], "Expected isolated CPU visibility")
    result = backend.run(circuit, shots=SHOTS, seed_simulator=SEED).result()
    require(result.success and len(result.results) == 1, "Aer CPU execution failed")
    exp = result.results[0]
    require(exp.success and exp.shots == SHOTS and exp.metadata["device"] == "CPU"
            and exp.metadata["method"] == "statevector" and exp.metadata["noise"] == "ideal"
            and exp.metadata["num_qubits"] == 2, "Unexpected Aer metadata")
    counts = result.get_counts()
    require(not counts.keys() - set(LABELS), "Unexpected register order")
    return {k: counts.get(k, 0) for k in LABELS}, probs


def evaluate(origin, counts):
    require(set(counts) == set(LABELS) and sum(counts.values()) == SHOTS
            and all(type(x) is int and x >= 0 for x in counts.values()), "Invalid histogram")
    # TVD is the largest discrepancy for an event. Enumerate all nontrivial
    # events independently of the implementation based on half the L1 norm.
    differences = {k: counts[k] - int(SHOTS * IDEAL[k]) for k in LABELS}
    units = max(abs(sum(differences[k] for k in event))
                for n in (1, 2, 3) for event in combinations(LABELS, n))
    tvd = units / SHOTS
    return dict(request=dict(schema_version=1, origin=origin, shots=SHOTS, counts=counts),
                distance_units=units, tvd=tvd, passed=5 * units <= SHOTS,
                interval=[max(0.0, tvd - RADIUS), min(1.0, tvd + RADIUS)])


def run():
    versions = {package: version(package) for package in PINS}
    require(versions == PINS, "Use the pinned Qiskit and Aer environment")
    record = archive()
    counts, state = direct()
    archived = {k: record["counts"].get(k, 0) for k in LABELS}
    require(counts == archived, "Aer failed to reproduce the local SamplerV2 histogram")
    cases = [evaluate("runtime-local-02", archived)]
    for values in ((512, 0, 0, 512), (308, 204, 0, 512), (307, 205, 0, 512),
                   (307, 0, 0, 717), (0, 512, 512, 0), (500, 10, 7, 507)):
        cases.append(evaluate("synthetic", dict(zip(LABELS, values, strict=True))))
    require([item["distance_units"] for item in cases] == [5, 0, 204, 205, 205, 1024, 17],
            "Event enumeration failed")
    return dict(schema_version=1, archive_sha256=ARCHIVE_SHA256, archive_versions=record["versions"],
                archive_input_sha256=record["input_sha256"], versions=versions, direct_counts=counts,
                statevector=state, ideal_probabilities=IDEAL, bit_order="q[1]q[0]", seed=SEED,
                backend="AerSimulator", device="CPU", method="statevector", physical_device=False,
                submitted=False, threshold=0.2, confidence=1 - ALPHA, radius=RADIUS,
                interval_model="Per histogram under independent identically distributed shots. "
                               "Two-sided Hoeffding bound over seven complementary event pairs. "
                               "Synthetic intervals illustrate the calculation only.",
                cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path")
    sys.dont_write_bytecode = True
    os.environ.update(CUDA_VISIBLE_DEVICES="-1", QISKIT_IGNORE_USER_SETTINGS="TRUE",
                      QISKIT_PARALLEL="FALSE", QISKIT_NUM_PROCS="1", RAYON_NUM_THREADS="1",
                      OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                      NUMEXPR_NUM_THREADS="1")
    sys.addaudithook(offline)
    evidence = run()
    with args.output.open("x", encoding="utf8", newline="\n") as target:
        json.dump(evidence, target, allow_nan=False, indent=2)
        target.write("\n")
    print("Local Bell histogram reproduced, six synthetic controls checked.")
