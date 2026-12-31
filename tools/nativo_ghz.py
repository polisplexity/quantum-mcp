"""Compare archived GHZ frequencies with independent, exact Qiskit CPU controls."""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO, StringIO
import json
from math import isfinite, log, sqrt
import os
from pathlib import Path
import sys
from time import perf_counter_ns
from zipfile import ZipFile


PINS = {"qiskit": "2.6.2", "qiskit-aer": "0.18.4"}
ARCHIVE = "qsim-benchmark-data-1.0.0.zip"
ARCHIVE_HASH = "cd4207352e2924b7fa505cb2a5fb04ff818357153972dd5cd91d6d9b5e587fc7"
TARGETS = ("Aer", "nvidia:fp32", "nvidia:fp64", "qpp-cpu")
SHOTS = (1000, 10000, 100000, 1000000)
WIDTHS = (2, 3)
TOTAL = 320
ALPHA = 0.01
TOLERANCE = 1e-12
SEED = 81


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


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def recover_count(probability, shots):
    require(probability.is_finite() and 0 <= probability <= 1, "Invalid source probability")
    exact = probability * shots
    nearest = round(exact)
    require(abs(exact - nearest) <= Decimal("1e-8"), "Probability cannot represent a shot count")
    return nearest


def historical():
    ops = Path(__file__).resolve().parent
    meta = json.loads((ops / "integraciones/38/zenodo.json").read_bytes())
    raw = (ops.parents[1] / "quantum-mcp/runs/accelerator-38" / ARCHIVE).read_bytes()
    require(meta["archive"] == ARCHIVE and sha256(raw).hexdigest() == meta["sha256"] == ARCHIVE_HASH,
            "Unexpected archive")
    require(meta["doi"] == "10.5281/zenodo.21189705" and meta["license"] == "CC-BY-4.0"
            and set(meta["files"]) == set(TARGETS), "Unrecognized source or target inventory")
    selected = {width: [] for width in WIDTHS}
    with ZipFile(BytesIO(raw)) as archive:
        for target in TARGETS:
            spec = meta["files"][target]
            data = archive.read(spec["csv_path"])
            require(sha256(data).hexdigest() == spec["sha256"], "Source CSV checksum mismatch")
            reader = csv.DictReader(StringIO(data.decode("utf-8-sig"), newline=""))
            groups = Counter()
            for record in reader:
                width = int(record["Width (n)"])
                if width not in selected:
                    continue
                shots = int(record["Shots"])
                require(record["Target"] == target and int(record["Depth"]) == width
                        and record["Package"] == ("Qiskit" if target == "Aer" else "CudaQ")
                        and shots in SHOTS, "Unexpected GHZ experiment")
                seconds = record["Time (s)"]
                elapsed = Decimal(seconds)
                require(elapsed.is_finite() and elapsed > 0, "Invalid archived time")
                p0, p1 = (Decimal(record[f"Probability n x |{bit}>"]) for bit in (0, 1))
                zeros, ones = recover_count(p0, shots), recover_count(p1, shots)
                require(abs(p0 + p1 - 1) <= Decimal("1e-12") and zeros + ones == shots,
                        "GHZ endpoint counts do not account for all shots")
                selected[width].append(dict(target=target, shots=shots, csv_line=reader.line_num,
                                            zeros=zeros, ones=ones, seconds=seconds))
                groups[width, shots] += 1
            require(groups == {(n, s): 10 for n in WIDTHS for s in SHOTS}
                    and sum(groups.values()) == spec["rows"], "Missing or repeated GHZ group")
    require(sum(map(len, selected.values())) == TOTAL, "Incomplete family of comparisons")
    for rows in selected.values():
        rows.sort(key=lambda row: (row["target"], row["shots"], row["csv_line"]))
    meta.update(title="Dataset for CPU/GPU Quantum Simulator Benchmark — Experimental Data",
                source="https://doi.org/10.5281/zenodo.21189705",
                license_url="https://creativecommons.org/licenses/by/4.0/",
                changes="Selected widths 2 and 3, recovered integer counts from probabilities, "
                        "retained original seconds as text and sorted by target, shots and CSV line.")
    return meta, selected


