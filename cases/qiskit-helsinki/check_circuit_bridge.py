"""Verify local Qiskit MCP preparation against the SDK and the installed circuit server."""

import argparse
import asyncio
from contextlib import AsyncExitStack
from hashlib import sha256
import json
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from qiskit import QuantumCircuit, qasm2
from qiskit.quantum_info import Operator
from qiskit_aer import AerSimulator

from run_bell_pilot import call, open_qiskit


def fixtures():
    for name, width in (("bell", 2), ("ghz", 3), ("low-bit", 3)):
        circuit = QuantumCircuit(width, width)
        if name == "low-bit":
            circuit.x(0)
        else:
            circuit.h(0)
            for index in range(1, width):
                circuit.cx(index - 1, index)
        circuit.measure(range(width), range(width))
        yield name, circuit


def checked_gates(source, compiled):
    before = source.remove_final_measurements(inplace=False)
    after = compiled.remove_final_measurements(inplace=False)
    if not Operator(before).equiv(Operator(after)):
        raise ValueError("Compiled unitary changed")
    measured = []
    gates = []
    for step in compiled.data:
        wires = [compiled.find_bit(q).index for q in step.qubits]
        if step.operation.name == "measure":
            measured.append((wires[0], compiled.find_bit(step.clbits[0]).index))
        elif measured or step.operation.name not in {"h", "x", "cx"}:
            raise ValueError("Unexpected instruction or mid-circuit measurement")
        else:
            gates.append({"gate": step.operation.name, "qubits": wires})
    if sorted(measured) != [(i, i) for i in range(source.num_qubits)]:
        raise ValueError("Measurement mapping changed")
    return gates


async def check(executable):
    results = []
    async with AsyncExitStack() as stack:
        upstream = await open_qiskit(stack)
        config = StdioServerParameters(command=str(executable.resolve()),
                                       args=["-B", "-I", "-m", "quantum_mcp", "circuit-serve"])
        read, write = await stack.enter_async_context(stdio_client(config))
        service = await stack.enter_async_context(ClientSession(read, write))
        await service.initialize()
        for name, source in fixtures():
            qasm = qasm2.dumps(source)
            loaded = await call(upstream, "load_circuit_from_qasm_tool",
                                {"qasm_string": qasm, "qasm_version": "2.0"})
            options = {"circuit": loaded["circuit_qpy"], "circuit_format": "qpy",
                       "seed_transpiler": 8142, "optimization_level": 0}
            bad = await call(upstream, "transpile_circuit_tool",
                             {**options, "basis_gates": "unsupported-test-target"})
            if bad.get("status") != "error":
                raise ValueError("Unsupported target accepted")
            good = await call(upstream, "transpile_circuit_tool",
                              {**options, "basis_gates": ["h", "x", "cx"]})
            output = await call(upstream, "export_circuit_to_qasm_tool", {
                "circuit_qpy": good["transpiled_circuit"]["circuit_qpy"], "qasm_version": "2.0"})
            compiled = qasm2.loads(output["qasm_string"], include_path=())
            request = {"schema_version": 1, "qubits": source.num_qubits,
                       "gates": checked_gates(source, compiled), "shots": 1024,
                       "seed": 8142, "readout_error": 0.0}
            native = AerSimulator(method="statevector", max_parallel_threads=1)
            expected = native.run(source, shots=1024, seed_simulator=8142).result().get_counts()
            actual = await call(service, "circuit_simulate", {"request": request})
            if expected != actual["counts"]:
                raise ValueError(f"Sampling mismatch in {name}")
            results.append({"case": name, "unitary_equivalent": True, "measurement_map": "identity",
                            "unsupported_target_rejected": True, "native_counts_match": True,
                            "source_sha256": sha256(qasm.encode()).hexdigest(),
                            "export_sha256": sha256(output["qasm_string"].encode()).hexdigest(),
                            "request": request, "result": actual})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True, help="Installed circuit server Python")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path")
    evidence = asyncio.run(asyncio.wait_for(check(args.python), timeout=90))
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(evidence, out, indent=2, allow_nan=False)
