"""Fixed-order, CX-only benchmarks for the local Qiskit Gym environment."""

from importlib.metadata import PackageNotFoundError, version
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest

SDK = {"qiskit": "2.6.2", "qiskit-gym": "0.4.2", "gymnasium": "1.4.0"}
EDGES = ((0, 1), (1, 0), (1, 2), (2, 1))
TARGETS = {"bridge": ((0, 2),), "chain": ((0, 1), (1, 2)),
           "reverse": ((2, 0),), "swap": ((0, 2), (2, 0), (0, 2))}
# Pinned counts after exact Boolean enumeration and direct Qiskit compilation.
COSTS = {"bridge": (4, 4, 3), "chain": (2, 2, 0), "reverse": (4, 4, 3), "swap": (8, 6, 3)}


def _installed():
    out = {}
    for key in SDK:
        try:
            out[key] = version(key)
        except PackageNotFoundError:
            out[key] = None
    return out


def gym_capabilities() -> dict[str, Any]:
    """Report local CX synthesis cases, connectivity and scope."""
    installed = _installed()
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                operations=["gym_capabilities", "gym_example", "gym_synthesize", "gym_verify"],
                execution="local-only", physical_device=False, sampling=False, policy_trained=False,
                required_sdk=dict(SDK), installed_sdk=installed, sdk_ready=installed == SDK,
                fixtures=list(TARGETS), edges=[list(e) for e in EDGES], basis=["CX"],
                limits=dict(qubits=3, states=168, worker_seconds=runtime.WORKER_SECONDS,
                            concurrent_workers=runtime.MAX_WORKERS))


def gym_example() -> dict[str, Any]:
    """Return a CX between the two ends of the line."""
    return {"schema_version": 1, "fixture": "bridge"}


def prepare(request):
    if (type(request) is not dict or request.keys() != gym_example().keys()
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["fixture"]) is not str or request["fixture"] not in TARGETS):
        raise ValueError("Expected version 1 and a known three-wire fixture")
    if _installed() != SDK:
        raise RuntimeError("Install the pinned gym-local extra")
    return {"request": request.copy(), "input_sha256": digest(request)}


def truth(gates):
    values = list(range(8))
    for control, target in gates:
        values = [v ^ (((v >> control) & 1) << target) for v in values]
    return values


def check_result(meta, result):
    name = meta["request"]["fixture"]
    goal = [list(edge) for edge in TARGETS[name]]
    table = truth(goal)
    fixed = {**meta, "target": goal, "truth_table": table, "versions": dict(SDK),
             "execution_kind": "local-gym-synthesis", "physical_device": False, "sampling": False,
             "policy_trained": False, "method": "breadth-first", "routing": "basic",
             "optimization_level": 1, "seed_transpiler": 34, "bit_order": "q2q1q0",
             "edges": [list(e) for e in EDGES], "equivalent": True}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"actions", "gym", "baseline", "trace", "final_layout"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Inconsistent synthesis target, reference or execution scope")
    best, routed, restore = COSTS[name]
    for label in ("gym", "baseline"):
        record = result[label]
        gates = record.get("gates") if type(record) is dict else None
        if (type(gates) is not list or not 1 <= len(gates) <= 9
                or any(type(e) is not list or len(e) != 2 or any(type(q) is not int for q in e)
                       or tuple(e) not in EDGES for e in gates)
                or truth(gates) != table):
            raise RuntimeError("Circuit fails connectivity or fixed-order equivalence")
        # Every legal operation touches the middle wire, so depth equals CX count.
        expected = dict(gates=gates, cx_count=len(gates), depth=len(gates))
        if label == "baseline":
            expected.update(routed_cx=routed, restore_cx=restore)
        if len(gates) != (best if label == "gym" else routed + restore) or digest(record) != digest(expected):
            raise RuntimeError("Inconsistent CX counts or depth")
    actions = [EDGES.index(tuple(e)) for e in result["gym"]["gates"]]
    if digest(result["actions"]) != digest(actions):
        raise RuntimeError("Gym actions disagree with the circuit")
    images = [table.index(1 << bit) for bit in range(3)]
    trace = []
    for c, t in result["gym"]["gates"]:
        images = [v ^ (((v >> c) & 1) << t) for v in images]
        done = images == [1, 2, 4]
        trace.append(dict(state=[(v >> q) & 1 for q in range(3) for v in images],
                          done=done, reward=0.9898999929428101 if done else -0.010099999606609344))
    if digest(result["trace"]) != digest(trace):
        raise RuntimeError("Unexpected Gym trajectory or reward")
    layout = result["final_layout"]
    if (type(layout) is not list or any(type(i) is not int for i in layout)
            or sorted(layout) != [0, 1, 2]):
        raise RuntimeError("Invalid output mapping")
    outputs = truth(result["baseline"]["gates"][:routed])
    if [sum(((v >> q) & 1) << i for i, q in enumerate(layout)) for v in outputs] != table:
        raise RuntimeError("Invalid routed circuit before restoration")
    return result


def _receipt(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected version 1 and a complete synthesis receipt")
    record = request["receipt"]
    if type(record) is not dict or type(record.get("wall_ns")) is not int or record["wall_ns"] <= 0:
        raise ValueError("Expected a synthesis receipt with positive elapsed time")
    meta = prepare(record.get("request"))
    try:
        return check_result(meta, {k: v for k, v in record.items() if k != "wall_ns"})
    except RuntimeError as exc:
        raise ValueError("Invalid synthesis receipt") from exc


def _verified(expected, fresh):
    if digest(expected) != digest({k: v for k, v in fresh.items() if k != "wall_ns"}):
        raise ValueError("Receipt differs from fresh local synthesis")
    return {**fresh, "verified": True}


def gym_synthesize(request: dict[str, Any]) -> dict[str, Any]:
    """Solve a three-wire linear synthesis task and compare against basic routing."""
    return runtime.execute_sync("gym_synthesize", request)


def gym_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Recompute the circuits and compare every field except local elapsed time."""
    expected = _receipt(request)
    return _verified(expected, gym_synthesize(expected["request"]))


def serve():
    """Expose the synthesis benchmark over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Gym synthesis",
                     instructions="Compare CX circuits on a fixed three-wire line.",
                     log_level="WARNING")

    async def gym_synthesize(request: dict[str, Any]) -> dict[str, Any]:
        """Synthesize with exact search in Qiskit Gym and compare against basic routing."""
        return await runtime.execute("gym_synthesize", request)

    async def gym_verify(request: dict[str, Any]) -> dict[str, Any]:
        """Check the receipt against a fresh synthesis run."""
        expected = _receipt(request)
        return _verified(expected, await gym_synthesize(expected["request"]))

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (gym_capabilities, gym_example, gym_synthesize, gym_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
