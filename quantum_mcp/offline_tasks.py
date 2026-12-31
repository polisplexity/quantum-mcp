"""Shared gate subset and bounded offline histories for local task fixtures."""

GATES = ("h", "x", "z", "cnot")


def validate_gates(request):
    """Check one to three declared wires before simulating any gate."""
    if type(request["qubits"]) is not int or not 1 <= request["qubits"] <= 3:
        raise ValueError("Expected one to three qubits")
    gates, n = request["gates"], request["qubits"]
    if type(gates) is not list or not 1 <= len(gates) <= 16:
        raise ValueError("Expected one to sixteen gates")
    used = set()
    for gate in gates:
        if type(gate) is not dict or gate.get("type") not in GATES:
            raise ValueError("Expected an h, x, z or cnot gate")
        keys = {"control", "target"} if gate["type"] == "cnot" else {"target"}
        if (gate.keys() != keys | {"type"} or any(type(gate[k]) is not int or
                not 0 <= gate[k] < n for k in keys) or gate.get("control") == gate["target"]):
            raise ValueError("Invalid gate operands")
        used.update(gate[k] for k in keys)
    if used != set(range(n)):
        raise ValueError("Use every declared qubit")


def reference(request):
    """Propagate integer path weights with a shared denominator for Hadamards."""
    n = request["qubits"]
    weights = [1] + [0] * ((1 << n) - 1)
    denominator = 1
    for gate in request["gates"]:
        target = 1 << (n - 1 - gate["target"])
        control = 1 << (n - 1 - gate.get("control", 0))
        for low in range(1 << n):
            if low & target:
                continue
            high = low | target
            a, b = weights[low], weights[high]
            if gate["type"] == "h":
                weights[low], weights[high] = a + b, a - b
            elif gate["type"] == "z":
                weights[high] = -b
            elif gate["type"] == "x" or low & control:
                weights[low], weights[high] = b, a
        if gate["type"] == "h":
            denominator *= 2
    return {format(i, f"0{n}b"): w * w / denominator for i, w in enumerate(weights)}


def history(request, transitions):
    """Separate execution from trailing collection attempts."""
    if (type(request) is not dict or request.keys() != {"schema_version", "events", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, events and receipt")
    events, receipt = request["events"], request["receipt"]
    if (type(events) is not list or not 1 <= len(events) <= 12 or events[0] != "queued"
            or any(type(e) is not str for e in events)):
        raise ValueError("Start with queued and supply at most twelve events")
    state, attempts = "queued", 0
    for event in events[1:]:
        if event == "collect" and attempts < 2:
            attempts += 1
        elif not attempts and event in transitions.get(state, ()):
            state = event
        else:
            raise ValueError("Illegal offline task transition or collection count")
    return state, attempts, receipt
