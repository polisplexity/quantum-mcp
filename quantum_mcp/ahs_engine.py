"""A bounded local Braket IR v1 program. No AWS client or remote device."""

from decimal import Decimal
from importlib.metadata import version
from itertools import product
from math import tau


def compute(request):
    import numpy as np
    from braket.analog_hamiltonian_simulator.rydberg.rydberg_simulator import RydbergAtomSimulator
    from braket.ir.ahs.program_v1 import Program
    from .ahs_api import SDK, STEPS

    sites = [[Decimal(str(x)) * Decimal("1e-6") for x in point] for point in request["coordinates_um"]]
    duration = Decimal(request["duration_ns"]) * Decimal("1e-9")
    n = len(sites)

    def constant(value):
        return {"time_series": {"times": [0, duration], "values": [value, value]}, "pattern": "uniform"}

    drive = {"amplitude": constant(tau * 1e6), "detuning": constant(0), "phase": constant(0)}
    program = Program(setup={"ahs_register": {"sites": sites, "filling": [1] * n}},
                      hamiltonian={"drivingFields": [drive], "localDetuning": []})
    # The SDK samples via np.random.multinomial. Each worker is single use.
    np.random.seed(request["seed"])
    result = RydbergAtomSimulator().run(program, shots=request["shots"], steps=STEPS)
    counts = {"".join(word): 0 for word in product("gr", repeat=n)}
    for shot in result.measurements:
        if shot.shotMetadata.shotStatus != "Success" or shot.shotResult.preSequence != [1] * n:
            raise RuntimeError("Invalid preparation or missing Braket measurement")
        post = shot.shotResult.postSequence
        if len(post) != n or any(bit not in (0, 1) for bit in post):
            raise RuntimeError("Invalid Braket post-sequence")
        counts["".join("g" if bit else "r" for bit in post)] += 1
    return {"counts": counts, "device_id": result.taskMetadata.deviceId,
            "shots": result.taskMetadata.shots, "versions": {k: version(k) for k in SDK}}
