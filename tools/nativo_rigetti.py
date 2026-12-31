"""Check teleportation by executing original MIT Quil programs on the local PyQVM."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import perf_counter


PINS = {"pyquil": "4.23.0", "quil": "0.18.0", "numpy": "2.4.6"}
SHOTS, SEED, TOLERANCE = 1024, 127, 0.05
WORDS = [format(i, "03b") for i in range(8)]


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("The PyQVM reference is offline")
    if event == "open" and isinstance(args[0], str):
        parts = Path(args[0]).parts
        if ".qcs" in parts or (parts and parts[-1] == ".env"):
            raise RuntimeError("Profiles are outside the PyQVM reference")


def fixtures():
    # Each Bell outcome in order 00, 01, 10, 11 has probability one quarter.
    # The four characters give the receiver's predicted bit in the preparation basis.
    for state in ("plus", "zero", "one", "minus", "plus_i", "minus_i"):
        yield state, state, "both", "1111" if state in ("one", "minus", "minus_i") else "0000"
    yield "zero_z_only", "zero", "z_only", "0101"
    yield "plus_x_only", "plus", "x_only", "0011"
    yield "plus_i_none", "plus_i", "none", "0110"
    yield "plus_i_x_only", "plus_i", "x_only", "0011"


def source(state, corrections):
    prep = {"zero": [], "one": ["X 0"], "plus": ["H 0"], "minus": ["X 0", "H 0"],
            "plus_i": ["H 0", "S 0"], "minus_i": ["X 0", "H 0", "S 0"]}
    lines = ["DECLARE ro BIT[3]", *prep[state], "H 1", "CNOT 1 2", "CNOT 0 1", "H 0",
             "MEASURE 0 ro[0]", "MEASURE 1 ro[1]"]
    if corrections in ("both", "x_only"):
        lines.extend(["JUMP-UNLESS @skipx ro[1]", "X 2", "LABEL @skipx"])
    if corrections in ("both", "z_only"):
        lines.extend(["JUMP-UNLESS @skipz ro[0]", "Z 2", "LABEL @skipz"])
    if state in ("plus_i", "minus_i"):
        lines.extend(["S 2", "Z 2"])
    if state not in ("zero", "one"):
        lines.append("H 2")
    lines.append("MEASURE 2 ro[2]")
    return "\n".join(lines) + "\n"


def cases():
    from pyquil import Program
    from pyquil.pyqvm import PyQVM
    from pyquil.simulation import ReferenceWavefunctionSimulator

    for name, state, corrections, predicted in fixtures():
        request = dict(schema_version=1, state=state, corrections=corrections, shots=SHOTS, seed=SEED)
        reference = {word: .25 if predicted[int(word[:2], 2)] == word[2] else 0. for word in WORDS}
        start = perf_counter()
        text = source(state, corrections)
        program = Program(text).wrap_in_numshots_loop(SHOTS)
        if program.out() != text:
            raise RuntimeError(f"{name} failed the Quil round trip")
        machine = PyQVM(n_qubits=3, quantum_simulator_type=ReferenceWavefunctionSimulator, seed=SEED)
        memory = machine.get_result(machine.execute(program)).get_register_map()["ro"]
        seconds = perf_counter() - start
        if memory.shape != (SHOTS, 3) or memory.dtype.kind not in "iub":
            raise RuntimeError(f"{name} failed the three-bit readout check")
        counts = dict.fromkeys(WORDS, 0)
        for row in memory:
            word = "".join(str(int(bit)) for bit in row)
            if word not in counts or reference[word] == 0:
                raise RuntimeError(f"{name} produced an impossible outcome {word}")
            counts[word] += 1
        delta = max(abs(counts[k] / SHOTS - reference[k]) for k in WORDS)
        if sum(counts.values()) != SHOTS or delta > TOLERANCE:
            raise RuntimeError(f"{name} failed the reference frequency check")
        yield dict(name=name, request=request, quil=program.out(), counts=counts, reference=reference,
                   shots=SHOTS, seed=SEED, max_abs_error=delta, seconds=seconds)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    sys.addaudithook(offline)
    versions = {key: version(key) for key in PINS}
    if versions != PINS:
        raise RuntimeError(f"Unexpected pinned versions {versions}")
    rows = list(cases())
    result = dict(versions=versions, cases=rows, execution="local-pyqvm",
                  simulator="ReferenceWavefunctionSimulator", physical_device=False,
                  sampling=True, provider_execution=False, tolerance=TOLERANCE,
                  shots=SHOTS, seed=SEED, bit_order="ro[0] ro[1] ro[2]")
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(result, output, indent=2, allow_nan=False)
        output.write("\n")
    print(len(rows), "fixtures,", len(rows) * SHOTS, "shots, maximum absolute error",
          max(row["max_abs_error"] for row in rows))


if __name__ == "__main__":
    main()
