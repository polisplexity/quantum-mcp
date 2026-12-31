"""Exact search through LinearFunctionGym and a fixed-layout Qiskit comparator."""

from collections import deque
from importlib.metadata import version

from .gym_api import EDGES, SDK, TARGETS, truth


def search(env, start):
    """Explore the actual Gym transitions in stable action order."""
    queue = deque([(tuple(start), [])])
    seen = {tuple(start)}
    while queue:
        state, prefix = queue.popleft()
        for action in range(4):
            env.set_state(list(state))
            obs, _, done, cut, _ = env.step(action)
            child = tuple(obs.flatten().tolist())
            if cut:
                raise RuntimeError("Unexpected truncation")
            if done:
                return prefix + [action]
            if child not in seen:
                seen.add(child)
                if len(seen) > 168:
                    raise RuntimeError("Unexpected linear state space")
                queue.append((child, prefix + [action]))
    raise RuntimeError("No linear synthesis solution")


def compute(request):
    from qiskit import QuantumCircuit, transpile
    from qiskit.quantum_info import Operator
    from qiskit.transpiler import CouplingMap
    from qiskit_gym.envs import LinearFunctionGym

    target = TARGETS[request["fixture"]]
    goal = QuantumCircuit(3)
    for edge in target:
        goal.cx(*edge)
    line = CouplingMap.from_line(3)
    env = LinearFunctionGym.from_coupling_map(line, basis_gates=("CX",),
                                               add_inverts=False, add_perms=False)
    if env.config["gateset"] != [("CX", pair) for pair in EDGES]:
        raise RuntimeError("Unexpected Gym actions")
    start = env.get_state(goal)
    actions = search(env, start)
    candidate = QuantumCircuit(3)
    trace = []
    env.set_state(start)
    for index, action in enumerate(actions):
        obs, reward, done, cut, _ = env.step(action)
        trace.append(dict(state=obs.flatten().tolist(), reward=reward, done=done))
        if cut or done != (index + 1 == len(actions)):
            raise RuntimeError("Gym did not reproduce the shortest path")
        candidate.cx(*EDGES[action])
    env.close()

    routed = transpile(goal, coupling_map=line, basis_gates=["cx"], routing_method="basic",
                       initial_layout=[0, 1, 2], optimization_level=1, seed_transpiler=34)
    if not Operator.from_circuit(routed).equiv(Operator(goal)):
        raise RuntimeError("Routing changed the logical operator")
    baseline = QuantumCircuit(3)
    for inst in routed.data:
        if inst.operation.name != "cx":
            raise RuntimeError("Unexpected compiled operation")
        baseline.cx(*(routed.find_bit(bit).index for bit in inst.qubits))
    # Physical output positions must agree. Count the extra CXs separately.
    layout = routed.layout.final_index_layout()
    positions = layout.copy()
    for i in range(3):
        while positions[i] != i:
            right = positions[i]
            other = positions.index(right - 1)
            baseline.cx(right - 1, right)
            baseline.cx(right, right - 1)
            baseline.cx(right - 1, right)
            positions[i], positions[other] = right - 1, right
    if not all(Operator(circuit).equiv(Operator(goal)) for circuit in (candidate, baseline)):
        raise RuntimeError("Fixed-wire operators differ")

    def describe(circuit):
        gates = [[circuit.find_bit(q).index for q in item.qubits] for item in circuit.data]
        return dict(gates=gates, depth=circuit.depth(), cx_count=circuit.size())

    return dict(versions={k: version(k) for k in SDK}, edges=EDGES, target=target,
                trace=trace, final_layout=layout,
                truth_table=truth(target), bit_order="q2q1q0", equivalent=True,
                method="breadth-first", policy_trained=False, actions=actions, gym=describe(candidate),
                routing="basic", optimization_level=1, seed_transpiler=34,
                baseline=dict(**describe(baseline), routed_cx=routed.size(),
                              restore_cx=baseline.size() - routed.size()))
