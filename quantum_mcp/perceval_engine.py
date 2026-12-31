"""Native Perceval simulation in a separate, single-use Python worker."""

from collections import Counter
from importlib.metadata import version
from .perceval_api import LABELS, SDK


def compute(request):
    import perceval as pcvl
    from perceval.backends import NaiveBackend

    theta = pcvl.BS.r_to_theta(request["reflectivity"])
    circuit = pcvl.Circuit(2).add(0, pcvl.BS.Rx(theta=theta))
    backend = NaiveBackend()
    backend.set_circuit(circuit)
    backend.set_input_state(pcvl.BasicState(request["input"]))
    states = {k: pcvl.BasicState([int(k[0]), int(k[1])]) for k in LABELS}
    probabilities = {k: float(backend.probability(v)) for k, v in states.items()}
    distribution = pcvl.BSDistribution()
    for k, state in states.items():
        distribution[state] = probabilities[k]
    pcvl.random_seed(request["seed"])
    samples = Counter(distribution.sample(request["shots"]))
    return {"versions": {k: version(k) for k in SDK}, "backend": "Naive", "splitter": "BS.Rx",
            "modes": 2, "probabilities": probabilities, "counts": {k: samples[v] for k, v in states.items()}}
