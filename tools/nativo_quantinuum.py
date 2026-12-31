"""Verify original MIT fixtures directly with the offline Quantinuum H2 compiler."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import perf_counter


PINS = {"pytket-quantinuum": "0.59.3", "pytket": "2.18.6", "numpy": "2.4.6"}
TOLERANCE = 1e-12


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("The Quantinuum control is offline")
    if event == "open" and isinstance(args[0], str) and Path(args[0]).name.lower() == ".env":
        raise RuntimeError("Profiles are outside this compiler control")


def fixtures():
    h0, h1 = dict(type="h", target=0), dict(type="h", target=1)
    x0, x1 = dict(type="x", target=0), dict(type="x", target=1)
    z0, z1 = dict(type="z", target=0), dict(type="z", target=1)
    cx = dict(type="cnot", control=0, target=1)
    cx12 = dict(type="cnot", control=1, target=2)
    reverse = dict(type="cnot", control=1, target=0)
    bell = [.5, 0., 0., .5]
    yield "bell", 2, [h0, cx], 2, bell
    yield "ghz", 3, [h0, cx, cx12], 2, [.5, 0., 0., 0., 0., 0., 0., .5]
    yield "asymmetric", 2, [x0, z1], 2, [0., 0., 1., 0.]
    yield "reversed", 2, [h1, reverse, x0], 2, [0., .5, .5, 0.]
    yield "phase", 1, [h0, z0, h0], 2, [0., 1.]
    yield "uniform", 2, [h0, h1], 2, [.25] * 4
    for level in (0, 1, 2):
        yield f"cancel_{level}", 2, [h0, cx, cx, cx, x1, x1], level, bell


def cases(backend):
    import numpy as np
    from pytket.circuit import Circuit

    for name, n, gates, level, expected in fixtures():
        request = dict(schema_version=1, qubits=n, gates=gates, level=level)
        source = Circuit(n)
        for gate in gates:
            if gate["type"] == "cnot":
                source.CX(gate["control"], gate["target"])
            else:
                getattr(source, gate["type"].upper())(gate["target"])
        start = perf_counter()
        compiled = source.copy()
        backend.default_compilation_pass(optimisation_level=level).apply(compiled)
        seconds = perf_counter() - start
        if not backend.valid_circuit(compiled) or compiled.n_qubits != n or compiled.n_bits:
            raise RuntimeError(f"{name} failed H2 validation")

        # Round-trip the serialized circuit, including any implicit wire permutation.
        artifact = compiled.to_dict()
        restored = Circuit.from_dict(artifact)
        if not backend.valid_circuit(restored):
            raise RuntimeError(f"{name} failed the native artifact round trip")
        before, after = source.get_unitary(), restored.get_unitary()
        pivot = np.unravel_index(np.argmax(np.abs(before)), before.shape)
        phase = after[pivot] / before[pivot]
        if not abs(abs(phase) - 1.) <= TOLERANCE:
            raise RuntimeError(f"{name} has no consistent global phase")
        error = float(np.max(np.abs(after - before * (phase / abs(phase)))))
        # pytket orders the standard basis by ascending wire index from the left.
        values = np.abs(after[:, 0]) ** 2
        delta = float(np.max(np.abs(values - expected)))
        if not (error <= TOLERANCE and delta <= TOLERANCE
                and abs(float(values.sum()) - 1.) <= TOLERANCE):
            raise RuntimeError(f"{name} failed the operator or probability comparison")
        labels = [format(i, f"0{n}b") for i in range(1 << n)]
        yield dict(name=name, request=request, compiled=artifact, valid=True,
                   source_gates=source.n_gates, compiled_gates=compiled.n_gates,
                   source_depth=source.depth(), compiled_depth=compiled.depth(),
                   probabilities=dict(zip(labels, map(float, values), strict=True)),
                   reference=dict(zip(labels, expected, strict=True)), matrix_error=error,
                   max_abs_error=delta, seconds=seconds)


def verify():
    from pytket.circuit import Circuit
    from pytket.extensions.quantinuum import H2, QuantinuumAPIOffline, QuantinuumBackend

    backend = QuantinuumBackend("H2-offline", data=H2, api_handler=QuantinuumAPIOffline())
    accepted = {"width_56": backend.valid_circuit(Circuit(56)),
                "width_57": backend.valid_circuit(Circuit(57)),
                "raw_cx": backend.valid_circuit(Circuit(2).CX(0, 1))}
    if H2.n_qubits != 56 or accepted != {"width_56": True, "width_57": False, "raw_cx": False}:
        raise RuntimeError("Unexpected offline target predicates")
    rows = list(cases(backend))
    return dict(cases=rows, target="H2-offline", profile="H2", n_qubits=H2.n_qubits,
                gate_set=sorted(g.name for g in H2.gate_set), accepted=accepted,
                tolerance=TOLERANCE, physical_device=False, sampling=False,
                provider_execution=False, execution="local-compiler-and-unitary", bit_order="q0 left")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    sys.addaudithook(offline)
    versions = {name: version(name) for name in PINS}
    if versions != PINS:
        raise RuntimeError(f"Unexpected versions {versions}")
    result = verify()
    rows = result["cases"]
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(dict(versions=versions, **result), output, indent=2, allow_nan=False)
        output.write("\n")
    print(len(rows), "circuits,", sum(len(c["probabilities"]) for c in rows),
          "probabilities, maximum error", max(c["max_abs_error"] for c in rows),
          "maximum matrix error", max(c["matrix_error"] for c in rows))


if __name__ == "__main__":
    main()
