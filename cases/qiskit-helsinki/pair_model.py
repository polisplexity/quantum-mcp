"""Five-qubit pair-index QAOA experiment. Classical scores are explicit inputs."""
from itertools import combinations
import hashlib
import json
import math
from time import perf_counter
import numpy as np
from qiskit import QuantumCircuit, qasm2, transpile
from qiskit.circuit.library import DiagonalGate
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator
from collect import OUT, CITIES

PAIRS = list(combinations(range(8), 2))
SHOTS = 1024
SEEDS = (8142, 8143, 8144)
TVD_LIMIT = 0.20
MATRICES = {
    "helsinki": "df1108478876befcdfa30a97e3e937a98a9a2fdb89b8aa58f8e1a356aae30dc8",
    "amsterdam": "33514a95b9f9b0f60bccf7f70bfc348ccd4386cb9d7b7ac8f31c738988e4497b",
}
HARDWARE_SHA256 = "a01c366c337880141f66187647a56be44675a188b47c528179e9cce559381c17"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def oracle(d):
    rows, sites = d["schools"], d["sites"]
    if (len(sites) != 8 or len({s["id"] for s in sites}) != 8 or d["threshold_m"] != 1200
            or not rows or len({r["id"] for r in rows}) != len(rows)):
        raise ValueError("Invalid site or school set")
    covers = [set() for _ in sites]
    for row in rows:
        if len(row["distances_m"]) != 8:
            raise ValueError("Wrong number of distances")
        for i, dist in enumerate(row["distances_m"]):
            if dist is None:
                continue
            if not math.isfinite(dist) or dist < 0:
                raise ValueError("Invalid distance")
            if dist <= 1200:
                covers[i].add(row["id"])
    pairs = []
    for i, j in PAIRS:
        covered = sorted(covers[i] | covers[j])
        direct = sorted(r["id"] for r in rows if any(r["distances_m"][k] is not None
                                                    and r["distances_m"][k] <= 1200 for k in (i, j)))
        if covered != direct:
            raise ValueError("Independent reference mismatch")
        pairs.append(dict(sites=[sites[i]["id"], sites[j]["id"]], score=len(covered), covered=covered))
    return pairs


def circuit(pairs):
    # Invalid indices score -1. Optimize the expectation on a fixed 16 x 16 grid.
    scores = np.array([p["score"] for p in pairs] + [-1] * 4)
    best = (-math.inf, None, None)
    for gamma in np.arange(16) * math.pi / 8:
        phase = np.exp(-1j * gamma * scores)
        for beta in np.arange(16) * math.pi / 16:
            c, s = math.cos(beta), -1j * math.sin(beta)
            mix = np.array([[c, s], [s, c]])
            amp = phase / math.sqrt(32)
            for _ in range(5):
                amp = (mix @ amp.reshape(2, -1)).T.flatten()
            value = float(abs(amp)**2 @ scores)
            if value > best[0]:
                best = value, float(gamma), float(beta)
    value, gamma, beta = best
    qc = QuantumCircuit(5)
    qc.h(range(5))
    qc.append(DiagonalGate(np.exp(-1j * gamma * scores)), range(5))
    qc.rx(2 * beta, range(5))
    probs = Statevector.from_instruction(qc).probabilities()
    if not math.isclose(float(probs @ scores), value, abs_tol=1e-8):
        raise ValueError("Statevector and grid expectation disagree")
    qc.measure_all()
    qc = transpile(qc, basis_gates=["rz", "sx", "x", "cx"], optimization_level=1, seed_transpiler=8142)
    if qc.num_qubits != 5 or qc.depth() > 200:
        raise ValueError("Logical budget exceeded")
    return qc, dict(gamma=gamma, beta=beta, expectation=value, grid_size=256, ideal=probs.tolist(),
                    depth=qc.depth(), qubits=5, qasm_sha256=digest(qasm2.dumps(qc).encode()))


def decode(counts, pairs, ideal):
    if sum(counts.values()) != SHOTS or any(len(k) != 5 or set(k) - set("01")
            or type(v) is not int or v < 0 for k, v in counts.items()):
        raise ValueError("Invalid shot counts")
    freq = [counts.get(format(i, "05b"), 0) for i in range(32)]
    optimum = max(p["score"] for p in pairs)
    valid = sum(freq[:28])
    hits = sum(freq[i] for i, p in enumerate(pairs) if p["score"] == optimum)
    best = max((p["score"] for i, p in enumerate(pairs) if freq[i]), default=None)
    tvd = sum(abs(n / SHOTS - prob) for n, prob in zip(freq, ideal)) / 2
    mode = int(np.argmax(freq))
    return dict(counts=counts, shots=SHOTS, valid=valid, optimal=hits, optimal_rate=hits / SHOTS,
                best=best, gap=None if best is None else optimum - best, mode_index=mode,
                mode_sites=pairs[mode]["sites"] if mode < 28 else None, tvd=tvd,
                passes=bool(tvd <= TVD_LIMIT and hits > 0))


def decision_summary(sample, pairs):
    """Describe a verified sample without changing the historical decode contract."""
    frequencies = [sample["counts"].get(f"{i:05b}", 0) for i in range(32)]
    peak = max(frequencies[:len(pairs)])
    optimum = max(pair["score"] for pair in pairs)
    modes = [dict(index=i, sites=p["sites"], score=p["score"], gap=optimum - p["score"],
                  count=peak, rate=peak / sample["shots"])
             for i, p in enumerate(pairs) if peak and frequencies[i] == peak]
    return dict(best_score=sample["best"], best_gap=sample["gap"], valid_modes=modes,
                raw_mode_indices=[i for i, n in enumerate(frequencies) if n == max(frequencies)],
                shots=sample["shots"], invalid=sample["shots"] - sample["valid"])


def recorded_result(source=OUT):
    """Read only the pinned, completed two-city experiment. Never poll a provider."""
    path = source / "hardware.json"
    if not path.is_file():
        raise ValueError("Missing offline hardware receipt")
    raw = path.read_bytes()
    if digest(raw) != HARDWARE_SHA256:
        raise ValueError("Offline hardware receipt checksum mismatch")
    return json.loads(raw)


def prepare(city, source=OUT):
    if city not in CITIES:
        raise ValueError("Unsupported city")
    raw = (source / f"{city}.json").read_bytes()
    d = json.loads(raw)
    if d["city"] != city or d["version"] != 1 or digest(raw) != MATRICES[city]:
        raise ValueError("Matrix mismatch")
    pairs = oracle(d)
    qc, model = circuit(pairs)
    optimum = max(p["score"] for p in pairs)
    return qc, dict(city=city, matrix_sha256=digest(raw), pairs=pairs, schools=len(d["schools"]),
                    winners=[p for p in pairs if p["score"] == optimum], model=model)


def simulate(city, source=OUT):
    start = perf_counter()
    qc, result = prepare(city, source)
    compiled = perf_counter()
    simulator = AerSimulator(method="statevector", max_parallel_threads=1)
    result["aer"] = []
    for seed in SEEDS:
        counts = simulator.run(qc, shots=SHOTS, seed_simulator=seed).result().get_counts()
        result["aer"].append(dict(seed=seed, **decode(counts, result["pairs"], result["model"]["ideal"])))
    result.update(prepare_s=compiled - start, total_s=perf_counter() - start)
    return result
