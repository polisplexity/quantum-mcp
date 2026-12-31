"""Native Mitiq folding and Richardson extrapolation for a local Ry fixture."""


def compute(request):
    """Run the validated experiment in the isolated Mitiq environment."""
    from importlib.metadata import version
    from math import isfinite

    import cirq
    import numpy as np
    from mitiq.zne.inference import RichardsonFactory
    from mitiq.zne.scaling import fold_global

    versions = {name: version(name) for name in ("mitiq", "cirq-core", "numpy", "scipy")}
    qubit = cirq.LineQubit(0)
    circuit = cirq.Circuit(cirq.ry(request["angle_rad"])(qubit))
    noise = cirq.depolarize(request["depolarizing_p"])(qubit)
    simulator = cirq.DensityMatrixSimulator(dtype=np.complex128)
    scales = [1, 3]
    expectations = []
    gate_counts = []
    for scale in scales:
        operations = list(fold_global(circuit, scale).all_operations())
        if len(operations) != scale:
            raise RuntimeError("Unexpected global fold length")
        gate_counts.append(len(operations))
        noisy = cirq.Circuit()
        for operation in operations:
            noisy.append(operation)
            noisy.append(noise)
        rho = simulator.simulate(noisy, qubit_order=[qubit]).final_density_matrix
        z = float((rho[0, 0] - rho[1, 1]).real)
        if not np.isfinite(rho).all() or abs(z) > 1 + 1e-12:
            raise RuntimeError("Invalid noisy density matrix")
        # Permit floating-point roundoff at the pure-state endpoints only.
        expectations.append(min(1.0, max(-1.0, z)))

    shots = request["shots"]
    samples = []
    for seed in request["seeds"]:
        # Stream 2 supplies another independent raw batch for equal-shot comparisons.
        ones = [int(np.random.default_rng([seed, stream]).binomial(shots, (1 - z) / 2))
                for stream, z in ((1, expectations[0]), (3, expectations[1]), (2, expectations[0]))]
        observed = [1 - 2 * n / shots for n in ones[:2]]
        zne = float(RichardsonFactory.extrapolate(scales, observed))
        if not isfinite(zne):
            raise RuntimeError("Non-finite Richardson estimate")
        # An extrapolated estimate may legitimately fall outside the Pauli spectrum.
        samples.append({"seed": seed, "ones": ones, "zne": zne})
    return {"versions": versions, "expectations": expectations, "gate_counts": gate_counts,
            "samples": samples}
