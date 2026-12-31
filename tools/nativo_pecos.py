"""Sample the nine local H2 compiler fixtures with the optional PECOS emulator."""

import argparse
from dataclasses import replace
from importlib.metadata import version
import json
from pathlib import Path
from runpy import run_path
import sys
from time import perf_counter


CONTROL = run_path(str(Path(__file__).with_name("nativo_quantinuum.py")))
PINS = {**CONTROL["PINS"], "pytket-pecos": "0.3.3", "quantum-pecos": "0.8.0.dev8",
        "pecos-rslib": "0.8.0.dev8", "pytket-phir": "0.10.2", "phir": "0.3.3"}
SHOTS, SEED, TOLERANCE = 4096, 126, 0.05


def samples():
    from pytket.circuit import Circuit, OpType
    from pytket.extensions.quantinuum import H2, QuantinuumAPIOffline, QuantinuumBackend

    data = replace(H2, local_emulator=True, gate_set=H2.gate_set | {OpType.Measure})
    for name, n, gates, level, expected in CONTROL["fixtures"]():
        request = dict(schema_version=1, qubits=n, gates=gates, level=level)
        backend = QuantinuumBackend("H2-offline-LE", data=data, api_handler=QuantinuumAPIOffline())
        if not backend.is_local_emulator:
            raise RuntimeError("The reference requires the offline PECOS emulator")
        source = Circuit(n)
        for op in gates:
            if op["type"] == "cnot":
                source.CX(op["control"], op["target"])
            else:
                getattr(source, op["type"].upper())(op["target"])
        start = perf_counter()
        compiled = backend.get_compiled_circuit(source.measure_all(), optimisation_level=level)
        if not backend.valid_circuit(compiled) or compiled.n_bits != n:
            raise RuntimeError(f"{name} failed offline target validation")
        handle = backend.process_circuit(compiled, n_shots=SHOTS, seed=SEED, multithreading=False)
        observed = backend.get_result(handle).get_counts()
        elapsed = perf_counter() - start
        words = [format(i, f"0{n}b") for i in range(1 << n)]
        reference = dict(zip(words, expected, strict=True))
        counts = dict.fromkeys(words, 0)
        for outcome, count in observed.items():
            word = "".join(str(int(bit)) for bit in outcome)
            if word not in counts or count < 0 or (reference[word] == 0 and count):
                raise RuntimeError(f"{name} produced an impossible observation")
            counts[word] += int(count)
        delta = max(abs(counts[word] / SHOTS - reference[word]) for word in words)
        if sum(counts.values()) != SHOTS or delta > TOLERANCE:
            raise RuntimeError(f"{name} failed the PECOS frequency check")
        yield dict(name=name, request=request, counts=counts, reference=reference,
                   seed=SEED, shots=SHOTS, max_abs_error=delta, seconds=elapsed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    sys.addaudithook(CONTROL["offline"])
    versions = {key: version(key) for key in PINS}
    if versions != PINS:
        raise RuntimeError(f"Unexpected versions {versions}")
    rows = list(samples())
    report = dict(cases=rows, versions=versions, execution="local-pecos", sampling=True,
                  physical_device=False, provider_execution=False, target="H2-offline-LE",
                  bit_order="q0 left", tolerance=TOLERANCE, multithreading=False,
                  seed=SEED, shots=SHOTS)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, allow_nan=False, indent=2)
        output.write("\n")
    print(len(rows), "circuits,", len(rows) * SHOTS, "shots, maximum absolute error",
          max(c["max_abs_error"] for c in rows))


if __name__ == "__main__":
    main()
