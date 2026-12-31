"""In-process PyQVM with fixed, forward-only control flow and no QCS backend."""

from importlib.metadata import version


def program_for(data):
    from pyquil import Program
    from pyquil.gates import CNOT, H, MEASURE, S, X, Z
    from pyquil.quilatom import Label
    from pyquil.quilbase import JumpTarget, JumpUnless

    state = data["state"]
    program = Program()
    ro = program.declare("ro", "BIT", 3)
    if state in ("one", "minus", "minus_i"):
        program.inst(X(0))
    if state not in ("zero", "one"):
        program.inst(H(0))
    if state in ("plus_i", "minus_i"):
        program.inst(S(0))
    program.inst(H(1), CNOT(1, 2), CNOT(0, 1), H(0), MEASURE(0, ro[0]), MEASURE(1, ro[1]))
    for bit, gate, name in ((1, X, "x"), (0, Z, "z")):
        if data["corrections"] in ("both", name + "_only"):
            end = Label("skip" + name)
            program.inst(JumpUnless(end, ro[bit]), gate(2), JumpTarget(end))
    if state in ("plus_i", "minus_i"):
        program.inst(S(2), Z(2))
    if state not in ("zero", "one"):
        program.inst(H(2))
    program.inst(MEASURE(2, ro[2]))
    return program


def compute(request):
    from pyquil.pyqvm import PyQVM
    from pyquil.simulation import NumpyWavefunctionSimulator
    from .rigetti_api import SDK

    program = program_for(request)
    text = program.out()
    program.wrap_in_numshots_loop(request["shots"])
    qvm = PyQVM(n_qubits=3, quantum_simulator_type=NumpyWavefunctionSimulator, seed=request["seed"])
    readout = qvm.run(program).get_register_map()["ro"]
    if readout.shape != (request["shots"], 3):
        raise RuntimeError("Expected three readout bits per simulated shot")
    counts = {format(i, "03b"): 0 for i in range(8)}
    for bits in readout:
        if any(bit not in (0, 1) for bit in bits):
            raise RuntimeError("Invalid readout bit")
        counts["".join(str(int(bit)) for bit in bits)] += 1
    return {"versions": {name: version(name) for name in SDK}, "quil": text, "counts": counts,
            "shots": request["shots"], "seed": request["seed"], "engine": "NumpyWavefunctionSimulator"}
