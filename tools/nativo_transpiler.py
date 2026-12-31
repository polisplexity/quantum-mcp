"""Run the local compiler directly and decode the output order without a service."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import perf_counter_ns


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise PermissionError("No network for synthetic targets")


if __name__ == "__main__":  # solo como programa; al importar no se contamina el proceso (pytest)
    sys.addaudithook(offline)
import numpy as np
from qiskit import QuantumCircuit, qasm2
from qiskit.quantum_info import Operator
from qiskit.transpiler import CouplingMap
from qiskit.transpiler.preset_passmanagers import generate_preset_pass_manager


def describe(circuit):
    raw = qasm2.dumps(circuit)
    restored = qasm2.loads(raw)
    if not Operator(restored).equiv(Operator(circuit)):
        raise RuntimeError("QASM round trip changed the matrix")
    return dict(qasm=raw, sha256=sha256(raw.encode()).hexdigest(), depth=restored.depth(),
                two_qubit=restored.num_nonlocal_gates(),
                gates=[[op.operation.name, *(restored.find_bit(q).index for q in op.qubits)]
                       for op in restored.data])


def run(name, target):
    start = perf_counter_ns()
    src = QuantumCircuit(3)
    if name == "basis":
        src.x(2)
        src.cx(2, 0)
    else:
        src.h(0)
        if name != "bell":
            src.cx(0, 1)
        src.cx(1 if name == "chain" else 0, 2)
    graph = CouplingMap.from_line(3) if target == "line" else CouplingMap.from_full(3)
    pm = generate_preset_pass_manager(0, basis_gates=["h", "x", "cx"], coupling_map=graph,
                                      initial_layout=[0, 1, 2], routing_method="basic", seed_transpiler=36)
    out = pm.run(src)
    layout = out.layout.final_index_layout()
    if sorted(layout) != [0, 1, 2]:
        raise RuntimeError("Output layout is not a permutation")
    physical = [sum(((i >> k) & 1) << q for k, q in enumerate(layout)) for i in range(8)]
    before, after = Operator(src).data, Operator(out).data[physical, :]
    err = float(np.max(np.abs(before - after)))
    if err > 1e-12:
        raise RuntimeError("Output differs in logical order")
    raw, compiled = describe(src), describe(out)
    if any(tuple(g[1:]) not in graph.get_edges() for g in compiled["gates"] if len(g) == 3):
        raise RuntimeError("Prohibited connection")
    return dict(request=dict(schema_version=1, fixture=name, target=target), source=raw, compiled=compiled,
                probabilities=np.round(abs(after[:, 0])**2, 12).tolist(), layout=layout, equivalent=True,
                max_abs_error=err, wall_ns=perf_counter_ns()-start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    opt = parser.parse_args()
    if version("qiskit") != "2.6.2":
        raise RuntimeError("Pin Qiskit 2.6.2")
    cases = [run(name, target) for name in ("bell", "chain", "fanout", "basis")
             for target in ("line", "triangle")]
    data = dict(cases=cases, versions={"qiskit": version("qiskit")}, execution="direct-local",
                physical_device=False, provider_execution=False, sampling=False, routing="basic",
                optimization_level=0, seed_transpiler=36, input_layout=[0, 1, 2], tolerance=1e-12)
    with opt.output.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, indent=2, allow_nan=False)
    print([(x["request"]["fixture"], x["layout"], x["compiled"]["two_qubit"],
            x["compiled"]["depth"], x["max_abs_error"]) for x in cases])
    print(cases[0]["compiled"]["qasm"])