def distribution(raw, expected):
    values = list(map(float, raw))
    require(len(values) == len(expected) and all(isfinite(v) and 0 <= v <= 1 for v in values)
            and abs(sum(values) - 1) <= TOLERANCE, "Invalid exact probability distribution")
    require(all(abs(x - y) <= TOLERANCE for x, y in zip(values, expected, strict=True)),
            "Local probability mismatch")
    return values


def control(width, rows):
    from qiskit import QuantumCircuit, transpile
    from qiskit.quantum_info import Statevector
    from qiskit_aer import AerSimulator

    qc = QuantumCircuit(width)
    qc.h(0)
    for index in range(1, width):
        qc.cx(index - 1, index)
    ideal = [0.5] + [0.0] * (2 ** width - 2) + [0.5]
    state = distribution(Statevector.from_instruction(qc).probabilities(), ideal)
    backend = AerSimulator(device="CPU", method="statevector", precision="double",
                           max_parallel_threads=1, cuStateVec_enable=False)
    require(list(backend.available_devices()) == ["CPU"], "Expected CPU-only visibility")
    qc.save_probabilities()
    start = perf_counter_ns()
    compiled = transpile(qc, backend, optimization_level=0, seed_transpiler=SEED)
    compile_ns = perf_counter_ns() - start
    require("measure" not in compiled.count_ops(), "Expected a circuit without measurements")
    start = perf_counter_ns()
    result = backend.run(compiled, shots=1, seed_simulator=SEED).result()
    execute_ns = perf_counter_ns() - start
    require(result.success and len(result.results) == 1 and result.results[0].success,
            "Aer execution failed")
    entry = result.results[0]
    observed = {k: entry.metadata[k] for k in ("device", "method", "noise", "num_qubits")}
    require(observed == dict(device="CPU", method="statevector", noise="ideal", num_qubits=width)
            and entry.shots == 1 and result.data(0).keys() == {"probabilities"},
            "Unexpected Aer execution metadata or measurements")
    aer = distribution(result.data(0)["probabilities"], ideal)
    distribution(aer, state)
    # The endpoints are complementary. Test one proportion per source row,
    # using one shared family of 320 tests across both widths and all targets.
    largest = 0.0
    for row in rows:
        shots = row["shots"]
        radius = sqrt(log(2 * TOTAL / ALPHA) / (2 * shots))
        deviation = abs(row["zeros"] / shots - 0.5)
        require(deviation <= radius, f"Hoeffding bound exceeded at {row['target']}:{row['csv_line']}")
        largest = max(largest, deviation)
    return dict(request=dict(schema_version=1, width=width), statevector=state, aer=aer,
                observed=observed, compile_ns=compile_ns, execute_ns=execute_ns,
                sampling_ns=None, transfer_ns=None, max_frequency_error=largest, rows=rows)


def run():
    versions = {name: version(name) for name in PINS}
    require(versions == PINS, "Use the pinned Qiskit and Aer versions")
    source, selected = historical()
    cases = [control(n, selected[n]) for n in WIDTHS]
    return dict(schema_version=1, versions=versions, source=source, cases=cases,
                bit_order="q[n-1]...q[0]", precision="double", max_parallel_threads=1,
                optimization_level=0, seed_transpiler=SEED, seed_simulator=SEED,
                aer_shots_field=1, sampling=False, abs_tolerance=TOLERANCE,
                family_size=TOTAL, family_alpha=ALPHA, verified_historical_device=False,
                bounds={str(s): sqrt(log(2 * TOTAL / ALPHA) / (2 * s)) for s in SHOTS})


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
    print("Checked 320 archived rows against two exact CPU controls.")
