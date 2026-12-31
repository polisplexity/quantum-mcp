# audit_readout.py · herramienta auxiliar de proyección de lecturas (origen: revisión quantum-76; sin cambios de lógica)
import json, math, sys
from typing import Any

def project(histogram: dict, qubits: int, readout: list) -> dict:
    if not isinstance(qubits, int) or isinstance(qubits, bool):
        raise TypeError("qubits must be strict int")
    if not (1 <= qubits <= 3):
        raise ValueError("qubits must be 1..3")
    if not isinstance(readout, list) or len(readout) == 0:
        raise ValueError("readout must be non-empty list")
    for q in readout:
        if not isinstance(q, int) or isinstance(q, bool):
            raise TypeError("readout elements must be strict int")
        if not (0 <= q < qubits):
            raise ValueError(f"readout element {q} out of range")
    if len(readout) != len(set(readout)):
        raise ValueError("readout has repeated elements")
    n = 2 ** qubits
    expected_keys = {str(i) for i in range(n)}
    if set(histogram.keys()) != expected_keys:
        raise ValueError("histogram keys must be all decimal indices 0..2**qubits-1")
    for k, v in histogram.items():
        if isinstance(v, bool):
            raise TypeError(f"histogram value for key {k} must not be bool")
        if not isinstance(v, (int, float)):
            raise TypeError(f"histogram value for key {k} must be numeric")
        if not math.isfinite(v):
            raise ValueError(f"histogram value for key {k} must be finite")
        if v < -1e-12 or v > 1 + 1e-12:
            raise ValueError(f"histogram value for key {k} out of [0,1]")
    total = sum(histogram.values())
    if abs(total - 1.0) > 1e-12:
        raise ValueError(f"histogram does not sum to 1, got {total}")
    width = len(readout)
    result: dict = {}
    for i in range(2 ** width):
        result[format(i, f'0{width}b')] = 0.0
    for j in range(n):
        prob = histogram[str(j)]
        label_int = sum(((j >> q) & 1) << i for i, q in enumerate(readout))
        label = format(label_int, f'0{width}b')
        result[label] += prob
    return result

def audit(doc: dict) -> dict:
    cases_in = doc.get("cases")
    if not isinstance(cases_in, list) or len(cases_in) == 0:
        raise ValueError("doc.cases must be non-empty list")
    seen_names: set = set()
    cases_out = []
    all_states: set = set()
    global_max = 0.0
    for case in cases_in:
        name = case["name"]
        if name in seen_names:
            raise ValueError(f"Duplicate case name: {name}")
        seen_names.add(name)
        req = case["request"]
        qubits = req["qubits"]
        readout = req["readout"]
        histogram = case["histogram"]
        reference = case["reference"]
        probabilities = case["probabilities"]
        projected = project(histogram, qubits, readout)
        for state, prob in projected.items():
            ref_val = reference.get(state)
            if ref_val is None:
                raise ValueError(f"reference missing state {state} in case {name}")
            if abs(prob - ref_val) > 1e-12:
                raise ValueError(f"projection != reference for state {state} in case {name}")
            sdk_val = probabilities.get(state)
            if sdk_val is None:
                raise ValueError(f"probabilities missing state {state} in case {name}")
            if abs(prob - sdk_val) > 1e-12:
                raise ValueError(f"projection != SDK probabilities for state {state} in case {name}")
        case_max = max(abs(projected[s] - reference[s]) for s in projected)
        all_states.update(projected.keys())
        global_max = max(global_max, case_max)
        cases_out.append({
            "name": name,
            "probabilities": projected,
            "states": sorted(projected.keys()),
            "max_abs_error": case_max,
        })
    return {
        "cases": cases_out,
        "states": sorted(all_states),
        "max_abs_error": global_max,
    }

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python audit_readout.py native.json")
    with open(sys.argv[1]) as f:
        doc = json.load(f)
    print(json.dumps(audit(doc), indent=2))
