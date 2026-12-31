"""Direct Qiskit Gym replay and an exhaustive Boolean reference on three wires."""

import argparse
from collections import deque
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import perf_counter_ns


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("Network access is disabled")


if __name__ == "__main__":  # solo como programa; al importar no se contamina el proceso (pytest)
    sys.addaudithook(offline)
from qiskit import QuantumCircuit, transpile
from qiskit.quantum_info import Operator
from qiskit.transpiler import CouplingMap
from qiskit_gym.envs import LinearFunctionGym


LINE = [(0, 1), (1, 0), (1, 2), (2, 1)]
FIXTURES = dict(bridge=[(0, 2)], chain=[(0, 1), (1, 2)], reverse=[(2, 0)],
                swap=[(0, 2), (2, 0), (0, 2)])
VERSIONS = {k: version(k) for k in ("qiskit", "qiskit-gym", "gymnasium")}


def require(ok):
    if not ok:
        raise RuntimeError("Direct synthesis reference failed")


def transition(values, pair):
    c, t = pair
    return tuple(x ^ (((x >> c) & 1) << t) for x in values)


def full_reference():
    root = tuple(range(8))
    queue, paths = deque([root]), {root: []}
    while queue:
        state = queue.popleft()
        for action, pair in enumerate(LINE):
            child = transition(state, pair)
            if child not in paths:
                paths[child] = paths[state] + [action]
                queue.append(child)
    require(len(paths) == 168)
    return paths


def case(name, target, paths):
    start = perf_counter_ns()
    cm = CouplingMap.from_line(3)
    gym = LinearFunctionGym.from_coupling_map(cm, basis_gates=("CX",), add_inverts=False, add_perms=False)
    goal = QuantumCircuit(3)
    truth = tuple(range(8))
    for pair in target:
        goal.cx(*pair)
        truth = transition(truth, pair)
    gym.set_state(gym.get_state(goal))
    circuit = QuantumCircuit(3)
    path = paths[truth]
    tracking = []
    for index, action in enumerate(path):
        gate, edge = gym.config["gateset"][action]
        require(gate == "CX" and tuple(edge) == LINE[action])
        circuit.cx(*edge)
        obs, reward, done, cut, _ = gym.step(action)
        tracking.append(dict(state=obs.flatten().tolist(), reward=reward, done=done))
        require(not cut and done == (index + 1 == len(path)))
    require(gym.is_final() and Operator(goal).equiv(Operator(circuit)))
    routed = transpile(goal, basis_gates=["cx"], coupling_map=cm, initial_layout=[0, 1, 2],
                       routing_method="basic", optimization_level=1, seed_transpiler=34)
    require(Operator.from_circuit(routed).equiv(Operator(goal)))
    layout = routed.layout.final_index_layout()
    order = [layout.index(i) for i in range(3)]
    baseline = QuantumCircuit(3)
    for inst in routed.data:
        require(inst.operation.name == "cx")
        baseline.cx(*(routed.find_bit(q).index for q in inst.qubits))
    routed_count = len(baseline.data)
    for logical in range(3):
        at = order.index(logical)
        while at > logical:
            baseline.cx(at-1, at)
            baseline.cx(at, at-1)
            baseline.cx(at-1, at)
            order[at-1], order[at] = order[at], order[at-1]
            at -= 1
    require(order == [0, 1, 2] and Operator(baseline).equiv(Operator(goal)))

    def describe(c):
        gates = [tuple(c.find_bit(q).index for q in op.qubits) for op in c.data]
        require(all(g in LINE for g in gates))
        return dict(gates=gates, cx_count=c.size(), depth=c.depth())

    return dict(request=dict(schema_version=1, fixture=name), versions=VERSIONS,
                target=target, truth_table=truth, actions=path, trace=tracking,
                gym=describe(circuit), baseline=dict(**describe(baseline), routed_cx=routed_count,
                    restore_cx=baseline.size()-routed_count), final_layout=layout,
                wall_ns=perf_counter_ns()-start)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    paths = full_reference()
    cases = [case(name, gates, paths) for name, gates in FIXTURES.items()]
    data = dict(versions=VERSIONS, execution="direct-local", physical_device=False, sampling=False,
                provider_execution=False, policy_trained=False, line=LINE, reachable=len(paths), cases=cases)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
    print([(r["request"]["fixture"], r["actions"], r["baseline"]) for r in cases])
