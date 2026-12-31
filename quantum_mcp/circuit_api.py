"""Bounded circuit experiment operations for Python, CLI and MCP clients."""

from copy import deepcopy
from hashlib import sha256
import cmath
import math
import itertools
import json
import re
from fractions import Fraction
from math import floor, fsum, isclose, log, log2, sqrt
from typing import Any

try:  # strict at the MCP boundary: no "3", 1.0 or true as counts
    from pydantic import StrictBool, StrictFloat, StrictInt
except ImportError:  # CLI/Python use without the mcp extra; _histogram stays strict anyway
    StrictBool = bool
    StrictInt = int
    StrictFloat = float

from . import __version__, circuits, runtime


def circuit_capabilities() -> dict[str, Any]:
    """Describe available gates, execution limits and measurement conventions."""
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only", "device": "CPU",
        "operations": ["circuit_capabilities", "circuit_example", "circuit_validate",
                       "circuit_simulate", "circuit_compare_histograms",
                       "circuit_fidelity", "circuit_compare_noise", "circuit_marginal",
                       "circuit_conditional", "circuit_compare_marginal",
                       "circuit_correlation", "circuit_qubit_summary",
                       "circuit_compare_qubit_summary", "circuit_compare_correlation",
                       "circuit_compare_mutual_information", "circuit_compare_parity",
                       "circuit_compare_entropy", "circuit_compare_ising_energy",
                       "circuit_compare_conditional", "circuit_confidence", "circuit_significance",
                       "circuit_entropy", "circuit_mutual_information",
                       "circuit_parity", "circuit_ising_energy", "circuit_hamming_weight",
                       "circuit_compare_hamming_weight",
                       "circuit_readout_correct", "circuit_top_states",
                       "circuit_shots_needed", "circuit_merge_counts",
                       "circuit_homogeneity", "circuit_independence",
                       "circuit_compare_independence", "circuit_compare_top_states",
                       "circuit_compare_chsh", "circuit_chsh","circuit_chsh_circuits", "circuit_chsh_noise",
                       "circuit_readout_estimate", "circuit_readout_estimate_mixed",
                       "circuit_readout_calibrate_correct",
                       "circuit_compare_noise_calibrated", "circuit_rank_histograms",
                       "circuit_success_rate", "circuit_compare_success_rate",
                       "circuit_coupling_check",
                       "circuit_heavy_output", "circuit_linear_xeb", "circuit_noise_sweep",
                       "circuit_divergence", "circuit_simplify",
                       "circuit_equivalent", "circuit_decompose", "circuit_rebase_cz",
                       "circuit_route", "circuit_inverse", "circuit_layers",
                       "circuit_light_cone", "circuit_compact", "circuit_expand_counts",
                       "circuit_canonical",
                       "circuit_resources", "circuit_diff", "circuit_commute", "circuit_move_gate",
                       "circuit_relabel", "circuit_concat", "circuit_repeat",
                       "circuit_slice", "circuit_insert", "circuit_remove_gate",
                       "circuit_replace_gate", "circuit_find_gates",
                       "circuit_swap_gates", "circuit_reverse_gates",
                       "circuit_exact_probabilities", "circuit_pauli_expectation",
                       "circuit_pauli_measurement", "circuit_measurement_plan",
                       "circuit_state_overlap", "circuit_entanglement_entropy",
                       "circuit_hamiltonian_expectation", "circuit_components",
                       "circuit_split", "circuit_split_verify", "circuit_clifford_check",
                       "circuit_basis_check", "circuit_rebase",
                       "circuit_orient_cx", "circuit_directed_check",
                       "circuit_compile_for_device", "circuit_qubit_usage",
                       "circuit_lint", "circuit_to_qasm", "circuit_from_qasm",
                       "circuit_draw", "circuit_idle_windows", "circuit_critical_path",
                       "circuit_gate_slack", "circuit_error_budget",
                       "circuit_route_cost", "circuit_max_repeats",
                       "circuit_max_two_qubit_error", "circuit_check_limits",
                       "circuit_max_prefix", "circuit_mirror", "circuit_conjugate",
                       "circuit_tensor", "circuit_basis_state", "circuit_ghz",
                       "circuit_is_identity", "circuit_unitary", "circuit_permutation",
                       "circuit_diagonal", "circuit_order", "circuit_statevector",
                       "circuit_gate_effect", "circuit_gate_ranking",
                       "circuit_prune", "circuit_remove_gates",
                       "circuit_replace_gates", "circuit_is_inverse",
                       "circuit_blocks_commute", "circuit_swap_blocks",
                       "circuit_replace_block", "circuit_find_identity_blocks",
                       "circuit_is_involution", "circuit_is_symmetric", "circuit_symmetric_pairs",
                       "circuit_commutes_with_pauli", "circuit_pauli_propagate",
                       "circuit_clifford_tableau", "circuit_stabilizers",
                       "circuit_stabilizer_group", "circuit_t_depth",
                       "circuit_entangling_layers", "circuit_ancilla_check",
                       "circuit_uncompute", "circuit_find_ancillas",
                       "circuit_equivalent_with_ancillas", "circuit_suggest_uncompute",
                       "circuit_check_permutation", "circuit_fixed_states",
                       "circuit_control_check", "circuit_is_controlled_version",
                       "circuit_is_power_of", "circuit_is_real", "circuit_is_hermitian",
                       "circuit_is_transpose_symmetric", "circuit_process_fidelity", "circuit_operator_schmidt_rank",
                       "circuit_unitary_factors",
                       "circuit_as_pauli", "circuit_transition_amplitude", "circuit_pauli_spectrum", "circuit_stabilizer_renyi",
                       "circuit_device_preflight", "circuit_bloch_vector",
                       "circuit_quantum_mutual_information", "circuit_correlation_groups",
                       "circuit_concurrence", "circuit_shots_to_see_all",
                       "circuit_deterministic_qubits", "circuit_check_counts",
                       "circuit_check_unitary", "circuit_check_state", "circuit_postselect",
                       "circuit_exact_marginal", "circuit_validate_batch", "circuit_compile_batch", "circuit_compare_devices", "circuit_compare_resources", "circuit_resource_diff", "circuit_depth_blame", "circuit_interaction_graph", "circuit_utilization", "circuit_cut_gates", "circuit_best_cut", "circuit_line_layout", "circuit_wire_reuse", "circuit_entangling_power", "circuit_trace", "circuit_eigenphases",
                       "circuit_equivalent_up_to_wires", "circuit_restore_layout",
                       "circuit_measurement_dead_gates", "circuit_inert_controls",
                       "circuit_fold_known_controls", "circuit_elide_swaps", "circuit_defer_flips",
                       "circuit_fault_reach", "circuit_controlled", "circuit_product_blocks",
                       "circuit_schmidt_spectrum", "circuit_commutator_norm",
                       "circuit_trotter_bound", "circuit_pauli_rotation",
                       "circuit_trotter_synthesis", "circuit_trotter_plan",
                       "circuit_trotter_error", "circuit_strang_synthesis",
                       "circuit_strang_plan", "circuit_observable_bias",
                       "circuit_determinant", "circuit_sparsity", "circuit_flatness", "circuit_input_collisions", "circuit_worst_case_distance",
                       "circuit_check_rewrite", "circuit_shrink",
                       "circuit_fuse_single_qubit", "circuit_duration",
                       "circuit_dependencies", "circuit_soft_dependencies",
                       "circuit_reorder", "circuit_reorder_duration",
                       "circuit_shorten_order", "circuit_best_layout",
                       "circuit_choose_basis", "circuit_choose_target",
                       "circuit_adapt_target"],
        "gate_arity": dict(circuits.GATE_ARITY),
        "limits": {"qubits": [1, 8], "gates": [0, 128], "shots": [1, 4096],
                   "seed": [0, 2**32 - 1], "readout_error": [0.0, 0.5],
                   "readout_error_one": [0.0, 0.5],
                   "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
        "initial_state": "All zero",
        "measurement": "All qubits at the end, qubit zero on the right",
        "noise": "Independent bit flips at readout: readout_error is P(read 1 | true 0) "
                 "and, when readout_error_one is given, that is P(read 0 | true 1) "
                 "(asymmetric); omitted, both are readout_error (symmetric). Optional "
                 "readout_error_by_qubit maps a qubit index (string key) to a symmetric flip "
                 "probability that replaces readout_error for that qubit; not combinable "
                 "with readout_error_one",
    }


def circuit_example() -> dict[str, Any]:
    """Return a complete two-qubit Bell request for validation or sampling."""
    return {"schema_version": 1, "qubits": 2, "shots": 1024, "seed": 8142,
            "readout_error": 0.0, "gates": [{"gate": "h", "qubits": [0]},
                                            {"gate": "cx", "qubits": [0, 1]}]}


def circuit_validate(request: dict[str, Any]) -> dict[str, Any]:
    """Check the circuit and return its input digest without starting the simulator.

    Also returns ``resources``: the statevector memory the CPU run would need (16 bytes per
    amplitude, complex128), the count of each gate and the circuit depth (gates on disjoint
    qubits share a layer), so a caller can size a request before simulating. An estimate,
    not a measurement; nothing is run."""
    metadata, instructions = circuits._plan(request)
    gate_counts: dict[str, int] = {}
    ready = [0] * metadata["qubits"]
    touched: set[int] = set()
    multi = 0
    ent_ready = [0] * metadata["qubits"]
    pairs: set[tuple[int, int]] = set()
    for gate, wires in instructions:
        gate_counts[gate] = gate_counts.get(gate, 0) + 1
        multi += len(wires) > 1
        pairs.update((min(a, b), max(a, b))
                     for i, a in enumerate(wires) for b in wires[i + 1:])
        touched.update(wires)
        layer = max(ready[w] for w in wires) + 1
        for w in wires:
            ready[w] = layer
        if len(wires) > 1:
            # entangling depth: only multi-qubit gates open a new layer
            ent_layer = max(ent_ready[w] for w in wires) + 1
            for w in wires:
                ent_ready[w] = ent_layer
    return {**metadata, "valid": True,
            "resources": {"statevector_bytes": 16 * 2 ** metadata["qubits"],
                          "gate_counts": dict(sorted(gate_counts.items())),
                          "depth": max(ready, default=0),
                          "multi_qubit_gates": multi,
                          "t_count": gate_counts.get("t", 0) + gate_counts.get("tdg", 0),
                          "entangling_depth": max(ent_ready, default=0),
                          "interaction_pairs": [list(p) for p in sorted(pairs)],
                          "idle_qubits": [q for q in range(metadata["qubits"])
                                          if q not in touched]}}


MAX_VALIDATE_BATCH = 20


def circuit_validate_batch(requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate up to 20 circuit requests in one call, without starting the simulator.

    Returns ``results`` in input order: each has ``index`` and ``valid``; a valid one adds
    ``qubits``, ``gates`` and ``depth``, an invalid one adds the validation ``error`` text,
    so one bad candidate does not hide the others. ``valid_count``, ``invalid_count`` and
    ``first_invalid`` (null when all pass) summarise the batch. A list that is empty, longer
    than 20 or not a list is rejected as a whole. Static check, no hardware."""
    if (not isinstance(requests, list) or not 1 <= len(requests) <= MAX_VALIDATE_BATCH):
        raise ValueError(f"requests must be a list of 1 to {MAX_VALIDATE_BATCH} circuits")
    results: list[dict[str, Any]] = []
    for index, item in enumerate(requests):
        try:
            if not isinstance(item, dict):
                raise ValueError("each circuit must be an object")
            checked = circuit_validate(item)
            results.append({"index": index, "valid": True, "qubits": checked["qubits"],
                            "gates": sum(checked["resources"]["gate_counts"].values()),
                            "depth": checked["resources"]["depth"]})
        except (ValueError, TypeError, KeyError) as error:
            results.append({"index": index, "valid": False, "error": str(error)[:300]})
    bad = [r["index"] for r in results if not r["valid"]]
    return {"results": results, "valid_count": len(results) - len(bad),
            "invalid_count": len(bad), "first_invalid": bad[0] if bad else None,
            "note": "Static validation only; nothing is simulated. No hardware."}


MAX_COUPLING_EDGES = 28


COUPLING_TOPOLOGIES = ("line", "ring", "star", "full")


def _topology_edges(kind: str, qubits: int) -> list[list[int]]:
    """Undirected edges of a named topology over qubits 0..qubits-1 (star centre is 0)."""
    if kind == "line":
        return [[i, i + 1] for i in range(qubits - 1)]
    if kind == "ring":
        edges = [[i, i + 1] for i in range(qubits - 1)]
        return edges + ([[0, qubits - 1]] if qubits > 2 else [])
    if kind == "star":
        return [[0, i] for i in range(1, qubits)]
    return [[i, j] for i in range(qubits) for j in range(i + 1, qubits)]


def circuit_coupling_check(request: dict[str, Any],
                           coupling_map: list[list[StrictInt]] | None = None,
                           topology: str | None = None) -> dict[str, Any]:
    """Check which qubit pairs of a circuit are not directly connected in a coupling map.

    Give exactly one of ``coupling_map`` or ``topology`` ("line", "ring", "star" with qubit 0
    at the centre, or "full"; generated over the circuit's qubits, so no edges to type).

    ``coupling_map`` is a list of undirected [a, b] qubit pairs (order ignored). Returns the
    circuit's ``interaction_pairs``, the ``unsupported_pairs`` absent from the map and
    ``compatible`` (true when none). Nothing is run and no routing or SWAP insertion is done;
    it is a static check, not a hardware transpilation."""
    resources = circuit_validate(request)["resources"]
    qubits = request["qubits"]
    if (coupling_map is None) == (topology is None):
        raise ValueError("give exactly one of coupling_map or topology")
    if topology is not None:
        if topology not in COUPLING_TOPOLOGIES:
            raise ValueError(f"topology must be one of {', '.join(COUPLING_TOPOLOGIES)}")
        coupling_map = _topology_edges(topology, qubits)
    elif (not isinstance(coupling_map, list) or len(coupling_map) > MAX_COUPLING_EDGES
            or not all(isinstance(e, list) and len(e) == 2 and
                       all(type(q) is int and 0 <= q < qubits for q in e) and e[0] != e[1]
                       for e in coupling_map)):
        raise ValueError(f"coupling_map must be at most {MAX_COUPLING_EDGES} pairs of "
                         f"distinct integer qubits in 0..{qubits - 1}")
    allowed = {(min(e), max(e)) for e in coupling_map}
    pairs = [tuple(p) for p in resources["interaction_pairs"]]
    missing = [list(p) for p in pairs if p not in allowed]
    # gate-level view: which gates (0-based position in the request) must be rewritten
    _, instructions = circuits._plan(request)
    bad_gates = []
    for index, (gate, wires) in enumerate(instructions):
        if any((min(a, b), max(a, b)) not in allowed
               for i, a in enumerate(wires) for b in wires[i + 1:]):
            bad_gates.append({"index": index, "gate": gate, "qubits": list(wires)})
    # how far apart each missing pair is in the map (shortest path, edges); None = unreachable
    neighbours: dict[int, list[int]] = {}
    for a, b in sorted(allowed):
        neighbours.setdefault(a, []).append(b)
        neighbours.setdefault(b, []).append(a)

    def _path(start, goal):
        previous, queue = {start: None}, [start]
        for node in queue:
            if node == goal:
                break
            for nxt in neighbours.get(node, []):
                if nxt not in previous:
                    previous[nxt] = node
                    queue.append(nxt)
        if goal not in previous:
            return None
        path, node = [], goal
        while node is not None:
            path.append(node)
            node = previous[node]
        return path[::-1]

    distances = []
    for a, b in missing:
        path = _path(a, b)
        distances.append({"pair": [a, b], "distance": None if path is None else len(path) - 1,
                          "path": path})
    reachable = [d["distance"] for d in distances if d["distance"] is not None]
    return {"qubits": qubits, "interaction_pairs": resources["interaction_pairs"],
            "coupling_pairs": [list(p) for p in sorted(allowed)],
            "unsupported_pairs": missing, "unsupported_gates": bad_gates,
            "unsupported_distances": distances,
            # summary: farthest reachable missing pair (0 if none) and pairs no path can join
            "worst_distance": max(reachable, default=0),
            # SWAPs to bring each reachable missing pair adjacent, counted pair by pair alone
            # (shared SWAPs and qubit movement between gates are NOT modelled: not a routing cost)
            "isolated_swaps_total": sum(d - 1 for d in reachable),
            "unreachable_pairs": [d["pair"] for d in distances if d["distance"] is None],
            "compatible": not missing,
            "note": "Static check against the given map; no routing, no hardware."}


_SELF_INVERSE = {"x", "y", "z", "h", "cx", "cz", "swap", "ccx"}
_INVERSE_PAIRS = {("s", "sdg"), ("sdg", "s"), ("t", "tdg"), ("tdg", "t")}
_SYMMETRIC = {"cz", "swap"}


def _cancels(first, second) -> bool:
    (g1, w1), (g2, w2) = first, second
    same = (w1 == w2 or (g1 == g2 and g1 in _SYMMETRIC and set(w1) == set(w2))
            # ccx is symmetric in its two controls: ccx(0,1,2) and ccx(1,0,2) are the same gate
            or (g1 == g2 == "ccx" and set(w1[:2]) == set(w2[:2]) and w1[2] == w2[2]))
    if not same:
        return False
    return (g1 == g2 and g1 in _SELF_INVERSE) or (g1, g2) in _INVERSE_PAIRS


_Z_TYPE = {"z", "s", "sdg", "t", "tdg"}


def _wire_kinds(gate, wires) -> dict[int, str]:
    """Operator family each gate applies on each qubit: 'z' (diagonal, incl. controls),
    'x' (x, cx/ccx targets) or 'o' (anything else: h, y, swap)."""
    if gate in _Z_TYPE:
        return {wires[0]: "z"}
    if gate == "x":
        return {wires[0]: "x"}
    if gate == "cz":
        return {w: "z" for w in wires}
    if gate in ("cx", "ccx"):
        return {**{w: "z" for w in wires[:-1]}, wires[-1]: "x"}
    return {w: "o" for w in wires}


def _commute(first, second) -> bool:
    """Sufficient test: on every shared qubit both gates act in the same z or x family."""
    if {first[0], second[0]} == {"swap", "cz"} and set(first[1]) == set(second[1]):
        return True  # cz is symmetric in its two qubits, so it commutes with the swap of that pair
    a, b = _wire_kinds(*first), _wire_kinds(*second)
    return all(a[w] == b[w] != "o" for w in set(a) & set(b))


# Phase gates as multiples of pi/4 on |1>: t=1, s=2, z=4, sdg=6, tdg=7 (mod 8).
_PHASE_EIGHTHS = {"t": 1, "s": 2, "z": 4, "sdg": 6, "tdg": 7}
_EIGHTHS_GATE = {1: "t", 2: "s", 4: "z", 6: "sdg", 7: "tdg"}


def circuit_simplify(request: dict[str, Any], verify: StrictBool = False,
                     merge_phases: StrictBool = False,
                     fold_hadamards: StrictBool = False,
                     fuse_swaps: StrictBool = False,
                     flip_cx: StrictBool = False,
                     through_swaps: StrictBool = False,
                     all_rules: StrictBool = False,
                     x_control: StrictBool = False,
                     resources: StrictBool = False,
                     z_target: StrictBool = False,
                     x_cz: StrictBool = False,
                     y_control: StrictBool = False,
                     y_target: StrictBool = False) -> dict[str, Any]:
    """Remove pairs of gates that cancel exactly, without simulating anything.

    With ``resources`` true the result also carries ``resources``: ``before``, ``after`` and
    ``saved`` for gates, two_qubit, t_count and depth (static counts, as circuit_resources).

    A gate cancels with the closest earlier gate touching any of its qubits when both act on
    the same qubits and are inverse of each other: x, y, z, h, cx, cz, swap or ccx twice, or
    s with sdg and t with tdg (either order). Cascades are found (h x x h empties). Returns the
    simplified ``request`` (same shots, seed and noise, so it can be simulated directly), the
    ``removed`` pairs as 0-based positions in the original gate list and both gate counts.
    A pair may also cancel across gates that commute with the later one on every shared
    qubit (both diagonal: z, s, t, cz, cx/ccx controls; or both x-type: x, cx/ccx targets).
    Static unitary identities only: no rotation merging, no transpilation.
    With ``fold_hadamards`` true, h y h becomes y (equal up to a global phase of pi, which no
    measurement sees), h x h becomes z and h z h becomes x when the three gates are
    consecutive on that qubit, and h cz h becomes cx (h cx h on the target becomes cz)
    (adds ``folded`` and ``folded_gates``).
    With ``fuse_swaps`` true, three alternating cx on the same pair of qubits with nothing
    else on them in between (cx a b, cx b a, cx a b) become one swap (adds ``fused`` and
    ``fused_gates``).
    With ``flip_cx`` true, a cx wrapped by h on both of its qubits (h a, h b, cx a b, h a,
    h b) becomes the reversed cx b a (adds ``flipped`` and ``flipped_gates``).
    With ``verify`` true (at most 6 qubits touched by the gates; idle ones do not count) the
    result also carries ``verified``: the exact circuit_equivalent comparison of the original
    and the simplified circuit.
    With ``through_swaps`` true, a one-qubit gate on one wire of a swap and its inverse on the
    other wire right after it (z(0) swap(0,1) z(1)) cancel and leave the swap, because the swap
    carries the gate across (adds ``swapped`` and ``swapped_gates``).
    With ``x_control`` true, x(c) cx(c,t) x(c), with both x the neighbours of the cx on its
    control wire, becomes cx(c,t) x(t): one gate less, same unitary (adds ``moved`` and
    ``moved_gates``; also switched on by ``all_rules``).
    With ``z_target`` true, z(t) cx(c,t) z(t), with both z the neighbours of the cx on its
    target wire, becomes cx(c,t) z(c): one gate less, same unitary (adds ``shifted`` and
    ``shifted_gates``; not part of ``all_rules``).
    With ``x_cz`` true, x(t) cz(c,t) x(t), with both x the neighbours of the cz on one of its
    wires, becomes cz(c,t) z(c) (the other wire): one gate less, same unitary (adds ``crossed``
    and ``crossed_gates``; not part of ``all_rules``).
    With ``y_control`` true, y(c) cx(c,t) y(c), with both y the neighbours of the cx on its
    control wire, becomes cx(c,t) x(t): one gate less, same unitary (adds ``turned`` and
    ``turned_gates``; not part of ``all_rules``).
    With ``y_target`` true, y(t) cx(c,t) y(t), with both y the neighbours of the cx on its
    target wire, becomes cx(c,t) z(c): one gate less, same unitary (adds ``carried`` and
    ``carried_gates``; not part of ``all_rules``).
    With ``all_rules`` true, merge_phases, fold_hadamards, fuse_swaps, flip_cx,
    through_swaps and x_control are all switched on in one call (each report key is then present) and the
    rewrite repeats until no gate is left to remove: ``passes`` counts the rounds and
    ``extra_pass_removed_gates`` (when above zero) the gates removed after the first one."""
    if all_rules is not False and all_rules is not True:
        raise ValueError("all_rules must be true or false")
    if resources is not False and resources is not True:
        raise ValueError("resources must be true or false")
    if x_control is not False and x_control is not True:
        raise ValueError("x_control must be true or false")
    if z_target is not False and z_target is not True:
        raise ValueError("z_target must be true or false")
    if y_control is not False and y_control is not True:
        raise ValueError("y_control must be true or false")
    if x_cz is not False and x_cz is not True:
        raise ValueError("x_cz must be true or false")
    if y_target is not False and y_target is not True:
        raise ValueError("y_target must be true or false")
    if all_rules:
        merge_phases = fold_hadamards = fuse_swaps = flip_cx = through_swaps = True
        x_control = True
    if through_swaps is not False and through_swaps is not True:
        raise ValueError("through_swaps must be true or false")
    if merge_phases is not False and merge_phases is not True:
        raise ValueError("merge_phases must be true or false")
    if fold_hadamards is not False and fold_hadamards is not True:
        raise ValueError("fold_hadamards must be true or false")
    if fuse_swaps is not False and fuse_swaps is not True:
        raise ValueError("fuse_swaps must be true or false")
    if flip_cx is not False and flip_cx is not True:
        raise ValueError("flip_cx must be true or false")
    _, instructions = circuits._plan(request)
    kept: list[tuple[int, str, tuple[int, ...]]] = []
    removed = []
    merged: list[dict[str, Any]] = []
    for index, (gate, wires) in enumerate(instructions):
        for position in range(len(kept) - 1, -1, -1):
            if set(kept[position][2]) & set(wires):
                if _cancels((kept[position][1], kept[position][2]), (gate, wires)):
                    removed.append({"gates": [kept[position][0], index], "gate": gate,
                                    "qubits": list(wires)})
                    del kept[position]
                    break
                if merge_phases and gate in _PHASE_EIGHTHS and \
                        kept[position][1] in _PHASE_EIGHTHS and kept[position][2] == wires:
                    total = (_PHASE_EIGHTHS[kept[position][1]] + _PHASE_EIGHTHS[gate]) % 8
                    if total in _EIGHTHS_GATE:
                        merged.append({"gates": [kept[position][0], index],
                                       "into": _EIGHTHS_GATE[total], "qubit": wires[0]})
                        kept[position] = (kept[position][0], _EIGHTHS_GATE[total], wires)
                        break
                if _commute((kept[position][1], kept[position][2]), (gate, wires)):
                    continue  # the new gate can slide past this one
                kept.append((index, gate, wires))
                break
        else:
            kept.append((index, gate, wires))
    simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
    circuits._plan(simplified)
    out = {"original_gate_count": len(instructions), "gate_count": len(kept),
           "removed_gates": 2 * len(removed), "removed": removed, "request": simplified,
           "note": "Exact inverse pairs only; same unitary, no hardware, nothing was run."}
    if merge_phases:
        # with merge_phases, two phase gates on one qubit fuse into one when the sum of their
        # angles (multiples of pi/4) is itself t, s, z, sdg or tdg: t t -> s, s s -> z, z s -> sdg
        out["merged"] = merged
        out["merged_gates"] = len(merged)
    if fuse_swaps:
        # cx(a,b) cx(b,a) cx(a,b) = swap(a,b) exactly, when nothing else touches a or b between
        fused: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            trio = None
            if gates[position][1] == "cx":
                a, b = gates[position][2]
                for qubit in (a, b):  # the trio must be consecutive on both qubits
                    touching = [i for i, (_, _, w) in enumerate(gates) if qubit in w]
                    at = touching.index(position)
                    if at + 2 < len(touching):
                        found = [touching[at + k] for k in range(3)]
                        if trio is None or trio == found:
                            trio = found
                            continue
                    trio = None
                    break
                if trio and (not all(gates[i][1] == "cx" for i in trio) or
                             [gates[i][2] for i in trio] != [(a, b), (b, a), (a, b)]):
                    trio = None
            if trio:
                fused.append({"gates": [gates[i][0] for i in trio], "into": "swap",
                              "qubits": [a, b]})
                gates[trio[0]] = (gates[trio[0]][0], "swap", (a, b))
                del gates[trio[2]], gates[trio[1]]
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "fused": fused, "fused_gates": len(fused)})
        if fused and not fold_hadamards:
            again = circuit_simplify(simplified, merge_phases=merge_phases, fuse_swaps=True)
            if again["gate_count"] < len(kept):
                simplified = again["request"]
                out.update({"request": simplified, "gate_count": again["gate_count"],
                            "fused_gates": len(fused) + again["fused_gates"]})
    if through_swaps:
        # g(a) swap(a,b) g^-1(b) = swap(a,b) exactly: the swap carries g from wire a to wire b,
        # where its inverse follows; both one-qubit gates must be the neighbours of the swap
        swapped: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            pair = None
            if gates[position][1] == "swap":
                a, b = gates[position][2]
                for u, v in ((a, b), (b, a)):
                    before = [i for i, (_, _, w) in enumerate(gates) if u in w]
                    after = [i for i, (_, _, w) in enumerate(gates) if v in w]
                    at_u, at_v = before.index(position), after.index(position)
                    if at_u == 0 or at_v + 1 >= len(after):
                        continue
                    first, last = gates[before[at_u - 1]], gates[after[at_v + 1]]
                    if len(first[2]) == 1 and len(last[2]) == 1 and \
                            _cancels((first[1], (v,)), (last[1], (v,))):
                        pair = (before[at_u - 1], after[at_v + 1], u, v)
                        break
            if pair:
                swapped.append({"gates": sorted([gates[pair[0]][0], gates[position][0],
                                                 gates[pair[1]][0]]),
                                "gate": gates[pair[0]][1], "from_qubit": pair[2],
                                "to_qubit": pair[3]})
                for i in sorted(pair[:2], reverse=True):
                    del gates[i]
                position = 0
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "swapped": swapped, "swapped_gates": len(swapped)})
        if swapped:
            again = circuit_simplify(simplified, merge_phases=merge_phases, through_swaps=True)
            if again["gate_count"] < len(kept):
                simplified = again["request"]
                out.update({"request": simplified, "gate_count": again["gate_count"],
                            "swapped_gates": len(swapped) + again["swapped_gates"]})
    if x_control:
        # x(c) cx(c,t) x(c) = cx(c,t) x(t) exactly, when both x are the neighbours of the cx on
        # its control wire: the pair of x on the control becomes one x on the target
        moved: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            around = None
            if gates[position][1] == "cx":
                control, target = gates[position][2]
                touching = [i for i, (_, _, w) in enumerate(gates) if control in w]
                at = touching.index(position)
                if 0 < at < len(touching) - 1:
                    pair = [touching[at - 1], touching[at + 1]]
                    if all(gates[i][1] == "x" and len(gates[i][2]) == 1 for i in pair):
                        around = pair
            if around:
                moved.append({"gates": sorted(gates[i][0] for i in around + [position]),
                              "into": "x", "qubit": target, "from_qubit": control})
                for i in sorted(around, reverse=True):
                    del gates[i]
                # the earlier x was removed, so the cx now sits one place before `position`
                gates.insert(position, (gates[position - 1][0], "x", (target,)))
                position = 0  # each rewrite removes one gate, so this terminates
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "moved": moved, "moved_gates": len(moved)})
    if z_target:
        # z(t) cx(c,t) z(t) = cx(c,t) z(c) exactly, when both z are the neighbours of the cx on
        # its target wire: the pair of z on the target becomes one z on the control
        shifted: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            around = None
            if gates[position][1] == "cx":
                control, target = gates[position][2]
                touching = [i for i, (_, _, w) in enumerate(gates) if target in w]
                at = touching.index(position)
                if 0 < at < len(touching) - 1:
                    pair = [touching[at - 1], touching[at + 1]]
                    if all(gates[i][1] == "z" and len(gates[i][2]) == 1 for i in pair):
                        around = pair
            if around:
                shifted.append({"gates": sorted(gates[i][0] for i in around + [position]),
                                "into": "z", "qubit": control, "from_qubit": target})
                first = gates[around[0]][0]
                for i in sorted(around, reverse=True):
                    del gates[i]
                # the earlier z was removed, so the cx now sits one place before `position`
                gates.insert(position, (first, "z", (control,)))
                position = 0  # each rewrite removes one gate, so this terminates
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "shifted": shifted, "shifted_gates": len(shifted)})
    if x_cz:
        # x(t) cz(c,t) x(t) = cz(c,t) z(c) exactly (X Z X = -Z flips the sign of the |1> branch
        # of c), when both x are the neighbours of the cz on one of its wires (cz is symmetric)
        crossed: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            around = None
            if gates[position][1] == "cz":
                for target, control in (gates[position][2], gates[position][2][::-1]):
                    touching = [i for i, (_, _, w) in enumerate(gates) if target in w]
                    at = touching.index(position)
                    if 0 < at < len(touching) - 1:
                        pair = [touching[at - 1], touching[at + 1]]
                        if all(gates[i][1] == "x" and len(gates[i][2]) == 1 for i in pair):
                            around = pair
                            break
            if around:
                crossed.append({"gates": sorted(gates[i][0] for i in around + [position]),
                                "into": "z", "qubit": control, "from_qubit": target})
                first = gates[around[0]][0]
                for i in sorted(around, reverse=True):
                    del gates[i]
                gates.insert(position, (first, "z", (control,)))
                position = 0  # each rewrite removes one gate, so this terminates
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "crossed": crossed, "crossed_gates": len(crossed)})
    if y_control:
        # y(c) cx(c,t) y(c) = cx(c,t) x(t) exactly (cx y_c cx = y_c x_t and y y = 1), when both y
        # are the neighbours of the cx on its control wire: the pair of y becomes one x on the target
        turned: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            around = None
            if gates[position][1] == "cx":
                control, target = gates[position][2]
                touching = [i for i, (_, _, w) in enumerate(gates) if control in w]
                at = touching.index(position)
                if 0 < at < len(touching) - 1:
                    pair = [touching[at - 1], touching[at + 1]]
                    if all(gates[i][1] == "y" and len(gates[i][2]) == 1 for i in pair):
                        around = pair
            if around:
                turned.append({"gates": sorted(gates[i][0] for i in around + [position]),
                               "into": "x", "qubit": target, "from_qubit": control})
                first = gates[around[0]][0]
                for i in sorted(around, reverse=True):
                    del gates[i]
                gates.insert(position - 1, (first, "x", (target,)))
                position = 0  # each rewrite removes one gate, so this terminates
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "turned": turned, "turned_gates": len(turned)})
    if y_target:
        # y(t) cx(c,t) y(t) = cx(c,t) z(c) exactly (cx y_t cx = z_c y_t and y y = 1), when both y
        # are the neighbours of the cx on its target wire: the pair of y becomes one z on the control
        carried: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            around = None
            if gates[position][1] == "cx":
                control, target = gates[position][2]
                touching = [i for i, (_, _, w) in enumerate(gates) if target in w]
                at = touching.index(position)
                if 0 < at < len(touching) - 1:
                    pair = [touching[at - 1], touching[at + 1]]
                    if all(gates[i][1] == "y" and len(gates[i][2]) == 1 for i in pair):
                        around = pair
            if around:
                carried.append({"gates": sorted(gates[i][0] for i in around + [position]),
                                "into": "z", "qubit": control, "from_qubit": target})
                first = gates[around[0]][0]
                for i in sorted(around, reverse=True):
                    del gates[i]
                gates.insert(position, (first, "z", (control,)))
                position = 0  # each rewrite removes one gate, so this terminates
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "carried": carried, "carried_gates": len(carried)})
    if flip_cx:
        # h(a) h(b) cx(a,b) h(a) h(b) = cx(b,a) exactly, when those h are the neighbours of the
        # cx on both of its qubits
        flipped: list[dict[str, Any]] = []
        gates = list(kept)
        position = 0
        while position < len(gates):
            around = None
            if gates[position][1] == "cx":
                a, b = gates[position][2]
                around = []
                for qubit in (a, b):
                    touching = [i for i, (_, _, w) in enumerate(gates) if qubit in w]
                    at = touching.index(position)
                    pair = [touching[at - 1], touching[at + 1]] \
                        if 0 < at < len(touching) - 1 else None
                    if pair is None or any(gates[i][1] != "h" or len(gates[i][2]) != 1
                                           for i in pair):
                        around = None
                        break
                    around += pair
            if around:
                flipped.append({"gates": sorted(gates[i][0] for i in around + [position]),
                                "into": "cx", "qubits": [b, a]})
                gates[position] = (gates[position][0], "cx", (b, a))
                for i in sorted(around, reverse=True):
                    del gates[i]
                position = 0
            else:
                position += 1
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "flipped": flipped, "flipped_gates": len(flipped)})
    if fold_hadamards:
        # h x h = z and h z h = x exactly: three consecutive one-qubit gates on one qubit
        folded: list[dict[str, Any]] = []
        gates = list(kept)
        changed = True
        while changed:
            changed = False
            for qubit in range(request["qubits"]):
                touching = [i for i, (_, _, w) in enumerate(gates) if qubit in w]
                for a in range(len(touching) - 2):
                    trio = [gates[touching[a + k]] for k in range(3)]
                    if all(len(w) == 1 for _, _, w in trio) and trio[0][1] == "h" \
                            and trio[2][1] == "h" and trio[1][1] in ("x", "z", "y"):
                        # h y h = -y: same gate up to a global phase of pi
                        into = {"x": "z", "z": "x", "y": "y"}[trio[1][1]]
                        folded.append({"gates": [t[0] for t in trio], "into": into,
                                       "qubit": qubit})
                        gates[touching[a + 1]] = (trio[1][0], into, (qubit,))
                        del gates[touching[a + 2]], gates[touching[a]]
                        changed = True
                        break
                    # h on the target of a cz turns it into a cx and vice versa (exact):
                    # h cz h -> cx with that qubit as target; h cx h (target) -> cz
                    mid = trio[1]
                    if trio[0][1] == "h" and trio[2][1] == "h" and len(trio[0][2]) == 1 \
                            and len(trio[2][2]) == 1 and mid[1] in ("cz", "cx") \
                            and (mid[1] == "cz" or mid[2][-1] == qubit):
                        other = next(w for w in mid[2] if w != qubit)
                        into = "cx" if mid[1] == "cz" else "cz"
                        wires = (other, qubit)
                        folded.append({"gates": [t[0] for t in trio], "into": into,
                                       "qubit": qubit})
                        gates[touching[a + 1]] = (mid[0], into, wires)
                        del gates[touching[a + 2]], gates[touching[a]]
                        changed = True
                        break
                if changed:
                    break
        kept = gates
        simplified = {**request, "gates": [{"gate": g, "qubits": list(w)} for _, g, w in kept]}
        circuits._plan(simplified)
        out.update({"request": simplified, "gate_count": len(kept),
                    "folded": folded, "folded_gates": len(folded),
                    "post_fold_removed_gates": 0})
        if folded:
            # a fold can leave new inverse pairs (x h z h x -> x x x): simplify again until stable
            again = circuit_simplify(simplified, merge_phases=merge_phases, fold_hadamards=True,
                                   fuse_swaps=fuse_swaps, flip_cx=flip_cx,
                                   through_swaps=through_swaps)
            if again["gate_count"] < len(kept):
                simplified = again["request"]
                out.update({"request": simplified, "gate_count": again["gate_count"],
                            "folded_gates": len(folded) + again["folded_gates"],
                            "post_fold_removed_gates": (len(kept) - again["gate_count"])})
    if all_rules:
        # one pass can leave pairs that only became adjacent or inverse after another rule
        # fired (tdg s from a removed gate between them): repeat until stable
        passes = 1
        while True:
            again = circuit_simplify(out["request"], merge_phases=True, fold_hadamards=True,
                                     fuse_swaps=True, flip_cx=True, through_swaps=True,
                                     x_control=True)
            if again["gate_count"] >= out["gate_count"]:
                break
            passes += 1
            out["extra_pass_removed_gates"] = (out.get("extra_pass_removed_gates", 0)
                                               + out["gate_count"] - again["gate_count"])
            out.update({"request": again["request"], "gate_count": again["gate_count"]})
            simplified = again["request"]
        out["passes"] = passes
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    if verify:
        out["verified"] = _verified_block(request, simplified)
    if resources:
        # same static counts as circuit_resources, before and after, plus what the rewrite saved
        before, after = circuit_resources(request), circuit_resources(simplified)
        keys = ("gates", "two_qubit", "t_count", "depth")
        out["resources"] = {"before": {k: before[k] for k in keys},
                            "after": {k: after[k] for k in keys},
                            "saved": {k: before[k] - after[k] for k in keys}}
    return out


MAX_UNITARY_QUBITS = 6
_ROOT_HALF = 0.5 ** 0.5
_ONE_QUBIT = {
    "x": ((0, 1), (1, 0)), "y": ((0, -1j), (1j, 0)), "z": ((1, 0), (0, -1)),
    "h": ((_ROOT_HALF, _ROOT_HALF), (_ROOT_HALF, -_ROOT_HALF)),
    "s": ((1, 0), (0, 1j)), "sdg": ((1, 0), (0, -1j)),
    "t": ((1, 0), (0, complex(_ROOT_HALF, _ROOT_HALF))),
    "tdg": ((1, 0), (0, complex(_ROOT_HALF, -_ROOT_HALF))),
}


def _apply_gate(vec, gate, wires):
    """Apply one gate in place to a state vector (qubit zero is the lowest index bit)."""
    size = len(vec)
    if gate in _ONE_QUBIT:
        (a, b), (c, d) = _ONE_QUBIT[gate]
        bit = 1 << wires[0]
        for i in range(size):
            if not i & bit:
                x, y = vec[i], vec[i | bit]
                vec[i], vec[i | bit] = a * x + b * y, c * x + d * y
        return
    if gate == "cz":
        mask = (1 << wires[0]) | (1 << wires[1])
        for i in range(size):
            if i & mask == mask:
                vec[i] = -vec[i]
    elif gate == "swap":
        lo, hi = 1 << wires[0], 1 << wires[1]
        for i in range(size):
            if i & lo and not i & hi:
                j = (i ^ lo) | hi
                vec[i], vec[j] = vec[j], vec[i]
    else:  # cx and ccx: controls first, target last
        controls = sum(1 << w for w in wires[:-1])
        target = 1 << wires[-1]
        for i in range(size):
            if i & controls == controls and not i & target:
                vec[i], vec[i | target] = vec[i | target], vec[i]


def _unitary(instructions, n):
    columns = []
    for k in range(2 ** n):
        vec = [0j] * 2 ** n
        vec[k] = 1 + 0j
        for gate, wires in instructions:
            _apply_gate(vec, gate, wires)
        columns.append(vec)
    return columns


def _compare_on_active(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any] | None:
    """Exact circuit_equivalent of two circuits restricted to the qubits either one touches.

    A qubit that no gate of either circuit touches carries the identity in both, so dropping
    it (and renumbering the rest) does not change the comparison. Returns None when more than
    MAX_UNITARY_QUBITS qubits are touched: the exact comparison cannot run."""
    wires = {w for req in (first, second) for _, ws in circuits._plan(req)[1] for w in ws}
    if len(wires) > MAX_UNITARY_QUBITS:
        return None
    index = {old: new for new, old in enumerate(sorted(wires))}
    base = {k: v for k, v in first.items()
            if k not in ("readout_error_by_qubit", "readout_error_one_by_qubit")}
    base["qubits"] = max(1, len(index))

    def shrink(req):
        return {**base, "gates": [{"gate": g, "qubits": [index[w] for w in ws]}
                                  for g, ws in circuits._plan(req)[1]]}
    return circuit_equivalent(shrink(first), shrink(second))


def _verified_block(request: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """``verified`` block for rewriting tools: exact comparison over the qubits the circuits
    touch, up to MAX_UNITARY_QUBITS of them (idle qubits are free); above that the rewrite is
    kept and reported as not checked (equivalent null)."""
    check = _compare_on_active(request, result)
    if check is None:
        return {"equivalent": None, "skipped":
                f"exact verification supports at most {MAX_UNITARY_QUBITS} active qubits"}
    return {"equivalent": check["equivalent"], "max_deviation": check["max_deviation"],
            "global_phase_radians": check.get("global_phase_radians")}


def circuit_equivalent(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Decide whether two circuits implement the same unitary up to a global phase.

    Both requests are validated like any circuit and must have the same number of qubits
    (1 to 6: the full 2^n by 2^n matrix is built exactly, in pure Python). Shots, seed and
    readout noise are ignored: only the gate lists are compared. Returns ``equivalent``,
    ``max_deviation`` (largest entry difference after removing the best global phase) and,
    when equivalent, ``global_phase_radians``. Exact linear algebra with tolerance 1e-9; it
    runs no simulator and no hardware, so it can certify a circuit_simplify result."""
    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    n = meta_a["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    if n > MAX_UNITARY_QUBITS:
        # 7-8 declared qubits are fine while the two circuits touch at most 6 of them
        # (idle qubits carry the identity in both).
        check = _compare_on_active(first, second)
        if check is None:
            raise ValueError(
                f"unitary comparison supports at most {MAX_UNITARY_QUBITS} qubits "
                f"(declared or touched by the gates)")
        return {**check, "qubits": n,
                "note": "Exact unitary comparison up to global phase over the qubits the "
                        "circuits touch; no simulator, no hardware."}
    u, v = _unitary(ins_a, n), _unitary(ins_b, n)
    best = max(((abs(x), c, r) for c, col in enumerate(u) for r, x in enumerate(col)))
    ref = u[best[1]][best[2]]
    other = v[best[1]][best[2]]
    phase = (other / ref) if abs(other) > 1e-12 else 0j
    if abs(abs(phase) - 1) > 1e-9:
        deviation = max(abs(x - y) for cu, cv in zip(u, v) for x, y in zip(cu, cv))
        equivalent, phase = False, 1 + 0j
    else:
        deviation = max(abs(y - phase * x) for cu, cv in zip(u, v) for x, y in zip(cu, cv))
        equivalent = deviation < 1e-9
    out = {"equivalent": equivalent, "qubits": n,
           "gate_counts": {"first": len(ins_a), "second": len(ins_b)},
           "max_deviation": round(deviation, 12),
           "note": "Exact unitary comparison up to global phase; no simulator, no hardware."}
    if equivalent:
        out["global_phase_radians"] = round(cmath.phase(phase), 12) + 0.0
    return out


def circuit_is_identity(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit does nothing: its unitary is the identity up to a global phase.

    Compares the gate list with an empty circuit of the same width using the exact check of
    circuit_equivalent (at most 6 touched qubits; idle qubits are free, so 7-8 declared
    qubits work). Useful to confirm that a block followed by its inverse cancels. Returns
    ``identity``, ``gate_count``, ``max_deviation`` and, when true, ``global_phase_radians``.
    Shots, seed and readout noise are ignored; no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    empty = {k: v for k, v in request.items() if k != "gates"}
    empty["gates"] = []
    check = _compare_on_active(request, empty) if ins else None
    if ins and check is None:
        raise ValueError(f"identity check supports at most {MAX_UNITARY_QUBITS} touched qubits")
    out = {"identity": True if check is None else check["equivalent"],
           "qubits": meta["qubits"], "gate_count": len(ins),
           "max_deviation": 0.0 if check is None else check["max_deviation"],
           "note": "Exact unitary comparison with the empty circuit up to global phase; "
                   "no simulator, no hardware."}
    if check is None:
        out["global_phase_radians"] = 0.0
    elif check["equivalent"]:
        out["global_phase_radians"] = check["global_phase_radians"]
    return out


def circuit_is_inverse(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Decide whether ``second`` undoes ``first``: running first then second is the identity.

    Both circuits must declare the same number of qubits; the joined gate list must respect the
    gate limit. Uses the exact check of circuit_is_identity on first followed by second, up to a
    global phase (at most 6 touched qubits; idle qubits are free). Returns ``inverse``,
    ``gate_counts``, ``max_deviation`` and, when true, ``global_phase_radians``. Shots, seed and
    readout noise are ignored; no simulator, no hardware."""
    joined = circuit_concat(first, second)
    check = circuit_is_identity(joined["request"])
    out = {"inverse": check["identity"], "qubits": check["qubits"],
           "gate_counts": {"first": joined["first_gates"], "second": joined["second_gates"]},
           "max_deviation": check["max_deviation"],
           "note": "Exact unitary check of first then second against the identity, up to "
                   "global phase; no simulator, no hardware."}
    if check["identity"]:
        out["global_phase_radians"] = check["global_phase_radians"]
    return out


def circuit_blocks_commute(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Decide whether two circuit blocks can run in either order: first;second == second;first.

    Both circuits must declare the same number of qubits and the joined gate lists must respect
    the gate limit. Compares the two orders with the exact check of circuit_equivalent, up to a
    global phase (at most 6 touched qubits; idle qubits are free). Returns ``commute``,
    ``gate_counts``, ``max_deviation`` and, when true, ``global_phase_radians``. Settings come
    from each block's own request for its order; shots, seed and noise are ignored. No
    simulator, no hardware."""
    forward = circuit_concat(first, second)
    backward = circuit_concat(second, first)
    check = circuit_equivalent(forward["request"], backward["request"])
    out = {"commute": check["equivalent"], "qubits": check["qubits"],
           "gate_counts": {"first": forward["first_gates"], "second": forward["second_gates"]},
           "max_deviation": check["max_deviation"],
           "note": "Exact unitary comparison of first-then-second against second-then-first, "
                   "up to global phase; no simulator, no hardware."}
    if check["equivalent"]:
        out["global_phase_radians"] = check["global_phase_radians"]
    return out


def circuit_commutator_norm(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Measure how far two circuit blocks are from commuting: the size of AB - BA.

    Unlike circuit_blocks_commute, which forgives a global phase (x and z "commute" that way),
    this keeps the phase: the commutator of the two exact unitaries is computed and reported as
    ``max_entry`` (largest entry magnitude) and ``frobenius`` (root of the sum of squared
    magnitudes). Both are 0 only when the blocks commute exactly; it is the quantity that bounds
    the error of reordering them (e.g. in a Trotter step). ``commute_exactly`` is true below 1e-9.
    Both circuits need the same qubit count (at most 6; idle qubits are free as in
    circuit_equivalent). Shots, seed and readout noise are ignored; no simulator, no hardware."""
    forward = circuit_concat(first, second)
    backward = circuit_concat(second, first)
    meta, ins_ab = circuits._plan(forward["request"])
    _, ins_ba = circuits._plan(backward["request"])
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"commutator needs at most {MAX_UNITARY_QUBITS} declared qubits")
    # first;second applies first first, so its matrix is (second)(first)
    u_ab, u_ba = _unitary(ins_ab, n), _unitary(ins_ba, n)
    diffs = [abs(x - y) for cu, cv in zip(u_ab, u_ba) for x, y in zip(cu, cv)]
    max_entry = max(diffs)
    frobenius = math.sqrt(sum(d * d for d in diffs))
    return {"qubits": n,
            "gate_counts": {"first": forward["first_gates"], "second": forward["second_gates"]},
            "max_entry": round(max_entry, 9) + 0.0,
            "frobenius": round(frobenius, 9) + 0.0,
            "commute_exactly": max_entry < 1e-9,
            "note": "Exact ||first;second - second;first|| without removing the global phase; "
                    "no simulator, no hardware."}


def circuit_swap_blocks(request: dict[str, Any], start: StrictInt, middle: StrictInt,
                        stop: StrictInt) -> dict[str, Any]:
    """Swap two adjacent blocks of gates, ``[start, middle)`` and ``[middle, stop)``, only if safe.

    ``0 <= start <= middle <= stop <= number of gates``. The blocks are reordered only when the
    exact check of circuit_blocks_commute says they can run in either order (up to global
    phase, at most 6 touched qubits). Otherwise the circuit comes back unchanged with
    ``swapped`` false and ``commute`` false: the circuit is never reordered without proof.
    Keeps every setting; no simulator, no hardware."""
    _, ins = circuits._plan(request)
    if (type(start) is not int or type(middle) is not int or type(stop) is not int
            or not 0 <= start <= middle <= stop <= len(ins)):
        raise ValueError(f"need integers 0 <= start <= middle <= stop <= {len(ins)} "
                         "(the gate count)")
    rows = [{"gate": g, "qubits": list(w)} for g, w in ins]
    left = {**request, "gates": rows[start:middle]}
    right = {**request, "gates": rows[middle:stop]}
    check = circuit_blocks_commute(left, right)
    out = {"commute": check["commute"], "swapped": check["commute"],
           "blocks": {"first": [start, middle], "second": [middle, stop]},
           "max_deviation": check["max_deviation"], "gates": len(ins)}
    if check["commute"]:
        out["request"] = {**request, "gates": rows[:start] + rows[middle:stop]
                          + rows[start:middle] + rows[stop:]}
        out["global_phase_radians"] = check["global_phase_radians"]
    else:
        out["request"] = request
    out["note"] = ("Reordered only after an exact unitary proof that the blocks commute; "
                   "settings are kept. No simulator, no hardware.")
    return out


def circuit_replace_block(request: dict[str, Any], start: StrictInt, stop: StrictInt,
                          replacement: dict[str, Any]) -> dict[str, Any]:
    """Replace the gates ``[start, stop)`` by those of ``replacement``, only if equivalent.

    ``0 <= start <= stop <= number of gates``. ``replacement`` is a circuit with the same number
    of qubits; its gates (not its settings) take the place of the block. The swap is made only
    when the exact check of circuit_equivalent says the old block and the replacement implement
    the same unitary up to global phase (at most 6 touched qubits). Otherwise the circuit comes
    back unchanged with ``replaced`` false: a peephole rewrite is never applied without proof.
    The result must respect the gate limit. Keeps every setting; no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    if (type(start) is not int or type(stop) is not int
            or not 0 <= start <= stop <= len(ins)):
        raise ValueError(f"need integers 0 <= start <= stop <= {len(ins)} (the gate count)")
    rows = [{"gate": g, "qubits": list(w)} for g, w in ins]
    old = {**request, "gates": rows[start:stop]}
    check = circuit_equivalent(old, replacement)
    out = {"equivalent": check["equivalent"], "replaced": check["equivalent"],
           "block": [start, stop], "max_deviation": check["max_deviation"],
           "gate_counts": {"before": len(ins), "block": stop - start,
                           "replacement": check["gate_counts"]["second"]}}
    if check["equivalent"]:
        _, new_ins = circuits._plan(replacement)
        new_rows = [{"gate": g, "qubits": list(w)} for g, w in new_ins]
        new_request = {**request, "gates": rows[:start] + new_rows + rows[stop:]}
        circuits._plan(new_request)  # enforces the gate limit
        out["request"] = new_request
        out["gate_counts"]["after"] = len(new_request["gates"])
        out["global_phase_radians"] = check["global_phase_radians"]
    else:
        out["request"] = request
        out["gate_counts"]["after"] = len(ins)
    out["note"] = ("Replaced only after an exact unitary proof that the block and its "
                   "replacement are equivalent; settings are kept. No simulator, no hardware.")
    return out


def circuit_is_involution(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit is its own inverse: running it twice is the identity.

    Uses the exact check of circuit_is_inverse with the circuit as both arguments, up to a global
    phase (at most 6 touched qubits; idle qubits are free); the doubled gate list must respect
    the gate limit. Useful to know that a block can be repeated an even number of times
    without effect. Returns ``involution``, ``gates``, ``max_deviation`` and, when true,
    ``global_phase_radians``. Shots, seed and readout noise are ignored; no simulator, no
    hardware."""
    check = circuit_is_inverse(request, request)
    out = {"involution": check["inverse"], "qubits": check["qubits"],
           "gates": check["gate_counts"]["first"], "max_deviation": check["max_deviation"],
           "note": "Exact unitary check of the circuit followed by itself against the "
                   "identity, up to global phase; no simulator, no hardware."}
    if check["inverse"]:
        out["global_phase_radians"] = check["global_phase_radians"]
    return out


def circuit_is_symmetric(request: dict[str, Any], qubit_a: StrictInt,
                         qubit_b: StrictInt) -> dict[str, Any]:
    """Decide whether the circuit treats two qubits interchangeably (swap symmetry).

    Renames ``qubit_a`` and ``qubit_b`` in every gate (circuit_relabel with a transposition) and
    compares the result with the original using the exact check of circuit_equivalent, up to a
    global phase (at most 6 touched qubits; idle qubits are free). When true, exchanging the two
    qubits before or after the circuit gives the same unitary, so a preparation or readout that
    treats them alike is unaffected by their order. Returns ``symmetric``, ``qubits_swapped``,
    ``max_deviation`` and, when true, ``global_phase_radians``. Shots, seed and readout noise
    are ignored; no simulator, no hardware."""
    meta, _ = circuits._plan(request)
    n = meta["qubits"]
    if (type(qubit_a) is not int or type(qubit_b) is not int or qubit_a == qubit_b
            or not 0 <= qubit_a < n or not 0 <= qubit_b < n):
        raise ValueError(f"qubit_a and qubit_b must be two different integers from 0 to {n - 1}")
    mapping = list(range(n))
    mapping[qubit_a], mapping[qubit_b] = qubit_b, qubit_a
    swapped = circuit_relabel(request, mapping)["request"]
    check = circuit_equivalent(request, swapped)
    out = {"symmetric": check["equivalent"], "qubits": n,
           "qubits_swapped": [qubit_a, qubit_b], "max_deviation": check["max_deviation"],
           "note": "Exact unitary comparison of the circuit with the same circuit after "
                   "exchanging the two qubits, up to global phase; no simulator, no hardware."}
    if check["equivalent"]:
        out["global_phase_radians"] = check["global_phase_radians"]
    return out


def circuit_symmetric_pairs(request: dict[str, Any]) -> dict[str, Any]:
    """List every pair of qubits the circuit treats interchangeably, and the groups they form.

    Runs the exact check of circuit_is_symmetric on each pair (at most 6 touched qubits, as in
    circuit_equivalent; idle qubits are free and always interchangeable with each other).
    Returns ``pairs`` (``[a, b]`` with a < b, in order), ``groups`` (sets of two or more
    mutually interchangeable qubits, each sorted, ordered by lowest member; swap symmetry is
    transitive) and ``checked`` (pairs examined). Shots, seed and readout noise are ignored;
    no simulator, no hardware."""
    meta, _ = circuits._plan(request)
    n = meta["qubits"]
    pairs = [[a, b] for a in range(n) for b in range(a + 1, n)
             if circuit_is_symmetric(request, a, b)["symmetric"]]
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            x = parent[x]
        return x

    for a, b in pairs:
        parent[find(b)] = find(a)
    members: dict[int, list[int]] = {}
    for q in range(n):
        members.setdefault(find(q), []).append(q)
    groups = sorted((g for g in members.values() if len(g) > 1), key=lambda g: g[0])
    return {"qubits": n, "pairs": pairs, "groups": groups, "checked": n * (n - 1) // 2,
            "note": "Exact unitary check of every qubit pair up to global phase; "
                    "no simulator, no hardware."}


def circuit_commutes_with_pauli(request: dict[str, Any], pauli: str) -> dict[str, Any]:
    """Decide whether a Pauli string is conserved by the circuit (U P = P U) or flipped in sign.

    ``pauli`` has one character per qubit from I, X, Y, Z (case-insensitive); as in
    circuit_pauli_expectation the leftmost character acts on the highest qubit. The string is
    turned into a block of x, y, z gates and compared in both orders with the exact check of
    circuit_blocks_commute (at most 6 touched qubits). A global phase must not hide a sign, so
    the phase is read: ``relation`` is ``commutes`` (U P U^dagger = P: the observable is
    conserved), ``anticommutes`` (U P U^dagger = -P: the circuit flips its sign) or ``neither``.
    Returns also ``commutes``, ``qubits``, ``pauli`` and ``max_deviation``. Shots, seed and
    readout noise are ignored; exact linear algebra, no simulator, no hardware."""
    meta, _ = circuits._plan(request)
    n = meta["qubits"]
    if not isinstance(pauli, str) or len(pauli) != n or any(c not in "IXYZ" for c in pauli.upper()):
        raise ValueError(f"pauli must be a string of {n} characters from I, X, Y, Z")
    word = pauli.upper()
    block = [{"gate": letter.lower(), "qubits": [position]}
             for position, letter in enumerate(reversed(word)) if letter != "I"]
    check = circuit_blocks_commute(request, {**request, "gates": block})
    relation = "neither"
    if check["commute"]:
        phase = abs(check["global_phase_radians"])
        if phase < 1e-6:
            relation = "commutes"
        elif abs(phase - cmath.pi) < 1e-6:
            relation = "anticommutes"
    return {"commutes": relation == "commutes", "relation": relation, "pauli": word,
            "qubits": n, "max_deviation": check["max_deviation"],
            "note": "Exact unitary comparison of U then P against P then U; the phase tells "
                    "commuting (0) from anticommuting (pi). No simulator, no hardware."}


MAX_PROPAGATE_QUBITS = 4
_PAULI_2X2 = {"I": ((1, 0), (0, 1)), "X": ((0, 1), (1, 0)),
              "Y": ((0, -1j), (1j, 0)), "Z": ((1, 0), (0, -1))}


def _pauli_matrix(word: str) -> list[list[complex]]:
    """Dense matrix of a Pauli string; leftmost character = highest qubit (Kronecker order)."""
    matrix: list[list[complex]] = [[1 + 0j]]
    for letter in word:
        small = _PAULI_2X2[letter]
        matrix = [[a * small[i][j] for a in row for j in range(2)]
                  for row in matrix for i in range(2)]
    return matrix


def _heisenberg_terms(cols, n: int, word: str):
    """Pauli expansion of U P U^dagger; returns (sorted terms, is_single_signed_pauli)."""
    size = 2 ** n
    p = _pauli_matrix(word)
    up = [[sum(cols[k][r] * p[k][c] for k in range(size)) for c in range(size)]
          for r in range(size)]                  # (U P)[r][c]
    moved = [[sum(up[r][k] * cols[k][c].conjugate() for k in range(size)) for c in range(size)]
             for r in range(size)]               # U P U^dagger, row r column c
    terms = []
    for letters in itertools.product("IXYZ", repeat=n):
        label = "".join(letters)
        q = _pauli_matrix(label)
        coefficient = sum(q[c][r] * moved[r][c] for r in range(size) for c in range(size)) / size
        if abs(coefficient) > 1e-9:
            terms.append((label, coefficient))
    terms.sort(key=lambda item: (-abs(item[1]), item[0]))
    single = len(terms) == 1 and abs(abs(terms[0][1]) - 1) < 1e-9 and abs(terms[0][1].imag) < 1e-9
    return terms, single


def circuit_clifford_tableau(request: dict[str, Any]) -> dict[str, Any]:
    """Give the Clifford tableau of the circuit: the image of X and Z on every qubit.

    For each qubit q it returns ``x`` and ``z``: the signed Pauli string that X_q and Z_q become
    after the circuit (U P U^dagger, as in circuit_pauli_propagate; leftmost character = highest
    qubit). Up to 4 declared qubits. ``clifford`` is true exactly when all images are single
    signed Pauli strings, which characterises a Clifford unitary (it then determines the circuit
    up to global phase). A non-Clifford circuit (e.g. T) reports ``clifford`` false and lists
    the offending generators in ``non_clifford_generators``; this is an exact, matrix-based
    answer, unlike the gate-set check of circuit_clifford_check, so it also recognises Clifford
    circuits written with other gates. Shots, seed and readout noise are ignored; exact linear
    algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_PROPAGATE_QUBITS:
        raise ValueError(f"clifford tableau supports at most {MAX_PROPAGATE_QUBITS} "
                         "declared qubits")
    cols = _unitary(ins, n)
    rows, bad = [], []
    for q in range(n):
        row: dict[str, Any] = {"qubit": q}
        for key, letter in (("x", "X"), ("z", "Z")):
            word = "".join(letter if i == q else "I" for i in reversed(range(n)))
            terms, single = _heisenberg_terms(cols, n, word)
            if single:
                row[key] = {"input": word, "output": terms[0][0],
                            "sign": 1 if terms[0][1].real > 0 else -1}
            else:
                row[key] = None
                bad.append(word)
        rows.append(row)
    return {"qubits": n, "clifford": not bad, "tableau": rows,
            "non_clifford_generators": bad,
            "note": "Exact images of X and Z under U P U^dagger; Clifford iff every image is a "
                    "single signed Pauli string. No simulator, no hardware."}


def circuit_t_depth(request: dict[str, Any]) -> dict[str, Any]:
    """Count the T-depth of a circuit: the longest chain of t/tdg gates linked by dependencies.

    Every gate waits for the latest earlier gate on any of its qubits; only t and tdg add one to
    the chain, all other gates (Clifford, ccx) add zero. ``t_depth`` is the longest chain,
    ``t_count`` the number of t/tdg gates and ``t_layers`` groups the gate positions by their
    T-layer (layer 1 first). Two T gates on disjoint qubits share a layer, so t_depth <= t_count.
    ccx is not decomposed (use circuit_resources for the 7-T convention). Static count: nothing
    is simulated, no hardware."""
    meta, instructions = circuits._plan(request)
    level = [0] * meta["qubits"]
    layers: dict[int, list[int]] = {}
    for index, (gate, wires) in enumerate(instructions):
        here = max(level[w] for w in wires) + (1 if gate in _T_GATES else 0)
        for w in wires:
            level[w] = here
        if gate in _T_GATES:
            layers.setdefault(here, []).append(index)
    return {"t_depth": max(level, default=0),
            "t_count": sum(len(v) for v in layers.values()),
            "t_layers": [layers[k] for k in sorted(layers)],
            "note": "Longest dependency chain of t/tdg gates; other gates add zero and ccx is "
                    "not decomposed. Static, no hardware."}


def circuit_entangling_layers(request: dict[str, Any]) -> dict[str, Any]:
    """Schedule the multi-qubit gates: which gate positions run together in each entangling layer.

    Every gate waits for the latest earlier gate on any of its qubits; only gates with two or
    more wires (cx, cz, swap, ccx...) add one to the chain, single-qubit gates add zero.
    ``entangling_depth`` is the longest chain, ``entangling_count`` the number of multi-qubit
    gates and ``layers`` groups their zero-based positions by layer (layer 1 first, each as
    ``{"layer", "gates": [positions], "pairs": [[a, b]...]}`` with the wires each one acts on).
    Complements circuit_resources, which only gives the depth number. Static: nothing is
    simulated, no hardware."""
    meta, instructions = circuits._plan(request)
    level = [0] * meta["qubits"]
    layers: dict[int, list[tuple[int, list[int]]]] = {}
    for index, (gate, wires) in enumerate(instructions):
        multi = len(wires) > 1
        here = max(level[w] for w in wires) + (1 if multi else 0)
        for w in wires:
            level[w] = here
        if multi:
            layers.setdefault(here, []).append((index, sorted(wires)))
    return {"entangling_depth": max(level, default=0),
            "entangling_count": sum(len(v) for v in layers.values()),
            "layers": [{"layer": k, "gates": [i for i, _ in layers[k]],
                        "pairs": [w for _, w in layers[k]]} for k in sorted(layers)],
            "note": "Longest dependency chain of multi-qubit gates; single-qubit gates add "
                    "zero. Static, no hardware."}


def circuit_stabilizers(request: dict[str, Any]) -> dict[str, Any]:
    """List the stabilizer generators of the state the circuit prepares from |0...0>.

    Each generator is a signed Pauli string S with S|psi> = |psi>, obtained as U Z_q U^dagger for
    every qubit q (leftmost character = highest qubit). A Bell circuit gives XX and ZZ. Up to 4
    declared qubits. When the circuit is not Clifford the state is generally not a stabilizer
    state: ``stabilizer_state`` is false and ``stabilizers`` lists only the qubits whose Z image
    is still a single signed Pauli (``non_stabilizer_qubits`` names the rest). Exact linear
    algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_PROPAGATE_QUBITS:
        raise ValueError(f"stabilizers support at most {MAX_PROPAGATE_QUBITS} declared qubits")
    cols = _unitary(ins, n)
    gens, bad = [], []
    for q in range(n):
        word = "".join("Z" if i == q else "I" for i in reversed(range(n)))
        terms, single = _heisenberg_terms(cols, n, word)
        if single:
            gens.append({"qubit": q, "pauli": terms[0][0],
                         "sign": 1 if terms[0][1].real > 0 else -1})
        else:
            bad.append(q)
    return {"qubits": n, "stabilizer_state": not bad, "stabilizers": gens,
            "non_stabilizer_qubits": bad,
            "note": "Generators U Z_q U^dagger of the state prepared from |0...0>; a generator "
                    "with sign -1 means that minus the listed string stabilizes the state "
                    "(e.g. X on |0> gives -Z). Exact, no simulator, no hardware."}


def circuit_stabilizer_group(request: dict[str, Any]) -> dict[str, Any]:
    """List every signed Pauli string that fixes the state the circuit prepares from |0...0>.

    Unlike circuit_stabilizers (n generators), this lists the whole group without the identity:
    each non-identity Pauli string P (leftmost character = highest qubit) whose expectation in
    the prepared state is exactly +1 or -1, with ``sign``. A Bell circuit gives XX, ZZ and -YY
    (3 = 2^2 - 1 elements). Up to 4 declared qubits. ``stabilizer_state`` is true exactly when
    the group has 2^n - 1 elements; otherwise the state is not a stabilizer state and only the
    strings that still fix it are listed. Exact linear algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_PROPAGATE_QUBITS:
        raise ValueError(f"stabilizer group supports at most {MAX_PROPAGATE_QUBITS} "
                         "declared qubits")
    psi = _unitary(ins, n)[0]                    # column 0 = U|0...0>
    size = 2 ** n
    elements = []
    for letters in itertools.product("IXYZ", repeat=n):
        label = "".join(letters)
        if set(label) == {"I"}:
            continue
        p = _pauli_matrix(label)
        value = sum(psi[r].conjugate() * sum(p[r][c] * psi[c] for c in range(size))
                    for r in range(size))
        if abs(abs(value.real) - 1) < 1e-9 and abs(value.imag) < 1e-9:
            elements.append({"pauli": label, "sign": 1 if value.real > 0 else -1})
    return {"qubits": n, "stabilizer_state": len(elements) == size - 1,
            "group_size": len(elements) + 1, "elements": elements,
            "note": "Non-identity Pauli strings with expectation exactly +1 or -1 in U|0...0>; "
                    "sign -1 means minus the string fixes the state. Exact, no simulator, "
                    "no hardware."}


def circuit_pauli_propagate(request: dict[str, Any], pauli: str) -> dict[str, Any]:
    """Say what a Pauli string becomes after the circuit: U P U^dagger (Heisenberg picture).

    ``pauli`` has one character per qubit from I, X, Y, Z (case-insensitive; leftmost = highest
    qubit, as in circuit_pauli_expectation). Up to 4 declared qubits. The operator U P U^dagger
    is expanded in the Pauli basis: when it is a single signed Pauli string (always the case for
    Clifford circuits) ``output`` is that string and ``sign`` is 1 or -1, e.g. H turns Z into X
    and CX(0,1) turns X on qubit 0 into XX. Otherwise ``output`` is null and ``terms`` lists the
    strongest real coefficients (at most 8, largest first), because a non-Clifford gate spreads
    the observable. Complements circuit_commutes_with_pauli, which only says conserved, flipped
    or neither. Shots, seed and readout noise are ignored; exact linear algebra, no simulator,
    no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_PROPAGATE_QUBITS:
        raise ValueError(f"pauli propagation supports at most {MAX_PROPAGATE_QUBITS} "
                         "declared qubits")
    if not isinstance(pauli, str) or len(pauli) != n or any(c not in "IXYZ" for c in pauli.upper()):
        raise ValueError(f"pauli must be a string of {n} characters from I, X, Y, Z")
    word = pauli.upper()
    cols = _unitary(ins, n)                      # cols[c][r] = <r|U|c>
    terms, single = _heisenberg_terms(cols, n, word)
    out: dict[str, Any] = {
        "pauli": word, "qubits": n, "output": terms[0][0] if single else None,
        "sign": (1 if terms[0][1].real > 0 else -1) if single else None,
        "terms": [{"pauli": label, "coefficient": round(c.real, 12) + 0.0}
                  for label, c in terms[:8]],
        "note": "Exact expansion of U P U^dagger in the Pauli basis; output is set only when "
                "it is one signed Pauli string. No simulator, no hardware."}
    return out


MAX_IDENTITY_WINDOW = 8


def circuit_find_identity_blocks(request: dict[str, Any],
                                 max_length: StrictInt = 4) -> dict[str, Any]:
    """Find runs of consecutive gates that do nothing, so they can be removed with proof.

    Scans left to right; at each gate it looks for the shortest window of 1 to ``max_length``
    gates (1 to 8) whose exact unitary is the identity up to global phase (the check of
    circuit_is_identity; windows touching more than 6 qubits are skipped). Found windows never
    overlap. Returns ``blocks`` (``start``, ``stop`` as gate positions in the original,
    ``gates`` and ``global_phase_radians``), ``removable_gates`` and ``request``: the circuit
    with every found block removed, which implements the same unitary up to global phase. The
    circuit comes back unchanged when nothing is found. Keeps every setting; no simulator, no
    hardware."""
    _, ins = circuits._plan(request)
    if (type(max_length) is not int
            or not 1 <= max_length <= MAX_IDENTITY_WINDOW):
        raise ValueError(f"max_length must be an integer from 1 to {MAX_IDENTITY_WINDOW}")
    return _identity_blocks(request, ins, max_length, {})


def _identity_blocks(request, ins, max_length, cache):
    """Share exact window checks across candidates in one search, never across calls."""
    rows = [{"gate": g, "qubits": list(w)} for g, w in ins]
    blocks: list[dict[str, Any]] = []
    i = 0
    while i < len(rows):
        found = None
        for length in range(1, min(max_length, len(rows) - i) + 1):
            key = tuple(ins[i:i + length])
            if key not in cache:
                if len({q for _, wires in key for q in wires}) > MAX_UNITARY_QUBITS:
                    break
                check = circuit_is_identity({**request, "gates": rows[i:i + length]})
                cache[key] = check["global_phase_radians"] if check["identity"] else None
            if cache[key] is not None:
                found = {"start": i, "stop": i + length, "gates": length,
                         "global_phase_radians": cache[key]}
                break
        if found:
            blocks.append(found)
            i = found["stop"]
        else:
            i += 1
    drop = {k for b in blocks for k in range(b["start"], b["stop"])}
    kept = [row for k, row in enumerate(rows) if k not in drop]
    return {"blocks": blocks, "removable_gates": len(drop), "gates": len(rows),
            "request": {**request, "gates": kept} if blocks else request,
            "note": "Windows are proven identity by an exact unitary check up to global phase; "
                    "removing them keeps the circuit's unitary. No simulator, no hardware."}


MAX_UNITARY_MATRIX_QUBITS = 3


def circuit_unitary(request: dict[str, Any]) -> dict[str, Any]:
    """Return the exact unitary matrix of a circuit of 1 to 3 declared qubits.

    ``matrix[row][column]`` is ``[re, im]`` (rounded to 12 decimals): column is the input basis
    state and row the output one. Basis index i has bit k equal to qubit k, so qubit 0 is the
    rightmost character of ``basis`` labels, as in measurement counts. The global phase is the
    one of the gate definitions (no phase is removed). Shots, seed and readout noise are
    ignored; exact linear algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_MATRIX_QUBITS:
        raise ValueError(f"unitary matrix supports at most {MAX_UNITARY_MATRIX_QUBITS} "
                         "declared qubits")
    cols = _unitary(ins, n)
    size = 2 ** n
    matrix = [[[round(cols[c][r].real, 12) + 0.0, round(cols[c][r].imag, 12) + 0.0]
               for c in range(size)] for r in range(size)]
    return {"qubits": n, "gate_count": len(ins), "dimension": size,
            "basis": [format(i, f"0{n}b") for i in range(size)], "matrix": matrix,
            "note": "Exact unitary, column = input state, row = output state; "
                    "no simulator, no hardware."}


def circuit_check_unitary(request: dict[str, Any], matrix: list[list[list[float]]],
                          tolerance: StrictFloat = 1e-9) -> dict[str, Any]:
    """Check a circuit against a target unitary matrix you supply (1 to 3 declared qubits).

    ``matrix[row][column]`` is ``[re, im]``, same layout as ``circuit_unitary`` (column = input
    basis state, qubit 0 = least significant bit). Returns ``matches`` (every entry within
    ``tolerance``, global phase included), ``matches_up_to_phase`` (the target equals the circuit
    times one global phase of modulus 1), the ``global_phase_radians`` found, the largest entry
    deviation of each comparison, the ``worst_entry`` [row, column] of the phase-free one and
    whether the target itself is unitary. ``tolerance`` is in (0, 0.1]. Exact linear algebra,
    no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_MATRIX_QUBITS:
        raise ValueError(f"unitary check supports at most {MAX_UNITARY_MATRIX_QUBITS} "
                         "declared qubits")
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float))
            or not 0 < tolerance <= 0.1):
        raise ValueError("tolerance must be a number in (0, 0.1]")
    size = 2 ** n
    bad = ValueError(f"matrix must be {size} rows of {size} entries [re, im] of finite numbers")
    if not isinstance(matrix, list) or len(matrix) != size:
        raise bad
    target: list[list[complex]] = []
    for row in matrix:
        if not isinstance(row, list) or len(row) != size:
            raise bad
        parsed = []
        for entry in row:
            if (not isinstance(entry, list) or len(entry) != 2
                    or any(isinstance(v, bool) or not isinstance(v, (int, float))
                           or not math.isfinite(v) for v in entry)):
                raise bad
            parsed.append(complex(entry[0], entry[1]))
        target.append(parsed)
    cols = _unitary(ins, n)
    actual = [[cols[c][r] for c in range(size)] for r in range(size)]
    pairs = [(r, c) for r in range(size) for c in range(size)]
    exact = max(abs(target[r][c] - actual[r][c]) for r, c in pairs)
    pivot = max(pairs, key=lambda rc: abs(actual[rc[0]][rc[1]]))
    ratio = target[pivot[0]][pivot[1]] / actual[pivot[0]][pivot[1]]
    phase = ratio / abs(ratio) if abs(ratio) > 1e-12 else 1 + 0j
    free_dev, worst = max(((abs(target[r][c] - phase * actual[r][c]), [r, c])
                           for r, c in pairs), key=lambda item: item[0])
    gram = max(abs(sum(target[k][i].conjugate() * target[k][j] for k in range(size))
                   - (1 if i == j else 0)) for i in range(size) for j in range(size))
    return {"qubits": n, "dimension": size,
            "matches": exact <= tolerance,
            "matches_up_to_phase": free_dev <= tolerance,
            "max_deviation": round(exact, 12),
            "max_deviation_up_to_phase": round(free_dev, 12),
            "global_phase_radians": round(cmath.phase(phase), 12) + 0.0,
            "worst_entry": worst,
            "target_is_unitary": gram <= max(tolerance, 1e-9),
            "tolerance": tolerance,
            "note": "Exact comparison with the unitary of the circuit; no simulator, "
                    "no hardware."}


def circuit_permutation(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit is a classical reversible map of basis states.

    Uses the exact unitary of at most 6 declared qubits. ``permutation`` is true when every
    input basis state goes to exactly one output basis state (superpositions make it false and
    ``first_superposed_input`` names the first offender). When true, ``mapping`` lists
    ``{"input", "output"}`` labels (qubit 0 is the rightmost character, as in counts), ``cycles``
    the non-trivial cycles by label, ``fixed`` the unchanged states and ``phase_free`` whether
    every amplitude is exactly 1 (false for e.g. Z or S, which only add phases). Shots, seed and
    readout noise are ignored; exact linear algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"permutation check supports at most {MAX_UNITARY_QUBITS} declared qubits")
    cols = _unitary(ins, n)
    size = 2 ** n

    def label(i: int) -> str:
        return format(i, f"0{n}b")

    target, phase_free = [], True
    for c in range(size):
        big = [r for r in range(size) if abs(cols[c][r]) > 1e-9]
        if len(big) != 1 or abs(abs(cols[c][big[0]]) - 1.0) > 1e-9:
            return {"qubits": n, "gate_count": len(ins), "permutation": False,
                    "first_superposed_input": label(c),
                    "note": "Exact unitary; no simulator, no hardware."}
        target.append(big[0])
        if abs(cols[c][big[0]] - 1.0) > 1e-9:
            phase_free = False
    seen, cycles = set(), []
    for start in range(size):
        if start in seen or target[start] == start:
            continue
        cyc, cur = [], start
        while cur not in seen:
            seen.add(cur)
            cyc.append(label(cur))
            cur = target[cur]
        cycles.append(cyc)
    return {"qubits": n, "gate_count": len(ins), "permutation": True, "phase_free": phase_free,
            "mapping": [{"input": label(i), "output": label(target[i])} for i in range(size)],
            "cycles": cycles, "fixed": [label(i) for i in range(size) if target[i] == i],
            "note": "Exact unitary; no simulator, no hardware."}


def circuit_ancilla_check(request: dict[str, Any], ancillas: list[int]) -> dict[str, Any]:
    """Check that the ancilla qubits are returned to zero for every input of the other qubits.

    ``ancillas`` lists distinct qubit indices (0-based, not all of them) that start in zero as
    scratch space. Uses the exact unitary of at most 6 declared qubits: for each basis input of
    the remaining (data) qubits with the ancillas at zero, ``clean`` is true when the ancillas
    are back at zero with probability 1 (linearity then covers superpositions of data inputs).
    Otherwise ``first_dirty_input`` names the first data input (label over all qubits, qubit 0
    rightmost) and ``max_leak`` is the largest probability, rounded to 12 decimals, of finding
    any ancilla at one. ``data_unchanged`` also tells whether the data qubits come back exactly as
    they went in (every data input maps to itself with one common global phase, ancillas at zero),
    which is what a compute-then-uncompute block must do; otherwise ``first_changed_input`` names
    the first data input that does not return to itself. ``dirty_ancillas`` lists which ancilla
    qubits can be found at one for some data input (empty when clean). ``data_moves`` lists, for
    each data input the circuit sends to a different basis state with probability 1, ``from`` and
    ``to`` labels (qubit 0 rightmost); it is ``null`` when some data input ends in a superposition
    (not a basis permutation), and ``[]`` when every input maps to itself. Static linear algebra: no simulator,
    no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"ancilla check supports at most {MAX_UNITARY_QUBITS} declared qubits")
    if (not isinstance(ancillas, list) or not ancillas
            or any(type(a) is not int or not 0 <= a < n for a in ancillas)):
        raise ValueError("ancillas must be a non-empty list of qubit indices in range")
    if len(set(ancillas)) != len(ancillas):
        raise ValueError("ancillas must not repeat a qubit")
    if len(ancillas) >= n:
        raise ValueError("at least one qubit must remain as data")
    mask = sum(1 << a for a in ancillas)
    cols = _unitary(ins, n)
    first, worst = None, 0.0
    changed, phase = None, None
    dirty = set()
    moves: list[dict[str, str]] | None = []
    for c in range(2 ** n):
        if c & mask:
            continue
        target = [r for r in range(2 ** n) if abs(cols[c][r]) ** 2 > 1 - 1e-9]
        if moves is not None:
            if not target:
                moves = None
            elif target[0] != c:
                moves.append({"from": format(c, f"0{n}b"), "to": format(target[0], f"0{n}b")})
        for a in ancillas:
            if sum(abs(cols[c][r]) ** 2 for r in range(2 ** n) if r >> a & 1) > 1e-9:
                dirty.add(a)
        diag = cols[c][c]
        if phase is None:
            phase = diag
        if changed is None and (abs(diag - phase) > 1e-9 or abs(abs(diag) - 1.0) > 1e-9):
            changed = c
        leak = sum(abs(cols[c][r]) ** 2 for r in range(2 ** n) if r & mask)
        if leak > 1e-9 and first is None:
            first = c
        worst = max(worst, leak)
    out = {"qubits": n, "gate_count": len(ins), "ancillas": sorted(ancillas),
           "clean": first is None, "max_leak": round(worst, 12) + 0.0,
           "data_unchanged": changed is None, "dirty_ancillas": sorted(dirty),
           "data_moves": moves,
           "note": "Exact unitary; no simulator, no hardware."}
    if first is not None:
        out["first_dirty_input"] = format(first, f"0{n}b")
    if changed is not None:
        out["first_changed_input"] = format(changed, f"0{n}b")
    return out


def circuit_uncompute(request: dict[str, Any], start: StrictInt, stop: StrictInt,
                      ancillas: list[int] | None = None) -> dict[str, Any]:
    """Append the inverse of the compute block ``[start, stop)`` at the end of the circuit.

    Builds the compute-use-uncompute pattern: the gates ``[start, stop)`` are the compute
    block, the gates after ``stop`` are the use, and the block's inverse (reverse order, s/t
    replaced by their dagger) is added last so scratch qubits can return to zero.
    ``0 <= start < stop <= number of gates``. With ``ancillas`` (distinct qubit indices, as in
    circuit_ancilla_check, at most 6 declared qubits) the result also carries ``ancilla_check``
    with ``clean`` and ``dirty_ancillas`` of the new circuit, so the fix is proved, not assumed.
    Keeps every setting; the result must respect the gate limit. Static rewrite: no simulator,
    no hardware."""
    _, ins = circuits._plan(request)
    if (type(start) is not int or type(stop) is not int
            or not 0 <= start < stop <= len(ins)):
        raise ValueError(f"need integers 0 <= start < stop <= {len(ins)} (the gate count)")
    inverse = [(_DAGGER.get(g, g), w) for g, w in reversed(ins[start:stop])]
    rows = [{"gate": g, "qubits": list(w)} for g, w in [*ins, *inverse]]
    new_request = {**request, "gates": rows}
    circuits._plan(new_request)  # enforces the gate limit
    out = {"request": new_request, "block": [start, stop], "appended": len(inverse),
           "gate_count": len(rows),
           "note": "Inverse of the block appended at the end; no simulator, no hardware."}
    if ancillas is not None:
        check = circuit_ancilla_check(new_request, ancillas)
        out["ancilla_check"] = {"clean": check["clean"], "max_leak": check["max_leak"],
                                "dirty_ancillas": check["dirty_ancillas"]}
    return out


def circuit_find_ancillas(request: dict[str, Any]) -> dict[str, Any]:
    """Find which qubits can serve as scratch space: they start in zero and come back to zero.

    Tests every qubit on its own with the same exact check as ``circuit_ancilla_check`` (at most
    6 declared qubits, at least 2). ``clean_ancillas`` lists qubits that gates touch and that
    return to zero for every input of the other qubits; ``dirty_qubits`` the ones that can end
    at one; ``idle_qubits`` the ones no gate touches (trivially clean, not worth calling
    ancillas). Each qubit is judged alone: a qubit that is dirty here may still be clean in a
    group check. Static linear algebra: no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"ancilla search supports at most {MAX_UNITARY_QUBITS} declared qubits")
    if n < 2:
        raise ValueError("ancilla search needs at least 2 declared qubits")
    touched = {q for _, w in ins for q in w}
    clean, dirty, idle = [], [], []
    for q in range(n):
        if q not in touched:
            idle.append(q)
        elif circuit_ancilla_check(request, [q])["clean"]:
            clean.append(q)
        else:
            dirty.append(q)
    return {"qubits": n, "gate_count": len(ins), "clean_ancillas": clean,
            "dirty_qubits": dirty, "idle_qubits": idle,
            "note": "Each qubit tested alone, exact unitary; no simulator, no hardware."}


def circuit_suggest_uncompute(request: dict[str, Any], ancillas: list[int]) -> dict[str, Any]:
    """Suggest which block to uncompute so the ancillas end in zero.

    Tries every compute block ``[start, stop)`` of a circuit of at most 16 gates and 6 declared
    qubits, appends its inverse as ``circuit_uncompute`` does and keeps the blocks whose result
    leaves every ancilla clean (as ``circuit_ancilla_check``). ``suggestions`` lists up to 5
    blocks, shortest first and then earliest, each with ``block``, ``appended`` (gates added),
    ``data_unchanged`` and ``gate_count`` of the fixed circuit; ``total_clean_blocks`` counts all
    of them. When the circuit is already clean, ``already_clean`` is true and the list is empty
    (nothing to add). Static linear algebra: no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    if len(ins) > 16:
        raise ValueError("uncompute suggestion supports at most 16 gates")
    if circuit_ancilla_check(request, ancillas)["clean"]:  # also validates the arguments
        return {"qubits": meta["qubits"], "gate_count": len(ins), "already_clean": True,
                "suggestions": [], "total_clean_blocks": 0,
                "note": "Ancillas already return to zero; no simulator, no hardware."}
    found = []
    for length in range(1, len(ins) + 1):
        for start in range(0, len(ins) - length + 1):
            try:
                fixed = circuit_uncompute(request, start, start + length, ancillas)
            except ValueError:
                continue  # fixed circuit would exceed the gate limit
            if fixed["ancilla_check"]["clean"]:
                keep = circuit_ancilla_check(fixed["request"], ancillas)["data_unchanged"]
                found.append({"block": [start, start + length], "appended": length,
                              "data_unchanged": keep, "gate_count": fixed["gate_count"]})
    return {"qubits": meta["qubits"], "gate_count": len(ins), "already_clean": False,
            "ancillas": sorted(ancillas), "suggestions": found[:5],
            "total_clean_blocks": len(found),
            "note": "Each block tried with its inverse appended, exact unitary; "
                    "no simulator, no hardware."}


def circuit_check_permutation(request: dict[str, Any], mapping: list[dict[str, str]]) -> dict[str, Any]:
    """Check the circuit against a target table of basis-state moves.

    ``mapping`` lists ``{"input", "output"}`` labels of exactly the declared qubits (2 to 6,
    characters 0/1, qubit 0 rightmost as in counts); inputs must be distinct and at most
    ``2**qubits`` rows are allowed. For each row the exact unitary must send that input to that
    output with probability 1 (global phase ignored). ``matches`` is true when every row holds;
    otherwise ``mismatches`` lists up to 5 rows with ``input``, ``expected`` and ``actual`` (the
    output label, or ``"superposition"`` when no single basis state has probability 1).
    ``checked`` counts the rows and ``unlisted`` the inputs not constrained. Static linear
    algebra: no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"permutation check supports at most {MAX_UNITARY_QUBITS} declared qubits")
    size = 2 ** n
    if not isinstance(mapping, list) or not 1 <= len(mapping) <= size:
        raise ValueError(f"mapping must be a list of 1 to {size} rows")

    def parse(value: Any) -> int:
        if (type(value) is not str or len(value) != n or any(ch not in "01" for ch in value)):
            raise ValueError(f"labels must be {n}-character strings of 0 and 1")
        return int(value, 2)

    rows = []
    for row in mapping:
        if not isinstance(row, dict) or set(row) != {"input", "output"}:
            raise ValueError("each mapping row needs exactly input and output")
        rows.append((parse(row["input"]), parse(row["output"])))
    if len({i for i, _ in rows}) != len(rows):
        raise ValueError("mapping inputs must not repeat")
    cols = _unitary(ins, n)
    bad = []
    for i, expected in rows:
        target = [r for r in range(size) if abs(cols[i][r]) ** 2 > 1 - 1e-9]
        if target != [expected]:
            bad.append({"input": format(i, f"0{n}b"), "expected": format(expected, f"0{n}b"),
                        "actual": format(target[0], f"0{n}b") if target else "superposition"})
    return {"qubits": n, "gate_count": len(ins), "matches": not bad, "checked": len(rows),
            "unlisted": size - len(rows), "mismatches": bad[:5],
            "note": "Exact unitary, global phase ignored; no simulator, no hardware."}


def circuit_fixed_states(request: dict[str, Any],
                         states: list[str] | None = None) -> dict[str, Any]:
    """List which basis states the circuit leaves unchanged.

    A state is *fixed* when the exact unitary sends it to itself with probability 1 (global
    phase ignored). ``states`` optionally restricts the check to some labels of exactly the
    declared qubits (2 to 6, characters 0/1, qubit 0 rightmost, no repeats); by default all
    ``2**qubits`` are examined. Returns ``fixed`` (labels), ``preserved`` (true when every
    examined state is fixed) and ``moved`` (up to 8 rows with ``input`` and ``output``, the
    label reached or ``"superposition"``), plus ``total_moved``. Static linear algebra: no
    simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"fixed-state check supports at most {MAX_UNITARY_QUBITS} declared qubits")
    size = 2 ** n
    if states is None:
        wanted = list(range(size))
    else:
        if not isinstance(states, list) or not 1 <= len(states) <= size:
            raise ValueError(f"states must be a list of 1 to {size} labels")
        wanted = []
        for value in states:
            if (type(value) is not str or len(value) != n
                    or any(ch not in "01" for ch in value)):
                raise ValueError(f"labels must be {n}-character strings of 0 and 1")
            wanted.append(int(value, 2))
        if len(set(wanted)) != len(wanted):
            raise ValueError("states must not repeat")
    cols = _unitary(ins, n)
    fixed, moved = [], []
    for i in wanted:
        target = [r for r in range(size) if abs(cols[i][r]) ** 2 > 1 - 1e-9]
        if target == [i]:
            fixed.append(format(i, f"0{n}b"))
        else:
            moved.append({"input": format(i, f"0{n}b"),
                          "output": format(target[0], f"0{n}b") if target else "superposition"})
    return {"qubits": n, "gate_count": len(ins), "examined": len(wanted), "fixed": fixed,
            "preserved": not moved, "moved": moved[:8], "total_moved": len(moved),
            "note": "Exact unitary, global phase ignored; no simulator, no hardware."}


def circuit_control_check(request: dict[str, Any], control: StrictInt) -> dict[str, Any]:
    """Decide whether one qubit acts as a true control of the circuit.

    ``control`` is a qubit index of a circuit with 2 to 6 declared qubits. ``controlled`` is true
    when every input with that qubit at 0 comes out exactly unchanged, phase included (the
    circuit is the identity on that half of the space); then ``acts_when_one`` says whether the
    circuit does anything when the qubit is 1 (false means it is the identity altogether), and
    the control qubit itself is never altered. When false, ``first_violating_input`` is the first
    input label (qubit 0 rightmost) with the control at 0 that is changed, ``max_deviation`` the
    largest amplitude error seen on that half, ``phase_only`` whether every violation is a pure
    phase. Exact linear algebra; no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n < 2 or n > MAX_UNITARY_QUBITS:
        raise ValueError(f"control check needs 2 to {MAX_UNITARY_QUBITS} declared qubits")
    if type(control) is not int or not 0 <= control < n:
        raise ValueError(f"control must be a qubit index from 0 to {n - 1}")
    size = 2 ** n
    cols = _unitary(ins, n)
    zero_half = [k for k in range(size) if not (k >> control) & 1]
    one_half = [k for k in range(size) if (k >> control) & 1]
    first_bad, worst, phase_only = None, 0.0, True
    for k in zero_half:
        dev = max(abs(cols[k][r] - (1 if r == k else 0)) for r in range(size))
        if dev > 1e-9:
            if first_bad is None:
                first_bad = k
            worst = max(worst, dev)
            if any(abs(cols[k][r]) > 1e-9 for r in range(size) if r != k):
                phase_only = False
    if first_bad is not None:
        return {"qubits": n, "gate_count": len(ins), "control": control, "controlled": False,
                "first_violating_input": format(first_bad, f"0{n}b"),
                "max_deviation": round(worst, 12), "phase_only": phase_only,
                "note": "Exact unitary; no simulator, no hardware."}
    acts = any(abs(cols[k][k] - 1) > 1e-9 or any(abs(cols[k][r]) > 1e-9
                                                  for r in range(size) if r != k)
               for k in one_half)
    return {"qubits": n, "gate_count": len(ins), "control": control, "controlled": True,
            "acts_when_one": acts,
            "note": "Exact unitary; no simulator, no hardware."}


def circuit_is_controlled_version(controlled: dict[str, Any], base: dict[str, Any],
                                  control: StrictInt) -> dict[str, Any]:
    """Decide whether ``controlled`` is exactly ``base`` controlled by one qubit.

    Both circuits declare the same 2 to 6 qubits. ``controlled`` must be the identity on every
    input with ``control`` at 0 (phase included) and must act as ``base`` on every input with
    ``control`` at 1, relative phase included (a global phase of ``base`` is not ignored,
    because under a control it becomes observable). ``base`` itself must leave ``control``
    untouched. Returns ``is_controlled_version`` and, when false, ``reason`` (``controlled_acts_
    on_zero``, ``base_moves_control`` or ``differs_when_one``) with ``first_differing_input``
    (label, qubit 0 rightmost) and ``max_deviation``. Exact linear algebra; no simulator, no
    hardware."""
    meta_c, ins_c = circuits._plan(controlled)
    meta_b, ins_b = circuits._plan(base)
    n = meta_c["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    if n < 2 or n > MAX_UNITARY_QUBITS:
        raise ValueError(f"controlled version check needs 2 to {MAX_UNITARY_QUBITS} declared qubits")
    if type(control) is not int or not 0 <= control < n:
        raise ValueError(f"control must be a qubit index from 0 to {n - 1}")
    size = 2 ** n
    uc, ub = _unitary(ins_c, n), _unitary(ins_b, n)

    def verdict(ok: bool, reason: str | None = None, bad: int | None = None,
                dev: float = 0.0) -> dict[str, Any]:
        out = {"qubits": n, "control": control, "is_controlled_version": ok,
               "gate_counts": {"controlled": len(ins_c), "base": len(ins_b)},
               "note": "Exact unitary, relative phase included; no simulator, no hardware."}
        if not ok:
            out.update({"reason": reason, "first_differing_input": format(bad, f"0{n}b"),
                        "max_deviation": round(dev, 12) + 0.0})
        return out

    for k in range(size):
        if (k >> control) & 1:
            continue
        dev = max(abs(uc[k][r] - (1 if r == k else 0)) for r in range(size))
        if dev > 1e-9:
            return verdict(False, "controlled_acts_on_zero", k, dev)
    for k in range(size):
        if not (k >> control) & 1:
            continue
        if any(abs(ub[k][r]) > 1e-9 for r in range(size) if not (r >> control) & 1):
            return verdict(False, "base_moves_control", k,
                           max(abs(ub[k][r]) for r in range(size) if not (r >> control) & 1))
        dev = max(abs(uc[k][r] - ub[k][r]) for r in range(size))
        if dev > 1e-9:
            return verdict(False, "differs_when_one", k, dev)
    return verdict(True)


def circuit_equivalent_with_ancillas(first: dict[str, Any], second: dict[str, Any],
                                     ancillas: list[int]) -> dict[str, Any]:
    """Decide whether two circuits act the same when the ancilla qubits start in zero.

    ``circuit_equivalent`` also demands equal behaviour for ancillas that start at one, which
    scratch qubits never do. Here only the inputs with every ancilla at zero are compared (full
    output vectors, ancillas included, up to one global phase common to all those inputs), so a
    compute-use-uncompute circuit can be checked against its short form. Both circuits need the
    same declared qubits (2 to 6), ``ancillas`` distinct indices with at least one data qubit
    left. Returns ``equivalent``, ``max_deviation`` and, when false, ``first_differing_input``
    (label over all qubits, qubit 0 rightmost). Exact linear algebra; no simulator, no
    hardware."""
    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    n = meta_a["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"ancilla equivalence supports at most {MAX_UNITARY_QUBITS} declared qubits")
    if (not isinstance(ancillas, list) or not ancillas
            or any(type(a) is not int or not 0 <= a < n for a in ancillas)):
        raise ValueError("ancillas must be a non-empty list of qubit indices in range")
    if len(set(ancillas)) != len(ancillas):
        raise ValueError("ancillas must not repeat a qubit")
    if len(ancillas) >= n:
        raise ValueError("at least one qubit must remain as data")
    mask = sum(1 << a for a in ancillas)
    u, v = _unitary(ins_a, n), _unitary(ins_b, n)
    inputs = [c for c in range(2 ** n) if not c & mask]
    best = max((abs(x), c, r) for c in inputs for r, x in enumerate(u[c]))
    ref, other = u[best[1]][best[2]], v[best[1]][best[2]]
    phase = (other / ref) if abs(other) > 1e-12 else 0j
    if abs(abs(phase) - 1) > 1e-9:
        phase = 1 + 0j
    deviation, bad = 0.0, None
    for c in inputs:
        d = max(abs(y - phase * x) for x, y in zip(u[c], v[c]))
        if d > 1e-9 and bad is None:
            bad = c
        deviation = max(deviation, d)
    out = {"qubits": n, "ancillas": sorted(ancillas), "equivalent": bad is None,
           "gate_counts": {"first": len(ins_a), "second": len(ins_b)},
           "max_deviation": round(deviation, 12) + 0.0,
           "note": "Exact unitary on inputs with ancillas at zero, up to global phase; "
                   "no simulator, no hardware."}
    if bad is not None:
        out["first_differing_input"] = format(bad, f"0{n}b")
    else:
        out["global_phase_radians"] = round(cmath.phase(phase), 12) + 0.0
    return out


def circuit_diagonal(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit only adds phases to basis states (a diagonal unitary).

    Uses the exact unitary of at most 6 declared qubits. ``diagonal`` is true when every input
    basis state is mapped to itself times a phase of modulus 1; measurement counts of such a
    circuit never change. When true, ``phases`` lists ``{"state", "radians"}`` per basis label
    (qubit 0 is the rightmost character, as in counts; radians in (-pi, pi] rounded to 12
    decimals) and ``relative_to_first`` the same phases minus the one of the all-zeros state, so
    a global phase is not mistaken for a real one. When false, ``first_off_diagonal_input`` names
    the first input state that goes somewhere else. Shots, seed and readout noise are ignored;
    exact linear algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"diagonal check supports at most {MAX_UNITARY_QUBITS} declared qubits")
    cols = _unitary(ins, n)
    size = 2 ** n

    def label(i: int) -> str:
        return format(i, f"0{n}b")

    for c in range(size):
        if any(abs(cols[c][r]) > 1e-9 for r in range(size) if r != c):
            return {"qubits": n, "gate_count": len(ins), "diagonal": False,
                    "first_off_diagonal_input": label(c),
                    "note": "Exact unitary; no simulator, no hardware."}
    angles = [cmath.phase(cols[c][c]) for c in range(size)]

    def clean(x: float) -> float:
        x = round(x, 12) + 0.0
        return cmath.pi if abs(x + cmath.pi) < 1e-9 else x

    def wrap(x: float) -> float:
        return clean(cmath.phase(cmath.exp(1j * x)))

    return {"qubits": n, "gate_count": len(ins), "diagonal": True,
            "phases": [{"state": label(i), "radians": clean(angles[i])} for i in range(size)],
            "relative_to_first": [{"state": label(i), "radians": wrap(angles[i] - angles[0])}
                                  for i in range(size)],
            "note": "Exact unitary; no simulator, no hardware."}


MAX_ORDER_QUBITS = 4
MAX_ORDER_REPEATS = 64


def circuit_order(request: dict[str, Any], max_order: StrictInt = 16) -> dict[str, Any]:
    """Find how many times the circuit must be repeated to do nothing (its multiplicative order).

    Uses the exact unitary of at most 4 declared qubits and returns the smallest ``order`` k in
    1..``max_order`` (at most 64) for which U^k is the identity up to a global phase, with the
    ``global_phase_radians`` of that power. When no such k exists within the bound, ``order`` is
    null and ``searched_up_to`` repeats the bound (a larger order or no finite order is not
    decided). Shots, seed and readout noise are ignored; exact linear algebra, no simulator, no
    hardware."""
    if not isinstance(max_order, int) or isinstance(max_order, bool) \
            or not 1 <= max_order <= MAX_ORDER_REPEATS:
        raise ValueError(f"max_order must be an integer from 1 to {MAX_ORDER_REPEATS}")
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"order search supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    base = [[cols[c][r] for c in range(size)] for r in range(size)]  # base[row][column]
    power = base
    for k in range(1, max_order + 1):
        ref = power[0][0]
        if abs(abs(ref) - 1.0) < 1e-9 and all(
                abs(power[r][c] - (ref if r == c else 0)) < 1e-9
                for r in range(size) for c in range(size)):
            phase = round(cmath.phase(ref), 12) + 0.0
            if abs(phase + cmath.pi) < 1e-9:
                phase = cmath.pi
            return {"qubits": n, "gate_count": len(ins), "order": k,
                    "global_phase_radians": phase,
                    "note": "Exact unitary; no simulator, no hardware."}
        power = [[sum(base[r][m] * power[m][c] for m in range(size)) for c in range(size)]
                 for r in range(size)]
    return {"qubits": n, "gate_count": len(ins), "order": None, "searched_up_to": max_order,
            "note": "No power up to the bound is the identity; the order may be larger or "
                    "infinite. Exact unitary; no simulator, no hardware."}


def circuit_is_power_of(circuit: dict[str, Any], base: dict[str, Any],
                        power: StrictInt) -> dict[str, Any]:
    """Decide whether ``circuit`` is ``base`` repeated ``power`` times (U_circuit = U_base^power).

    Both circuits declare the same qubits (at most 4); ``power`` is an integer from 1 to 64.
    The comparison is up to a global phase, which is reported as ``global_phase_radians``
    (``exact_phase`` is true when that phase is zero). When false, ``max_deviation`` is the
    largest amplitude difference after the best global phase is removed. Shots, seed and
    readout noise are ignored; exact linear algebra, no simulator, no hardware."""
    if type(power) is not int or not 1 <= power <= MAX_ORDER_REPEATS:
        raise ValueError(f"power must be an integer from 1 to {MAX_ORDER_REPEATS}")
    meta_c, ins_c = circuits._plan(circuit)
    meta_b, ins_b = circuits._plan(base)
    n = meta_c["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"power check supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n

    def rows(ins):
        cols = _unitary(ins, n)
        return [[cols[c][r] for c in range(size)] for r in range(size)]

    uc, ub = rows(ins_c), rows(ins_b)
    result = ub
    for _ in range(power - 1):
        result = [[sum(ub[r][m] * result[m][c] for m in range(size)) for c in range(size)]
                  for r in range(size)]
    r0, c0 = max(((r, c) for r in range(size) for c in range(size)),
                 key=lambda rc: abs(result[rc[0]][rc[1]]))
    ref = result[r0][c0]
    ratio = uc[r0][c0] / ref if abs(ref) > 1e-12 else 0j
    phase = ratio / abs(ratio) if abs(ratio) > 1e-12 else 1 + 0j
    dev = max(abs(uc[r][c] - phase * result[r][c]) for r in range(size) for c in range(size))
    ok = dev < 1e-9
    out = {"qubits": n, "power": power, "is_power": ok,
           "gate_counts": {"circuit": len(ins_c), "base": len(ins_b)},
           "note": "Exact unitary up to a global phase; no simulator, no hardware."}
    if ok:
        angle = round(cmath.phase(phase), 12) + 0.0
        if abs(angle + cmath.pi) < 1e-9:
            angle = cmath.pi
        out.update({"global_phase_radians": angle, "exact_phase": abs(angle) < 1e-9})
    else:
        out["max_deviation"] = round(dev, 12) + 0.0
    return out


def circuit_is_real(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit's unitary is a real (orthogonal) matrix up to a global phase.

    At most 4 declared qubits. A real circuit never needs complex amplitudes, so it can be
    simulated or compared with real arithmetic. The global phase is chosen so that the largest
    entry is real and positive; ``max_imaginary`` is the largest remaining imaginary part
    (``real`` is true below 1e-9) and ``global_phase_radians`` is that phase. Shots, seed and
    readout noise are ignored; exact linear algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"real check supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    entries = [cols[c][r] for r in range(size) for c in range(size)]
    ref = max(entries, key=abs)
    phase = ref.conjugate() / abs(ref)
    # tie-break: among entries of equal modulus the first wins, so the phase is deterministic
    dev = max(abs((e * phase).imag) for e in entries)
    angle = round(cmath.phase(1 / phase), 12) + 0.0
    if abs(angle + cmath.pi) < 1e-9:
        angle = cmath.pi
    return {"qubits": n, "gate_count": len(ins), "real": dev < 1e-9,
            "max_imaginary": round(dev, 12) + 0.0, "global_phase_radians": angle,
            "note": "Exact unitary up to a global phase; no simulator, no hardware."}


def circuit_is_hermitian(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit's unitary equals its own adjoint (U = U^dagger), phase included.

    At most 4 declared qubits. A Hermitian circuit has eigenvalues +1/-1, so it can be read as
    a two-outcome observable. Unlike circuit_is_involution, which forgives a global phase, the
    phase is NOT removed here: ``-i`` times the identity squares to the identity up to phase
    but is not Hermitian. ``max_deviation`` is the largest entry of ``|U - U^dagger|``
    (``hermitian`` is true below 1e-9). Shots, seed and readout noise are ignored; exact linear
    algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"hermitian check supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    dev = max(abs(cols[c][r] - cols[r][c].conjugate())
              for r in range(size) for c in range(size))
    return {"qubits": n, "gate_count": len(ins), "hermitian": dev < 1e-9,
            "max_deviation": round(dev, 12) + 0.0,
            "note": "Exact unitary compared with its adjoint, global phase kept; "
                    "no simulator, no hardware."}


def circuit_is_transpose_symmetric(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit's unitary equals its own transpose (U = U^T), phase included.

    At most 4 declared qubits. A transpose-symmetric circuit gives the same amplitude for
    going from state a to b as from b to a (a reciprocity check). It is not the same as
    Hermitian: ``y`` is Hermitian but not symmetric, ``s`` is symmetric but not Hermitian.
    ``max_deviation`` is the largest entry of ``|U - U^T|`` (``symmetric`` is true below
    1e-9). Shots, seed and readout noise are ignored; exact linear algebra, no simulator,
    no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"transpose check supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    dev = max(abs(cols[c][r] - cols[r][c]) for r in range(size) for c in range(size))
    return {"qubits": n, "gate_count": len(ins), "symmetric": dev < 1e-9,
            "max_deviation": round(dev, 12) + 0.0,
            "note": "Exact unitary compared with its transpose, global phase kept; "
                    "no simulator, no hardware."}


def circuit_process_fidelity(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """How close two circuits are as operations, as a number instead of a yes/no.

    At most 4 declared qubits, same width. Returns the process fidelity
    ``|tr(U1^dagger U2)|^2 / 4^n`` (1.0 = equal up to a global phase, which it ignores) and the
    average gate fidelity ``(2^n F + 1) / (2^n + 1)``. Useful to judge an approximate rewrite
    (for example a rotation rounded to a coarser angle) where circuit_equivalent only says no.
    Shots, seed and readout noise are ignored; exact linear algebra, no simulator, no hardware."""
    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    n = meta_a["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"process fidelity supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    ua, ub = _unitary(ins_a, n), _unitary(ins_b, n)
    trace = sum(ua[c][r].conjugate() * ub[c][r] for c in range(size) for r in range(size))
    fid = min(1.0, abs(trace) ** 2 / size ** 2)
    avg = (size * fid + 1) / (size + 1)
    return {"qubits": n, "gate_counts": {"first": len(ins_a), "second": len(ins_b)},
            "process_fidelity": round(fid, 12) + 0.0,
            "average_gate_fidelity": round(avg, 12) + 0.0,
            "note": "Exact unitaries, global phase ignored; descriptive distance between "
                    "operations, not a hardware error rate. No simulator, no hardware."}


def circuit_operator_schmidt_rank(request: dict[str, Any], qubits: list[StrictInt]) -> dict[str, Any]:
    """Operator Schmidt rank of the circuit across the cut ``qubits`` versus the other qubits.

    2 to 4 declared qubits; ``qubits`` is a non-empty proper subset of distinct indices. Rank 1
    means the whole circuit is a product of an operation on the chosen side and one on the rest:
    it can never create entanglement across that cut. Rank above 1 means it can (CX, CZ: 2; SWAP
    across a 1-versus-1 cut: 4). Also returns ``max_entangling_rank`` (the largest rank possible
    for that cut). Exact linear algebra, tolerance 1e-9; shots, seed and noise are ignored; no
    simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n < 2 or n > MAX_ORDER_QUBITS:
        raise ValueError(f"operator Schmidt rank needs 2 to {MAX_ORDER_QUBITS} declared qubits")
    if (not isinstance(qubits, list) or not qubits
            or any(type(q) is not int or not 0 <= q < n for q in qubits)
            or len(set(qubits)) != len(qubits) or len(qubits) >= n):
        raise ValueError(f"qubits must be a non-empty proper subset of distinct indices 0 to {n - 1}")
    side = sorted(qubits)
    rest = [q for q in range(n) if q not in side]

    def pick(index: int, wires: list[int]) -> int:
        return sum(((index >> w) & 1) << k for k, w in enumerate(wires))

    size = 2 ** n
    cols = _unitary(ins, n)
    rows_n, cols_n = 4 ** len(side), 4 ** len(rest)
    matrix = [[0j] * cols_n for _ in range(rows_n)]
    for c in range(size):
        for r in range(size):
            matrix[pick(r, side) * 2 ** len(side) + pick(c, side)][
                pick(r, rest) * 2 ** len(rest) + pick(c, rest)] = cols[c][r]
    rank = 0
    for col in range(cols_n):
        best = max(range(rank, rows_n), key=lambda i: abs(matrix[i][col]), default=None)
        if best is None or abs(matrix[best][col]) < 1e-9:
            continue
        matrix[rank], matrix[best] = matrix[best], matrix[rank]
        for i in range(rank + 1, rows_n):
            factor = matrix[i][col] / matrix[rank][col]
            matrix[i] = [x - factor * y for x, y in zip(matrix[i], matrix[rank])]
        rank += 1
        if rank == rows_n:
            break
    return {"qubits": n, "side": side, "rest": rest, "gate_count": len(ins),
            "operator_schmidt_rank": rank, "can_entangle": rank > 1,
            "max_entangling_rank": min(rows_n, cols_n),
            "note": "Exact unitary; rank 1 = product of operations across the cut. "
                    "No simulator, no hardware."}


def circuit_unitary_factors(request: dict[str, Any]) -> dict[str, Any]:
    """Split the circuit's unitary into the finest independent qubit groups (exact).

    2 to 4 declared qubits. A group is independent when the operator Schmidt rank of
    circuit_operator_schmidt_rank across that group is 1, so the unitary is a tensor product
    of one operation per group, whatever the gates look like (cx(0,1) twice leaves qubits 0
    and 1 independent although the gates connect them, which the wiring-based
    circuit_components cannot see). Returns ``factors`` (sorted qubit groups, ordered by lowest
    member, idle qubits as singletons), ``entangling_cuts`` (rank above 1 for the singleton
    versus the rest) and ``independent`` (more than one factor). Exact linear algebra; shots,
    seed and noise are ignored; no simulator, no hardware."""
    meta, _ = circuits._plan(request)
    n = meta["qubits"]
    if n < 2 or n > MAX_ORDER_QUBITS:
        raise ValueError(f"unitary factors need 2 to {MAX_ORDER_QUBITS} declared qubits")
    product: list[frozenset[int]] = []
    for mask in range(1, 2 ** n - 1):
        side = [q for q in range(n) if mask >> q & 1]
        if circuit_operator_schmidt_rank(request, side)["operator_schmidt_rank"] == 1:
            product.append(frozenset(side))
    full = frozenset(range(n))
    factors = []
    for q in range(n):
        block = full
        for s in product:
            if q in s:
                block &= s
        factors.append(sorted(block))
    factors = sorted({tuple(f) for f in factors})
    factors = [list(f) for f in sorted(factors)]
    entangled = [q for q in range(n)
                 if circuit_operator_schmidt_rank(request, [q])["operator_schmidt_rank"] > 1]
    return {"qubits": n, "factors": factors, "independent": len(factors) > 1,
            "entangling_qubits": entangled, "cuts_checked": 2 ** n - 2,
            "note": "Exact operator Schmidt rank of every cut; a group of rank 1 is an "
                    "independent tensor factor. No simulator, no hardware."}


def circuit_as_pauli(request: dict[str, Any]) -> dict[str, Any]:
    """Decide whether the circuit's unitary is a single Pauli string times a global phase.

    At most 4 declared qubits. ``U = c * P`` with ``P`` a Pauli string and ``|c| = 1``. When it
    is, returns the label (qubit 0 first, ``"ZX"`` = Z on qubit 0, X on qubit 1), the exact
    coefficient ``c`` (real and imaginary parts) and its phase in radians; for example ``h z h``
    is ``X``, ``x`` then ``y`` is ``-i*Z``. Otherwise ``pauli`` is null and ``best_weight`` says how much
    of the unitary the closest Pauli string explains (1 means exactly Pauli). Shots, seed and
    readout noise are ignored; exact linear algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"Pauli check supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    best = ("", 0.0, 0j)
    for code in range(4 ** n):
        label = "".join("IXYZ"[(code >> (2 * q)) & 3] for q in range(n))
        flip = sum(1 << q for q, s in enumerate(label) if s in "XY")
        trace = 0j
        for r in range(size):
            phase = 1 + 0j
            for q, s in enumerate(label):
                bit = (r >> q) & 1
                if s == "Z" and bit:
                    phase = -phase
                elif s == "Y":
                    phase *= -1j if bit else 1j
            trace += phase * cols[r ^ flip][r]
        coeff = trace / size
        weight = abs(coeff) ** 2
        if weight > best[1] + 1e-12:
            best = (label, weight, coeff)
    label, weight, coeff = best
    is_pauli = weight > 1 - 1e-9
    out: dict[str, Any] = {"qubits": n, "gate_count": len(ins), "is_pauli": is_pauli,
                           "best_weight": round(weight, 12) + 0.0,
                           "pauli": label if is_pauli else None}
    if is_pauli:
        out["coefficient"] = {"real": round(coeff.real, 12) + 0.0,
                              "imag": round(coeff.imag, 12) + 0.0}
        out["phase_radians"] = round(cmath.phase(coeff), 12) + 0.0
    out["note"] = ("Exact unitary against every Pauli string, qubit 0 first; ties go to the "
                   "first label in I,X,Y,Z order. No simulator, no hardware.")
    return out


def circuit_transition_amplitude(request: dict[str, Any], input_bits: str,
                                 output_bits: str) -> dict[str, Any]:
    """Exact amplitude and probability of going from basis state ``input_bits`` to ``output_bits``.

    1 to 8 declared qubits. Both strings have one ``0``/``1`` per qubit, written like
    simulation counts (rightmost character is qubit 0). Returns ``<output|U|input>`` (real and
    imaginary parts, phase in radians) and its probability ``|amplitude|^2``. Unlike
    circuit_exact_probabilities it does not have to start from all zeros, so it answers
    "where does |01> go?" directly. Shots, seed and readout noise are ignored; exact state
    vector, no sampling, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > 8:
        raise ValueError("transition amplitude supports at most 8 declared qubits")
    for name, bits in (("input_bits", input_bits), ("output_bits", output_bits)):
        if not isinstance(bits, str) or len(bits) != n or set(bits) - {"0", "1"}:
            raise ValueError(f"{name} must be a string of exactly {n} characters, each 0 or 1")
    vec = [0j] * 2 ** n
    vec[int(input_bits, 2)] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    amp = vec[int(output_bits, 2)]
    prob = min(1.0, abs(amp) ** 2)
    out: dict[str, Any] = {"qubits": n, "gate_count": len(ins), "input_bits": input_bits,
                           "output_bits": output_bits,
                           "amplitude": {"real": round(amp.real, 12) + 0.0,
                                         "imag": round(amp.imag, 12) + 0.0},
                           "probability": round(prob, 12) + 0.0}
    if prob > 1e-12:
        out["phase_radians"] = round(cmath.phase(amp), 12) + 0.0
    out["note"] = ("Exact state vector from the chosen basis state, rightmost bit is qubit 0; "
                   "no sampling, no hardware.")
    return out


def circuit_pauli_spectrum(request: dict[str, Any]) -> dict[str, Any]:
    """Expand the circuit's unitary in the Pauli basis and report how many terms it needs.

    At most 4 declared qubits. ``U = sum_P c_P P`` over Pauli strings; each term's weight is
    ``|c_P|^2`` (the weights add up to 1 and ignore the global phase). A Pauli gate gives one
    term, H gives two (X and Z), CX gives four. Labels list qubit 0 first (``"ZX"`` = Z on qubit
    0, X on qubit 1). Returns the number of terms above 1e-9, the largest Pauli weight (qubits
    acted on non-trivially) among them, and the 16 heaviest terms in a stable order (weight
    descending, then label). Shots, seed and readout noise are ignored; exact linear algebra,
    no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"Pauli spectrum supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    terms = []
    for code in range(4 ** n):
        label = "".join("IXYZ"[(code >> (2 * q)) & 3] for q in range(n))
        flip = sum(1 << q for q, s in enumerate(label) if s in "XY")
        trace = 0j
        for r in range(size):
            phase = 1 + 0j
            for q, s in enumerate(label):
                bit = (r >> q) & 1
                if s == "Z" and bit:
                    phase = -phase
                elif s == "Y":
                    phase *= -1j if bit else 1j
            trace += phase * cols[r ^ flip][r]
        weight = abs(trace / size) ** 2
        if weight > 1e-18:
            terms.append((label, weight))
    terms.sort(key=lambda t: (-round(t[1], 12), t[0]))
    return {"qubits": n, "gate_count": len(ins), "term_count": len(terms),
            "max_pauli_weight": max(sum(s != "I" for s in lab) for lab, _ in terms),
            "terms": [{"pauli": lab, "weight": round(w, 12) + 0.0} for lab, w in terms[:16]],
            "terms_truncated": len(terms) > 16,
            "note": "Exact unitary in the Pauli basis, qubit 0 first; weights |c|^2 sum to 1 and "
                    "ignore global phase. No simulator, no hardware."}


def circuit_stabilizer_renyi(request: dict[str, Any]) -> dict[str, Any]:
    """Measure how far the ideal output state is from a stabilizer state (its "magic").

    At most 4 declared qubits. Uses the stabilizer 2-Renyi entropy
    ``M2 = -log2( sum_P <P>^4 / 2^n )`` over all 4^n Pauli strings on the state the circuit
    prepares from |0...0>. M2 is 0 for stabilizer states (any Clifford circuit output: H, S, CX,
    Paulis...) and grows with non-Clifford content (one T on |+> gives log2(4/3) = 0.415). Also
    returns ``nonzero_paulis`` (strings with |<P>| above 1e-9, 2^n for a stabilizer state) and
    ``is_stabilizer``. Exact local linear algebra on the state vector; shots, seed and readout
    noise are ignored; no simulator, no hardware. A descriptive resource measure, not a
    statement about hardware performance."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"stabilizer Renyi entropy supports at most {MAX_ORDER_QUBITS} "
                         "declared qubits")
    size = 2 ** n
    vec = [0j] * size
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    total, nonzero = 0.0, 0
    for code in range(4 ** n):
        label = [(code >> (2 * q)) & 3 for q in range(n)]  # 0 I, 1 X, 2 Y, 3 Z per qubit
        flip = sum(1 << q for q, s in enumerate(label) if s in (1, 2))
        value = 0j
        for r in range(size):
            phase = 1 + 0j
            for q, s in enumerate(label):
                bit = (r >> q) & 1
                if s == 3 and bit:
                    phase = -phase
                elif s == 2:
                    phase *= -1j if bit else 1j
            value += vec[r ^ flip].conjugate() * phase * vec[r]
        exp = value.real
        if abs(exp) > 1e-9:
            nonzero += 1
        total += exp ** 4
    m2 = max(0.0, -log2(total / size))
    return {"qubits": n, "gate_count": len(ins), "m2": round(m2, 12) + 0.0,
            "nonzero_paulis": nonzero, "is_stabilizer": m2 < 1e-9,
            "note": "Stabilizer 2-Renyi entropy of the ideal output state from |0...0>; 0 for "
                    "stabilizer states. Exact, descriptive, no simulator, no hardware."}


def _two_qubit_linear_entropy(ins: list) -> float:
    """``E(U) = 1 - sum(l_i^2)`` where ``l_i`` are the normalised operator Schmidt weights."""
    cols = _unitary(ins, 2)
    # Realignment: R[(r0, c0)][(r1, c1)] = U[r][c] with qubit 0 on the left factor.
    real = [[0j] * 4 for _ in range(4)]
    for c in range(4):
        for r in range(4):
            real[(r & 1) * 2 + (c & 1)][(r >> 1) * 2 + (c >> 1)] = cols[c][r]
    gram = [[sum(real[i][k] * real[j][k].conjugate() for k in range(4)) for j in range(4)]
            for i in range(4)]
    # sum sigma^4 = ||R R^dagger||_F^2 ; sum sigma^2 = 4 for a unitary.
    return 1.0 - sum(abs(x) ** 2 for row in gram for x in row) / 16.0


def circuit_entangling_power(request: dict[str, Any]) -> dict[str, Any]:
    """Entangling power of a two-qubit circuit (Zanardi): average entanglement it creates.

    Exactly 2 declared qubits. ``entangling_power`` is the Haar average, over random product
    input states, of the linear entropy of the output (0 for local circuits and SWAP; 2/9 for
    CX, CZ, iSWAP, the maximum for two qubits; 1/6 for sqrt(SWAP)). Computed from the operator
    Schmidt weights of the circuit and of the circuit preceded by SWAP. Global phase is
    ignored. Exact linear algebra; shots, seed and readout noise are ignored; no simulator, no
    hardware. Descriptive, not a statement about hardware performance."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n != 2:
        raise ValueError("entangling power needs exactly 2 declared qubits")
    e_u = _two_qubit_linear_entropy(ins)
    e_us = _two_qubit_linear_entropy([("swap", (0, 1))] + list(ins))
    e_s = 0.75  # linear entropy of SWAP itself (rank 4, equal weights)
    power = max(0.0, (4.0 / 9.0) * (e_u + e_us - e_s))
    return {"qubits": n, "gate_count": len(ins),
            "entangling_power": round(power, 12) + 0.0,
            "max_entangling_power": round(2 / 9, 12), "can_entangle": power > 1e-9,
            "note": "Zanardi entangling power over Haar-random product inputs, exact unitary; "
                    "ignores global phase. No simulator, no hardware."}


def circuit_trace(request: dict[str, Any]) -> dict[str, Any]:
    """Trace of the circuit's unitary, as a global-phase-free magnitude.

    At most 4 declared qubits. ``trace_magnitude`` is ``|tr U|`` and ``normalized_trace`` is
    ``|tr U| / 2^n`` (1.0 for the identity up to a phase, 0.0 when ``traceless``: the circuit
    has no component along the identity, as for H, X or Z). The
    process fidelity with the empty circuit is ``normalized_trace ** 2``. Shots, seed and
    readout noise are ignored; exact linear algebra, no simulator, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"trace supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    tr = abs(sum(cols[c][c] for c in range(size)))
    norm = min(1.0, tr / size)
    return {"qubits": n, "gate_count": len(ins),
            "trace_magnitude": round(tr, 12) + 0.0,
            "normalized_trace": round(norm, 12) + 0.0, "traceless": tr < 1e-9,
            "note": "Exact unitary, global phase ignored (magnitude only). No simulator, "
                    "no hardware."}


def circuit_equivalent_up_to_wires(first: dict[str, Any], second: dict[str, Any],
                                   relabel: str = "output") -> dict[str, Any]:
    """Decide whether two circuits agree up to a global phase and a relabeling of wires.

    Same number of qubits, at most 4. ``relabel="output"`` (default) permutes only the
    output wires, the final layout that routing leaves behind (CX then SWAP equals CX with
    crossed outputs); ``relabel="all"`` renames the qubits consistently on input and output
    (X on q0 equals X on q1). Searches every wire map; ``wire_map[q]`` is the qubit of the
    second circuit that plays the role of qubit ``q`` of the first (q0 is the right-hand
    bit, as in counts). Returns ``equivalent``, the lexicographically first ``wire_map`` (or
    null), ``identity_map`` (true when no relabeling is needed) and ``max_deviation`` of the
    best map. Exact linear algebra, tolerance 1e-9; no simulator, no hardware."""
    if relabel not in ("output", "all"):
        raise ValueError("relabel must be 'output' or 'all'")
    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    n = meta_a["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"wire comparison supports at most {MAX_ORDER_QUBITS} declared qubits")
    u, v = _unitary(ins_a, n), _unitary(ins_b, n)
    size = 2 ** n
    best_dev, found = None, None
    for perm in itertools.permutations(range(n)):
        rows = []
        for r in range(size):
            r2 = 0
            for q in range(n):
                if (r >> q) & 1:
                    r2 |= 1 << perm[q]
            rows.append(r2)
        cols = rows if relabel == "all" else range(size)
        w = [[v[cols[c]][rows[r]] for r in range(size)] for c in range(size)]
        c0, r0 = max(((abs(x), c, r) for c, col in enumerate(u) for r, x in enumerate(col)))[1:]
        ref, other = u[c0][r0], w[c0][r0]
        phase = other / ref if abs(ref) > 1e-12 else 0j
        if abs(abs(phase) - 1) > 1e-9:
            dev = max(abs(x - y) for cu, cw in zip(u, w) for x, y in zip(cu, cw))
        else:
            dev = max(abs(y - phase * x) for cu, cw in zip(u, w) for x, y in zip(cu, cw))
        if best_dev is None or dev < best_dev - 1e-12:
            best_dev = dev
        if dev < 1e-9 and found is None:
            found = list(perm)
    return {"qubits": n, "equivalent": found is not None, "wire_map": found,
            "identity_map": found == list(range(n)), "relabel": relabel,
            "max_deviation": round(best_dev, 12) + 0.0,
            "note": "Exact unitary comparison up to global phase and output-wire "
                    "relabeling; no simulator, no hardware."}


def circuit_restore_layout(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Append the SWAPs that undo the final layout of ``second`` so it equals ``first``.

    ``second`` is typically a routed or rewritten copy of ``first`` whose outputs ended on
    permuted wires (see circuit_equivalent_up_to_wires with relabel ``output``). Same number
    of qubits, at most 4. When such a permutation exists, returns ``equivalent`` true, the
    corrected ``request`` (``second`` plus at most qubits-1 SWAPs, settings of ``second``),
    the ``swaps`` added as qubit pairs and ``wire_map``; the result is checked with the exact
    circuit_equivalent (``verified`` true). With no permutation it returns ``equivalent``
    false and ``request`` null. Static rewrite plus exact linear algebra; no simulator, no
    hardware."""
    found = circuit_equivalent_up_to_wires(first, second, "output")
    n = found["qubits"]
    if not found["equivalent"]:
        return {"qubits": n, "equivalent": False, "request": None, "swaps": [],
                "wire_map": None, "verified": False,
                "note": "No permutation of the output wires makes the circuits equal. "
                        "No hardware."}
    _, ins_b = circuits._plan(second)

    def swaps_of(perm: list[int]) -> list[list[int]]:
        current, out = list(range(n)), []
        for i in range(n):
            j = current.index(perm[i])
            if j != i:
                current[i], current[j] = current[j], current[i]
                out.append([i, j])
        return out

    wire_map = found["wire_map"]
    inverse = [wire_map.index(i) for i in range(n)]
    options = []
    for perm in (wire_map, inverse):
        chain = swaps_of(perm)
        options += [chain, chain[::-1]]
    for chain in options:
        fixed = {**second, "gates": [{"gate": g, "qubits": list(w)} for g, w in ins_b]
                 + [{"gate": "swap", "qubits": pair} for pair in chain]}
        circuits._plan(fixed)
        if circuit_equivalent(first, fixed)["equivalent"]:
            return {"qubits": n, "equivalent": True, "request": fixed, "swaps": chain,
                    "wire_map": wire_map, "verified": True,
                    "note": "SWAPs appended to the second circuit; checked exactly "
                            "against the first. No hardware."}
    raise ValueError("could not express the wire map as SWAPs that restore the layout")


def circuit_eigenphases(request: dict[str, Any]) -> dict[str, Any]:
    """Eigenphases of the circuit's unitary: its spectrum on the unit circle.

    At most 4 declared qubits. ``eigenphases`` lists every eigenvalue phase in radians, in
    (-pi, pi], sorted ascending; ``distinct`` groups equal phases (within 1e-6) with their
    ``multiplicity``. The phases are those of the unitary as the gates define it, so a global
    phase shifts them all (Z gives 0 and pi; a phase-carrying gate such as rz shifts both). The
    gaps between phases do not depend on it. Shots, seed and readout noise are ignored; exact
    linear algebra with numpy, no simulator, no hardware."""
    import numpy as np

    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"eigenphases supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    matrix = np.array([[cols[c][r] for c in range(size)] for r in range(size)], dtype=complex)
    phases = []
    for value in np.linalg.eigvals(matrix):
        phase = float(np.angle(value))
        phases.append(cmath.pi if phase < -cmath.pi + 1e-9 else phase)
    phases.sort()
    distinct: list[dict[str, Any]] = []
    for phase in phases:
        if distinct and abs(phase - distinct[-1]["_last"]) < 1e-6:
            distinct[-1]["multiplicity"] += 1
            distinct[-1]["_last"] = phase
        else:
            distinct.append({"phase_radians": phase, "multiplicity": 1, "_last": phase})
    for item in distinct:
        item.pop("_last")
        item["phase_radians"] = round(item["phase_radians"], 9) + 0.0
    return {"qubits": n, "gate_count": len(ins),
            "eigenphases": [round(p, 9) + 0.0 for p in phases], "distinct": distinct,
            "note": "Exact unitary spectrum; phases include the gates' global phase, gaps do "
                    "not. No simulator, no hardware."}


def circuit_determinant(request: dict[str, Any]) -> dict[str, Any]:
    """Determinant of the circuit's unitary: it always has modulus 1, so only its phase matters.

    At most 4 declared qubits. ``determinant_phase_radians`` is the phase of det U in
    (-pi, pi]; ``special_unitary`` is true when det U = 1 (the gates as defined already lie in
    SU(2^n)); ``su_phase_radians`` is one global phase a (modulo 2*pi/2^n) such that
    e^{ia} U has determinant 1. The determinant is the product of the eigenvalues, so the phase
    is the sum of the eigenphases. Shots, seed and readout noise are ignored; exact linear
    algebra with numpy, no simulator, no hardware."""
    import numpy as np

    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"determinant supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    matrix = np.array([[cols[c][r] for c in range(size)] for r in range(size)], dtype=complex)
    det = complex(np.linalg.det(matrix))
    phase = cmath.phase(det)
    if phase < -cmath.pi + 1e-9:
        phase = cmath.pi
    special = abs(det - 1) < 1e-9
    if special:
        phase = 0.0
    return {"qubits": n, "gate_count": len(ins),
            "determinant_phase_radians": round(phase, 9) + 0.0,
            "special_unitary": special,
            "su_phase_radians": round(-phase / size, 9) + 0.0,
            "note": "Exact unitary determinant (modulus 1); phase includes the gates' global "
                    "phase. No simulator, no hardware."}


def circuit_sparsity(request: dict[str, Any]) -> dict[str, Any]:
    """How many basis states each basis input spreads to: sparsity of the circuit's unitary.

    At most 4 declared qubits. ``nonzero_entries`` counts matrix entries with modulus above
    1e-9; ``max_branching`` is the largest number of nonzero entries in one column (how many
    outcomes one basis input can reach); ``branching_inputs`` lists the basis inputs (q0 is the
    rightmost bit, as in measurement counts) that reach more than one outcome; ``monomial`` is true when every column and
    row has exactly one nonzero entry (a basis input always gives one basis output, as a
    permutation with phases, so measuring in the computational basis is deterministic).
    Shots, seed and readout noise are ignored; exact linear algebra with numpy, no simulator,
    no hardware."""
    import numpy as np

    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"sparsity supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    matrix = np.array([[cols[c][r] for c in range(size)] for r in range(size)], dtype=complex)
    mask = np.abs(matrix) > 1e-9
    per_col = mask.sum(axis=0)
    per_row = mask.sum(axis=1)
    nonzero = int(mask.sum())
    return {"qubits": n, "gate_count": len(ins), "dimension": size,
            "nonzero_entries": nonzero,
            "density": round(nonzero / (size * size), 9),
            "max_branching": int(per_col.max()),
            "branching_inputs": [format(c, f"0{n}b") for c in range(size) if per_col[c] > 1],
            "monomial": bool((per_col == 1).all() and (per_row == 1).all()),
            "note": "Exact unitary sparsity; q0 is the rightmost bit. No simulator, no hardware."}


def circuit_flatness(request: dict[str, Any]) -> dict[str, Any]:
    """Which basis inputs the circuit turns into a uniform superposition (the opposite of sparse).

    At most 4 declared qubits. For every basis input (q0 is the rightmost bit) the output
    probabilities are the squared moduli of one unitary column; ``uniform_inputs`` lists the
    inputs whose column is flat (every outcome has probability 1/2^n, within 1e-9);
    ``flat`` is true when all inputs are uniform (a Hadamard-type matrix: the circuit is
    maximally mixing in the computational basis, so a readout says nothing about the input);
    ``min_probability`` and ``max_probability`` are the extreme outcome probabilities over all
    inputs. Shots, seed and readout noise are ignored; exact linear algebra with numpy, no
    simulator, no hardware."""
    import numpy as np

    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"flatness supports at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    probs = np.abs(np.array([[cols[c][r] for c in range(size)] for r in range(size)],
                            dtype=complex)) ** 2
    target = 1.0 / size
    uniform = [format(c, f"0{n}b") for c in range(size)
               if bool((np.abs(probs[:, c] - target) < 1e-9).all())]
    return {"qubits": n, "gate_count": len(ins), "dimension": size,
            "uniform_probability": round(target, 9),
            "uniform_inputs": uniform,
            "flat": len(uniform) == size,
            "min_probability": round(float(probs.min()), 9) + 0.0,
            "max_probability": round(float(probs.max()), 9) + 0.0,
            "note": "Exact unitary flatness; q0 is the rightmost bit. No simulator, no hardware."}


def circuit_input_collisions(request: dict[str, Any]) -> dict[str, Any]:
    """Which basis inputs a computational-basis readout cannot tell apart.

    At most 4 declared qubits. Two basis inputs (written like simulation counts: the
    rightmost character is qubit 0) collide when the
    circuit gives them the same outcome probabilities (within 1e-9), so no number of shots
    can separate them by measuring in the computational basis. ``groups`` lists only the
    colliding groups (two or more inputs), ``distinguishable_classes`` counts the classes of
    inputs with distinct distributions, and ``injective`` is true when every input has its own
    distribution (the readout statistics reveal the input). Shots, seed and readout noise are
    ignored; exact linear algebra with numpy, no simulator, no hardware."""
    import numpy as np

    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"input collisions support at most {MAX_ORDER_QUBITS} declared qubits")
    size = 2 ** n
    cols = _unitary(ins, n)
    probs = np.abs(np.array([[cols[c][r] for c in range(size)] for r in range(size)],
                            dtype=complex)) ** 2
    classes: list[list[int]] = []
    for c in range(size):
        for cls in classes:
            if bool((np.abs(probs[:, cls[0]] - probs[:, c]) < 1e-9).all()):
                cls.append(c)
                break
        else:
            classes.append([c])
    groups = [[format(c, f"0{n}b") for c in cls] for cls in classes if len(cls) > 1]
    return {"qubits": n, "gate_count": len(ins), "dimension": size,
            "groups": groups,
            "distinguishable_classes": len(classes),
            "injective": len(classes) == size,
            "note": "Exact unitary; rightmost bit is qubit 0; descriptive of the computational "
                    "readout only. No simulator, no hardware."}


def circuit_worst_case_distance(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Worst-case distance between two circuits: how wrong an approximate rewrite can be.

    At most 4 declared qubits, same width. ``distance`` is the operator-norm distance
    ``min over phi of ||U1 - e^{i phi} U2||`` (0 = equal up to a global phase, 2 = the largest
    possible): the largest error over every input state, where circuit_process_fidelity gives
    an average. ``phase_spread_radians`` is the smallest arc of the unit circle that holds all
    eigenphases of ``U2^dagger U1`` (distance = 2 sin(spread / 4)); ``equivalent`` is true when
    the distance is below 1e-9. Shots, seed and readout noise are ignored; exact linear
    algebra with numpy, no simulator, no hardware."""
    import numpy as np

    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    n = meta_a["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    if n > MAX_ORDER_QUBITS:
        raise ValueError(f"worst-case distance supports at most {MAX_ORDER_QUBITS} "
                         "declared qubits")
    size = 2 ** n
    ua, ub = _unitary(ins_a, n), _unitary(ins_b, n)
    ma = np.array([[ua[c][r] for c in range(size)] for r in range(size)], dtype=complex)
    mb = np.array([[ub[c][r] for c in range(size)] for r in range(size)], dtype=complex)
    phases = sorted(float(np.angle(v)) for v in np.linalg.eigvals(mb.conj().T @ ma))
    gaps = [phases[i + 1] - phases[i] for i in range(size - 1)]
    gaps.append(phases[0] + 2 * cmath.pi - phases[-1])
    spread = 2 * cmath.pi - max(gaps)
    distance = 2 * np.sin(spread / 4)
    if distance < 1e-9:
        distance, spread = 0.0, 0.0
    return {"qubits": n, "gate_counts": {"first": len(ins_a), "second": len(ins_b)},
            "distance": round(float(distance), 9) + 0.0,
            "phase_spread_radians": round(float(spread), 9) + 0.0,
            "equivalent": bool(distance < 1e-9),
            "note": "Exact unitaries, global phase minimised; operator-norm (worst-case input) "
                    "distance, descriptive, not a hardware error rate. No simulator, "
                    "no hardware."}


def circuit_check_rewrite(original: dict[str, Any], rewrite: dict[str, Any],
                          tolerance: float = 0.0) -> dict[str, Any]:
    """Accept or reject a rewrite of a circuit against an explicit worst-case tolerance.

    At most 4 declared qubits, same width. ``tolerance`` is a finite number in [0, 2] in the
    units of circuit_worst_case_distance (operator-norm distance, global phase minimised).
    ``accepted`` is true when that distance is at most the tolerance (plus 1e-9 for rounding);
    ``margin`` is tolerance minus distance (negative when rejected); ``gates_saved`` is the
    original gate count minus the rewrite's (negative if the rewrite is longer). Exact linear
    algebra with numpy; descriptive, not a hardware error rate. No simulator, no hardware."""
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float))
            or not math.isfinite(tolerance) or not 0 <= tolerance <= 2):
        raise ValueError("tolerance must be a finite number between 0 and 2")
    measured = circuit_worst_case_distance(original, rewrite)
    distance = measured["distance"]
    counts = measured["gate_counts"]
    return {"qubits": measured["qubits"], "tolerance": float(tolerance), "distance": distance,
            "accepted": bool(distance <= tolerance + 1e-9),
            "margin": round(float(tolerance) - distance, 9) + 0.0,
            "gates_original": counts["first"], "gates_rewrite": counts["second"],
            "gates_saved": counts["first"] - counts["second"],
            "note": "Exact unitaries; the tolerance is the worst case over all inputs, "
                    "descriptive, not a hardware error rate. No simulator, no hardware."}


MAX_SHRINK_GATES = 24


def circuit_shrink(request: dict[str, Any],
                   tolerance: float = 0.0) -> dict[str, Any]:
    """Find a shorter rewrite of a circuit by dropping gates within a worst-case tolerance.

    At most 4 declared qubits and 24 gates. Greedy: at each step it removes the gate whose
    removal leaves the circuit closest to the ORIGINAL in the operator-norm distance of
    circuit_worst_case_distance (global phase minimised; ties: lowest position), while that
    distance stays at most ``tolerance`` (finite, 0 to 2, plus 1e-9 for rounding). Tolerance 0
    drops only gates that leave the unitary equal up to a global phase. Returns the shrunk
    ``request``, the ``removed`` gates with their original positions, ``kept`` indices,
    ``distance`` of the result to the original, ``next_removal`` (the cheapest removal the
    tolerance did not allow) and the gate counts. A heuristic, not the minimum: it can miss a
    shorter rewrite that needs several gates changed at once. Exact linear algebra with
    numpy; descriptive, not a hardware error rate. No simulator, no hardware."""
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float))
            or not math.isfinite(tolerance) or not 0 <= tolerance <= 2):
        raise ValueError("tolerance must be a finite number between 0 and 2")
    meta, ins = circuits._plan(request)
    if meta["qubits"] > MAX_ORDER_QUBITS:
        raise ValueError(f"shrink supports at most {MAX_ORDER_QUBITS} declared qubits")
    if len(ins) > MAX_SHRINK_GATES:
        raise ValueError(f"shrink supports at most {MAX_SHRINK_GATES} gates")

    def as_request(items):
        return {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in items]}

    original = as_request(ins)
    current = list(enumerate(ins))
    removed, distance, next_removal = [], 0.0, None
    while current:
        best = None
        for pos in range(len(current)):
            rest = current[:pos] + current[pos + 1:]
            d = circuit_worst_case_distance(
                original, as_request([item for _, item in rest]))["distance"]
            if best is None or d < best[0] - 1e-12:
                best = (d, pos)
        if best[0] > tolerance + 1e-9:
            next_removal = {"index": current[best[1]][0], "distance": best[0]}
            break
        distance = best[0]
        index, (gate, wires) = current.pop(best[1])
        removed.append({"index": index, "gate": {"gate": gate, "qubits": list(wires)}})
    return {"qubits": meta["qubits"], "tolerance": float(tolerance),
            "request": as_request([item for _, item in current]),
            "removed": removed, "kept": [i for i, _ in current],
            "distance": distance, "next_removal": next_removal,
            "gates_before": len(ins), "gates_after": len(current),
            "note": "Greedy removal against the original exact unitary, worst case over all "
                    "inputs, descriptive, not a hardware error rate. No simulator, "
                    "no hardware."}


_FUSE_TARGETS = ("x", "y", "z", "h", "s", "sdg", "t", "tdg")


def _fuse_run(gates: list[str]) -> str | None:
    """Name of the single gate (or "" for nothing) a run of 1-qubit gates equals up to phase."""
    product = ((1 + 0j, 0j), (0j, 1 + 0j))
    for gate in gates:  # later gates multiply on the left
        m = _ONE_QUBIT[gate]
        product = tuple(tuple(sum(m[r][k] * product[k][c] for k in range(2))
                              for c in range(2)) for r in range(2))
    for name in ("",) + _FUSE_TARGETS:
        target = ((1, 0), (0, 1)) if name == "" else _ONE_QUBIT[name]
        overlap = sum(complex(target[r][c]).conjugate() * product[r][c]
                      for r in range(2) for c in range(2))
        if abs(abs(overlap) - 2) < 1e-9:
            return name
    return None


def circuit_fuse_single_qubit(request: dict[str, Any]) -> dict[str, Any]:
    """Fuse runs of 1-qubit gates on one wire into the single gate they equal (or nothing).

    A run is two or more consecutive 1-qubit gates on a wire with no 2- or 3-qubit gate on that
    wire in between. The run is multiplied exactly; when it equals, up to a global phase, the
    identity or one of x, y, z, h, s, sdg, t, tdg, it is replaced by that gate (or dropped) at
    the position of its last gate. Runs that equal none of them are left alone and listed in
    ``unfused``. Catches what circuit_simplify's inverse pairs miss, e.g. t t t t -> z or
    s t tdg -> s. Returns the rewritten ``request`` (same shots, seed and noise), ``fused``
    (run positions, original gates, replacement), ``unfused`` and the gate counts. Up to a
    global phase, which no measurement sees. Pure arithmetic on 2x2 matrices: no simulator,
    no hardware."""
    meta, ins = circuits._plan(request)
    open_runs: dict[int, list[int]] = {}
    runs: list[list[int]] = []

    def close(wire):
        run = open_runs.pop(wire, None)
        if run and len(run) >= 2:
            runs.append(run)

    for index, (gate, wires) in enumerate(ins):
        if len(wires) == 1:
            open_runs.setdefault(wires[0], []).append(index)
        else:
            for wire in wires:
                close(wire)
    for wire in list(open_runs):
        close(wire)
    runs.sort(key=lambda run: run[0])
    fused, unfused, drop, put = [], [], set(), {}
    for run in runs:
        names = [ins[i][0] for i in run]
        replacement = _fuse_run(names)
        wire = ins[run[0]][1][0]
        entry = {"qubit": wire, "positions": run, "gates": names}
        if replacement is None:
            unfused.append(entry)
            continue
        drop.update(run)
        if replacement:
            put[run[-1]] = (replacement, (wire,))
        fused.append({**entry, "replacement": replacement or None})
    kept = []
    for index, item in enumerate(ins):
        if index in put:
            kept.append(put[index])
        elif index not in drop:
            kept.append(item)
    return {"qubits": meta["qubits"],
            "request": {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in kept]},
            "fused": fused, "unfused": unfused,
            "gates_before": len(ins), "gates_after": len(kept),
            "note": "Runs of 1-qubit gates multiplied exactly, equal up to a global phase. "
                    "No simulator, no hardware."}


def circuit_duration(request: dict[str, Any],
                     durations: dict[str, StrictFloat | StrictInt],
                     coherence_time: StrictFloat | StrictInt | None = None) -> dict[str, Any]:
    """Schedule the circuit ASAP with a duration per gate kind you supply (any one time unit).

    ``durations`` must give a positive finite number for every gate kind the circuit uses (none
    is guessed; booleans refused; extra kinds are ignored). Each gate starts when the last gate
    on any of its qubits ends. Returns ``makespan`` (total time), ``schedule`` (per gate
    position: ``start``, ``end``), ``per_qubit`` (``busy``, ``idle`` up to the makespan and
    ``idle_share``) and ``critical_path`` (gate positions of one chain whose durations add up to
    the makespan, lowest-index ties). With ``coherence_time`` (positive, same unit) it also gives
    ``makespan_over_coherence``, ``within_coherence`` (makespan < coherence_time) and the qubits
    whose total idle time alone reaches it. Unlike circuit_layers the weights are real times, so
    a slow two-qubit gate can move the critical path. A planning figure from the numbers you
    pass: no noise model, nothing is simulated, no hardware."""
    meta, ins = circuits._plan(request)

    def positive(value, name):
        if (type(value) not in (int, float) or value != value or value <= 0
                or value == float("inf")):
            raise ValueError(f"{name} must be a positive finite number")
        return float(value)

    if not isinstance(durations, dict):
        raise ValueError("durations must be an object of gate kind to time")
    used = sorted({gate for gate, _ in ins})
    missing = [gate for gate in used if gate not in durations]
    if missing:
        raise ValueError(f"durations is missing gate kinds: {', '.join(missing)}")
    cost = {gate: positive(durations[gate], f"duration of {gate}") for gate in used}
    if coherence_time is not None:
        coherence_time = positive(coherence_time, "coherence_time")
    ready = [0.0] * meta["qubits"]
    busy = [0.0] * meta["qubits"]
    last_gate = [None] * meta["qubits"]
    schedule, before = [], []
    for index, (gate, wires) in enumerate(ins):
        start = max(ready[w] for w in wires)
        end = start + cost[gate]
        before.append([last_gate[w] for w in wires if ready[w] == start
                       and last_gate[w] is not None])
        for w in wires:
            ready[w] = end
            busy[w] += cost[gate]
            last_gate[w] = index
        schedule.append({"index": index, "gate": gate, "qubits": list(wires),
                         "start": round(start, 9), "end": round(end, 9)})
    makespan = max(ready, default=0.0)
    path: list[int] = []
    if ins:
        current = min(i for i, row in enumerate(schedule)
                      if abs(row["end"] - makespan) < 1e-9)
        path.append(current)
        while before[current]:
            current = min(before[current])
            path.append(current)
        path.reverse()
    per_qubit = [{"qubit": q, "busy": round(busy[q], 9),
                  "idle": round(makespan - busy[q], 9),
                  "idle_share": round((makespan - busy[q]) / makespan, 9) if makespan else 0.0}
                 for q in range(meta["qubits"])]
    out = {"makespan": round(makespan, 9), "schedule": schedule, "per_qubit": per_qubit,
           "critical_path": path,
           "note": "ASAP schedule from the gate times you supply; no noise model, nothing "
                   "simulated, no hardware."}
    if coherence_time is not None:
        out["makespan_over_coherence"] = round(makespan / coherence_time, 9)
        out["within_coherence"] = makespan < coherence_time
        out["idle_exceeds_coherence"] = [row["qubit"] for row in per_qubit
                                         if row["idle"] >= coherence_time]
    return out


def circuit_dependencies(request: dict[str, Any]) -> dict[str, Any]:
    """Explicit gate dependency graph: which gate must wait for which, and over which qubits.

    A gate depends directly on the previous gate that touches each of its qubits. Returns per
    gate position ``after`` (direct predecessors, each with the shared ``via`` qubits, ordered by
    position), ``roots`` (gates with no predecessor), ``leaves`` (gates nothing depends on),
    ``edges`` (number of distinct predecessor links) and ``unrelated_to`` per gate: the other
    positions it neither precedes nor follows, i.e. gates it may be reordered or run in parallel
    with (transitive closure; whether a swap is also exact is circuit_commute's question).
    Structural only: nothing is simulated, no hardware."""
    meta, ins = circuits._plan(request)
    last: list[int | None] = [None] * meta["qubits"]
    after: list[dict[int, list[int]]] = []
    for index, (_, wires) in enumerate(ins):
        links: dict[int, list[int]] = {}
        for w in wires:
            if last[w] is not None:
                links.setdefault(last[w], []).append(w)
        after.append(links)
        for w in wires:
            last[w] = index
    ancestors: list[set[int]] = []
    for links in after:
        seen: set[int] = set()
        for pred in links:
            seen |= ancestors[pred] | {pred}
        ancestors.append(seen)
    has_successor = {pred for links in after for pred in links}
    gates = []
    for index, (gate, wires) in enumerate(ins):
        related = ancestors[index] | {j for j in range(len(ins)) if index in ancestors[j]}
        gates.append({"index": index, "gate": gate, "qubits": list(wires),
                      "after": [{"gate": pred, "via": sorted(via)}
                                for pred, via in sorted(after[index].items())],
                      "unrelated_to": [j for j in range(len(ins))
                                       if j != index and j not in related]})
    return {"gates": gates,
            "roots": [i for i, links in enumerate(after) if not links],
            "leaves": [i for i in range(len(ins)) if i not in has_successor],
            "edges": sum(len(links) for links in after),
            "note": "Direct dependencies by shared qubits; structural only, nothing simulated, "
                    "no hardware."}


def circuit_soft_dependencies(request: dict[str, Any]) -> dict[str, Any]:
    """Find consecutive gates that share a qubit yet can still swap places.

    circuit_dependencies orders gates by shared qubits, which over-states the constraint: two
    neighbouring gates such as cx(0,1) cx(0,2) (same control) commute. For every pair of gates at
    positions ``i`` and ``i + 1`` that share a qubit, runs the exact circuit_commute algebra and
    returns it in ``soft`` when ``swap_equivalent`` (with ``exact`` true when AB = BA, false when
    only a global phase differs) or in ``hard`` when swapping would change the circuit. ``checked``
    counts the pairs examined (pairs on disjoint qubits are always swappable and are not listed).
    Use circuit_move_gate to apply one. Static algebra; nothing simulated, no hardware."""
    _, ins = circuits._plan(request)
    soft: list[dict[str, Any]] = []
    hard: list[dict[str, Any]] = []
    for i in range(len(ins) - 1):
        if not set(ins[i][1]) & set(ins[i + 1][1]):
            continue
        verdict = circuit_commute(request, i, i + 1)
        row = {"first": i, "second": i + 1, "gates": [ins[i][0], ins[i + 1][0]]}
        if verdict["swap_equivalent"]:
            soft.append({**row, "exact": verdict["commute"]})
        else:
            hard.append(row)
    return {"soft": soft, "hard": hard, "checked": len(soft) + len(hard),
            "note": "Adjacent pairs sharing a qubit, decided by exact two-gate algebra; structural, "
                    "nothing simulated, no hardware."}


def circuit_reorder(request: dict[str, Any], order: list[int]) -> dict[str, Any]:
    """Apply a whole new gate order if every pair it inverts can swap places.

    ``order`` is a permutation of the gate positions: ``order[k]`` is the original position of
    the gate that should end up at position ``k``. Every pair of gates whose relative order
    changes is checked with circuit_commute (exact two-gate algebra; pairs on disjoint qubits
    are always swappable). Returns ``equivalent`` (all inverted pairs swap, so the new circuit
    equals the original up to a global phase), ``exact`` (every inverted pair commutes exactly),
    ``inverted`` (the number of pairs whose order changed), ``blocking`` (inverted pairs that do
    not swap) and the rewritten ``request``; when something blocks, ``request`` is the unchanged
    input. Use it to take a schedule from circuit_dependencies or circuit_soft_dependencies in
    one step instead of many circuit_move_gate calls. Static algebra; no hardware."""
    _, ins = circuits._plan(request)
    n = len(ins)
    if (not isinstance(order, list) or len(order) != n
            or any(type(v) is not int for v in order) or sorted(order) != list(range(n))):
        raise ValueError(f"order must be a permutation of the gate positions 0..{n - 1}")
    place = {original: new for new, original in enumerate(order)}
    inverted = exact = 0
    blocking: list[dict[str, Any]] = []
    all_exact = True
    for i in range(n):
        for j in range(i + 1, n):
            if place[i] < place[j] or not set(ins[i][1]) & set(ins[j][1]):
                continue
            inverted += 1
            verdict = circuit_commute(request, i, j)
            if not verdict["swap_equivalent"]:
                blocking.append({"first": i, "second": j, "gates": [ins[i][0], ins[j][0]]})
            all_exact = all_exact and verdict["commute"]
    if blocking:
        return {"equivalent": False, "exact": False, "inverted": inverted, "blocking": blocking,
                "request": request,
                "note": "Some inverted pairs do not commute; circuit unchanged. No hardware."}
    rewritten = {**request, "gates": [{"gate": ins[i][0], "qubits": list(ins[i][1])}
                                      for i in order]}
    circuits._plan(rewritten)
    return {"equivalent": True, "exact": all_exact, "inverted": inverted, "blocking": [],
            "request": rewritten,
            "note": "Same circuit up to a global phase when exact is false. No hardware."}


def circuit_reorder_duration(request: dict[str, Any], order: list[int],
                             durations: dict[str, StrictFloat | StrictInt]) -> dict[str, Any]:
    """Tell how much total time a gate reordering saves, only if the reordering is valid.

    Applies ``order`` as circuit_reorder does (``order[k]`` = original position of the gate that
    ends at k, every inverted pair must swap) and, when it is equivalent, schedules both
    circuits ASAP with the gate times you supply (as circuit_duration). Returns ``equivalent``,
    ``blocking``, ``makespan_before``, ``makespan_after``, ``saved`` (before - after, negative
    if the new order is slower) and the rewritten ``request``. When something blocks, the
    makespans are null and the circuit is unchanged. Commuting gates on a shared qubit can be
    scheduled in either order, so the order can change the total time. Planning figure: no
    noise model, nothing is simulated, no hardware."""
    moved = circuit_reorder(request, order)
    before = circuit_duration(request, durations)["makespan"]
    if not moved["equivalent"]:
        return {"equivalent": False, "blocking": moved["blocking"], "makespan_before": before,
                "makespan_after": None, "saved": None, "request": request,
                "note": "Some inverted pairs do not commute; circuit unchanged. No hardware."}
    after = circuit_duration(moved["request"], durations)["makespan"]
    return {"equivalent": True, "blocking": [], "makespan_before": before,
            "makespan_after": after, "saved": round(before - after, 9),
            "request": moved["request"],
            "note": "ASAP times from the gate durations you supply; same circuit up to a "
                    "global phase. No hardware."}


def circuit_shorten_order(request: dict[str, Any],
                          durations: dict[str, StrictFloat | StrictInt]) -> dict[str, Any]:
    """Find a faster gate order on its own, using only swaps that keep the circuit equivalent.

    Greedy search: passes over neighbouring gates that share a qubit; a pair is swapped when
    circuit_commute says the swap is equivalent (exact algebra) and the ASAP makespan with your
    gate ``durations`` (as circuit_duration) strictly drops. Stops when a pass changes nothing
    (at most 64 passes). Returns ``makespan_before``, ``makespan_after``, ``saved``, ``swaps``
    (each ``first``/``second`` positions in the circuit at that moment and the gates), ``improved``
    and the rewritten ``request`` (unchanged when nothing helps). Greedy: it can stop at a local
    optimum, so ``saved`` 0 does not prove no faster order exists (try circuit_reorder_duration
    with your own order). Planning figure: no noise model, nothing simulated, no hardware."""
    _, ins = circuits._plan(request)
    current = request
    best = circuit_duration(current, durations)["makespan"]
    before = best
    swaps: list[dict[str, Any]] = []
    for _ in range(64):
        changed = False
        _, ins = circuits._plan(current)
        for i in range(len(ins) - 1):
            if not set(ins[i][1]) & set(ins[i + 1][1]):
                continue
            if not circuit_commute(current, i, i + 1)["swap_equivalent"]:
                continue
            gates = [{"gate": g, "qubits": list(w)} for g, w in ins]
            gates[i], gates[i + 1] = gates[i + 1], gates[i]
            trial = {**current, "gates": gates}
            span = circuit_duration(trial, durations)["makespan"]
            if span < best:
                swaps.append({"first": i, "second": i + 1, "gates": [ins[i][0], ins[i + 1][0]]})
                current, best, changed = trial, span, True
                break
        if not changed:
            break
    return {"improved": bool(swaps), "makespan_before": before, "makespan_after": best,
            "saved": round(before - best, 9), "swaps": swaps, "request": current,
            "note": "Greedy search over equivalent neighbour swaps with the gate times you "
                    "supply; may stop at a local optimum. No hardware."}


DECOMPOSABLE = ("cz", "swap", "ccx")


def _decompose_gate(gate: str, wires: tuple[int, ...]) -> list[tuple[str, tuple[int, ...]]]:
    """Exact rewrite of cz, swap or ccx into h, t, tdg and cx (up to a global phase of 1)."""
    if gate == "cz":
        a, b = wires
        return [("h", (b,)), ("cx", (a, b)), ("h", (b,))]
    if gate == "swap":
        a, b = wires
        return [("cx", (a, b)), ("cx", (b, a)), ("cx", (a, b))]
    a, b, c = wires  # ccx: controls a and b, target c (standard 6-cx Toffoli)
    return [("h", (c,)), ("cx", (b, c)), ("tdg", (c,)), ("cx", (a, c)), ("t", (c,)),
            ("cx", (b, c)), ("tdg", (c,)), ("cx", (a, c)), ("t", (b,)), ("t", (c,)),
            ("h", (c,)), ("cx", (a, b)), ("t", (a,)), ("tdg", (b,)), ("cx", (a, b))]


def circuit_decompose(request: dict[str, Any], gates: list[str] | None = None,
                      verify: StrictBool = False) -> dict[str, Any]:
    """Rewrite cz, swap and ccx gates with h, t, tdg and cx only, without simulating anything.

    ``gates`` picks which of cz, swap, ccx to rewrite (distinct; default all three). cz becomes
    h cx h on the target, swap three alternating cx, ccx the standard 15-gate Toffoli (6 cx).
    Other gates are kept in place. Returns the rewritten ``request`` (same shots, seed and
    noise), ``decomposed`` (0-based original position, gate, number of gates it became), both
    gate counts and ``two_qubit_gates`` before and after, so a caller can see the cost of
    targeting a cx-only device. The result must still fit the 128-gate limit. With ``verify``
    true (at most 6 qubits touched by gates) it carries ``verified``: the exact circuit_equivalent comparison.
    A static rewrite, not a hardware transpilation: no routing, no optimisation."""
    chosen = DECOMPOSABLE if gates is None else gates
    if (not isinstance(chosen, (list, tuple)) or not chosen or
            len(set(chosen)) != len(chosen) or
            any(type(g) is not str or g not in DECOMPOSABLE for g in chosen)):
        raise ValueError(f"gates must be distinct names among {', '.join(DECOMPOSABLE)}")
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    _, instructions = circuits._plan(request)
    rewritten: list[tuple[str, tuple[int, ...]]] = []
    decomposed = []
    for index, (gate, wires) in enumerate(instructions):
        if gate in chosen:
            parts = _decompose_gate(gate, wires)
            decomposed.append({"index": index, "gate": gate, "became": len(parts)})
            rewritten.extend(parts)
        else:
            rewritten.append((gate, wires))
    result = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in rewritten]}
    circuits._plan(result)  # raises if the expansion exceeds the gate limit

    def _two_plus(items):
        return sum(len(w) > 1 for _, w in items)

    out = {"request": result, "decomposed": decomposed, "decomposed_gates": len(decomposed),
           "gate_count": {"before": len(instructions), "after": len(rewritten)},
           "two_qubit_gates": {"before": _two_plus(instructions), "after": _two_plus(rewritten)},
           "note": "Static rewrite into h, t, tdg and cx; no routing, no hardware."}
    if verify:
        out["verified"] = _verified_block(request, result)
    return out


def circuit_rebase_cz(request: dict[str, Any], verify: StrictBool = False) -> dict[str, Any]:
    """Rewrite every cx as h cz h on the target, so a circuit fits a cz-native device.

    The inverse direction of circuit_decompose's cz rule. Other gates stay in place. Returns
    the rewritten ``request``, ``rebased`` (number of cx rewritten), gate counts before and
    after and ``two_qubit_gates`` (unchanged: each cx becomes exactly one cz), plus
    ``verified`` (exact circuit_equivalent, at most 6 qubits touched by gates) when ``verify`` is true.
    Static rewrite: no routing, no optimisation, no hardware."""
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    _, instructions = circuits._plan(request)
    rewritten: list[tuple[str, tuple[int, ...]]] = []
    rebased = 0
    for gate, wires in instructions:
        if gate == "cx":
            a, b = wires
            rewritten.extend([("h", (b,)), ("cz", (a, b)), ("h", (b,))])
            rebased += 1
        else:
            rewritten.append((gate, wires))
    result = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in rewritten]}
    circuits._plan(result)  # raises if the expansion exceeds the gate limit

    def _two_plus(items):
        return sum(len(w) > 1 for _, w in items)

    out = {"request": result, "rebased": rebased,
           "gate_count": {"before": len(instructions), "after": len(rewritten)},
           "two_qubit_gates": {"before": _two_plus(instructions), "after": _two_plus(rewritten)},
           "note": "Static rewrite of cx into h cz h; no routing, no hardware."}
    if verify:
        out["verified"] = _verified_block(request, result)
    return out


_INSERTED_SWAP = "swap*"


def _route_without_restore(request: dict[str, Any], instructions: list, n: int,
                           check: dict[str, Any], max_swaps: int | None,
                           verify: bool) -> dict[str, Any]:
    """Greedy routing that leaves moved qubits in place and tracks the final layout."""
    pairs = {tuple(p) for p in check["coupling_pairs"]}
    adjacent: dict[int, list[int]] = {}
    for a, b in pairs:
        adjacent.setdefault(a, []).append(b)
        adjacent.setdefault(b, []).append(a)

    def linked(a: int, b: int) -> bool:
        return (min(a, b), max(a, b)) in pairs

    def path(src: int, dst: int) -> list[int]:
        prev, queue = {src: None}, [src]
        for cur in queue:
            for nxt in sorted(adjacent.get(cur, [])):
                if nxt not in prev:
                    prev[nxt] = cur
                    queue.append(nxt)
        out, cur = [], dst
        while cur is not None:
            out.append(cur)
            cur = prev[cur]
        return out[::-1]

    loc = list(range(n))  # loc[logical] = wire that holds it
    held = list(range(n))  # held[wire] = logical qubit on it
    routed: list[tuple[str, tuple[int, ...]]] = []
    swaps = 0
    for gate, wires in instructions:
        phys = [loc[w] for w in wires]
        if len(phys) == 3 and any(not linked(a, b) for i, a in enumerate(phys)
                                  for b in phys[i + 1:]):
            raise ValueError(f"{gate} on qubits {list(wires)} needs a fully connected triple")
        if len(phys) == 2 and not linked(*phys):
            hop = path(phys[0], phys[1])
            for i in range(len(hop) - 2):
                x, y = hop[i], hop[i + 1]
                routed.append(("swap", (x, y)))
                held[x], held[y] = held[y], held[x]
                loc[held[x]], loc[held[y]] = x, y
                swaps += 1
            phys = [loc[w] for w in wires]
        routed.append((gate, tuple(phys)))
    result = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in routed]}
    circuits._plan(result)
    out = {"request": result, "swaps_inserted": swaps, "cx_added": 3 * swaps,
           "gate_count": {"before": len(instructions), "after": len(routed)},
           "compatible_after": circuit_coupling_check(
               result, coupling_map=check["coupling_pairs"])["compatible"],
           "restore": False, "final_layout": loc,
           "note": "Greedy routing without restoring the layout: equivalent up to the "
                   "final_layout output relabeling (circuit_restore_layout undoes it); "
                   "not optimal, no hardware."}
    if max_swaps is not None:
        out["swap_budget"] = {"limit": max_swaps, "actual": swaps, "ok": swaps <= max_swaps}
    if verify:
        if n > MAX_ORDER_QUBITS:
            out["verified"] = {"equivalent": None, "skipped":
                               f"layout verification supports at most {MAX_ORDER_QUBITS} qubits"}
        else:
            found = circuit_equivalent_up_to_wires(request, result, "output")
            out["verified"] = {"equivalent": found["equivalent"] and found["wire_map"] == loc,
                               "equivalent_up_to_layout": found["equivalent"]}
    return out


def circuit_route(request: dict[str, Any],
                  coupling_map: list[list[StrictInt]] | None = None,
                  topology: str | None = None, verify: StrictBool = False,
                  share_swaps: StrictBool = False,
                  max_swaps: StrictInt | None = None,
                  restore: StrictBool = True) -> dict[str, Any]:
    """Insert SWAPs so every two-qubit gate acts on connected qubits of a coupling map.

    ``restore`` (default true) swaps each moved qubit back, so the output wires keep the
    input order. With ``restore`` false the qubits are left where the SWAPs put them: far fewer
    SWAPs, and the result gains ``final_layout`` (``final_layout[q]`` is the wire that holds
    logical qubit ``q`` at the end; q0 is the right-hand bit) and is equivalent only up to that
    output relabeling (``verify`` checks it at most 4 qubits; circuit_restore_layout appends the
    SWAPs that undo it). It cannot be combined with ``share_swaps``.

    ``max_swaps`` (an integer of 0 or more) is an optional budget of inserted SWAPs. It never
    changes the routing: the result gains ``swap_budget`` with ``limit``, ``actual`` (the
    ``swaps_inserted``) and ``ok``, so a routing that costs too much is flagged, not hidden.

    Give exactly one of ``coupling_map`` or ``topology`` (as circuit_coupling_check). Each
    gate on a pair that is not an edge moves its first qubit along a shortest path with SWAPs,
    applies the gate and moves it back, so the logical qubit order is unchanged and the result
    is equivalent to the input. Returns the routed ``request``, ``swaps_inserted``,
    ``cx_added`` (3 per SWAP), gate counts before and after and, with ``verify`` (exact
    circuit_equivalent, at most 6 qubits touched by gates), ``verified``. Gates on three qubits (ccx) must
    already be fully connected; an unreachable pair raises. Naive swap-and-restore, not an
    optimal router; no hardware. With ``share_swaps`` true, two adjacent SWAPs on the same
    pair (the restore of one gate and the approach of the next) cancel, which lowers
    ``swaps_inserted`` and ``cx_added``; the result stays equivalent."""
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    if share_swaps is not False and share_swaps is not True:
        raise ValueError("share_swaps must be true or false")
    if max_swaps is not None and (
            isinstance(max_swaps, bool) or not isinstance(max_swaps, int) or max_swaps < 0):
        raise ValueError("max_swaps must be an integer of 0 or more")
    if restore is not False and restore is not True:
        raise ValueError("restore must be true or false")
    if not restore and share_swaps:
        raise ValueError("share_swaps only applies with restore true")
    check = circuit_coupling_check(request, coupling_map=coupling_map, topology=topology)
    if check["unreachable_pairs"]:
        raise ValueError(f"unreachable pairs in the coupling map: {check['unreachable_pairs']}")
    paths = {tuple(d["pair"]): d["path"] for d in check["unsupported_distances"]}
    meta, instructions = circuits._plan(request)
    if not restore:
        return _route_without_restore(request, instructions, meta["qubits"], check,
                                      max_swaps, verify)
    routed: list[tuple[str, tuple[int, ...]]] = []
    swaps = 0
    for gate, wires in instructions:
        if len(wires) == 3 and any(
                [min(a, b), max(a, b)] not in check["coupling_pairs"]
                for i, a in enumerate(wires) for b in wires[i + 1:]):
            raise ValueError(f"{gate} on qubits {list(wires)} needs a fully connected triple")
        if len(wires) != 2 or (min(wires), max(wires)) not in paths:
            routed.append((gate, wires))
            continue
        a, b = wires
        path = paths[(min(a, b), max(a, b))]
        if path[0] != a:
            path = path[::-1]  # walk from the first qubit of the gate towards the second
        hops = [(path[i], path[i + 1]) for i in range(len(path) - 2)]
        routed.extend((_INSERTED_SWAP, hop) for hop in hops)
        routed.append((gate, (path[-2], b)))
        routed.extend((_INSERTED_SWAP, hop) for hop in reversed(hops))
        swaps += 2 * len(hops)
    merged: list[tuple[str, tuple[int, ...]]] = []
    for item in routed:
        # only SWAPs inserted here may cancel; the user's own swaps are never touched
        if (share_swaps and item[0] == _INSERTED_SWAP and merged
                and merged[-1][0] == _INSERTED_SWAP
                and sorted(merged[-1][1]) == sorted(item[1])):
            merged.pop()
            swaps -= 2
        else:
            merged.append(item)
    routed = [("swap" if g == _INSERTED_SWAP else g, w) for g, w in merged]
    result = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in routed]}
    circuits._plan(result)  # raises if the routed circuit exceeds the gate limit
    out = {"request": result, "swaps_inserted": swaps, "cx_added": 3 * swaps,
           "gate_count": {"before": len(instructions), "after": len(routed)},
           "compatible_after": circuit_coupling_check(
               result, coupling_map=check["coupling_pairs"])["compatible"],
           "note": "Naive swap-and-restore routing; not optimal, no hardware."}
    if max_swaps is not None:
        out["swap_budget"] = {"limit": max_swaps, "actual": swaps, "ok": swaps <= max_swaps}
    if verify:
        out["verified"] = _verified_block(request, result)
    return out


def circuit_best_layout(request: dict[str, Any],
                        coupling_map: list[list[StrictInt]] | None = None,
                        topology: str | None = None,
                        share_swaps: StrictBool = False,
                        restore: StrictBool = True) -> dict[str, Any]:
    """Choose which logical qubit goes on which physical qubit to need the fewest routing SWAPs.

    ``restore`` (default true) scores each layout with the swap-and-restore router; with false
    it scores them with circuit_route's ``restore=false`` (qubits left where the SWAPs put
    them), so the SWAP counts are those of that cheaper route (not combinable with share_swaps).

    Give exactly one of ``coupling_map`` or ``topology`` (as circuit_route). Tries every
    permutation of the declared qubits (at most 6, so at most 720), relabels the circuit as
    circuit_relabel does and routes it as circuit_route does, and keeps the one with the fewest
    ``swaps_inserted`` (ties: the first in lexicographic order, so the identity wins a tie).
    Layouts whose routing is impossible are skipped. Returns ``mapping`` (``mapping[i]`` is the
    new index of qubit ``i``), ``swaps_identity`` (no relabelling), ``swaps_best``, ``saved``,
    ``tried``, the relabelled ``request`` (not yet routed; pass it to circuit_route) and
    ``improved``. The relabelled circuit's result bits are permuted as in circuit_relabel.
    Exhaustive over layouts but using the naive router, so it is the best layout for that router,
    not a proof of a global optimum. Static: nothing simulated, no hardware."""
    if restore is not False and restore is not True:
        raise ValueError("restore must be true or false")
    if not restore and share_swaps:
        raise ValueError("share_swaps only applies with restore true")
    meta, _ = circuits._plan(request)
    n = meta["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"layout search supports at most {MAX_UNITARY_QUBITS} declared qubits")
    best: tuple[int, list[int]] | None = None
    identity_swaps: int | None = None
    tried = 0
    for perm in itertools.permutations(range(n)):
        mapping = list(perm)
        relabeled = circuit_relabel(request, mapping)["request"]
        try:
            swaps = circuit_route(relabeled, coupling_map=coupling_map, topology=topology,
                                  share_swaps=share_swaps, restore=restore)["swaps_inserted"]
        except ValueError:
            if tried == 0 and mapping == list(range(n)):
                # argument errors (both or neither of map/topology) must not be hidden
                circuit_coupling_check(request, coupling_map=coupling_map, topology=topology)
            continue
        tried += 1
        if identity_swaps is None and mapping == list(range(n)):
            identity_swaps = swaps
        if best is None or swaps < best[0]:
            best = (swaps, mapping)
    if best is None:
        raise ValueError("no layout can be routed on this coupling map")
    mapping = best[1]
    first = identity_swaps if identity_swaps is not None else best[0]
    return {"mapping": mapping, "swaps_identity": identity_swaps, "swaps_best": best[0],
            "saved": first - best[0], "tried": tried, "improved": best[0] < first,
            "request": circuit_relabel(request, mapping)["request"],
            "note": "Best layout for the naive swap-and-restore router; bits of the relabelled "
                    "result are permuted (circuit_relabel). No hardware."}


_DAGGER = {"s": "sdg", "sdg": "s", "t": "tdg", "tdg": "t"}


def circuit_inverse(request: dict[str, Any], verify: StrictBool = False) -> dict[str, Any]:
    """Return the inverse circuit: the gates in reverse order, s/t replaced by sdg/tdg.

    x, y, z, h, cx, cz, swap and ccx are their own inverse, so only the order changes for
    them; s, sdg, t and tdg swap with their dagger. Running the circuit and then its inverse
    returns every qubit to |0>, which is the compute-uncompute pattern. Returns the inverse
    ``request`` (same qubits, shots, seed and readout settings), ``gate_count`` and, with
    ``verify`` (exact circuit_equivalent of circuit followed by inverse against the empty
    circuit, at most 6 qubits touched by gates), ``verified``. Static rewrite: no simulator, no hardware."""
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    _, instructions = circuits._plan(request)
    inverted = [(_DAGGER.get(g, g), w) for g, w in reversed(instructions)]
    result = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in inverted]}
    out = {"request": result, "gate_count": len(inverted),
           "note": "Reverse order with s/t replaced by their dagger; no hardware."}
    if verify:
        both = {**request, "gates": [{"gate": g, "qubits": list(w)}
                                     for g, w in [*instructions, *inverted]]}
        circuits._plan(both)  # a doubled circuit may exceed the gate limit
        identity = _compare_on_active(both, {**request, "gates": []})
        if identity is None:
            out["verified"] = {"identity": None, "skipped":
                               f"exact verification supports at most {MAX_UNITARY_QUBITS} "
                               "active qubits"}
            return out
        out["verified"] = {"identity": identity["equivalent"],
                           "max_deviation": identity["max_deviation"]}
    return out


def circuit_mirror(request: dict[str, Any], verify: StrictBool = False) -> dict[str, Any]:
    """Build the mirror (compute-uncompute) benchmark of a circuit: gates, then their inverse.

    Ideally the mirror returns every qubit to |0>, so the only ideal outcome is all zeros and
    any other count in a later circuit_simulate (with noise or readout error) is error. Returns
    the mirror ``request`` (same qubits, shots, seed and readout settings), ``source_gates``,
    ``gate_count`` (twice the source), ``expected`` (the all-zero bit string, q0 on the left)
    and ``expected_index``. With ``verify`` the mirror is also checked exactly against the
    empty circuit (up to global phase, at most 6 touched qubits) and ``verified`` is added.
    The doubled circuit must fit the gate limit. Static rewrite: nothing is simulated, no hardware."""
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    metadata, instructions = circuits._plan(request)
    inverted = [(_DAGGER.get(g, g), w) for g, w in reversed(instructions)]
    both = {**request, "gates": [{"gate": g, "qubits": list(w)}
                                 for g, w in [*instructions, *inverted]]}
    circuits._plan(both)  # the doubled circuit may exceed the gate limit
    out = {"request": both, "source_gates": len(instructions),
           "gate_count": len(instructions) * 2,
           "expected": "0" * metadata["qubits"], "expected_index": 0,
           "note": "Gates then their inverse; ideal outcome all zeros; no hardware."}
    if verify:
        check = _compare_on_active(both, {**request, "gates": []}) if instructions else None
        if instructions and check is None:
            out["verified"] = {"identity": None, "skipped":
                               f"exact verification supports at most {MAX_UNITARY_QUBITS} "
                               "active qubits"}
        else:
            out["verified"] = {"identity": True if check is None else check["equivalent"],
                               "max_deviation": 0.0 if check is None else check["max_deviation"]}
    return out


def circuit_product_blocks(request: dict[str, Any]) -> dict[str, Any]:
    """Split the qubits into the finest blocks whose ideal output state is an exact product.

    Runs the ideal circuit on a local state vector (at most 6 declared qubits) and finds the
    finest partition of the qubits such that the output equals the tensor product of one pure
    state per block (a subset splits off exactly when its reduced state has purity 1). It tests
    whole subsets rather than qubit pairs as ``circuit_correlation_groups`` does, so it also
    certifies the factorization itself; on the examples checked both agree. Returns ``blocks`` (sorted qubit
    lists, ordered by lowest qubit), ``is_product`` (more than one block) and ``largest_block``.
    Shots, seed and readout noise are ignored. Not a measurement, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"product blocks need at most {MAX_UNITARY_QUBITS} declared qubits")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)

    def pure(subset: tuple[int, ...]) -> bool:
        other = [q for q in range(n) if q not in subset]
        if not other:
            return True

        def split(index: int, wires: list[int] | tuple[int, ...]) -> int:
            return sum(((index >> w) & 1) << pos for pos, w in enumerate(wires))

        dim_a, dim_b = 2 ** len(subset), 2 ** len(other)
        psi = [[0j] * dim_b for _ in range(dim_a)]
        for index, amp in enumerate(vec):
            if amp:
                psi[split(index, subset)][split(index, other)] = amp
        purity = 0.0
        for i in range(dim_a):
            for j in range(dim_a):
                entry = sum(psi[i][k] * psi[j][k].conjugate() for k in range(dim_b))
                purity += abs(entry) ** 2
        return purity > 1 - 1e-9

    remaining = list(range(n))
    blocks: list[list[int]] = []
    while remaining:
        first, others = remaining[0], remaining[1:]
        found: tuple[int, ...] | None = None
        for size in range(0, len(others) + 1):
            for extra in itertools.combinations(others, size):
                if pure((first, *extra)):
                    found = (first, *extra)
                    break
            if found:
                break
        blocks.append(sorted(found))
        remaining = [q for q in remaining if q not in found]
    return {"qubits": n, "blocks": blocks, "is_product": len(blocks) > 1,
            "largest_block": max(len(b) for b in blocks),
            "note": "Exact product factorization of the ideal pure output state; "
                    "readout_error ignored. Simulation only, no hardware."}


def circuit_schmidt_spectrum(request: dict[str, Any],
                             qubits: list[StrictInt]) -> dict[str, Any]:
    """Schmidt spectrum of the ideal output state across a cut: chosen qubits versus the rest.

    Runs the ideal circuit on a local state vector (at most 6 declared qubits) and returns
    ``weights`` (the squared Schmidt coefficients, eigenvalues of the reduced state, sorted
    descending, summing to 1, at most min(2**k, 2**(n-k)) of them kept), ``rank`` (how many are
    above 1e-9: 1 means no entanglement across the cut) and ``max_weight``. Unlike
    ``circuit_entanglement_entropy`` it exposes the whole spectrum and the rank, so a
    GHZ state (weights 0.5, 0.5) and a partially entangled state with the same rank can be
    told apart. Shots, seed and readout noise are ignored. Not a measurement, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    if n > MAX_UNITARY_QUBITS:
        raise ValueError(f"schmidt spectrum needs at most {MAX_UNITARY_QUBITS} declared qubits")
    chosen = list(qubits)
    if (not chosen or len(set(chosen)) != len(chosen) or len(chosen) >= n
            or any(isinstance(q, bool) or not isinstance(q, int) or not 0 <= q < n
                   for q in chosen)):
        raise ValueError(f"qubits must be distinct indices in 0..{n - 1} leaving at least "
                         "one qubit outside")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    rest = [q for q in range(n) if q not in chosen]
    side, other = (rest, chosen) if len(rest) < len(chosen) else (chosen, rest)

    def split(index: int, wires: list[int]) -> int:
        return sum(((index >> w) & 1) << pos for pos, w in enumerate(wires))

    dim_a, dim_b = 2 ** len(side), 2 ** len(other)
    psi = [[0j] * dim_b for _ in range(dim_a)]
    for index, amp in enumerate(vec):
        if amp:
            psi[split(index, side)][split(index, other)] = amp
    rho = [[sum(psi[i][k] * psi[j][k].conjugate() for k in range(dim_b))
            for j in range(dim_a)] for i in range(dim_a)]
    eigenvalues = sorted((max(float(v), 0.0) for v in _hermitian_eigenvalues(rho)),
                         reverse=True)
    weights = [round(v, 9) + 0.0 for v in eigenvalues]
    return {"qubits": n, "subset": sorted(chosen), "weights": weights,
            "rank": sum(1 for v in eigenvalues if v > 1e-9),
            "max_weight": weights[0],
            "note": "Ideal pure state, readout_error ignored. Simulation only, no hardware."}


def circuit_controlled(request: dict[str, Any], verify: StrictBool = False) -> dict[str, Any]:
    """Build the version of a circuit controlled by one NEW qubit (the last one, index n).

    Each gate is rewritten with the new control: x->cx, z->cz, y->sdg,cx,s on the target,
    cx->ccx, cz->h,ccx,h on the target, swap->cx,ccx,cx (Fredkin), s/sdg->controlled phase
    of +-pi/2 (t, cx, tdg, cx, t). Other gates (h, t, tdg, ccx) have no exact controlled form
    in this gate set and are rejected by name. With the control at 0 the result is the identity; with it at 1 it acts as the source circuit,
    phase included. Needs one spare qubit (at most 7 declared) and the result must fit the
    gate limit. With ``verify`` the result is checked exactly with circuit_is_controlled_version
    (at most 6 declared qubits in the result; ``verified`` is true/false or ``skipped``).
    Static rewrite: nothing is simulated, no hardware."""
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    metadata, instructions = circuits._plan(request)
    n = metadata["qubits"]
    if n >= 8:
        raise ValueError("a controlled version needs one spare qubit: declare at most 7 qubits")
    c = n
    out_gates: list[tuple[str, tuple[int, ...]]] = []
    for position, (gate, wires) in enumerate(instructions):
        if gate == "x":
            out_gates.append(("cx", (c, wires[0])))
        elif gate == "z":
            out_gates.append(("cz", (c, wires[0])))
        elif gate == "y":
            t = wires[0]
            out_gates += [("sdg", (t,)), ("cx", (c, t)), ("s", (t,))]
        elif gate == "cx":
            out_gates.append(("ccx", (c, wires[0], wires[1])))
        elif gate == "cz":
            t = wires[1]
            out_gates += [("h", (t,)), ("ccx", (c, wires[0], t)), ("h", (t,))]
        elif gate == "swap":
            a, b = wires
            out_gates += [("cx", (b, a)), ("ccx", (c, a, b)), ("cx", (b, a))]
        elif gate in ("s", "sdg"):
            # controlled phase of +-pi/2 from t/tdg quarter-turns around a cx pair
            t = wires[0]
            up, down = ("t", "tdg") if gate == "s" else ("tdg", "t")
            out_gates += [(up, (c,)), ("cx", (c, t)), (down, (t,)), ("cx", (c, t)), (up, (t,))]
        else:
            raise ValueError(f"gates[{position}] '{gate}' has no exact controlled form here "
                             "(supported: x, y, z, s, sdg, cx, cz, swap)")
    result = {**request, "qubits": n + 1,
              "gates": [{"gate": g, "qubits": list(w)} for g, w in out_gates]}
    circuits._plan(result)  # the rewrite may exceed the gate limit
    out = {"request": result, "control": c, "source_gates": len(instructions),
           "gate_count": len(out_gates),
           "note": "New last qubit controls every gate; identity when it is 0; no hardware."}
    if verify:
        if n + 1 > MAX_UNITARY_QUBITS:
            out["verified"] = {"controlled_version": None, "skipped":
                               f"exact verification supports at most {MAX_UNITARY_QUBITS} qubits"}
        else:
            base = {**request, "qubits": n + 1}
            check = circuit_is_controlled_version(result, base, c)
            out["verified"] = {"controlled_version": check["is_controlled_version"]}
    return out


def circuit_conjugate(request: dict[str, Any], inner: dict[str, Any]) -> dict[str, Any]:
    """Conjugate ``inner`` by ``request``: build the circuit A, then B, then the inverse of A.

    The pattern changes basis around a block (for example H, Z, H acts as X). Both circuits
    must declare the same number of qubits; settings (shots, seed, readout) come from
    ``request``. Returns the combined ``request``, ``basis_gates`` (gates of A), ``inner_gates``
    (gates of B), ``gate_count`` (2 * A + B) and a note. The result must fit the gate limit.
    Static rewrite: nothing is simulated, no hardware."""
    meta_a, ins_a = circuits._plan(request)
    meta_b, ins_b = circuits._plan(inner)
    if meta_a["qubits"] != meta_b["qubits"]:
        raise ValueError(f"both circuits must have the same qubits "
                         f"({meta_a['qubits']} != {meta_b['qubits']})")
    back = [(_DAGGER.get(g, g), w) for g, w in reversed(ins_a)]
    joined = {**request, "gates": [{"gate": g, "qubits": list(w)}
                                   for g, w in [*ins_a, *ins_b, *back]]}
    circuits._plan(joined)  # the combined circuit may exceed the gate limit
    return {"request": joined, "basis_gates": len(ins_a), "inner_gates": len(ins_b),
            "gate_count": 2 * len(ins_a) + len(ins_b),
            "note": "A, then B, then the inverse of A; settings from the first; no hardware."}


def circuit_choose_basis(request: dict[str, Any],
                         bases: list[list[str]]) -> dict[str, Any]:
    """Compare candidate native gate bases and say which one the circuit adapts to most cheaply.

    ``bases`` lists 1 to 6 candidate bases (each as in circuit_rebase: distinct gate names).
    For each one the circuit is rebased as circuit_rebase does and the call reports ``feasible``,
    ``gate_count``, ``two_qubit_gates`` and ``depth`` after the rewrite, or the ``reason`` it
    cannot be rewritten. ``best`` is the 0-based position of the feasible basis with the fewest
    two-qubit gates, then the fewest gates, then the lowest position (``null`` when none fits).
    Counts are gate-name based, not calibrated device costs. Static: no routing, no
    simulation, no hardware."""
    if (not isinstance(bases, (list, tuple)) or not 1 <= len(bases) <= 6
            or any(not isinstance(b, (list, tuple)) for b in bases)):
        raise ValueError("bases must be a list of 1 to 6 gate-name lists")
    options = []
    for position, basis in enumerate(bases):
        entry: dict[str, Any] = {"index": position, "basis": list(basis)}
        try:
            rebased = circuit_rebase(request, list(basis))
        except ValueError as error:
            entry.update(feasible=False, reason=str(error))
        else:
            entry.update(feasible=True, gate_count=rebased["gate_count"]["after"],
                         two_qubit_gates=rebased["two_qubit_gates"]["after"],
                         depth=rebased["depth"]["after"])
        options.append(entry)
    fits = [o for o in options if o["feasible"]]
    best = min(fits, key=lambda o: (o["two_qubit_gates"], o["gate_count"], o["index"]),
               default=None)
    return {"options": options, "best": None if best is None else best["index"],
            "note": "Gate-name counts after circuit_rebase for each basis; not calibrated "
                    "device costs; static, no hardware."}


def circuit_choose_target(request: dict[str, Any], bases: list[list[str]],
                          coupling_map: list[list[StrictInt]] | None = None,
                          topology: str | None = None,
                          simplify: StrictBool = False,
                          adapt: StrictBool = False,
                          verify: StrictBool = False,
                          max_two_qubit_gates: StrictInt | None = None,
                          max_depth: StrictInt | None = None,
                          restore: StrictBool = True) -> dict[str, Any]:
    """Choose native basis and qubit layout together for a device: full cost of adapting.

    ``restore`` (default true) costs each basis with swap-and-restore routing; with false the
    layout and routing use ``restore=false`` (qubits left where the SWAPs put them: fewer
    SWAPs, output wires relabelled), so each option carries ``restore`` false. It cannot be
    combined with ``adapt`` (the adapted circuit keeps the original wire order).

    ``max_depth`` (an integer of 0 or more) is a second budget on the depth of the final
    circuit; with either budget each feasible option carries ``within_budget`` (true only if
    it meets every budget given) and ``best`` only considers those.

    ``max_two_qubit_gates`` (an integer of 0 or more) is a budget: each feasible option then
    carries ``within_budget`` and ``best`` only considers bases whose final circuit has at
    most that many two-qubit gates (``null`` if none does, so ``adapted`` is ``null`` too).

    ``verify`` true (only with ``adapt`` true) makes ``adapted`` carry ``verified``, the exact
    circuit_equivalent check of circuit_adapt_target for the chosen basis.

    With ``adapt`` true the call also returns ``adapted``: the circuit_adapt_target result
    (same ``simplify``) for the ``best`` basis, so choosing and adapting is one call; it is
    ``null`` when no basis fits.

    With ``simplify`` true each basis is costed after cancelling the adjacent inverse pairs
    its rewrite leaves (as circuit_adapt_target simplify), so the ranking matches what that
    tool would return; each feasible option then carries ``removed_gates``.

    ``bases`` lists 1 to 6 candidate bases (as circuit_choose_basis) and exactly one of
    ``coupling_map`` or ``topology`` gives the connectivity (as circuit_route). For each basis
    the circuit is rebased, relabelled with circuit_best_layout, routed with circuit_route
    and rebased again (the inserted SWAPs must also fit the basis). Reports per basis
    ``feasible`` with ``mapping``, ``swaps_inserted``, ``gate_count``, ``two_qubit_gates``
    and ``depth`` of the final circuit, or the ``reason`` it cannot be adapted. ``best`` is the
    0-based basis with the fewest final two-qubit gates, then gates, then position (``null``
    if none fits). Gate-name counts, naive router, at most 6 qubits; no simulation, no
    hardware."""
    if (not isinstance(bases, (list, tuple)) or not 1 <= len(bases) <= 6
            or any(not isinstance(b, (list, tuple)) for b in bases)):
        raise ValueError("bases must be a list of 1 to 6 gate-name lists")
    if simplify is not False and simplify is not True:
        raise ValueError("simplify must be true or false")
    if adapt is not False and adapt is not True:
        raise ValueError("adapt must be true or false")
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    if verify and not adapt:
        raise ValueError("verify needs adapt true")
    if restore is not False and restore is not True:
        raise ValueError("restore must be true or false")
    if not restore and adapt:
        raise ValueError("restore false cannot be combined with adapt")
    if max_two_qubit_gates is not None and (
            isinstance(max_two_qubit_gates, bool) or not isinstance(max_two_qubit_gates, int)
            or max_two_qubit_gates < 0):
        raise ValueError("max_two_qubit_gates must be an integer of 0 or more")
    if max_depth is not None and (
            isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 0):
        raise ValueError("max_depth must be an integer of 0 or more")
    circuit_coupling_check(request, coupling_map=coupling_map, topology=topology)
    options = []
    for position, basis in enumerate(bases):
        entry: dict[str, Any] = {"index": position, "basis": list(basis)}
        try:
            step = circuit_rebase(request, list(basis))["request"]
            layout = circuit_best_layout(step, coupling_map=coupling_map, topology=topology,
                                         restore=restore)
            routed = circuit_route(layout["request"], coupling_map=coupling_map,
                                   topology=topology, restore=restore)
            final = circuit_rebase(routed["request"], list(basis))
            removed = 0
            if simplify:
                before = final["gate_count"]["after"]
                final = circuit_rebase(circuit_simplify(final["request"])["request"],
                                       list(basis))
                removed = before - final["gate_count"]["after"]
        except ValueError as error:
            entry.update(feasible=False, reason=str(error))
        else:
            if simplify:
                entry["removed_gates"] = removed
            entry.update(feasible=True, mapping=layout["mapping"],
                         swaps_inserted=routed["swaps_inserted"],
                         gate_count=final["gate_count"]["after"],
                         two_qubit_gates=final["two_qubit_gates"]["after"],
                         depth=final["depth"]["after"])
            if max_two_qubit_gates is not None or max_depth is not None:
                entry["within_budget"] = (
                    (max_two_qubit_gates is None
                     or entry["two_qubit_gates"] <= max_two_qubit_gates)
                    and (max_depth is None or entry["depth"] <= max_depth))
        options.append(entry)
    fits = [o for o in options if o["feasible"] and o.get("within_budget", True)]
    best = min(fits, key=lambda o: (o["two_qubit_gates"], o["gate_count"], o["index"]),
               default=None)
    out = {"options": options, "best": None if best is None else best["index"],
           "note": "Rebase, best layout, naive routing and rebase again for each basis; "
                   "gate-name counts, not calibrated device costs; static, no hardware."}
    if adapt:
        out["adapted"] = None if best is None else circuit_adapt_target(
            request, list(bases[best["index"]]), coupling_map=coupling_map,
            topology=topology, simplify=simplify, verify=verify)
    return out


def circuit_adapt_target(request: dict[str, Any], basis: list[str],
                         coupling_map: list[list[StrictInt]] | None = None,
                         topology: str | None = None,
                         verify: StrictBool = False,
                         simplify: StrictBool = False) -> dict[str, Any]:
    """Return the circuit adapted to one native basis and one coupling map, ready to use.

    With ``simplify`` true, adjacent inverse pairs left by the rewrite (e.g. the h h between
    two consecutive cx converted to h cz h) are cancelled after adapting (circuit_simplify
    default rule: it only removes gates, so basis and coupling still hold); the result then
    carries ``simplified`` with ``removed_gates`` and ``gate_count_before``, and the counts
    describe the shorter circuit.

    Same pipeline as circuit_choose_target for a single ``basis`` (rebase, best layout,
    naive routing, rebase again) but it returns the adapted ``request`` itself, with the
    ``mapping`` of qubits, ``swaps_inserted``, ``gate_count``, ``two_qubit_gates`` and
    ``depth``. The result is checked before it is returned: every gate belongs to ``basis``
    (``in_basis``) and every multi-qubit gate sits on a coupled pair (``coupled``); if either
    fails a ValueError is raised. With ``verify`` true the result also carries ``verified``:
    the exact circuit_equivalent comparison (up to global phase) of the adapted circuit with
    the original relabelled by ``mapping``. Gate-name rewrite with a naive router, at most 6
    qubits; no simulation, no hardware."""
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    if simplify is not False and simplify is not True:
        raise ValueError("simplify must be true or false")
    circuit_coupling_check(request, coupling_map=coupling_map, topology=topology)
    step = circuit_rebase(request, list(basis))["request"]
    layout = circuit_best_layout(step, coupling_map=coupling_map, topology=topology)
    routed = circuit_route(layout["request"], coupling_map=coupling_map, topology=topology)
    final = circuit_rebase(routed["request"], list(basis))
    adapted = final["request"]
    before = final["gate_count"]["after"]
    if simplify:
        adapted = circuit_simplify(adapted)["request"]
        final = circuit_rebase(adapted, list(basis))
        adapted = final["request"]
    in_basis = {g["gate"] for g in adapted["gates"]} <= set(basis)
    coupled = circuit_coupling_check(adapted, coupling_map=coupling_map,
                                     topology=topology)["compatible"]
    if not (in_basis and coupled):
        raise ValueError("adapted circuit does not satisfy the basis and the coupling map")
    out = {"request": adapted, "mapping": layout["mapping"],
           "swaps_inserted": routed["swaps_inserted"],
           "gate_count": final["gate_count"]["after"],
           "two_qubit_gates": final["two_qubit_gates"]["after"],
           "depth": final["depth"]["after"], "in_basis": in_basis, "coupled": coupled,
           "note": "Rebase, best layout, naive routing and rebase again; checked against "
                   "basis and map; gate-name rewrite, no simulation, no hardware."}
    if simplify:
        out["simplified"] = {"gate_count_before": before,
                             "removed_gates": before - final["gate_count"]["after"]}
    if verify:
        out["verified"] = _verified_block(
            circuit_relabel(request, layout["mapping"])["request"], adapted)
    return out


def circuit_tensor(request: dict[str, Any], other: dict[str, Any]) -> dict[str, Any]:
    """Place ``other`` beside ``request`` on a wider register (tensor product of circuits).

    The qubits of ``other`` are shifted up by the width of ``request``, so both blocks act on
    disjoint qubits and do not interact. The total width must be at most 8 qubits and the
    total gates at most 128. Settings (shots, seed, readout) come from ``request``. Returns
    the combined ``request``, ``qubits`` (total), ``offset`` (the shift applied to ``other``)
    and ``gate_count``. Qubit 0 is the rightmost bit of simulation counts. Static rewrite:
    nothing is simulated, no hardware."""
    meta_a, ins_a = circuits._plan(request)
    meta_b, ins_b = circuits._plan(other)
    offset = meta_a["qubits"]
    width = offset + meta_b["qubits"]
    if width > 8:
        raise ValueError(f"combined width {width} exceeds the 8 qubit limit")
    shifted = [(g, tuple(w + offset for w in wires)) for g, wires in ins_b]
    joined = {**request, "qubits": width,
              "gates": [{"gate": g, "qubits": list(w)} for g, w in [*ins_a, *shifted]]}
    circuits._plan(joined)
    return {"request": joined, "qubits": width, "offset": offset,
            "gate_count": len(ins_a) + len(ins_b),
            "note": "Second circuit shifted above the first; settings from the first; no hardware."}


def circuit_basis_state(bits: str, shots: int = 1024, seed: int = 8142) -> dict[str, Any]:
    """Build a request that prepares the computational basis state ``bits``.

    ``bits`` is a string of 1 to 8 characters ``0``/``1`` written like simulation counts:
    the rightmost character is qubit 0. An ``x`` gate is placed on every qubit whose bit is
    ``1``. Returns the ``request`` (no readout error), ``qubits`` and ``gate_count``. Use it
    as an input block for circuit_concat or circuit_tensor. Static construction: nothing is
    simulated, no hardware."""
    if not isinstance(bits, str) or not 1 <= len(bits) <= 8 or set(bits) - {"0", "1"}:
        raise ValueError("bits must be a string of 1 to 8 characters, each 0 or 1")
    width = len(bits)
    gates = [{"gate": "x", "qubits": [q]} for q in range(width) if bits[width - 1 - q] == "1"]
    built = {"schema_version": 1, "qubits": width, "shots": shots, "seed": seed,
             "readout_error": 0.0, "gates": gates}
    circuits._plan(built)
    return {"request": built, "qubits": width, "gate_count": len(gates),
            "note": "Rightmost character of bits is qubit 0; no hardware."}


def circuit_ghz(qubits: StrictInt = 3, shots: StrictInt = 1024, seed: StrictInt = 8142) -> dict[str, Any]:
    """Build a request that prepares the GHZ state on ``qubits`` qubits (2 to 8).

    An ``h`` on qubit 0 followed by ``cx`` from qubit 0 to every other qubit. Ideal counts
    are half all-zeros and half all-ones (never mixed bits); with 2 qubits it is the Bell
    pair. Returns the ``request`` (no readout error), ``qubits``, ``gate_count`` and the
    two ideal outcomes in ``expected``. Static construction: nothing is simulated, no
    hardware."""
    if isinstance(qubits, bool) or not isinstance(qubits, int) or not 2 <= qubits <= 8:
        raise ValueError("qubits must be an integer from 2 to 8")
    gates = [{"gate": "h", "qubits": [0]}]
    gates += [{"gate": "cx", "qubits": [0, q]} for q in range(1, qubits)]
    built = {"schema_version": 1, "qubits": qubits, "shots": shots, "seed": seed,
             "readout_error": 0.0, "gates": gates}
    circuits._plan(built)
    return {"request": built, "qubits": qubits, "gate_count": len(gates),
            "expected": ["0" * qubits, "1" * qubits],
            "note": "H on qubit 0 then CX from qubit 0 to the rest; no hardware."}


def circuit_layers(request: dict[str, Any]) -> dict[str, Any]:
    """Schedule the circuit into parallel layers (as soon as possible).

    Each gate goes to the earliest layer after the last gate that touches any of its qubits,
    so gates on disjoint qubits share a layer; the layer count equals ``depth`` from
    circuit_validate. Returns ``layers`` (each a list of ``{"index", "gate", "qubits"}`` with
    ``index`` the gate position in the request), ``depth`` and ``max_width`` (most gates in one
    layer). Static analysis: nothing is simulated, no hardware."""
    metadata, instructions = circuits._plan(request)
    ready = [0] * metadata["qubits"]
    layers: list[list[dict[str, Any]]] = []
    for index, (gate, wires) in enumerate(instructions):
        layer = max(ready[w] for w in wires)
        for w in wires:
            ready[w] = layer + 1
        if layer == len(layers):
            layers.append([])
        layers[layer].append({"index": index, "gate": gate, "qubits": list(wires)})
    return {"layers": layers, "depth": len(layers),
            "max_width": max((len(item) for item in layers), default=0),
            "note": "ASAP schedule by qubit dependencies; no hardware."}


_DRAW_CELLS = {
    "cx": ("@", "X"), "cz": ("@", "Z"), "swap": ("x", "x"), "ccx": ("@", "@", "X"),
}


def circuit_draw(request: dict[str, Any]) -> dict[str, Any]:
    """Draw the circuit as plain-text art to read it at a glance (no simulation).

    One row per qubit, qubit 0 on top, one column per ASAP layer (same schedule as
    circuit_layers). Single-qubit gates show their upper-case name (``H``, ``SDG``); controls
    are ``@``, cx/ccx targets ``X``, cz target ``Z``, swap ends ``x``; ``|`` marks a wire a
    multi-qubit gate passes over. Returns ``diagram`` (rows joined by newlines), ``lines``,
    ``depth``, ``qubits`` and ``legend``. Qubit 0 is the rightmost bit of simulation counts.
    Static view: nothing is simulated, no hardware."""
    metadata, instructions = circuits._plan(request)
    n = metadata["qubits"]
    ready = [0] * n
    asap = [0] * n
    depth = 0
    columns: list[dict[int, str]] = []
    for gate, wires in instructions:
        # ``depth`` keeps the ASAP schedule of circuit_layers; the drawing column also waits for
        # every wire the gate passes over, so a crossing is never hidden behind another gate.
        level = max(asap[w] for w in wires)
        for w in wires:
            asap[w] = level + 1
        depth = max(depth, level + 1)
        span = range(min(wires), max(wires) + 1)
        layer = max(ready[w] for w in span)
        for w in span:
            ready[w] = layer + 1
        while layer >= len(columns):
            columns.append({})
        cells = _DRAW_CELLS.get(gate)
        for position, wire in enumerate(wires):
            columns[layer][wire] = cells[position] if cells else gate.upper()
        for wire in range(min(wires) + 1, max(wires)):
            columns[layer].setdefault(wire, "|")
    lines = []
    for wire in range(n):
        text = f"q{wire}: "
        for column in columns:
            width = max(len(cell) for cell in column.values())
            text += "-" + f"{column.get(wire, '-'):-^{width}}" + "-"
        lines.append(text)
    return {"diagram": "\n".join(lines), "lines": lines, "depth": depth,
            "columns": len(columns), "qubits": n,
            "legend": {"@": "control", "X": "cx/ccx target (or X gate)", "Z": "cz target (or Z gate)",
                       "x": "swap end", "|": "wire crossed by a multi-qubit gate"},
            "note": "Plain-text view by ASAP layer; qubit 0 on top. No hardware."}


def circuit_idle_windows(request: dict[str, Any]) -> dict[str, Any]:
    """Find where a qubit waits between its own gates (a proxy for decoherence exposure).

    Uses the same ASAP layers as circuit_layers. Per qubit it returns ``busy`` (layers with a
    gate on it), ``windows`` (inclusive ``[start, end]`` layer runs where it waits between its
    first and last gate), ``idle_between`` (layers inside those windows), ``leading`` (layers
    before the first gate) and ``trailing`` (after the last one); a qubit with no gates is
    ``idle`` with null ``leading``/``trailing``. ``most_exposed`` is the lowest index among
    the qubits with the largest ``idle_between`` (null when none waits). Descriptive of the
    schedule only: no noise model, nothing is simulated, no hardware."""
    layered = circuit_layers(request)
    depth = layered["depth"]
    meta, _ = circuits._plan(request)
    busy: list[set[int]] = [set() for _ in range(meta["qubits"])]
    for number, layer in enumerate(layered["layers"]):
        for item in layer:
            for wire in item["qubits"]:
                busy[wire].add(number)
    rows = []
    for qubit, used in enumerate(busy):
        if not used:
            rows.append({"qubit": qubit, "idle": True, "busy": 0, "windows": [],
                         "idle_between": 0, "leading": None, "trailing": None})
            continue
        first, last = min(used), max(used)
        windows: list[list[int]] = []
        for number in range(first, last + 1):
            if number in used:
                continue
            if windows and windows[-1][1] == number - 1:
                windows[-1][1] = number
            else:
                windows.append([number, number])
        rows.append({"qubit": qubit, "idle": False, "busy": len(used), "windows": windows,
                     "idle_between": sum(end - start + 1 for start, end in windows),
                     "leading": first, "trailing": depth - 1 - last})
    top = max((row["idle_between"] for row in rows), default=0)
    return {"qubits": rows, "depth": depth,
            "most_exposed": next((r["qubit"] for r in rows if r["idle_between"] == top), None)
            if top else None,
            "note": "ASAP layer schedule; counts waiting layers only, no noise model, "
                    "no hardware."}


def circuit_critical_path(request: dict[str, Any]) -> dict[str, Any]:
    """Return one longest dependency chain: the gates that fix the circuit depth.

    Built on the ASAP layers of circuit_layers. ``path`` lists one gate per layer
    (``{"layer", "index", "gate", "qubits"}``, ``index`` = position in the request), from the
    first layer to the last. Ties are broken deterministically: the last-layer gate with the
    lowest index, then at each earlier layer the lowest-index gate that shares a qubit with the
    next one. ``length`` equals ``depth``; ``two_qubit`` counts multi-qubit gates on the path.
    An empty circuit gives an empty path. Static analysis: nothing is simulated, no hardware."""
    layered = circuit_layers(request)
    layers = layered["layers"]
    path: list[dict[str, Any]] = []
    if layers:
        current = min(layers[-1], key=lambda item: item["index"])
        path.append({"layer": len(layers) - 1, **current})
        for number in range(len(layers) - 2, -1, -1):
            wires = set(current["qubits"])
            current = min((item for item in layers[number] if wires & set(item["qubits"])),
                          key=lambda item: item["index"])
            path.append({"layer": number, **current})
        path.reverse()
    return {"path": path, "length": len(path), "depth": layered["depth"],
            "two_qubit": sum(1 for item in path if len(item["qubits"]) > 1),
            "note": "One longest ASAP dependency chain (lowest-index ties); no hardware."}


def circuit_gate_slack(request: dict[str, Any]) -> dict[str, Any]:
    """Say how many layers each gate can slide without raising the circuit depth.

    ``asap`` is the layer from circuit_layers, ``alap`` the latest layer the gate could take
    with the same depth (scheduling backwards from the last layer) and ``slack`` their
    difference. ``critical`` lists every gate index with zero slack (all of them, not one
    chain as circuit_critical_path); ``movable`` those with slack above zero. Static analysis:
    nothing is simulated, no hardware."""
    layered = circuit_layers(request)
    depth = layered["depth"]
    meta, instructions = circuits._plan(request)
    asap = {item["index"]: number for number, layer in enumerate(layered["layers"])
            for item in layer}
    latest = [depth] * meta["qubits"]
    alap: dict[int, int] = {}
    for index in range(len(instructions) - 1, -1, -1):
        _, wires = instructions[index]
        layer = min(latest[w] for w in wires) - 1
        alap[index] = layer
        for w in wires:
            latest[w] = layer
    rows = [{"index": i, "gate": instructions[i][0], "qubits": list(instructions[i][1]),
             "asap": asap[i], "alap": alap[i], "slack": alap[i] - asap[i]}
            for i in range(len(instructions))]
    return {"gates": rows, "depth": depth,
            "critical": [r["index"] for r in rows if r["slack"] == 0],
            "movable": [r["index"] for r in rows if r["slack"] > 0],
            "note": "ASAP vs ALAP by qubit dependencies; no hardware."}


def circuit_error_budget(request: dict[str, Any], one_qubit_error: StrictFloat | StrictInt,
                         two_qubit_error: StrictFloat | StrictInt,
                         three_qubit_error: StrictFloat | StrictInt | None = None
                         ) -> dict[str, Any]:
    """Estimate the success probability of a circuit from per-gate error rates you supply.

    Each one-, two- and three-qubit gate (ccx) fails independently with the rate given for its
    width; ``success_estimate`` is the product of ``1 - rate`` over all gates and
    ``expected_errors`` the sum of the rates. ``three_qubit_error`` is required only when the
    circuit has a ccx (it is never guessed). Rates are numbers in [0, 1) (booleans refused).
    ``by_width`` gives gates, rate and ``share`` of the expected errors per width; ``dominant``
    is the width with the largest share (lowest width on ties, null without gates). A planning
    figure from the rates you pass: no noise model, nothing is simulated, no hardware."""
    meta, ins = circuits._plan(request)
    rates = {1: one_qubit_error, 2: two_qubit_error, 3: three_qubit_error}
    for width, rate in rates.items():
        if rate is None and width == 3:
            continue
        if type(rate) not in (int, float) or not 0 <= rate < 1 or rate != rate:
            raise ValueError("error rates must be numbers in [0, 1)")
    counts = {1: 0, 2: 0, 3: 0}
    for _, wires in ins:
        counts[len(wires)] += 1
    if counts[3] and three_qubit_error is None:
        raise ValueError("three_qubit_error is required when the circuit has a ccx")
    success = 1.0
    for width, count in counts.items():
        if count:
            success *= (1.0 - rates[width]) ** count
    expected = fsum(rates[w] * c for w, c in counts.items() if c)
    rows = [{"width": w, "gates": c, "rate": rates[w],
             "share": (rates[w] * c / expected) if expected else 0.0}
            for w, c in counts.items() if c]
    top = max((r["share"] for r in rows), default=0.0)
    return {"gates": len(ins), "by_width": rows,
            "success_estimate": round(success, 12), "expected_errors": round(expected, 12),
            "dominant": next((r["width"] for r in rows if r["share"] == top), None)
            if expected else None,
            "note": "Independent-gate product from the supplied rates; no noise model, "
                    "nothing simulated, no hardware."}


def circuit_route_cost(request: dict[str, Any], one_qubit_error: StrictFloat | StrictInt,
                       two_qubit_error: StrictFloat | StrictInt,
                       coupling_map: list[list[StrictInt]] | None = None,
                       topology: str | None = None, share_swaps: StrictBool = False
                       ) -> dict[str, Any]:
    """What does fitting a circuit to a coupling map cost in estimated success probability?

    Routes the circuit as circuit_route does (exactly one of ``coupling_map`` or
    ``topology``; ``share_swaps`` optional) and compares circuit_error_budget before and
    after: each inserted SWAP is charged as 3 two-qubit gates (3 cx). Returns ``before`` and
    ``after`` (``success_estimate``, ``expected_errors``), ``swaps_inserted``, ``cx_added``,
    ``success_drop`` (before minus after) and the routed ``request``. Circuits with a ccx are
    refused (no three-qubit rate here). A planning figure from the rates you pass: no noise
    model, nothing is simulated, no hardware."""
    if any(wires == 3 for wires in (len(w) for _, w in circuits._plan(request)[1])):
        raise ValueError("circuit_route_cost does not accept ccx (no three-qubit rate)")
    before = circuit_error_budget(request, one_qubit_error, two_qubit_error)
    routed = circuit_route(request, coupling_map=coupling_map, topology=topology,
                           share_swaps=share_swaps)
    added = routed["cx_added"]
    success = before["success_estimate"] * (1.0 - two_qubit_error) ** added
    expected = before["expected_errors"] + added * two_qubit_error
    after = {"success_estimate": round(success, 12), "expected_errors": round(expected, 12)}
    keep = ("success_estimate", "expected_errors")
    return {"before": {k: before[k] for k in keep}, "after": after,
            "swaps_inserted": routed["swaps_inserted"], "cx_added": added,
            "success_drop": round(before["success_estimate"] - success, 12),
            "request": routed["request"],
            "note": "Routing cost with SWAP = 3 two-qubit gates at the supplied rate; "
                    "no noise model, nothing simulated, no hardware."}


def circuit_max_repeats(request: dict[str, Any], one_qubit_error: StrictFloat | StrictInt,
                        two_qubit_error: StrictFloat | StrictInt,
                        min_success: StrictFloat | StrictInt,
                        three_qubit_error: StrictFloat | StrictInt | None = None
                        ) -> dict[str, Any]:
    """How many back-to-back runs of this circuit keep the estimated success above a floor?

    Uses circuit_error_budget (same rates, ccx needs ``three_qubit_error``) for the success
    of one run ``s`` and returns the largest ``repeats`` n with ``s**n >= min_success``
    (``min_success`` a number in (0, 1], booleans refused), plus ``success_at_repeats`` and
    ``success_at_next``. When one run cannot fail (``s`` is 1: no gates or zero rates)
    ``repeats`` is null and ``unbounded`` true. Zero means even one run is below the floor.
    A planning figure from the rates you pass: no noise model, nothing is simulated, no
    hardware; it does not build the repeated circuit (see circuit_repeat for that)."""
    if type(min_success) not in (int, float) or not 0 < min_success <= 1 \
            or min_success != min_success:
        raise ValueError("min_success must be a number in (0, 1]")
    single = circuit_error_budget(request, one_qubit_error, two_qubit_error,
                                  three_qubit_error)["success_estimate"]
    if single >= 1.0:
        return {"success_per_run": single, "min_success": min_success, "repeats": None,
                "unbounded": True, "success_at_repeats": 1.0, "success_at_next": 1.0,
                "note": "A run that cannot fail never drops below the floor."}
    n = 0
    if single > 0.0:
        n = max(0, int(log(min_success) / log(single)))
        while single ** (n + 1) >= min_success:
            n += 1
        while n > 0 and single ** n < min_success:
            n -= 1
    return {"success_per_run": single, "min_success": min_success, "repeats": n,
            "unbounded": False, "success_at_repeats": round(single ** n, 12),
            "success_at_next": round(single ** (n + 1), 12),
            "note": "Independent-run product from the supplied rates; no noise model, "
                    "nothing simulated, no hardware."}


def circuit_max_two_qubit_error(request: dict[str, Any],
                                one_qubit_error: StrictFloat | StrictInt,
                                min_success: StrictFloat | StrictInt) -> dict[str, Any]:
    """What two-qubit error rate can this circuit tolerate and still reach a success floor?

    With the one-qubit rate you supply, finds the largest two-qubit gate error rate ``p`` such
    that the estimated success (as in circuit_error_budget: independent gates) stays at or above
    ``min_success`` (a number in (0, 1], booleans refused). Returns ``max_two_qubit_error``,
    ``one_qubit_gates``, ``two_qubit_gates`` and ``feasible``. When the one-qubit gates alone
    already fall below the floor, ``feasible`` is false and ``max_two_qubit_error`` null; with no
    two-qubit gate and a feasible floor the rate is not constrained (``unbounded`` true, value
    null). Circuits with a ccx are refused (no three-qubit rate here). A planning figure from
    the rate you pass: no noise model, nothing is simulated, no hardware."""
    if type(min_success) not in (int, float) or not 0 < min_success <= 1 \
            or min_success != min_success:
        raise ValueError("min_success must be a number in (0, 1]")
    if type(one_qubit_error) not in (int, float) or not 0 <= one_qubit_error < 1 \
            or one_qubit_error != one_qubit_error:
        raise ValueError("error rates must be numbers in [0, 1)")
    widths = [len(w) for _, w in circuits._plan(request)[1]]
    if 3 in widths:
        raise ValueError("circuit_max_two_qubit_error does not accept ccx (no three-qubit rate)")
    ones, twos = widths.count(1), widths.count(2)
    base = (1.0 - one_qubit_error) ** ones
    out = {"one_qubit_gates": ones, "two_qubit_gates": twos, "min_success": min_success,
           "note": "Independent-gate product from the supplied one-qubit rate; no noise "
                   "model, nothing simulated, no hardware."}
    if base < min_success:
        return {**out, "feasible": False, "unbounded": False, "max_two_qubit_error": None}
    if twos == 0:
        return {**out, "feasible": True, "unbounded": True, "max_two_qubit_error": None}
    rate = 1.0 - (min_success / base) ** (1.0 / twos)
    return {**out, "feasible": True, "unbounded": False,
            "max_two_qubit_error": round(max(rate, 0.0), 12)}


def circuit_check_limits(request: dict[str, Any], max_depth: StrictInt | None = None,
                         max_gates: StrictInt | None = None,
                         max_two_qubit: StrictInt | None = None,
                         max_qubits: StrictInt | None = None,
                         max_t_count: StrictInt | None = None) -> dict[str, Any]:
    """Does this circuit fit the size limits you state (depth, gates, two-qubit gates, width, T)?

    Give at least one limit (non-negative integers, booleans refused; ``max_qubits`` at
    least 1). ``checks`` has one row per limit given: ``limit``, ``value`` (what the circuit
    has), ``max``, ``ok`` and ``excess`` (0 when within). ``fits`` is true when every row is
    ok and ``violations`` lists the names that fail, in a fixed order (depth, gates,
    two_qubit, qubits, t_count). ``max_t_count`` budgets t and tdg gates (a ccx is not
    charged, as circuit_validate counts them). Depth counts ASAP layers as circuit_layers
    does. Static count of the request: nothing is simulated, no hardware; the limits are
    yours, not a device's."""
    given = {"depth": max_depth, "gates": max_gates, "two_qubit": max_two_qubit,
             "qubits": max_qubits, "t_count": max_t_count}
    given = {k: v for k, v in given.items() if v is not None}
    if not given:
        raise ValueError("give at least one limit")
    for name, bound in given.items():
        if type(bound) is not int or bound < (1 if name == "qubits" else 0):
            raise ValueError(f"max_{name} must be a whole number "
                             f"{'>= 1' if name == 'qubits' else '>= 0'}")
    meta, instructions = circuits._plan(request)
    values = {"depth": len(circuit_layers(request)["layers"]), "gates": len(instructions),
              "two_qubit": sum(1 for g, _ in instructions if circuits.GATE_ARITY[g] >= 2),
              "qubits": meta["qubits"],
              "t_count": sum(1 for g, _ in instructions if g in ("t", "tdg"))}
    checks = [{"limit": name, "value": values[name], "max": given[name],
               "ok": values[name] <= given[name],
               "excess": max(0, values[name] - given[name])}
              for name in ("depth", "gates", "two_qubit", "qubits", "t_count")
              if name in given]
    bad = [row["limit"] for row in checks if not row["ok"]]
    return {"fits": not bad, "violations": bad, "checks": checks,
            "note": "Static count against the limits you pass; nothing simulated, "
                    "no hardware."}


def circuit_max_prefix(request: dict[str, Any], max_depth: StrictInt | None = None,
                       max_gates: StrictInt | None = None,
                       max_two_qubit: StrictInt | None = None,
                       max_t_count: StrictInt | None = None) -> dict[str, Any]:
    """How many leading gates of this circuit fit the limits you state?

    Give at least one of ``max_depth``, ``max_gates``, ``max_two_qubit``, ``max_t_count``
    (non-negative integers, booleans refused; ``max_t_count`` budgets t and tdg gates). Returns the longest prefix that respects every limit as
    ``prefix_gates`` with that prefix as a new ``request`` (settings kept), the ``first_excess``
    gate index that no longer fits (null when the whole circuit fits) and the ``limit`` that
    stops it. Depth counts ASAP layers as circuit_check_limits does. Static rewrite: nothing is
    simulated, no hardware; the limits are yours, not a device's."""
    given = {"depth": max_depth, "gates": max_gates, "two_qubit": max_two_qubit,
             "t_count": max_t_count}
    given = {k: v for k, v in given.items() if v is not None}
    if not given:
        raise ValueError("give at least one limit")
    for name, bound in given.items():
        if type(bound) is not int or bound < 0:
            raise ValueError(f"max_{name} must be a whole number >= 0")
    _, ins = circuits._plan(request)

    def stop_reason(count: int) -> str | None:
        part = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in ins[:count]]}
        have = {"depth": len(circuit_layers(part)["layers"]), "gates": count,
                "two_qubit": sum(1 for g, _ in ins[:count] if circuits.GATE_ARITY[g] >= 2),
                "t_count": sum(1 for g, _ in ins[:count] if g in ("t", "tdg"))}
        for name in ("depth", "gates", "two_qubit", "t_count"):
            if name in given and have[name] > given[name]:
                return name
        return None

    low, high = 0, len(ins)  # every measure grows with the prefix, so bisect
    while low < high:
        mid = (low + high + 1) // 2
        if stop_reason(mid) is None:
            low = mid
        else:
            high = mid - 1
    part = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in ins[:low]]}
    circuits._plan(part)
    blocked = low < len(ins)
    return {"request": part, "prefix_gates": low, "gates_total": len(ins),
            "fits_whole": not blocked,
            "first_excess": low if blocked else None,
            "limit": stop_reason(low + 1) if blocked else None,
            "note": "Static count against the limits you pass; nothing simulated, "
                    "no hardware."}


_PHASE_ONLY = {"z", "s", "sdg", "t", "tdg", "cz"}


def _diagonal_on(gate: str, wires: list[int], wire: int) -> bool:
    """True when ``gate`` acts on ``wire`` only through its computational-basis value."""
    if gate in _PHASE_ONLY:
        return True
    if gate == "cx":
        return wire == wires[0]
    if gate == "ccx":
        return wire in wires[:2]
    return False


def circuit_measurement_dead_gates(request: dict[str, Any]) -> dict[str, Any]:
    """Find phase gates that cannot change the measured counts and drop them.

    A gate among z, s, sdg, t, tdg, cz is dead when every later gate touching its wires
    acts on them only as a control or phase (z, s, t, cz, the controls of cx and ccx): it then
    commutes to the end of the circuit and the final computational-basis measurement ignores
    it. Returns ``dead`` (zero-based positions), ``request`` (the circuit without them) and
    ``verified`` (the exact output probabilities of both circuits agree within 1e-9). The
    circuit is NOT equivalent as a unitary (phases change); only the measured distribution is
    preserved, and only when no later basis change reads those phases. Static analysis plus
    an exact check; no simulator sampling, no hardware."""
    meta, ins = circuits._plan(request)
    dead = []
    # A wire is "fresh" (still |0>) until a gate touches it other than as phase or control;
    # a phase gate on a fresh wire (cz: on either wire) multiplies by 1, so it is dead even
    # when a later basis change reads that wire.
    fresh = set(range(meta["qubits"]))
    for i, (gate, wires) in enumerate(ins):
        if gate in _PHASE_ONLY:
            on_zero = [w in fresh for w in wires]
            if (any(on_zero) if gate == "cz" else all(on_zero)) or all(
                    _diagonal_on(g2, w2, w) for g2, w2 in ins[i + 1:]
                    for w in wires if w in w2):
                dead.append(i)
        else:
            fresh -= {w for w in wires if not _diagonal_on(gate, wires, w)}
    kept = [{"gate": g, "qubits": list(w)} for i, (g, w) in enumerate(ins) if i not in dead]
    reduced = {**request, "gates": kept}
    before = circuit_exact_probabilities(request)["probabilities"]
    after = circuit_exact_probabilities(reduced)["probabilities"]
    verified = all(abs(before.get(k, 0.0) - after.get(k, 0.0)) <= 1e-9
                   for k in set(before) | set(after))
    return {"qubits": meta["qubits"], "dead": dead, "removed": len(dead),
            "request": reduced, "verified": verified,
            "note": "Phase gates with no later basis change on their wires; the measured "
                    "distribution is unchanged, the unitary is not. No hardware."}


def circuit_inert_controls(request: dict[str, Any]) -> dict[str, Any]:
    """Find controlled gates whose control is still |0> and drop them.

    A cx, cz or ccx never fires while one of its controls (cz: either wire) is exactly |0>:
    a wire is |0> until an x, y or h touches it (as target of cx/ccx, or by a swap with a
    wire that is not |0>). Returns ``inert`` (zero-based positions, each with the ``gate``
    and the ``wire`` that is still |0>), ``request`` (the circuit without them) and
    ``verified`` (the exact output probabilities of both circuits agree within 1e-9). Unlike
    circuit_measurement_dead_gates the output state itself is unchanged, not only the
    distribution. Static analysis plus an exact check; nothing sampled, no hardware."""
    meta, ins = circuits._plan(request)
    fresh = set(range(meta["qubits"]))
    inert: list[dict[str, Any]] = []
    for i, (gate, wires) in enumerate(ins):
        if gate in ("cx", "cz", "ccx"):
            controls = wires if gate == "cz" else wires[:-1] if gate == "ccx" else wires[:1]
            zero = next((w for w in controls if w in fresh), None)
            if zero is not None:
                inert.append({"index": i, "gate": gate, "wire": zero})
            else:
                fresh -= {w for w in wires if not _diagonal_on(gate, wires, w)}
        elif gate == "swap":
            a, b = wires
            if (a in fresh) != (b in fresh):
                fresh ^= {a, b}
        elif gate in ("x", "y", "h"):
            fresh -= set(wires)
    drop = {row["index"] for row in inert}
    kept = [{"gate": g, "qubits": list(w)} for i, (g, w) in enumerate(ins) if i not in drop]
    reduced = {**request, "gates": kept}
    before = circuit_exact_probabilities(request)["probabilities"]
    after = circuit_exact_probabilities(reduced)["probabilities"]
    verified = all(abs(before.get(k, 0.0) - after.get(k, 0.0)) <= 1e-9
                   for k in set(before) | set(after))
    return {"qubits": meta["qubits"], "inert": inert, "removed": len(inert),
            "request": reduced, "verified": verified,
            "note": "Controlled gates with a control still in |0> never act; the output "
                    "state is unchanged. No hardware."}


def circuit_fold_known_controls(request: dict[str, Any]) -> dict[str, Any]:
    """Shrink controlled gates whose controls hold a known classical bit.

    Wires start at |0>; x and y flip a known bit, h makes it unknown, swap exchanges bits and
    cx/ccx with known controls update the target. A control known to be 1 is redundant: cx
    becomes x, ccx becomes cx (or x), cz becomes z on the other wire; a control known to be 0
    drops the gate (as circuit_inert_controls does). Returns ``folded`` (``index``, original
    ``gate``, ``becomes``: the replacement gate name or null when dropped, ``wires`` it
    acted on), ``request`` (the rewritten circuit) and ``verified`` (exact output
    probabilities of both circuits agree within 1e-9). The output state itself is unchanged.
    Static analysis plus an exact check; nothing sampled, no hardware."""
    meta, ins = circuits._plan(request)
    known: dict[int, int | None] = {q: 0 for q in range(meta["qubits"])}
    new: list[tuple[str, list[int]]] = []
    folded: list[dict[str, Any]] = []

    def unknown(wires: list[int]) -> None:
        for w in wires:
            known[w] = None

    for i, (gate, wires) in enumerate(ins):
        wires = list(wires)
        if gate in ("x", "y"):
            known[wires[0]] = None if known[wires[0]] is None else 1 - known[wires[0]]
        elif gate == "h":
            unknown(wires)
        elif gate == "swap":
            known[wires[0]], known[wires[1]] = known[wires[1]], known[wires[0]]
        elif gate in ("cx", "ccx"):
            controls, target = wires[:-1], wires[-1]
            states = [known[c] for c in controls]
            if 0 in states:
                folded.append({"index": i, "gate": gate, "becomes": None, "wires": wires})
                continue
            live = [c for c, s in zip(controls, states) if s is None]
            if len(live) < len(controls):
                name = {0: "x", 1: "cx"}[len(live)]
                folded.append({"index": i, "gate": gate, "becomes": name, "wires": wires})
                wires = live + [target]
                gate = name
            if not live:
                known[target] = None if known[target] is None else 1 - known[target]
            else:
                known[target] = None
        elif gate == "cz":
            states = [known[w] for w in wires]
            if 0 in states:
                folded.append({"index": i, "gate": gate, "becomes": None, "wires": wires})
                continue
            if 1 in states:
                other = wires[1 - states.index(1)] if states[0] != states[1] else wires[1]
                folded.append({"index": i, "gate": gate, "becomes": "z", "wires": wires})
                wires, gate = [other], "z"
        new.append((gate, wires))
    reduced = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in new]}
    before = circuit_exact_probabilities(request)["probabilities"]
    after = circuit_exact_probabilities(reduced)["probabilities"]
    verified = all(abs(before.get(k, 0.0) - after.get(k, 0.0)) <= 1e-9
                   for k in set(before) | set(after))
    return {"qubits": meta["qubits"], "folded": folded, "folded_count": len(folded),
            "request": reduced, "verified": verified,
            "note": "Controls with a known classical bit are folded away; the output "
                    "state is unchanged. No hardware."}


def circuit_elide_swaps(request: dict[str, Any]) -> dict[str, Any]:
    """Remove swap gates by renaming the wires of the gates that follow them.

    A swap only moves states between wires, so it can be absorbed into the wire names of every
    later gate. Returns the rewritten ``request`` (no swaps), ``removed`` (how many), ``output_map``
    (original bit ``w`` of a measured string is bit ``output_map[w]`` of the rewritten circuit;
    qubit zero is the rightmost character) and ``verified`` (the exact output probabilities of
    the original equal those of the rewritten circuit read through ``output_map``, within 1e-9).
    A circuit made only of swaps is rejected (nothing would remain). Static rewrite plus an
    exact check; nothing sampled, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    at = list(range(n))  # at[w]: wire of the rewritten circuit holding original wire w's state
    kept: list[tuple[str, list[int]]] = []
    removed = 0
    for gate, wires in ins:
        if gate == "swap":
            a, b = wires
            at[a], at[b] = at[b], at[a]
            removed += 1
        else:
            kept.append((gate, [at[w] for w in wires]))
    if not kept:
        raise ValueError("the circuit has only swap gates; nothing would remain to run")
    reduced = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in kept]}
    before = circuit_exact_probabilities(request)["probabilities"]
    after = circuit_exact_probabilities(reduced)["probabilities"]
    mapped: dict[str, float] = {}
    for key, p in after.items():
        bits = key[::-1]  # bits[w] is the rewritten wire w
        mapped["".join(bits[at[w]] for w in range(n))[::-1]] = p
    verified = all(abs(before.get(k, 0.0) - mapped.get(k, 0.0)) <= 1e-9
                   for k in set(before) | set(mapped))
    return {"qubits": n, "removed": removed, "request": reduced, "output_map": at,
            "identity_map": at == list(range(n)), "verified": verified,
            "note": "Swaps absorbed into wire names; read each result through output_map. "
                    "No hardware."}


def circuit_defer_flips(request: dict[str, Any]) -> dict[str, Any]:
    """Move x gates to the end of the circuit as a classical readout flip.

    An x gate commutes through cx (on its target) and swap, and an x on a cx control also
    flips the target; those flips are tracked instead of run. Any other gate on a wire with a
    pending flip puts the x gates back just before it. Returns the rewritten ``request``,
    ``flips`` (wires whose measured bit must be inverted, ascending), ``flip_mask`` (bit
    string, qubit zero rightmost: XOR it with every measured string), ``removed`` (x gates
    saved, never negative: when tracking would not shorten the circuit the original is kept)
    and ``verified`` (the exact output probabilities of the original equal those of the
    rewritten circuit after the XOR, within 1e-9). A circuit made only of x gates is
    rejected. Static rewrite plus an exact check; nothing sampled, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    pending: set[int] = set()
    kept: list[tuple[str, list[int]]] = []
    for gate, wires in ins:
        wires = list(wires)
        if gate == "x":
            pending ^= {wires[0]}
        elif gate == "cx":
            if wires[0] in pending:
                pending ^= {wires[1]}
            kept.append((gate, wires))
        elif gate == "swap":
            a, b = wires
            if (a in pending) != (b in pending):
                pending ^= {a, b}
            kept.append((gate, wires))
        else:
            flush = sorted(pending & set(wires))
            kept.extend(("x", [w]) for w in flush)
            pending -= set(flush)
            kept.append((gate, wires))
    if not kept:
        raise ValueError("the circuit has only x gates; nothing would remain to run")
    flips = sorted(pending)
    if len(kept) >= len(ins):
        kept, flips = [(g, list(w)) for g, w in ins], []
    reduced = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in kept]}
    mask = "".join("1" if w in flips else "0" for w in range(n - 1, -1, -1))
    before = circuit_exact_probabilities(request)["probabilities"]
    after = circuit_exact_probabilities(reduced)["probabilities"]
    mapped = {"".join(str(int(a) ^ int(b)) for a, b in zip(key, mask)): p
              for key, p in after.items()}
    verified = all(abs(before.get(k, 0.0) - mapped.get(k, 0.0)) <= 1e-9
                   for k in set(before) | set(mapped))
    return {"qubits": n, "flips": flips, "flip_mask": mask,
            "removed": len(ins) - len(kept), "request": reduced, "verified": verified,
            "note": "x gates deferred to a classical readout flip; XOR flip_mask with each "
                    "measured string. No hardware."}


def circuit_qubit_usage(request: dict[str, Any]) -> dict[str, Any]:
    """Report, per qubit, how many gates touch it and where (idle qubits, hot spots).

    Returns ``qubits``: one entry per wire with ``gates`` (gates touching it), ``two_qubit``
    (those with two or more wires), ``first`` and ``last`` (zero-based gate positions, null
    when idle) and ``idle``; plus ``idle_qubits`` and ``busiest`` (lowest index among the
    wires with most gates, null when the circuit has no gates). Static analysis of the
    request: nothing is simulated, no hardware."""
    meta, ins = circuits._plan(request)
    rows = [{"qubit": q, "gates": 0, "two_qubit": 0, "first": None, "last": None, "idle": True}
            for q in range(meta["qubits"])]
    for index, (_, wires) in enumerate(ins):
        for w in wires:
            row = rows[w]
            row["gates"] += 1
            row["two_qubit"] += len(wires) >= 2
            row["first"] = index if row["first"] is None else row["first"]
            row["last"] = index
            row["idle"] = False
    top = max((r["gates"] for r in rows), default=0)
    return {"qubits": rows, "idle_qubits": [r["qubit"] for r in rows if r["idle"]],
            "busiest": next((r["qubit"] for r in rows if r["gates"] == top), None) if top else None,
            "gates_total": len(ins), "note": "Static usage by wire; no hardware."}


def circuit_fault_reach(request: dict[str, Any], qubit: StrictInt,
                        after: StrictInt = 0, error: str = "any") -> dict[str, Any]:
    """Which qubits a fault on one wire can reach, and through which gates.

    ``error`` (default "any") keeps the conservative reading below. With "x", "z" or "y" the
    fault is that Pauli and it is followed through the gates with their Pauli rules (h swaps
    x and z, cx spreads x from control to target and z from target to control, cz turns x
    into z on the other wire, swap moves it, s/t turn x into x and z, ccx spreads everything),
    so for example a z fault on a cx control reaches nothing else.

    The fault is an arbitrary error placed on ``qubit`` just before the gate at position
    ``after`` (0 = before the whole circuit, number of gates = after the last one). Walking the
    gates in order, any gate with a wire already reached spreads the fault to all its wires.
    Returns ``reached`` (ascending, includes ``qubit``), ``safe`` (qubits no error can touch:
    their measured marginal is guaranteed unchanged), ``spread`` (gate positions at or after
    ``after`` that carried the fault) and ``first_reach`` (per reached qubit, the gate position
    that first brought the fault there, null for ``qubit`` itself). Conservative: it ignores
    that some gates stop some errors (a z fault on a cx control does not spread). Static, no
    simulation, no hardware."""
    meta, ins = circuits._plan(request)
    n = meta["qubits"]
    for name, value, low, high in (("qubit", qubit, 0, n - 1), ("after", after, 0, len(ins))):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{name} must be an integer in {low}..{high}")
    if error not in ("any", "x", "z", "y"):
        raise ValueError("error must be 'any', 'x', 'z' or 'y'")
    reached = {qubit}
    first: dict[int, int | None] = {qubit: None}
    spread: list[int] = []
    xs = {qubit} if error in ("any", "x", "y") else set()
    zs = {qubit} if error in ("any", "z", "y") else set()
    for index in range(after, len(ins)):
        gate, wires = ins[index][0], ins[index][1]
        if reached & set(wires):
            spread.append(index)
            if error == "any":
                for wire in wires:
                    if wire not in reached:
                        reached.add(wire)
                        first[wire] = index
                continue
            # Pauli-sensitive rules: xs/zs hold the wires that may carry an X or Z component.
            old_x, old_z = set(xs), set(zs)
            if gate == "h":
                w = wires[0]
                xs.discard(w), zs.discard(w)
                xs |= {w} & old_z
                zs |= {w} & old_x
            elif gate in ("s", "sdg", "t", "tdg"):
                zs |= {wires[0]} & old_x
            elif gate == "cx":
                c, t = wires
                if c in old_x:
                    xs.add(t)
                if t in old_z:
                    zs.add(c)
            elif gate == "cz":
                a, b = wires
                zs |= ({b} if a in old_x else set()) | ({a} if b in old_x else set())
            elif gate == "swap":
                a, b = wires
                for s, o in ((xs, old_x), (zs, old_z)):
                    s.difference_update(wires)
                    s |= ({b} if a in o else set()) | ({a} if b in o else set())
            elif gate == "ccx":
                xs |= set(wires)
                zs |= set(wires)
            for wire in (xs | zs) - reached:
                reached.add(wire)
                first[wire] = index
    return {"qubits": n, "qubit": qubit, "after": after, "error": error,
            "reached": sorted(reached),
            "safe": [q for q in range(n) if q not in reached], "spread": spread,
            "first_reach": [{"qubit": q, "gate": first[q]} for q in sorted(reached)],
            "note": "Conservative structural reach of one fault; no simulation, no hardware."}


def circuit_lint(request: dict[str, Any], fix: StrictBool = False,
                 basis: list[str] | None = None,
                 directed_map: list[list[StrictInt]] | None = None,
                 limits: dict[str, StrictInt] | None = None) -> dict[str, Any]:
    """Review a circuit before running it and list concrete findings.

    ``limits`` (optional, keys among depth, gates, two_qubit, qubits, t_count, whole numbers
    as in circuit_check_limits; t_count budgets t and tdg gates) adds a warning ``over_limits`` on the original circuit and, with
    fix, ``fixed_remaining.limits``: the same check on the fixed circuit (its own width).

    One call instead of chaining circuit_qubit_usage and circuit_simplify(all_rules). Each
    finding has ``code``, ``severity`` ("warning" or "info"), ``detail`` and ``gates``
    or ``qubits``: ``empty_circuit`` (no gates), ``idle_qubit`` (declared wires no gate
    touches, they only read 0) and ``removable_gates`` (gates the exact all_rules
    rewrite would drop, as many as ``removed_gates``; ``gates`` lists the removed pairs as
    circuit_simplify reports them, with positions in the original).
    ``clean`` is true when there are no findings. With ``fix=true`` the result also has
    ``fixed``: the request after dropping the removable gates and the idle qubits (qubits
    renumbered in order, so outcome strings lose the idle bits), plus ``fixed_qubits``,
    ``fixed_gates``, ``fixed_active`` (original wire behind each fixed wire, ready for
    circuit_expand_counts) and ``fixed_mapping`` (original wire as a string -> fixed wire); a circuit without gates is returned unchanged. With ``basis`` (distinct
    gate names, as in circuit_basis_check) a warning ``outside_basis`` lists the gates the
    target basis does not offer (``gates`` with ``index``, ``gate``, ``qubits`` and
    ``outside_counts``); it is evaluated on the original circuit and fix does not rewrite
    them. With ``directed_map`` (allowed [control, target] pairs, as in circuit_directed_check)
    a warning ``coupling_violation`` lists the multi-qubit gates that are ``reversed``,
    ``absent`` or ``unsupported`` (``gates``, ``counts`` and ``fix``, the tool that resolves
    them); it is not rewritten by fix. With fix and basis and/or directed_map the result
    also has ``fixed_remaining``: the same checks re-run on the fixed circuit in its own
    numbering (``outside_basis``, ``coupling`` and ``fixed_directed_map``, the pairs whose
    two qubits survive, renumbered); when only reversed cx remain, ``coupling.oriented`` is the
    fixed circuit already oriented to that map (exact identity) and ``coupling.flipped_gates``
    how many cx were flipped. Static analysis: nothing is simulated, no hardware."""
    meta, ins = circuits._plan(request)
    findings: list[dict[str, Any]] = []
    limit_args: dict[str, int] = {}
    if limits is not None:
        if (not isinstance(limits, dict) or not limits
                or set(limits) - {"depth", "gates", "two_qubit", "qubits", "t_count"}):
            raise ValueError("limits must be a non-empty object with keys among "
                             "depth, gates, two_qubit, qubits, t_count")
        limit_args = {f"max_{k}": v for k, v in limits.items()}
        sized = circuit_check_limits(request, **limit_args)  # same validation and errors
        if not sized["fits"]:
            findings.append({"code": "over_limits", "severity": "warning",
                             "violations": sized["violations"], "checks": sized["checks"],
                             "detail": "The circuit exceeds the limits you stated; "
                                       "circuit_max_prefix or circuit_simplify can shrink it."})
    if basis is not None:
        check = circuit_basis_check(request, basis)  # validates basis, same errors
        if check["outside"]:
            findings.append({"code": "outside_basis", "severity": "warning",
                             "gates": check["outside"],
                             "outside_counts": check["outside_counts"],
                             "detail": "These gates are not in the target basis; "
                                       "circuit_rebase or circuit_decompose can rewrite some."})
    if directed_map is not None:
        directed = circuit_directed_check(request, directed_map)  # same validation and errors
        bad = [g for g in directed["gates"] if g["status"] != "ok"]
        if bad:
            findings.append({"code": "coupling_violation", "severity": "warning",
                             "gates": bad, "counts": directed["counts"],
                             "fix": directed["fix"],
                             "detail": "These gates do not fit the directed coupling map; "
                                       "the tool named in fix resolves them."})
    if not ins:
        findings.append({"code": "empty_circuit", "severity": "warning",
                         "detail": "The circuit has no gates; every shot reads all zeros."})
    idle = circuit_qubit_usage(request)["idle_qubits"] if ins else []
    if idle:
        findings.append({"code": "idle_qubit", "severity": "info", "qubits": idle,
                         "detail": "No gate touches these qubits; they always read 0."})
    removed = 0
    if ins:
        slim = circuit_simplify(request, all_rules=True)
        removed = len(ins) - slim["gate_count"]
        if removed:
            findings.append({"code": "removable_gates", "severity": "warning",
                             "removed_gates": removed, "gates": slim["removed"],
                             "detail": "These gates cancel or merge exactly; "
                                       "circuit_simplify with all_rules removes them."})
    out = {"findings": findings, "clean": not findings, "removed_gates": removed,
           "gates_total": len(ins), "qubits": meta["qubits"],
           "note": "Static lint; no hardware."}
    if fix:
        fixed = request
        fixed_active = list(range(meta["qubits"]))  # original wire behind each fixed wire
        if ins:
            fixed = circuit_simplify(request, all_rules=True)["request"]
            if circuits._plan(fixed)[1]:  # compact rejects a circuit left without gates
                compacted = circuit_compact(fixed)
                fixed, fixed_active = compacted["request"], compacted["active"]
        fixed_meta, fixed_ins = circuits._plan(fixed)
        out.update({"fixed": fixed, "fixed_qubits": fixed_meta["qubits"],
                    "fixed_gates": len(fixed_ins), "fixed_active": fixed_active,
                    "fixed_mapping": {str(old): new for new, old in enumerate(fixed_active)}})
        if basis is not None or directed_map is not None or limit_args:
            out["fixed_remaining"] = _lint_fixed_remaining(
                fixed, fixed_active, basis, directed_map)
            if limit_args:
                out["fixed_remaining"]["limits"] = circuit_check_limits(fixed, **limit_args)
    return out


def _lint_fixed_remaining(fixed: dict[str, Any], active: list[int],
                          basis: list[str] | None,
                          directed_map: list[list[int]] | None) -> dict[str, Any]:
    """Re-run the basis and coupling checks on the fixed circuit, in its own numbering."""
    remaining: dict[str, Any] = {}
    if basis is not None:
        check = circuit_basis_check(fixed, basis)
        remaining["outside_basis"] = {"gates": check["outside"],
                                      "outside_counts": check["outside_counts"]}
    if directed_map is not None:
        new_of = {old: new for new, old in enumerate(active)}
        pairs = [[new_of[c], new_of[t]] for c, t in directed_map
                 if c in new_of and t in new_of]
        remaining["fixed_directed_map"] = pairs
        if pairs:
            check = circuit_directed_check(fixed, pairs)
            remaining["coupling"] = {"counts": check["counts"],
                                     "compatible": check["compatible"], "fix": check["fix"]}
            if check["fix"] == "circuit_orient_cx":
                # Only reversed cx remain: hand over the fixed circuit already oriented, in
                # its own numbering (exact identity), so no second call is needed.
                try:
                    oriented = circuit_orient_cx(fixed, pairs)
                    remaining["coupling"]["oriented"] = oriented["request"]
                    remaining["coupling"]["flipped_gates"] = oriented["flipped_gates"]
                except ValueError:  # expansion beyond the gate limit: leave the hint only
                    pass
            elif check["fix"] == "circuit_route":
                # Absent pairs remain: hand over the fixed circuit already routed on the
                # (undirected) edges of the map, in its own numbering; direction of the cx
                # is not touched, so reversed ones may still need circuit_orient_cx.
                try:
                    routed = circuit_route(fixed, coupling_map=pairs)
                    remaining["coupling"]["routed"] = routed["request"]
                    remaining["coupling"]["swaps_inserted"] = routed["swaps_inserted"]
                except ValueError:  # unreachable pair, ccx or gate limit: leave the hint only
                    pass
        else:  # no allowed pair survives: every multi-qubit gate is absent (ccx unsupported)
            counts = {"ok": 0, "reversed": 0, "absent": 0, "unsupported": 0}
            for gate, wires in circuits._plan(fixed)[1]:
                if len(wires) > 1:
                    counts["unsupported" if gate == "ccx" else "absent"] += 1
            fix = ("circuit_route" if counts["absent"]
                   else "circuit_decompose" if counts["unsupported"] else None)
            remaining["coupling"] = {"counts": counts, "compatible": fix is None, "fix": fix}
    return remaining


def circuit_light_cone(request: dict[str, Any], qubits: list[StrictInt],
                       z_basis: StrictBool = False) -> dict[str, Any]:
    """Keep only the gates that can influence the measurement of the chosen qubits.

    Walks the circuit backwards: a gate stays when it touches a qubit already in the cone,
    and then all of its qubits join the cone. With ``z_basis`` true the cone is sharper: a
    wire that is only read by its computational-basis value (the chosen qubits at the end, the
    controls of a kept cx/ccx, the wires of a kept cz) is not disturbed by gates that act on
    it through its value alone (z, s, t, cz, a cx/ccx control), so those gates are dropped
    and, e.g., a cx whose control is the chosen qubit no longer pulls its target in. Wires a
    kept gate really changes (and every wire an earlier non-diagonal gate reads) keep every
    earlier gate. Dropped gates cannot change the outcome
    distribution of ``qubits`` (their marginal), though other qubits may differ. Returns the
    reduced ``request`` (same qubit count, shots, seed and readout settings), ``kept`` and
    ``dropped`` gate indices of the original, ``cone_qubits`` and ``gate_count``. Static
    rewrite: nothing is simulated, no hardware."""
    metadata, instructions = circuits._plan(request)
    if not isinstance(qubits, list) or not qubits:
        raise ValueError("qubits must be a non-empty list of qubit indices")
    if any(isinstance(q, bool) or not isinstance(q, int) or not 0 <= q < metadata["qubits"]
           for q in qubits):
        raise ValueError(f"qubits must be integers in 0..{metadata['qubits'] - 1}")
    if len(set(qubits)) != len(qubits):
        raise ValueError("qubits must not repeat")
    cone = set(qubits)
    keep: list[int] = []
    if z_basis:
        # ``cone`` = wires whose value is read; ``full`` = wires whose phase also matters
        # (a kept gate changes them), so every earlier gate on them stays.
        full: set[int] = set()
        for index in range(len(instructions) - 1, -1, -1):
            gate, wires = instructions[index]
            if not any(w in full or (w in cone and not _diagonal_on(gate, wires, w))
                       for w in wires):
                continue
            keep.append(index)
            for w in wires:
                (cone if _diagonal_on(gate, wires, w) else full).add(w)
        cone |= full
    else:
        for index in range(len(instructions) - 1, -1, -1):
            wires = instructions[index][1]
            if cone.intersection(wires):
                keep.append(index)
                cone.update(wires)
    keep.reverse()
    reduced = {**request, "gates": [{"gate": instructions[i][0],
                                     "qubits": list(instructions[i][1])} for i in keep]}
    return {"request": reduced, "kept": keep,
            "dropped": [i for i in range(len(instructions)) if i not in set(keep)],
            "cone_qubits": sorted(cone), "gate_count": len(keep),
            "note": "Marginal of the chosen qubits is preserved; other qubits may change. "
                    "No hardware."}


def circuit_compact(request: dict[str, Any]) -> dict[str, Any]:
    """Drop the qubits no gate touches and renumber the rest, keeping their order.

    An idle qubit stays in |0> for the whole circuit, so it only adds a constant 0 bit to every
    outcome. Returns the compacted ``request`` (fewer qubits, same gates renumbered, same shots,
    seed and readout settings), ``active`` and ``idle`` original qubit indices, ``mapping``
    (original index as a string -> new index) and ``qubits``. A circuit without gates is
    rejected because no qubit would remain. Static rewrite: no simulator, no hardware."""
    metadata, instructions = circuits._plan(request)
    if not instructions:
        raise ValueError("the circuit has no gates, so no qubit would remain")
    active = sorted({w for _, wires in instructions for w in wires})
    new_index = {old: new for new, old in enumerate(active)}
    compact = {**request, "qubits": len(active),
               "gates": [{"gate": g, "qubits": [new_index[w] for w in wires]}
                         for g, wires in instructions]}
    by_qubit = request.get("readout_error_by_qubit")
    if isinstance(by_qubit, dict):  # keys are qubit indices: renumber, drop the idle ones
        kept = {str(new_index[int(k)]): v for k, v in by_qubit.items() if int(k) in new_index}
        if kept:
            compact["readout_error_by_qubit"] = kept
        else:
            compact.pop("readout_error_by_qubit")
    circuits._plan(compact)  # the rewrite must itself be a valid request
    return {"request": compact, "qubits": len(active), "active": active,
            "idle": [q for q in range(metadata["qubits"]) if q not in new_index],
            "mapping": {str(old): new for old, new in new_index.items()},
            "note": "Idle qubits always read 0; their bits are removed from the outcomes. "
                    "No hardware."}


def circuit_expand_counts(counts: dict[str, StrictInt], active: list[StrictInt],
                          qubits: StrictInt) -> dict[str, Any]:
    """Undo ``circuit_compact`` on a measured histogram: put the idle qubits' 0 bits back.

    ``counts`` were measured on the compacted circuit (width = len(active)); ``active`` is the
    ``active`` list that ``circuit_compact`` returned (strictly increasing original indices) and
    ``qubits`` the original qubit count. Compact qubit ``i`` goes back to original qubit
    ``active[i]``; every other qubit reads 0. Qubit zero stays the rightmost bit and the counts
    are unchanged. Pure relabelling of a sample you already have: nothing is run."""
    width, hist, total = _histogram("counts", counts)
    if type(qubits) is not int or not 1 <= qubits <= 8:
        raise ValueError("qubits must be an integer from 1 to 8")
    if (not isinstance(active, list) or len(active) != width
            or any(type(q) is not int or not 0 <= q < qubits for q in active)
            or any(a >= b for a, b in zip(active, active[1:]))):
        raise ValueError(f"active must be {width} strictly increasing integers from 0 to "
                         f"{qubits - 1}, one per qubit of the counts")
    expanded: dict[str, int] = {}
    for state, value in hist.items():
        bits = ["0"] * qubits
        for new, old in enumerate(active):
            bits[qubits - 1 - old] = state[width - 1 - new]
        key = "".join(bits)
        expanded[key] = expanded.get(key, 0) + value
    return {"schema_version": 1, "qubits": qubits, "total": total,
            "counts": {k: expanded[k] for k in sorted(expanded)},
            "idle": [q for q in range(qubits) if q not in set(active)],
            "bit_order": "Qubit zero on the right",
            "note": "Idle qubits are added as 0 bits; counts are unchanged. Nothing was run."}


def circuit_canonical(request: dict[str, Any]) -> dict[str, Any]:
    """Rewrite the circuit in a canonical gate order so equal circuits compare equal.

    Gates on disjoint qubits commute, so the circuit is scheduled into ASAP layers (as in
    circuit_layers) and each layer is sorted by its smallest qubit, then by its qubit tuple.
    The order of gates that share a qubit never changes, so the unitary is exactly preserved.
    Returns the reordered ``request``, ``order`` (original gate index at each new position),
    ``changed`` and ``depth``. Static rewrite: nothing is simulated, no hardware."""
    _, instructions = circuits._plan(request)
    layers = circuit_layers(request)["layers"]
    order = [item["index"]
             for layer in layers
             for item in sorted(layer, key=lambda g: (min(g["qubits"]), g["qubits"]))]
    canonical = {**request, "gates": [{"gate": instructions[i][0],
                                       "qubits": list(instructions[i][1])} for i in order]}
    circuits._plan(canonical)
    return {"request": canonical, "order": order, "changed": order != sorted(order),
            "depth": len(layers),
            "note": "Same unitary: only gates on disjoint qubits are reordered. No hardware."}


_CLIFFORD_GATES = frozenset({"x", "y", "z", "h", "s", "sdg", "cx", "cz", "swap"})
_T_GATES = frozenset({"t", "tdg"})
_CCX_T_COUNT = 7  # standard Toffoli decomposition: 7 T/Tdg gates, 6 CX, 2 H


def circuit_resources(request: dict[str, Any]) -> dict[str, Any]:
    """Count the gates of a circuit by kind: Clifford, T and Toffoli, and two-qubit gates.

    ``t_count`` counts t/tdg gates; ``t_count_with_ccx`` also charges 7 T gates per ccx (the
    standard Toffoli decomposition, an upper-bound convention, not an optimum). Static
    count: nothing is simulated, no hardware."""
    _, instructions = circuits._plan(request)
    per_gate: dict[str, int] = {}
    for gate, _ in instructions:
        per_gate[gate] = per_gate.get(gate, 0) + 1
    t_count = sum(n for g, n in per_gate.items() if g in _T_GATES)
    ccx = per_gate.get("ccx", 0)
    return {"gates": len(instructions), "per_gate": dict(sorted(per_gate.items())),
            "clifford": sum(n for g, n in per_gate.items() if g in _CLIFFORD_GATES),
            "t_count": t_count, "ccx": ccx, "t_count_with_ccx": t_count + _CCX_T_COUNT * ccx,
            "two_qubit": sum(n for g, n in per_gate.items() if circuits.GATE_ARITY[g] == 2),
            "depth": len(circuit_layers(request)["layers"]),
            "note": "Static gate count; ccx charged 7 T by convention. No hardware."}


def circuit_components(request: dict[str, Any]) -> dict[str, Any]:
    """Split a circuit into groups of qubits that never interact.

    Two qubits belong to the same component when a chain of multi-qubit gates (cx, cz, swap,
    ccx) links them. Components are independent: no gate couples them, so each could be
    simulated or run on its own. Returns ``components`` (sorted by smallest qubit; each with
    its ``qubits``, ``gate_count`` and 0-based ``gates`` positions in the original list),
    ``idle`` qubits that no gate touches, and ``separable`` (more than one component).
    Static analysis: nothing is simulated, no hardware."""
    metadata, instructions = circuits._plan(request)
    parent = list(range(metadata["qubits"]))

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    touched: set[int] = set()
    for _, wires in instructions:
        touched.update(wires)
        for other in wires[1:]:
            parent[find(other)] = find(wires[0])
    groups: dict[int, dict[str, Any]] = {}
    for qubit in sorted(touched):
        groups.setdefault(find(qubit), {"qubits": [], "gates": []})["qubits"].append(qubit)
    for index, (_, wires) in enumerate(instructions):
        groups[find(wires[0])]["gates"].append(index)
    components = sorted(({"qubits": g["qubits"], "gate_count": len(g["gates"]),
                          "gates": g["gates"]} for g in groups.values()),
                        key=lambda c: c["qubits"][0])
    return {"qubits": metadata["qubits"], "components": components,
            "component_count": len(components),
            "idle": [q for q in range(metadata["qubits"]) if q not in touched],
            "separable": len(components) > 1,
            "note": "Qubits linked by multi-qubit gates; static analysis, nothing was run."}


def circuit_split(request: dict[str, Any]) -> dict[str, Any]:
    """Cut a circuit into one ready-to-run request per independent group of qubits.

    Uses the components of circuit_components: each ``parts`` item has the original ``qubits``
    of the group, its ``gate_count`` and a ``request`` with only that group's gates, renumbered
    from 0 (same shots, seed and readout settings; per-qubit readout errors follow their
    qubits), so each part can be validated or simulated on its own. Idle qubits belong to no
    part and are listed in ``idle``. Static rewrite: nothing is simulated, no hardware."""
    parts_info = circuit_components(request)
    _, instructions = circuits._plan(request)
    parts = []
    for component in parts_info["components"]:
        sub = {**request, "gates": [{"gate": instructions[i][0],
                                     "qubits": list(instructions[i][1])}
                                    for i in component["gates"]]}
        parts.append({"qubits": component["qubits"], "gate_count": component["gate_count"],
                      "request": circuit_compact(sub)["request"]})
    return {"parts": parts, "part_count": len(parts), "idle": parts_info["idle"],
            "note": "One request per independent qubit group, renumbered from 0; "
                    "static rewrite, nothing was run."}


def circuit_split_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Check that simulating the parts of circuit_split reproduces the whole circuit.

    Computes the exact ideal probabilities of every part (circuit_split) on its own, multiplies
    them back into the original qubit positions (idle qubits stay 0; qubit zero is the rightmost
    character) and compares with the exact probabilities of the complete circuit. Returns
    ``consistent`` (largest absolute difference below 1e-9), ``max_difference``, ``parts`` (each
    with its original ``qubits`` and exact ``probabilities``) and the recombined
    ``probabilities``. The cost is the sum of 2**k over the parts instead of 2**n, but the
    complete circuit is also run here as the reference. Local exact calculation, no hardware."""
    split = circuit_split(request)
    n = circuits._plan(request)[0]["qubits"]
    whole = circuit_exact_probabilities(request)["probabilities"]
    combined: dict[int, float] = {0: 1.0}
    parts = []
    for part in split["parts"]:
        probs = circuit_exact_probabilities(part["request"])["probabilities"]
        parts.append({"qubits": part["qubits"], "probabilities": probs})
        merged: dict[int, float] = {}
        for base, weight in combined.items():
            for bits, p in probs.items():
                value = base
                for local, original in enumerate(part["qubits"]):
                    if bits[len(bits) - 1 - local] == "1":
                        value |= 1 << original
                merged[value] = merged.get(value, 0.0) + weight * p
        combined = merged
    recombined = {format(v, f"0{n}b"): p for v, p in sorted(combined.items()) if p > 1e-12}
    keys = set(recombined) | set(whole)
    gap = max((abs(recombined.get(k, 0.0) - whole.get(k, 0.0)) for k in keys), default=0.0)
    return {"qubits": n, "part_count": split["part_count"], "idle": split["idle"],
            "parts": parts, "probabilities": recombined,
            "max_difference": float(gap), "consistent": bool(gap < 1e-9),
            "note": "Exact ideal probabilities, parts recombined by product; "
                    "simulation only, no hardware."}


def circuit_clifford_check(request: dict[str, Any]) -> dict[str, Any]:
    """Say whether a circuit uses only Clifford gates and where it stops being Clifford.

    Clifford circuits (x, y, z, h, s, sdg, cx, cz, swap) can be simulated efficiently on a
    classical computer (Gottesman-Knill); t, tdg and ccx leave that class. Returns ``clifford``
    (true when every gate is Clifford, also for an empty circuit), ``non_clifford`` (0-based
    ``index``, ``gate`` and ``qubits`` of each offending gate), ``first_non_clifford`` (index or
    null), ``clifford_prefix`` (gates before the first offender) and ``clifford_fraction``.
    Static gate-set check: nothing is simulated, no hardware."""
    _, instructions = circuits._plan(request)
    offenders = [{"index": i, "gate": g, "qubits": list(w)}
                 for i, (g, w) in enumerate(instructions) if g not in _CLIFFORD_GATES]
    total = len(instructions)
    return {"gates": total, "clifford": not offenders, "non_clifford": offenders,
            "first_non_clifford": offenders[0]["index"] if offenders else None,
            "clifford_prefix": offenders[0]["index"] if offenders else total,
            "clifford_fraction": (total - len(offenders)) / total if total else 1.0,
            "note": "Gate-set check only (Clifford = efficiently simulable classically); "
                    "static analysis, nothing was run."}


def circuit_basis_check(request: dict[str, Any], basis: list[str]) -> dict[str, Any]:
    """Say whether a circuit fits a target gate basis and which gates fall outside it.

    ``basis`` is a non-empty list of distinct gate names of the circuit format (for example
    ``["h", "cx"]`` for a device that only offers those). Returns ``supported`` (true when every
    gate is in the basis, also for an empty circuit), ``outside`` (0-based ``index``, ``gate``
    and ``qubits`` of each gate not in the basis), ``outside_counts`` per gate name,
    ``unused_basis`` (basis gates the circuit never uses) and ``rewritable``: for each outside
    gate name that circuit_decompose can rewrite (cz, swap, ccx), whether its rewrite uses only
    basis gates. Static check: nothing is rewritten or simulated, no hardware."""
    if (not isinstance(basis, (list, tuple)) or not basis or
            len(set(basis)) != len(basis) or
            any(type(g) is not str or g not in circuits.GATE_ARITY for g in basis)):
        raise ValueError("basis must be distinct gate names among "
                         + ", ".join(circuits.GATE_ARITY))
    _, instructions = circuits._plan(request)
    allowed = set(basis)
    outside = [{"index": i, "gate": g, "qubits": list(w)}
               for i, (g, w) in enumerate(instructions) if g not in allowed]
    counts: dict[str, int] = {}
    first_wires: dict[str, tuple[int, ...]] = {}
    for item in outside:
        counts[item["gate"]] = counts.get(item["gate"], 0) + 1
        first_wires.setdefault(item["gate"], tuple(item["qubits"]))
    rewritable = {g: all(part in allowed for part, _ in _decompose_gate(g, first_wires[g]))
                  for g in counts if g in DECOMPOSABLE}
    used = {g for g, _ in instructions}
    return {"gates": len(instructions), "supported": not outside, "outside": outside,
            "outside_counts": counts,
            "unused_basis": [g for g in basis if g not in used],
            "rewritable": rewritable,
            "note": "Gate-name check against the given basis; static analysis, nothing was "
                    "rewritten or run."}


def circuit_rebase(request: dict[str, Any], basis: list[str],
                   verify: StrictBool = False) -> dict[str, Any]:
    """Rewrite a circuit so that every gate belongs to ``basis`` (the step after basis_check).

    Rules, each used only when its output gates end up in the basis: cz -> h cx h, swap ->
    cx cx cx, ccx -> the 15-gate Toffoli (h, cx, t, tdg), cx -> h cz h;
    one-qubit gates (exact up to global phase): z -> s s, h x h or t^4 / tdg^4, x -> h z h, y -> z x or z h z h,
    s -> t t or sdg x3, sdg -> tdg tdg or s x3, t -> tdg x7, tdg -> t x7. Rules chain up to three
    levels (swap on an h,cz basis -> cx cx cx -> nine gates). Gates already in the
    basis stay in place. If some gate outside the basis has no applicable rule the call raises
    ValueError naming the gate and its 0-based index; nothing partial is returned. Returns the
    rewritten ``request``, ``rebased`` (0-based original index, gate, gates it became), gate
    counts, ``two_qubit_gates`` and circuit ``depth`` before and after (the cost of adapting to
    the basis), and ``verified`` (exact circuit_equivalent,
    at most 6 qubits touched by gates) when ``verify`` is true. Static rewrite: no routing, no hardware."""
    if (not isinstance(basis, (list, tuple)) or not basis or
            len(set(basis)) != len(basis) or
            any(type(g) is not str or g not in circuits.GATE_ARITY for g in basis)):
        raise ValueError("basis must be distinct gate names among "
                         + ", ".join(circuits.GATE_ARITY))
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    _, instructions = circuits._plan(request)
    allowed = set(basis)

    def _cx_as_cz(gate, wires):
        a, b = wires
        return [("h", (b,)), ("cz", (a, b)), ("h", (b,))]

    def _seq(*names):
        return lambda gate, wires: [(n, wires) for n in names]

    # candidate rewrites per gate, tried in order until one ends up inside the basis; the
    # one-qubit rules are exact up to a global phase (y = i z x), which circuit_equivalent ignores
    rules = {"cz": [_decompose_gate], "swap": [_decompose_gate], "ccx": [_decompose_gate],
             "cx": [_cx_as_cz],
             # z = t^4 = tdg^4 (exact): a base with only tdg (or only t) reaches z, x and y
             "z": [_seq("s", "s"), _seq("h", "x", "h"), _seq("t", "t", "t", "t"),
                   _seq("tdg", "tdg", "tdg", "tdg"),
                   # Paulis: x y = i z (up to global phase), so {x, y} reaches z
                   _seq("x", "y")],
             "x": [_seq("h", "z", "h"), _seq("y", "z")],  # y z = i x: {y, z} reaches x
             # y = z h z h (up to phase): keeps z one level deep so Clifford+T (h, t) can reach it
             "y": [_seq("z", "x"), _seq("z", "h", "z", "h")], "s": [_seq("t", "t"), _seq("sdg", "sdg", "sdg")],
             "sdg": [_seq("tdg", "tdg"), _seq("s", "s", "s")],
             # t has order 8: t = tdg^7 and tdg = t^7 (exact, no phase), for a base with only one
             "t": [_seq(*["tdg"] * 7)], "tdg": [_seq(*["t"] * 7)]}

    def _expand(gate, wires, levels):
        # a rule may emit gates that themselves need a rule (swap -> cx -> h cz h on a cz
        # device); follow at most ``levels`` rewrites, return None when it never fits the basis
        if gate in allowed:
            return [(gate, wires)]
        if levels == 0:
            return None
        for rule in rules.get(gate, ()):
            out_parts: list[tuple[str, tuple[int, ...]]] = []
            for part, part_wires in rule(gate, wires):
                sub = _expand(part, tuple(part_wires), levels - 1)
                if sub is None:
                    break
                out_parts.extend(sub)
            else:
                return out_parts
        return None

    rewritten: list[tuple[str, tuple[int, ...]]] = []
    rebased = []
    for index, (gate, wires) in enumerate(instructions):
        if gate in allowed:
            rewritten.append((gate, wires))
            continue
        parts = _expand(gate, wires, 3)
        if parts is None:
            raise ValueError(f"gate {gate} at index {index} cannot be rewritten with the basis")
        rebased.append({"index": index, "gate": gate, "became": len(parts)})
        rewritten.extend(parts)
    result = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in rewritten]}
    circuits._plan(result)  # raises if the expansion exceeds the gate limit

    def _two_plus(items):
        return sum(len(w) > 1 for _, w in items)

    out = {"request": result, "rebased": rebased, "rebased_gates": len(rebased),
           "gate_count": {"before": len(instructions), "after": len(rewritten)},
           "two_qubit_gates": {"before": _two_plus(instructions), "after": _two_plus(rewritten)},
           "depth": {"before": circuit_layers(request)["depth"],
                     "after": circuit_layers(result)["depth"]},
           "note": "Static rewrite into the given basis; no routing, no optimisation, "
                   "no hardware."}
    if verify:
        out["verified"] = _verified_block(request, result)
    return out


def circuit_orient_cx(request: dict[str, Any], directed_map: list[list[StrictInt]],
                      verify: StrictBool = False) -> dict[str, Any]:
    """Make every cx follow the direction of a directed coupling map (control -> target).

    ``directed_map`` lists the allowed [control, target] pairs (at most 28). A cx on an allowed
    pair stays; a cx whose reverse pair is allowed becomes h h cx h h (control and target swap
    roles, exact identity). cz and swap are symmetric, so they only need the pair allowed in
    either direction; ccx and cx/cz/swap on a pair absent from the map raise ValueError naming
    the gate and its 0-based index (no partial result; routing is circuit_route). Returns the
    rewritten ``request``, ``flipped`` (0-based original index, control, target as written, and
    the allowed direction), gate counts, ``depth`` before and after and ``verified`` (exact
    circuit_equivalent, at most 6 qubits touched by gates) when ``verify`` is true. Static rewrite, no hardware."""
    circuits._plan(request)
    qubits = request["qubits"]
    if (not isinstance(directed_map, list) or not directed_map
            or len(directed_map) > MAX_COUPLING_EDGES
            or not all(isinstance(e, list) and len(e) == 2 and
                       all(type(q) is int and 0 <= q < qubits for q in e) and e[0] != e[1]
                       for e in directed_map)):
        raise ValueError(f"directed_map must be 1 to {MAX_COUPLING_EDGES} [control, target] "
                         f"pairs of distinct integer qubits in 0..{qubits - 1}")
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    allowed = {(e[0], e[1]) for e in directed_map}
    _, instructions = circuits._plan(request)
    rewritten: list[tuple[str, tuple[int, ...]]] = []
    flipped = []
    for index, (gate, wires) in enumerate(instructions):
        if len(wires) == 1:
            rewritten.append((gate, wires))
            continue
        if gate == "ccx":
            raise ValueError(f"gate ccx at index {index} is not supported by a coupling map")
        a, b = wires
        if gate in ("cz", "swap"):
            if (a, b) not in allowed and (b, a) not in allowed:
                raise ValueError(f"gate {gate} at index {index} acts on a pair "
                                 "absent from the map")
            rewritten.append((gate, wires))
        elif (a, b) in allowed:
            rewritten.append((gate, wires))
        elif (b, a) in allowed:
            flipped.append({"index": index, "control": a, "target": b,
                            "allowed": [b, a]})
            rewritten.extend([("h", (a,)), ("h", (b,)), ("cx", (b, a)),
                              ("h", (a,)), ("h", (b,))])
        else:
            raise ValueError(f"gate cx at index {index} acts on a pair absent from the map")
    result = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in rewritten]}
    circuits._plan(result)  # raises if the expansion exceeds the gate limit
    out = {"request": result, "flipped": flipped, "flipped_gates": len(flipped),
           "gate_count": {"before": len(instructions), "after": len(rewritten)},
           "depth": {"before": circuit_layers(request)["depth"],
                     "after": circuit_layers(result)["depth"]},
           "note": "Static rewrite to the map direction; no routing, no optimisation, "
                   "no hardware."}
    if verify:
        out["verified"] = _verified_block(request, result)
    return out


def circuit_directed_check(request: dict[str, Any],
                           directed_map: list[list[StrictInt]]) -> dict[str, Any]:
    """Report, without rewriting, how every multi-qubit gate fits a directed coupling map.

    ``directed_map`` lists the allowed [control, target] pairs (at most 28). Each cx gets one
    status: ``ok`` (pair allowed as written), ``reversed`` (only the opposite direction is
    allowed; circuit_orient_cx fixes it), ``absent`` (pair not in the map either way; needs
    circuit_route). cz and swap are symmetric: ``ok`` if allowed in either direction, else
    ``absent``. ccx is ``unsupported`` (a coupling map has no three-qubit gates). Unlike
    circuit_orient_cx, nothing raises on the first bad gate: all problems are listed with
    their 0-based gate index, so the whole circuit is diagnosed in one call. Returns
    ``gates`` (index, gate, qubits, status), ``counts`` per status, ``compatible`` (every
    multi-qubit gate ``ok``) and ``fix`` (which tool resolves what remains, or null).
    Static analysis, no simulation, no hardware."""
    circuits._plan(request)
    qubits = request["qubits"]
    if (not isinstance(directed_map, list) or not directed_map
            or len(directed_map) > MAX_COUPLING_EDGES
            or not all(isinstance(e, list) and len(e) == 2 and
                       all(type(q) is int and 0 <= q < qubits for q in e) and e[0] != e[1]
                       for e in directed_map)):
        raise ValueError(f"directed_map must be 1 to {MAX_COUPLING_EDGES} [control, target] "
                         f"pairs of distinct integer qubits in 0..{qubits - 1}")
    allowed = {(e[0], e[1]) for e in directed_map}
    _, instructions = circuits._plan(request)
    rows = []
    counts = {"ok": 0, "reversed": 0, "absent": 0, "unsupported": 0}
    for index, (gate, wires) in enumerate(instructions):
        if len(wires) == 1:
            continue
        if gate == "ccx":
            status = "unsupported"
        else:
            a, b = wires
            if (a, b) in allowed or (gate in ("cz", "swap") and (b, a) in allowed):
                status = "ok"
            elif gate == "cx" and (b, a) in allowed:
                status = "reversed"
            else:
                status = "absent"
        counts[status] += 1
        rows.append({"index": index, "gate": gate, "qubits": list(wires), "status": status})
    if counts["absent"] or counts["unsupported"]:
        fix = "circuit_route" if counts["absent"] else "circuit_decompose"
    elif counts["reversed"]:
        fix = "circuit_orient_cx"
    else:
        fix = None
    return {"gates": rows, "counts": counts,
            "compatible": not (counts["reversed"] or counts["absent"] or counts["unsupported"]),
            "fix": fix,
            "note": "Static check against the directed map; nothing is rewritten, no hardware."}


def circuit_compile_for_device(request: dict[str, Any], directed_map: list[list[StrictInt]],
                               basis: list[str] | None = None,
                               verify: StrictBool = False,
                               cleanup: StrictBool = False,
                               decompose_ccx: StrictBool = False,
                               max_two_qubit_gates: StrictInt | None = None,
                               max_depth: StrictInt | None = None) -> dict[str, Any]:
    """Compile a circuit for a device in one call: route, rebase to ``basis``, orient cx.

    ``max_two_qubit_gates`` and ``max_depth`` (integers of 0 or more) are optional budgets of
    the device. They never change the compilation: the result gains ``budget`` with, per budget
    given, ``limit``, ``actual`` and ``ok`` of the compiled circuit, plus ``within_budget``
    (all given budgets met), so a routing that costs too much is flagged, not hidden.

    With ``decompose_ccx`` true, a first step rewrites every ccx into the 15-gate Toffoli
    (h, t, tdg, cx) with circuit_decompose, so a circuit with Toffoli gates can be routed and
    oriented (a coupling map has no three-qubit gates; without it a ccx is an error). It adds
    ``steps.decompose`` with the number of ccx rewritten; a ``basis`` must then contain h, t,
    tdg and cx.

    With ``cleanup`` true, a last step removes the exact inverse pairs the rewrites leave
    behind (e.g. the h h between two consecutive reversed cx) with circuit_simplify; it only
    deletes gates, so the basis and the orientation are kept (adds ``steps.cleanup``).

    ``directed_map`` is the device's allowed [control, target] pairs (at most 28); the
    connectivity is its undirected version. Steps, in this order so that no step undoes the
    previous one: circuit_route (SWAPs for pairs that are not connected), circuit_rebase when
    ``basis`` is given (swap -> cx cx cx keeps the pair), circuit_orient_cx (reverse cx become
    h h cx h h). With ``basis`` given, the h gates of the orientation must be in it, otherwise
    ValueError. Returns the compiled ``request``, per-step counts (``steps``), final gate counts,
    ``two_qubit_gates`` (before/after: the usual cost of routing, e.g. each swap becomes 3 cx),
    ``compatible`` (connected pairs) and ``verified`` (exact circuit_equivalent against the
    input, at most 6 qubits touched by gates) when ``verify`` is true; above 6 touched qubits the compiled circuit is
    still returned with ``verified`` = {"equivalent": null, "skipped": reason}. Static rewrite, naive routing, no
    optimisation, no hardware.

    A ValueError from a step is re-raised as "compile step '<name>' failed: ..." (decompose,
    route, rebase, orient, cleanup), so an over-long expansion says where it broke."""
    if verify is not False and verify is not True:
        raise ValueError("verify must be true or false")
    if cleanup is not False and cleanup is not True:
        raise ValueError("cleanup must be true or false")
    if decompose_ccx is not False and decompose_ccx is not True:
        raise ValueError("decompose_ccx must be true or false")
    for name, value in (("max_two_qubit_gates", max_two_qubit_gates),
                        ("max_depth", max_depth)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                  or value < 0):
            raise ValueError(f"{name} must be an integer of 0 or more")
    _, before = circuits._plan(request)
    qubits = request["qubits"]
    if (not isinstance(directed_map, list) or not directed_map
            or len(directed_map) > MAX_COUPLING_EDGES
            or not all(isinstance(e, list) and len(e) == 2 and
                       all(type(q) is int and 0 <= q < qubits for q in e) and e[0] != e[1]
                       for e in directed_map)):
        raise ValueError(f"directed_map must be 1 to {MAX_COUPLING_EDGES} [control, target] "
                         f"pairs of distinct integer qubits in 0..{qubits - 1}")
    undirected = [list(p) for p in sorted({tuple(sorted(e)) for e in directed_map})]
    source = request
    steps: dict[str, Any] = {}

    def run_step(name: str, operation, *args, **kwargs):
        try:
            return operation(*args, **kwargs)
        except ValueError as error:
            raise ValueError(f"compile step '{name}' failed: {error}") from error

    if decompose_ccx:
        split = run_step("decompose", circuit_decompose, request, gates=["ccx"])
        source = split["request"]
        steps["decompose"] = {"ccx_rewritten": len(split["decomposed"])}
    routed = run_step("route", circuit_route, source, coupling_map=undirected)
    current = routed["request"]
    steps["route"] = {"swaps_inserted": routed["swaps_inserted"]}
    if basis is not None:
        rebased = run_step("rebase", circuit_rebase, current, basis)
        current = rebased["request"]
        steps["rebase"] = {"rebased_gates": rebased["rebased_gates"]}
    oriented = run_step("orient", circuit_orient_cx, current, directed_map)
    current = oriented["request"]
    steps["orient"] = {"flipped_gates": oriented["flipped_gates"]}
    if basis is not None:
        outside = sorted({g["gate"] for g in current["gates"]} - set(basis))
        if outside:
            raise ValueError("compile step 'orient' failed: orientation needs gates outside "
                             f"the basis: {outside}")
    if cleanup:
        cleaned = run_step("cleanup", circuit_simplify, current)
        current = cleaned["request"]
        steps["cleanup"] = {"removed_gates": cleaned["removed_gates"]}
    _, final = circuits._plan(current)
    out = {"request": current, "steps": steps,
           "gate_count": {"before": len(before), "after": len(final)},
           "two_qubit_gates": {
               "before": sum(1 for g, _ in before if circuits.GATE_ARITY[g] == 2),
               "after": sum(1 for g, _ in final if circuits.GATE_ARITY[g] == 2)},
           "depth": {"before": circuit_layers(request)["depth"],
                     "after": circuit_layers(current)["depth"]},
           "compatible": circuit_coupling_check(current, coupling_map=undirected)["compatible"],
           "note": "Static compilation (route, rebase, orient); naive, no optimisation, "
                   "no hardware."}
    if max_two_qubit_gates is not None or max_depth is not None:
        budget: dict[str, Any] = {}
        for name, limit, actual in (
                ("two_qubit_gates", max_two_qubit_gates, out["two_qubit_gates"]["after"]),
                ("depth", max_depth, out["depth"]["after"])):
            if limit is not None:
                budget[name] = {"limit": limit, "actual": actual, "ok": actual <= limit}
        budget["within_budget"] = all(v["ok"] for v in budget.values())
        out["budget"] = budget
    check = _compare_on_active(request, current) if verify else None
    if verify and check is None:
        # the exact comparison cannot run: keep the compiled circuit and say it was not checked
        out["verified"] = {"equivalent": None, "skipped":
                           f"exact verification supports at most {MAX_UNITARY_QUBITS} "
                           "active qubits"}
    elif verify:
        out["verified"] = {"equivalent": check["equivalent"],
                           "max_deviation": check["max_deviation"],
                           "global_phase_radians": check.get("global_phase_radians")}
    return out


MAX_COMPILE_BATCH = 10


def circuit_compile_batch(requests: list[dict[str, Any]], directed_map: list[list[StrictInt]],
                          basis: list[str] | None = None,
                          max_two_qubit_gates: StrictInt | None = None,
                          max_depth: StrictInt | None = None) -> dict[str, Any]:
    """Compile 1 to 10 candidate circuits for the same device and rank them.

    Each candidate goes through circuit_compile_for_device with the shared ``directed_map``,
    ``basis`` and optional budgets. ``results`` (input order) has per candidate ``index`` and
    ``compiled`` true with ``two_qubit_gates_after``, ``depth_after``, ``compatible`` and, when
    a budget is given, ``within_budget``; or ``compiled`` false with the ``error`` text, so one
    failing candidate does not hide the rest. ``best`` is the index of the compiled candidate
    with the fewest two-qubit gates (ties: smaller depth, then lower index), limited to those
    within budget when a budget is given; null when none qualifies. ``best_request`` is its
    compiled circuit. A bad list, directed_map or budget rejects the call as a whole. Static,
    naive compilation, no hardware; the ranking says nothing about fidelity."""
    if not isinstance(requests, list) or not 1 <= len(requests) <= MAX_COMPILE_BATCH:
        raise ValueError(f"requests must be a list of 1 to {MAX_COMPILE_BATCH} circuits")
    if (not isinstance(directed_map, list) or not directed_map
            or len(directed_map) > MAX_COUPLING_EDGES):
        raise ValueError(f"directed_map must be 1 to {MAX_COUPLING_EDGES} [control, target] "
                         "pairs")
    for name, value in (("max_two_qubit_gates", max_two_qubit_gates),
                        ("max_depth", max_depth)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                  or value < 0):
            raise ValueError(f"{name} must be an integer of 0 or more")
    results: list[dict[str, Any]] = []
    compiled: dict[int, dict[str, Any]] = {}
    for index, item in enumerate(requests):
        try:
            if not isinstance(item, dict):
                raise ValueError("each circuit must be an object")
            out = circuit_compile_for_device(item, directed_map, basis=basis,
                                             max_two_qubit_gates=max_two_qubit_gates,
                                             max_depth=max_depth)
        except (ValueError, TypeError, KeyError) as error:
            results.append({"index": index, "compiled": False, "error": str(error)[:300]})
            continue
        row = {"index": index, "compiled": True,
               "two_qubit_gates_after": out["two_qubit_gates"]["after"],
               "depth_after": out["depth"]["after"], "compatible": out["compatible"]}
        if "budget" in out:
            row["within_budget"] = out["budget"]["within_budget"]
        results.append(row)
        compiled[index] = out
    eligible = [r for r in results if r["compiled"] and r.get("within_budget", True)]
    best = min(eligible, key=lambda r: (r["two_qubit_gates_after"], r["depth_after"],
                                        r["index"]), default=None)
    return {"results": results, "compiled_count": len(compiled),
            "failed_count": len(results) - len(compiled),
            "best": best["index"] if best else None,
            "best_request": compiled[best["index"]]["request"] if best else None,
            "note": "Static compilation of each candidate; naive, no optimisation, no "
                    "hardware. The ranking counts gates and depth only, not fidelity."}


MAX_COMPARE_DEVICES = 6


def circuit_compare_devices(request: dict[str, Any], devices: list[dict[str, Any]],
                            max_two_qubit_gates: StrictInt | None = None,
                            max_depth: StrictInt | None = None) -> dict[str, Any]:
    """Compile one circuit for 1 to 6 described devices and say which one fits it best.

    Each device is an object with ``directed_map`` (required, as in circuit_compile_for_device),
    optional ``basis`` (list of gate names) and optional ``name`` (text of up to 40 characters;
    default ``device<index>``). ``results`` (input order) has per device ``index``, ``name`` and
    ``compiled`` true with ``two_qubit_gates_after``, ``depth_after``, ``compatible`` and, when a
    budget is given, ``within_budget``; or ``compiled`` false with the ``error`` text (for
    instance a circuit with more qubits than the device map allows), so one unfit device does not
    hide the rest. ``best`` is the index of the compiled device with the fewest two-qubit gates
    (ties: smaller depth, then lower index), limited to those within budget when one is given;
    null when none qualifies; ``best_name`` is its name. A bad circuit, device list or budget
    rejects the call as a whole. Static, naive compilation of the described devices, no
    hardware, no real device data; the ranking counts gates and depth only, not fidelity."""
    if not isinstance(devices, list) or not 1 <= len(devices) <= MAX_COMPARE_DEVICES:
        raise ValueError(f"devices must be a list of 1 to {MAX_COMPARE_DEVICES} objects")
    for name, value in (("max_two_qubit_gates", max_two_qubit_gates),
                        ("max_depth", max_depth)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                  or value < 0):
            raise ValueError(f"{name} must be an integer of 0 or more")
    circuits._plan(request)
    names: list[str] = []
    for index, device in enumerate(devices):
        if not isinstance(device, dict) or set(device) - {"name", "directed_map", "basis"}:
            raise ValueError("each device must be an object with directed_map, optional "
                             "basis and name")
        label = device.get("name", f"device{index}")
        if not isinstance(label, str) or not 1 <= len(label) <= 40:
            raise ValueError("device name must be text of 1 to 40 characters")
        names.append(label)
    results: list[dict[str, Any]] = []
    compiled: dict[int, dict[str, Any]] = {}
    for index, device in enumerate(devices):
        try:
            out = circuit_compile_for_device(request, device.get("directed_map"),
                                             basis=device.get("basis"),
                                             max_two_qubit_gates=max_two_qubit_gates,
                                             max_depth=max_depth)
        except (ValueError, TypeError, KeyError) as error:
            results.append({"index": index, "name": names[index], "compiled": False,
                            "error": str(error)[:300]})
            continue
        row = {"index": index, "name": names[index], "compiled": True,
               "two_qubit_gates_after": out["two_qubit_gates"]["after"],
               "depth_after": out["depth"]["after"], "compatible": out["compatible"]}
        if "budget" in out:
            row["within_budget"] = out["budget"]["within_budget"]
        results.append(row)
        compiled[index] = out
    eligible = [r for r in results if r["compiled"] and r.get("within_budget", True)]
    best = min(eligible, key=lambda r: (r["two_qubit_gates_after"], r["depth_after"],
                                        r["index"]), default=None)
    return {"results": results, "compiled_count": len(compiled),
            "failed_count": len(results) - len(compiled),
            "best": best["index"] if best else None,
            "best_name": best["name"] if best else None,
            "best_request": compiled[best["index"]]["request"] if best else None,
            "note": "Static compilation for the devices you describe; naive, no optimisation, "
                    "no hardware. The ranking counts gates and depth only, not fidelity."}


MAX_COMPARE_RESOURCES = 10
_RESOURCE_METRICS = ("two_qubit", "depth", "gates", "t_count_with_ccx")


def circuit_compare_resources(requests: list[dict[str, Any]],
                              metric: str = "two_qubit") -> dict[str, Any]:
    """Compare the static cost of 1 to 10 candidate circuits and pick the cheapest.

    Each candidate goes through circuit_resources. ``results`` (input order) has per candidate
    ``index`` and ``ok`` true with ``gates``, ``two_qubit``, ``depth`` and ``t_count_with_ccx``,
    or ``ok`` false with the ``error`` text, so one bad candidate does not hide the rest.
    ``metric`` is one of two_qubit (default), depth, gates or t_count_with_ccx. ``best`` is the
    index of the valid candidate with the smallest value of that metric (ties: the other
    metrics in the order two_qubit, depth, gates, t_count_with_ccx, then lowest index); null
    when none is valid. ``ranking`` lists the valid indices best first. Static count: nothing
    is simulated, no hardware; it says nothing about equivalence of the candidates or fidelity."""
    if not isinstance(requests, list) or not 1 <= len(requests) <= MAX_COMPARE_RESOURCES:
        raise ValueError(f"requests must be a list of 1 to {MAX_COMPARE_RESOURCES} circuits")
    if metric not in _RESOURCE_METRICS:
        raise ValueError(f"metric must be one of {', '.join(_RESOURCE_METRICS)}")
    results: list[dict[str, Any]] = []
    for index, item in enumerate(requests):
        try:
            if not isinstance(item, dict):
                raise ValueError("each circuit must be an object")
            out = circuit_resources(item)
        except (ValueError, TypeError, KeyError) as error:
            results.append({"index": index, "ok": False, "error": str(error)[:300]})
            continue
        results.append({"index": index, "ok": True, "gates": out["gates"],
                        "two_qubit": out["two_qubit"], "depth": out["depth"],
                        "t_count_with_ccx": out["t_count_with_ccx"]})
    order = [metric] + [m for m in _RESOURCE_METRICS if m != metric]
    valid = sorted((r for r in results if r["ok"]),
                   key=lambda r: tuple(r[m] for m in order) + (r["index"],))
    return {"metric": metric, "results": results, "valid_count": len(valid),
            "failed_count": len(results) - len(valid),
            "best": valid[0]["index"] if valid else None,
            "ranking": [r["index"] for r in valid],
            "note": "Static gate count of each candidate; nothing simulated, no hardware. "
                    "Does not check that the candidates are equivalent or measure fidelity."}


def circuit_resource_diff(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Locate which gate kinds make one circuit costlier than another.

    Both circuits go through circuit_resources. ``per_gate`` lists every gate kind present in
    either circuit with ``first``, ``second`` and ``delta`` (second minus first), ordered by
    the largest absolute delta, then name. ``totals`` has the same triple for gates,
    two_qubit, depth and t_count_with_ccx. ``costlier`` (two_qubit metric, then gates) is
    ``first``, ``second`` or ``tie``; ``drivers`` are the gate kinds with a positive delta in
    the costlier circuit, i.e. where its extra cost sits. Static count: nothing is
    simulated, no hardware; it says nothing about equivalence or fidelity."""
    if not isinstance(first, dict) or not isinstance(second, dict):
        raise ValueError("first and second must be circuit objects")
    one, two = circuit_resources(first), circuit_resources(second)
    kinds = sorted(set(one["per_gate"]) | set(two["per_gate"]))
    rows = [{"gate": k, "first": one["per_gate"].get(k, 0), "second": two["per_gate"].get(k, 0),
             "delta": two["per_gate"].get(k, 0) - one["per_gate"].get(k, 0)} for k in kinds]
    rows.sort(key=lambda r: (-abs(r["delta"]), r["gate"]))
    totals = {m: {"first": one[m], "second": two[m], "delta": two[m] - one[m]}
              for m in ("gates", "two_qubit", "depth", "t_count_with_ccx")}
    gap = totals["two_qubit"]["delta"] or totals["gates"]["delta"]
    costlier = "tie" if gap == 0 else ("second" if gap > 0 else "first")
    sign = 1 if costlier == "second" else -1
    drivers = [r["gate"] for r in rows if costlier != "tie" and r["delta"] * sign > 0]
    return {"per_gate": rows, "totals": totals, "costlier": costlier, "drivers": drivers,
            "note": "Static gate count of each circuit; nothing simulated, no hardware. "
                    "Does not check equivalence or measure fidelity."}


def circuit_depth_blame(request: dict[str, Any]) -> dict[str, Any]:
    """Say which single gates, if removed, would lower the circuit depth.

    For every gate (up to 200) the circuit is recounted without it, through circuit_resources.
    ``gates`` lists each gate whose removal lowers the depth, as ``index`` (position in the
    request), ``gate``, ``qubits``, ``depth_without`` and ``reduction``, largest reduction
    first, then lowest index. ``depth`` is the current depth; ``blame`` is the index of the
    first gate in that order, or ``null`` when no single gate lowers the depth (parallel
    critical paths). Complements circuit_critical_path (one chain) and circuit_slack (spare
    layers). Static counting: nothing is simulated and the reduced circuits are not
    equivalent to the original; no hardware."""
    meta = circuit_resources(request)
    items = request["gates"]
    if len(items) > 200:
        raise ValueError("circuit_depth_blame accepts at most 200 gates")
    rows = []
    for position, item in enumerate(items):
        reduced = circuit_resources({**request, "gates": items[:position] + items[position + 1:]})
        cut = meta["depth"] - reduced["depth"]
        if cut > 0:
            rows.append({"index": position, "gate": item["gate"], "qubits": list(item["qubits"]),
                         "depth_without": reduced["depth"], "reduction": cut})
    rows.sort(key=lambda r: (-r["reduction"], r["index"]))
    return {"depth": meta["depth"], "gates": rows,
            "blame": rows[0]["index"] if rows else None,
            "note": "Static recount without each single gate; the reduced circuits are not "
                    "equivalent to the original. Nothing simulated, no hardware."}


def circuit_interaction_graph(request: dict[str, Any]) -> dict[str, Any]:
    """Count how many times each pair of qubits interacts, to see which links matter.

    Every gate on two or more qubits adds one to each unordered pair among its qubits
    (a ccx on 0,1,2 counts pairs 0-1, 0-2 and 1-2). ``pairs`` lists ``qubits`` ([a, b] with
    a < b) and ``count``, most used first then lowest pair; ``degree`` gives, per qubit, how
    many distinct partners it has; ``busiest`` is the first pair or ``null`` when no gate
    links qubits; ``isolated`` lists qubits that never interact. Complements the plain
    ``interaction_pairs`` of circuit_coupling_check (a set, no counts). Static counting: nothing
    is simulated, no hardware."""
    meta = circuit_resources(request)
    counts: dict[tuple[int, int], int] = {}
    for item in request["gates"]:
        wires = sorted(set(item["qubits"]))
        for left in range(len(wires)):
            for right in range(left + 1, len(wires)):
                key = (wires[left], wires[right])
                counts[key] = counts.get(key, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    rows = [{"qubits": list(pair), "count": count} for pair, count in ordered]
    n = request["qubits"]
    degree = [sum(1 for pair in counts if q in pair) for q in range(n)]
    return {"pairs": rows, "degree": degree,
            "busiest": rows[0]["qubits"] if rows else None,
            "isolated": [q for q in range(n) if degree[q] == 0],
            "note": "Static count of gate pairs per qubit pair; nothing simulated, "
                    "no hardware."}


def circuit_utilization(request: dict[str, Any]) -> dict[str, Any]:
    """Say how full the circuit schedule is: how much of depth x qubits is actually used.

    Uses the ASAP schedule of circuit_layers. ``utilization`` is occupied wire-slots (each gate
    fills one slot per qubit it touches) divided by ``depth * qubits``, between 0 and 1;
    ``mean_width`` is gates per layer; ``per_qubit`` gives each wire's ``gates`` and
    ``busy`` (gates / depth); ``least_busy`` is the lowest index among the wires with the
    lowest ``busy`` and ``most_busy`` the lowest index with the highest. Without gates the
    ratios and both extremes are ``null``. Static counting: nothing is simulated, no
    hardware. It does not say whether the empty slots are removable."""
    schedule = circuit_layers(request)
    n = request["qubits"]
    depth = schedule["depth"]
    gates = [0] * n
    for layer in schedule["layers"]:
        for item in layer:
            for w in item["qubits"]:
                gates[w] += 1
    slots = sum(gates)
    busy = [round(g / depth, 6) if depth else None for g in gates]
    rows = [{"qubit": q, "gates": gates[q], "busy": busy[q]} for q in range(n)]
    return {"depth": depth, "qubits": n, "gates": sum(len(layer) for layer in schedule["layers"]),
            "mean_width": round(sum(len(layer) for layer in schedule["layers"]) / depth, 6)
            if depth else None,
            "utilization": round(slots / (depth * n), 6) if depth else None,
            "per_qubit": rows,
            "least_busy": gates.index(min(gates)) if depth else None,
            "most_busy": gates.index(max(gates)) if depth else None,
            "note": "Static occupancy of the ASAP schedule; nothing simulated, no hardware."}


def circuit_cut_gates(request: dict[str, Any], side: list[StrictInt]) -> dict[str, Any]:
    """Count the gates that cross a split of the qubits into two groups (a chip or module cut).

    ``side`` lists the qubits of group A; every other qubit is group B (A must be a proper,
    non-empty subset without repeats). A gate crosses the cut when it touches both groups.
    Returns ``crossing`` (0-based ``index``, ``gate``, ``qubits``, ``ebits``), ``count``,
    ``by_gate`` (crossings per gate name), ``local_a`` / ``local_b`` (gates entirely inside
    one group) and ``ebit_bound``: an upper bound on the entanglement across the cut that
    these gates can create, summing 1 per crossing gate (2 for swap) and capped at
    min(|A|, |B|). It is a bound by convention, not the actual entanglement. Static counting:
    nothing is simulated, no hardware."""
    metadata, instructions = circuits._plan(request)
    n = metadata["qubits"]
    if not isinstance(side, list) or not side:
        raise ValueError("side must be a non-empty list of qubit indices")
    if any(isinstance(q, bool) or not isinstance(q, int) or not 0 <= q < n for q in side):
        raise ValueError(f"side must hold integers in 0..{n - 1}")
    if len(set(side)) != len(side):
        raise ValueError("side must not repeat")
    if len(side) >= n:
        raise ValueError("side must leave at least one qubit in the other group")
    group_a = set(side)
    crossing: list[dict[str, Any]] = []
    by_gate: dict[str, int] = {}
    local_a = local_b = 0
    for index, (gate, wires) in enumerate(instructions):
        inside = [w in group_a for w in wires]
        if all(inside):
            local_a += 1
        elif not any(inside):
            local_b += 1
        else:
            ebits = 2 if gate == "swap" else 1
            crossing.append({"index": index, "gate": gate, "qubits": list(wires), "ebits": ebits})
            by_gate[gate] = by_gate.get(gate, 0) + 1
    bound = min(sum(row["ebits"] for row in crossing), len(group_a), n - len(group_a))
    return {"side": sorted(group_a), "crossing": crossing, "count": len(crossing),
            "by_gate": dict(sorted(by_gate.items())), "local_a": local_a, "local_b": local_b,
            "ebit_bound": bound,
            "note": "Static count of gates touching both groups; ebit_bound is an upper "
                    "bound by convention, not the real entanglement. Nothing simulated, "
                    "no hardware."}


def circuit_best_cut(request: dict[str, Any], min_group: StrictInt = 1) -> dict[str, Any]:
    """Find the split of the qubits into two groups that fewest gates cross (module/chip cut).

    Tries every split whose smaller group holds at least ``min_group`` qubits (default 1) and
    keeps the one with the fewest crossing gates (see circuit_cut_gates); ties go to the most
    balanced split, then to the lowest ``side``. ``side`` is the group that contains qubit 0.
    Exhaustive, so at most 12 qubits; at least 2 qubits are needed and ``min_group`` must
    allow a split (1 <= min_group <= qubits // 2). Returns ``side``, ``other``, ``count``,
    ``crossing``, ``local_a``, ``local_b``, ``ebit_bound``, ``candidates`` (splits examined)
    and ``zero_cut`` (true when the groups never interact). Static counting: nothing is
    simulated, no hardware."""
    metadata, _ = circuits._plan(request)
    n = metadata["qubits"]
    if isinstance(min_group, bool) or not isinstance(min_group, int):
        raise ValueError("min_group must be an integer")
    if n < 2:
        raise ValueError("a cut needs at least 2 qubits")
    if n > 12:
        raise ValueError("circuit_best_cut is exhaustive and accepts at most 12 qubits")
    if not 1 <= min_group <= n // 2:
        raise ValueError(f"min_group must be between 1 and {n // 2}")
    best: tuple[tuple[int, int, list[int]], dict[str, Any]] | None = None
    candidates = 0
    for mask in range(1 << (n - 1)):
        side = [0] + [q for q in range(1, n) if (mask >> (q - 1)) & 1]
        if len(side) >= n or not min_group <= min(len(side), n - len(side)):
            continue
        candidates += 1
        cut = circuit_cut_gates(request, side)
        key = (cut["count"], abs(n - 2 * len(side)), side)
        if best is None or key < best[0]:
            best = (key, cut)
    assert best is not None
    cut = best[1]
    return {"side": cut["side"], "other": [q for q in range(n) if q not in cut["side"]],
            "count": cut["count"], "crossing": cut["crossing"], "local_a": cut["local_a"],
            "local_b": cut["local_b"], "ebit_bound": cut["ebit_bound"],
            "candidates": candidates, "zero_cut": cut["count"] == 0,
            "note": "Exhaustive static search for the split with fewest crossing gates; "
                    "ebit_bound is a bound by convention. Nothing simulated, no hardware."}


def _line_stretch(instructions: list[Any], order: list[int]) -> list[dict[str, Any]]:
    """Per multi-qubit gate: its span on a line where ``order[i]`` is the qubit at position i."""
    position = {q: i for i, q in enumerate(order)}
    rows = []
    for index, (gate, wires) in enumerate(instructions):
        if len(wires) < 2:
            continue
        spots = [position[w] for w in wires]
        rows.append({"index": index, "gate": gate, "qubits": list(wires),
                     "stretch": max(spots) - min(spots)})
    return rows


def circuit_line_layout(request: dict[str, Any], order: list[StrictInt] | None = None) -> dict[str, Any]:
    """Judge (or find) a placement of the qubits on a line so interacting qubits sit close.

    ``order`` lists the qubits from the left end to the right end of the line (a permutation
    of 0..qubits-1); without it every placement is tried (at most 8 qubits) and the best is
    returned, ties going to the lexicographically lowest ``order``. A multi-qubit gate has
    ``stretch`` = distance between its farthest wires (1 = neighbours). ``excess`` is the sum of
    ``stretch - 1`` over those gates (0 means every gate already acts on neighbours),
    ``max_stretch`` the largest one, ``far_gates`` the gates with stretch > 1 and
    ``identity_excess`` the excess of the natural order 0..n-1 for comparison. Needs no device
    description, unlike circuit_best_layout. A geometric measure only: it does not insert swaps
    or prove a routing cost. Static counting: nothing is simulated, no hardware."""
    meta, instructions = circuits._plan(request)
    n = meta["qubits"]
    natural = list(range(n))
    searched = order is None
    if searched:
        if n > 8:
            raise ValueError("searching a line placement accepts at most 8 qubits; give order")
    else:
        if not isinstance(order, list) or any(isinstance(q, bool) or not isinstance(q, int)
                                              for q in order):
            raise ValueError("order must be a list of qubit integers")
        if sorted(order) != natural:
            raise ValueError(f"order must use each qubit 0..{n - 1} exactly once")

    def excess(placement: list[int]) -> int:
        return sum(row["stretch"] - 1 for row in _line_stretch(instructions, placement))

    identity_excess = excess(natural)
    candidates = 1
    if searched:
        import itertools
        order = natural
        best = identity_excess
        candidates = 0
        for perm in itertools.permutations(natural):
            candidates += 1
            cost = excess(list(perm))
            if cost < best:
                best, order = cost, list(perm)
    rows = _line_stretch(instructions, order)
    return {"order": list(order), "excess": sum(r["stretch"] - 1 for r in rows),
            "max_stretch": max((r["stretch"] for r in rows), default=0),
            "far_gates": [r for r in rows if r["stretch"] > 1],
            "identity_excess": identity_excess, "searched": searched, "candidates": candidates,
            "note": "Static line-placement measure; inserts no swaps, nothing simulated, "
                    "no hardware."}


def circuit_wire_reuse(request: dict[str, Any], schedule: str = "asap") -> dict[str, Any]:
    """Say how few physical wires the circuit needs if a finished qubit can be reset and reused.

    ``schedule`` picks the layer each gate takes: ``asap`` (default, circuit_layers), ``alap``
    (every gate as late as the same depth allows, from circuit_gate_slack) or ``best`` (run
    both and keep the one with fewer wires; ASAP on a tie). Moving a gate inside its slack
    never changes the depth but can shorten a qubit's life, so ``alap``/``best`` can need
    fewer wires; they are two fixed schedules, not a search over every order (``schedule`` in
    the result says which one was used, ``asap_width`` / ``alap_width`` give both).
    Default: ASAP schedule of circuit_layers. Each used qubit is live from its first to its last
    layer (inclusive). A qubit may take over the wire of another one only when that one's last
    layer is strictly earlier than its own first layer (a measurement and reset in between would
    be needed). A greedy sweep by first layer is optimal for these intervals. ``min_width`` is
    the number of wires needed (equal to the largest number of qubits live in one layer);
    ``saved`` is used qubits minus ``min_width``; ``wires`` lists, per wire, the ``qubits`` that
    share it in time order; ``assignment`` gives each used qubit's wire; ``live`` gives each
    used qubit's ``first`` and ``last`` layer; ``unused`` lists qubits no gate touches (they
    need no wire). Static counting: it does not check that the target device supports
    mid-circuit measurement and reset, and the result is not simulated; no hardware."""
    if schedule not in ("asap", "alap", "best"):
        raise ValueError("schedule must be 'asap', 'alap' or 'best'")
    n = request["qubits"]

    def lifetimes(kind: str) -> tuple[dict[int, int], dict[int, int]]:
        placed: list[tuple[int, list[int]]] = []
        if kind == "asap":
            for number, layer in enumerate(circuit_layers(request)["layers"]):
                placed.extend((number, item["qubits"]) for item in layer)
        else:
            placed.extend((row["alap"], row["qubits"])
                          for row in circuit_gate_slack(request)["gates"])
        lo: dict[int, int] = {}
        hi: dict[int, int] = {}
        for number, qubits in sorted(placed, key=lambda p: p[0]):
            for w in qubits:
                lo.setdefault(w, number)
                hi[w] = number
        return lo, hi

    def pack(lo: dict[int, int], hi: dict[int, int]):
        order = sorted(lo, key=lambda q: (lo[q], q))
        wire_end: list[int] = []
        groups: list[list[int]] = []
        owner: dict[int, int] = {}
        for q in order:
            for wire, end in enumerate(wire_end):
                if end < lo[q]:
                    break
            else:
                wire = len(wire_end)
                wire_end.append(-1)
                groups.append([])
            wire_end[wire] = hi[q]
            groups[wire].append(q)
            owner[q] = wire
        return order, groups, owner

    asap_life = lifetimes("asap")
    alap_life = lifetimes("alap") if schedule != "asap" else asap_life
    asap_width = len(pack(*asap_life)[1])
    alap_width = len(pack(*alap_life)[1]) if schedule != "asap" else None
    chosen = "asap"
    if schedule == "alap" or (schedule == "best" and alap_width < asap_width):
        chosen = "alap"
    first, last = alap_life if chosen == "alap" else asap_life
    used, wires, assignment = pack(first, last)
    return {"schedule": chosen, "asap_width": asap_width, "alap_width": alap_width,
            "min_width": len(wires), "used": len(used), "saved": len(used) - len(wires),
            "wires": [{"wire": i, "qubits": qs} for i, qs in enumerate(wires)],
            "assignment": [{"qubit": q, "wire": assignment[q]} for q in sorted(assignment)],
            "live": [{"qubit": q, "first": first[q], "last": last[q]} for q in sorted(first)],
            "unused": [q for q in range(n) if q not in first],
            "note": "Static lifetime analysis of the ASAP schedule; reuse needs mid-circuit "
                    "measurement and reset, which is not checked. Nothing simulated, "
                    "no hardware."}


def circuit_device_preflight(request: dict[str, Any], basis: list[str],
                             directed_map: list[list[StrictInt]],
                             max_depth: StrictInt | None = None,
                             max_two_qubit: StrictInt | None = None) -> dict[str, Any]:
    """One-call readiness report of a circuit against a described device, before compiling.

    Combines circuit_basis_check (gates outside ``basis``), circuit_directed_check (cx in the
    wrong direction, pairs absent from ``directed_map``, ccx) and, when given, the limits
    ``max_depth`` / ``max_two_qubit`` (circuit_check_limits). Nothing is rewritten and nothing
    stops at the first problem. Returns ``ready`` (no issue at all), ``issues`` (each with
    ``kind`` basis | connectivity | limits, ``index`` and ``detail`` where a gate is meant),
    ``counts`` per kind and ``next_step``: ``null`` when ready, else the tool to call
    (circuit_compile_for_device fixes basis and connectivity; limits are only reported, as
    compiling can add gates). Static analysis, no simulation, no hardware."""
    basis_report = circuit_basis_check(request, basis)
    direction = circuit_directed_check(request, directed_map)
    issues: list[dict[str, Any]] = []
    for item in basis_report["outside"]:
        issues.append({"kind": "basis", "index": item["index"],
                       "detail": f"gate {item['gate']} is not in the basis"})
    for row in direction["gates"]:
        if row["status"] != "ok":
            issues.append({"kind": "connectivity", "index": row["index"],
                           "detail": f"{row['gate']} on {row['qubits']} is {row['status']}"})
    if max_depth is not None or max_two_qubit is not None:
        limits = circuit_check_limits(request, max_depth=max_depth, max_two_qubit=max_two_qubit)
        for row in limits["checks"]:
            if not row["ok"]:
                issues.append({"kind": "limits", "index": None,
                               "detail": f"{row['limit']} is {row['value']}, "
                                         f"limit {row['max']} (excess {row['excess']})"})
    counts = {kind: sum(1 for i in issues if i["kind"] == kind)
              for kind in ("basis", "connectivity", "limits")}
    fixable = counts["basis"] or counts["connectivity"]
    return {"ready": not issues, "issues": issues, "counts": counts,
            "next_step": ("circuit_compile_for_device" if fixable else None),
            "note": "Static preflight against the device you describe; nothing is rewritten "
                    "or run, no hardware."}


def circuit_diff(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Compare two circuits gate by gate, as written (no reordering, no simulation).

    Returns ``identical``, ``same_qubits``, the gate counts, ``common_prefix`` and
    ``common_suffix`` (non-overlapping), the ``first_difference`` index (null when identical),
    the differing ``changed`` span of each circuit as ``{"index", "gate", "qubits"}`` lists and
    ``count_delta`` (second minus first, per gate name, only non-zero). Textual comparison:
    equal here implies equal circuits, but different text may still be equivalent (use
    circuit_canonical or circuit_equivalent). No hardware."""
    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    a = [(g, tuple(w)) for g, w in ins_a]
    b = [(g, tuple(w)) for g, w in ins_b]
    prefix = 0
    while prefix < min(len(a), len(b)) and a[prefix] == b[prefix]:
        prefix += 1
    suffix = 0
    while (suffix < min(len(a), len(b)) - prefix and a[len(a) - 1 - suffix] == b[len(b) - 1 - suffix]):
        suffix += 1

    def span(items: list, lo: int, hi: int) -> list[dict[str, Any]]:
        return [{"index": i, "gate": items[i][0], "qubits": list(items[i][1])}
                for i in range(lo, hi)]

    same_qubits = meta_a["qubits"] == meta_b["qubits"]
    identical = same_qubits and a == b
    delta: dict[str, int] = {}
    for g, _ in a:
        delta[g] = delta.get(g, 0) - 1
    for g, _ in b:
        delta[g] = delta.get(g, 0) + 1
    return {"identical": identical, "same_qubits": same_qubits,
            "qubits": [meta_a["qubits"], meta_b["qubits"]], "gates": [len(a), len(b)],
            "common_prefix": prefix, "common_suffix": suffix,
            "first_difference": None if a == b else prefix,
            "changed": {"first": span(a, prefix, len(a) - suffix),
                        "second": span(b, prefix, len(b) - suffix)},
            "count_delta": dict(sorted((g, n) for g, n in delta.items() if n)),
            "note": "Textual gate-by-gate diff; may differ yet be equivalent. No hardware."}


def circuit_commute(request: dict[str, Any], first: int, second: int) -> dict[str, Any]:
    """Decide exactly whether two gates of a circuit can swap places.

    ``first`` and ``second`` are distinct 0-based gate positions of ``request``. The two gates
    are applied in both orders on the wires they touch (at most 6, renumbered) and the exact
    unitaries are compared. Returns ``disjoint`` (no shared qubit: trivially swappable),
    ``commute`` (AB = BA exactly) and ``swap_equivalent`` (AB = BA up to a global phase, which
    is what matters when reordering gates in a circuit: x and z anticommute, so ``commute`` is
    false but swapping them changes only the global phase). Static algebra; no simulator, no
    hardware."""
    _, instructions = circuits._plan(request)
    for name, value in (("first", first), ("second", second)):
        if type(value) is not int or not 0 <= value < len(instructions):
            raise ValueError(f"{name} must be a gate position between 0 and {len(instructions) - 1}")
    if first == second:
        raise ValueError("first and second must be different gate positions")
    (ga, wa), (gb, wb) = instructions[first], instructions[second]
    used = sorted(set(wa) | set(wb))
    local = {q: i for i, q in enumerate(used)}
    a = (ga, tuple(local[q] for q in wa))
    b = (gb, tuple(local[q] for q in wb))
    n = len(used)
    u, v = _unitary([a, b], n), _unitary([b, a], n)
    exact = max(abs(x - y) for cu, cv in zip(u, v) for x, y in zip(cu, cv))
    best = max(((abs(x), c, r) for c, col in enumerate(u) for r, x in enumerate(col)))
    ref, other = u[best[1]][best[2]], v[best[1]][best[2]]
    phase = other / ref
    up_to_phase = max(abs(y - phase * x) for cu, cv in zip(u, v) for x, y in zip(cu, cv))
    return {"first": {"index": first, "gate": ga, "qubits": list(wa)},
            "second": {"index": second, "gate": gb, "qubits": list(wb)},
            "disjoint": not set(wa) & set(wb),
            "commute": exact < 1e-9,
            "swap_equivalent": abs(abs(phase) - 1) < 1e-9 and up_to_phase < 1e-9,
            "note": "Exact two-gate algebra; swap_equivalent ignores a global phase. No hardware."}


def circuit_move_gate(request: dict[str, Any], index: int, to: int) -> dict[str, Any]:
    """Move one gate to another position if it can swap past every gate in between.

    ``index`` is the 0-based position of the gate and ``to`` its new position in the rewritten
    circuit. Each gate crossed is checked with circuit_commute (exact two-gate algebra,
    ``swap_equivalent``). Returns ``moved`` and the rewritten ``request``; when a crossed gate
    blocks the move, ``moved`` is false, ``blocked_by`` is that gate and ``request`` is the
    unchanged input. ``exact`` is true when every crossing commutes exactly (otherwise only a
    global phase may change). Static rewrite: nothing is simulated, no hardware."""
    _, instructions = circuits._plan(request)
    for name, value in (("index", index), ("to", to)):
        if type(value) is not int or not 0 <= value < len(instructions):
            raise ValueError(f"{name} must be a gate position between 0 and {len(instructions) - 1}")
    step = 1 if to > index else -1
    crossed = list(range(index + step, to + step, step)) if to != index else []
    exact = True
    for other in crossed:
        verdict = circuit_commute(request, index, other)
        if not verdict["swap_equivalent"]:
            return {"moved": False, "request": request, "exact": True,
                    "blocked_by": {"index": other, "gate": verdict["second"]["gate"],
                                   "qubits": verdict["second"]["qubits"]},
                    "note": "A gate in between does not commute; circuit unchanged. No hardware."}
        exact = exact and verdict["commute"]
    order = [i for i in range(len(instructions)) if i != index]
    order.insert(to, index)
    moved = {**request, "gates": [{"gate": instructions[i][0], "qubits": list(instructions[i][1])}
                                  for i in order]}
    circuits._plan(moved)
    return {"moved": index != to, "request": moved, "order": order, "crossed": crossed,
            "exact": exact,
            "note": "Same circuit up to a global phase when exact is false. No hardware."}


def circuit_relabel(request: dict[str, Any], mapping: list[int]) -> dict[str, Any]:
    """Rename the qubits of a circuit with a permutation (to choose a layout by hand).

    ``mapping[i]`` is the new index of qubit ``i`` and must be a permutation of
    ``0..qubits-1``. Returns the rewritten ``request`` and ``mapping``. Each measured bit string
    of the new circuit is the old one with its bits permuted the same way (qubit zero stays the
    rightmost bit of the string), so a result must be un-permuted before comparing it with the
    original. Static rewrite: nothing is simulated, no hardware."""
    meta, instructions = circuits._plan(request)
    n = meta["qubits"]
    if (not isinstance(mapping, list) or len(mapping) != n
            or any(type(q) is not int for q in mapping) or sorted(mapping) != list(range(n))):
        raise ValueError(f"mapping must be a permutation of 0..{n - 1} with one entry per qubit")
    relabeled = {**request, "gates": [{"gate": g, "qubits": [mapping[q] for q in w]}
                                      for g, w in instructions]}
    circuits._plan(relabeled)
    return {"request": relabeled, "mapping": list(mapping), "identity": mapping == list(range(n)),
            "note": "Bit i of the old result is bit mapping[i] of the new one. No hardware."}


def circuit_concat(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Join two circuits of the same width: the gates of ``second`` run after those of ``first``.

    Both must declare the same number of qubits. The result keeps every setting of ``first``
    (shots, seed, readout error) and the combined gate list must respect the gate limit.
    Static rewrite: nothing is simulated, no hardware."""
    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    if meta_a["qubits"] != meta_b["qubits"]:
        raise ValueError(f"both circuits must have the same qubits "
                         f"({meta_a['qubits']} != {meta_b['qubits']})")
    joined = {**first, "gates": [{"gate": g, "qubits": list(w)} for g, w in ins_a + ins_b]}
    circuits._plan(joined)
    return {"request": joined, "first_gates": len(ins_a), "second_gates": len(ins_b),
            "gates": len(ins_a) + len(ins_b),
            "note": "Settings come from the first circuit. No hardware."}


def circuit_repeat(request: dict[str, Any], times: StrictInt) -> dict[str, Any]:
    """Repeat the gate list of a circuit ``times`` times (1 to 128) in sequence.

    Keeps every setting of the circuit; the repeated list must respect the gate limit.
    Static rewrite: nothing is simulated, no hardware."""
    if type(times) is not int or not 1 <= times <= 128:
        raise ValueError("times must be an integer from 1 to 128")
    _, ins = circuits._plan(request)
    repeated = {**request, "gates": [{"gate": g, "qubits": list(w)}
                                     for _ in range(times) for g, w in ins]}
    circuits._plan(repeated)
    return {"request": repeated, "times": times, "gates_each": len(ins),
            "gates": len(ins) * times, "note": "Settings are kept. No hardware."}


def circuit_slice(request: dict[str, Any], start: StrictInt, stop: StrictInt) -> dict[str, Any]:
    """Extract the gates ``start`` to ``stop`` (stop excluded, zero based) as a new circuit.

    ``0 <= start <= stop <= number of gates``; an empty slice is valid. Keeps the qubits and
    every setting of the circuit. Together with circuit_concat it splits and rejoins a circuit.
    Static rewrite: nothing is simulated, no hardware."""
    _, ins = circuits._plan(request)
    if (type(start) is not int or type(stop) is not int
            or not 0 <= start <= stop <= len(ins)):
        raise ValueError(f"need integers 0 <= start <= stop <= {len(ins)} (the gate count)")
    part = {**request, "gates": [{"gate": g, "qubits": list(w)} for g, w in ins[start:stop]]}
    circuits._plan(part)
    return {"request": part, "start": start, "stop": stop, "gates": stop - start,
            "gates_total": len(ins), "note": "Settings are kept. No hardware."}


def circuit_insert(request: dict[str, Any], index: StrictInt,
                   gates: list[dict[str, Any]]) -> dict[str, Any]:
    """Insert ``gates`` (each ``{"gate": name, "qubits": [...]}``) before position ``index``.

    ``0 <= index <= number of gates``; ``index`` equal to the gate count appends. The new
    gates are validated like any gate (known name, arity, qubit range) and the result must
    respect the gate limit. Keeps every setting. Static rewrite: nothing is simulated, no hardware."""
    _, ins = circuits._plan(request)
    if type(index) is not int or not 0 <= index <= len(ins):
        raise ValueError(f"index must be an integer from 0 to {len(ins)} (the gate count)")
    if not isinstance(gates, list) or not all(isinstance(g, dict) for g in gates):
        raise ValueError("gates must be a list of {gate, qubits} objects")
    old = [{"gate": g, "qubits": list(w)} for g, w in ins]
    new = [{"gate": g.get("gate"), "qubits": g.get("qubits")} for g in gates]
    merged = {**request, "gates": old[:index] + new + old[index:]}
    _, total = circuits._plan(merged)
    # re-read through the planner so the output carries normalised gates only
    merged["gates"] = [{"gate": g, "qubits": list(w)} for g, w in total]
    return {"request": merged, "index": index, "inserted": len(gates),
            "gates": len(total), "note": "Settings are kept. No hardware."}


def circuit_remove_gate(request: dict[str, Any], index: StrictInt) -> dict[str, Any]:
    """Remove the gate at position ``index`` (zero based, ``0 <= index < number of gates``).

    Returns the removed gate and the circuit without it, keeping every setting. Inverse of
    circuit_insert for one gate. Static rewrite: nothing is simulated, no hardware."""
    _, ins = circuits._plan(request)
    if type(index) is not int or not 0 <= index < len(ins):
        raise ValueError(f"index must be an integer from 0 to {len(ins) - 1} "
                         f"(there are {len(ins)} gates)" if ins
                         else "the circuit has no gates to remove")
    old = [{"gate": g, "qubits": list(w)} for g, w in ins]
    removed = old.pop(index)
    result = {**request, "gates": old}
    circuits._plan(result)
    return {"request": result, "index": index, "removed": removed, "gates": len(old),
            "note": "Settings are kept. No hardware."}


def circuit_replace_gate(request: dict[str, Any], index: StrictInt,
                         gate: dict[str, Any]) -> dict[str, Any]:
    """Replace the gate at ``index`` (``0 <= index < number of gates``) by ``gate``.

    ``gate`` is ``{"gate": name, "qubits": [...]}`` and is validated like any gate. Returns the
    replaced gate and the new circuit, keeping every setting. Static rewrite: nothing is
    simulated, no hardware."""
    _, ins = circuits._plan(request)
    if type(index) is not int or not 0 <= index < len(ins):
        raise ValueError(f"index must be an integer from 0 to {len(ins) - 1} "
                         f"(there are {len(ins)} gates)" if ins
                         else "the circuit has no gates to replace")
    if not isinstance(gate, dict):
        raise ValueError("gate must be a {gate, qubits} object")
    old = [{"gate": g, "qubits": list(w)} for g, w in ins]
    replaced = old[index]
    old[index] = {"gate": gate.get("gate"), "qubits": gate.get("qubits")}
    result = {**request, "gates": old}
    _, total = circuits._plan(result)
    result["gates"] = [{"gate": g, "qubits": list(w)} for g, w in total]
    return {"request": result, "index": index, "replaced": replaced,
            "gates": len(total), "note": "Settings are kept. No hardware."}


def circuit_remove_gates(request: dict[str, Any], gates: list[str] | None = None,
                         qubits: list[StrictInt] | None = None) -> dict[str, Any]:
    """Remove EVERY gate that matches a name filter and/or touches given qubits, in one call.

    Same filters as circuit_find_gates (``gates``: known gate names; ``qubits``: integers inside
    the circuit width; combined with AND). At least one filter is required so the circuit is
    never emptied by accident, and at least one gate must match. Returns the circuit without
    them, ``removed`` (original zero-based ``index`` and gate, in order), ``kept`` (original
    positions that remain) and the counts; every setting is kept. Static rewrite: nothing is
    simulated, no hardware. Removing non-identity gates changes the circuit: check with
    circuit_equivalent."""
    if gates is None and qubits is None:
        raise ValueError("give gates and/or qubits: refusing to remove every gate")
    found = circuit_find_gates(request, gates=gates, qubits=qubits)
    if not found["matches"]:
        raise ValueError("no gate matches the filters")
    _, ins = circuits._plan(request)
    gone = {m["index"] for m in found["matches"]}
    kept = [{"gate": g, "qubits": list(w)} for i, (g, w) in enumerate(ins) if i not in gone]
    result = {**request, "gates": kept}
    circuits._plan(result)
    return {"request": result, "removed": found["matches"], "removed_count": len(gone),
            "kept": [i for i in range(len(ins)) if i not in gone], "gates": len(kept),
            "note": "Settings are kept. Static rewrite, not simulated. No hardware."}


def circuit_replace_gates(request: dict[str, Any], old: str, new: str,
                          qubits: list[StrictInt] | None = None) -> dict[str, Any]:
    """Rename EVERY gate called ``old`` to ``new`` (same number of qubits), in one call.

    Both names must be known and have the same arity; they must differ. ``qubits`` optionally
    limits the change to gates touching at least one of those qubits (integers inside the circuit
    width). At least one gate must match. Wires, order and settings are kept. Returns the new
    circuit, ``replaced`` (original index, old and new gate) and the counts. Static rewrite:
    nothing is simulated, no hardware. Replacing changes the circuit unless the gates are
    equivalent: check with circuit_equivalent."""
    if (not isinstance(old, str) or not isinstance(new, str)
            or old not in circuits.GATE_ARITY or new not in circuits.GATE_ARITY):
        raise ValueError("old and new must be known gate names")
    if old == new:
        raise ValueError("old and new are the same gate")
    if circuits.GATE_ARITY[old] != circuits.GATE_ARITY[new]:
        raise ValueError(f"{old} acts on {circuits.GATE_ARITY[old]} qubits and {new} on "
                         f"{circuits.GATE_ARITY[new]}: arity must match")
    found = circuit_find_gates(request, gates=[old], qubits=qubits)
    if not found["matches"]:
        raise ValueError("no gate matches the filters")
    _, ins = circuits._plan(request)
    hit = {m["index"] for m in found["matches"]}
    out = [{"gate": new if i in hit else g, "qubits": list(w)} for i, (g, w) in enumerate(ins)]
    result = {**request, "gates": out}
    circuits._plan(result)
    return {"request": result,
            "replaced": [{"index": m["index"], "from": old, "to": new, "qubits": m["qubits"]}
                         for m in found["matches"]],
            "replaced_count": len(hit), "gates": len(out),
            "note": "Settings are kept. Static rewrite, not simulated. No hardware."}


def circuit_find_gates(request: dict[str, Any], gates: list[str] | None = None,
                       qubits: list[StrictInt] | None = None) -> dict[str, Any]:
    """List the positions of the gates that match a name filter and/or touch given qubits.

    ``gates`` keeps only those gate names (known names only); ``qubits`` keeps only gates that
    act on at least one of those qubits (integers inside the circuit width). Both filters are
    optional and combine with AND; with none, every gate is listed. Returns ``matches`` with the
    zero-based ``index`` accepted by circuit_remove_gate, circuit_replace_gate, circuit_insert and
    circuit_move_gate. Read only: nothing is rewritten or simulated, no hardware."""
    meta, ins = circuits._plan(request)
    if gates is not None:
        if (not isinstance(gates, list) or not all(isinstance(g, str) for g in gates)
                or any(g not in circuits.GATE_ARITY for g in gates)):
            raise ValueError("gates must be a list of known gate names")
    if qubits is not None:
        if (not isinstance(qubits, list)
                or any(type(q) is not int or not 0 <= q < meta["qubits"] for q in qubits)):
            raise ValueError(f"qubits must be a list of integers from 0 to {meta['qubits'] - 1}")
    names = None if gates is None else set(gates)
    wires = None if qubits is None else set(qubits)
    matches = [{"index": i, "gate": g, "qubits": list(w)} for i, (g, w) in enumerate(ins)
               if (names is None or g in names) and (wires is None or wires & set(w))]
    return {"matches": matches, "count": len(matches), "gates_total": len(ins),
            "note": "Read only; indexes are zero based. No hardware."}


def circuit_swap_gates(request: dict[str, Any], first: StrictInt,
                       second: StrictInt) -> dict[str, Any]:
    """Exchange the gates at positions ``first`` and ``second`` (zero based, distinct).

    Both indexes must be integers from 0 to the gate count minus one (see circuit_find_gates).
    Swapping non commuting gates changes the circuit: use circuit_equivalent to check. Keeps
    every setting. Static rewrite: nothing is simulated, no hardware."""
    _, ins = circuits._plan(request)
    for index in (first, second):
        if type(index) is not int or not 0 <= index < len(ins):
            raise ValueError(f"indexes must be integers from 0 to {len(ins) - 1} "
                             f"(there are {len(ins)} gates)" if ins
                             else "the circuit has no gates to swap")
    if first == second:
        raise ValueError("first and second must be different positions")
    old = [{"gate": g, "qubits": list(w)} for g, w in ins]
    old[first], old[second] = old[second], old[first]
    result = {**request, "gates": old}
    circuits._plan(result)
    return {"request": result, "first": first, "second": second,
            "moved": {"first": old[first], "second": old[second]}, "gates": len(old),
            "note": "Settings are kept. No hardware."}


def circuit_reverse_gates(request: dict[str, Any]) -> dict[str, Any]:
    """Write the gates of a circuit in the opposite order (first becomes last).

    This is NOT the adjoint (see circuit_inverse): s and t keep their kind instead of becoming
    sdg and tdg. For a circuit made only of self-inverse gates (h, x, y, z, cx, cz, swap, ccx)
    the reversed circuit is its inverse. Keeps every setting. Static rewrite: nothing is
    simulated, no hardware."""
    _, ins = circuits._plan(request)
    if not ins:
        raise ValueError("the circuit has no gates to reverse")
    gates = [{"gate": g, "qubits": list(w)} for g, w in reversed(ins)]
    result = {**request, "gates": gates}
    circuits._plan(result)
    return {"request": result, "gates": len(gates),
            "note": "Order reversed, gates unchanged; not the adjoint. No hardware."}


def circuit_to_qasm(request: dict[str, Any]) -> dict[str, Any]:
    """Export a circuit as OpenQASM 2.0 text to run or inspect it in other local tools.

    One register q[n] and one classical register c[n] with ``measure q[i] -> c[i]`` for every
    qubit at the end, so the bitstring c[n-1]..c[0] has qubit zero on the right, as in
    circuit_simulate counts. Only qelib1.inc gates are used; swap, missing from some qelib1.inc
    versions, is declared in the text as three cx when present. Readout error, shots and seed
    are simulator settings and are NOT part of the text. Static export: nothing is simulated,
    no hardware."""
    metadata, instructions = circuits._plan(request)
    n = metadata["qubits"]
    lines = ["OPENQASM 2.0;", 'include "qelib1.inc";']
    if any(gate == "swap" for gate, _ in instructions):
        # qelib1.inc as parsed by Qiskit does not define swap: declare it from three cx.
        lines.append("gate swap a,b { cx a,b; cx b,a; cx a,b; }")
    lines += [f"qreg q[{n}];", f"creg c[{n}];"]
    lines += [f"{gate} " + ",".join(f"q[{w}]" for w in wires) + ";" for gate, wires in instructions]
    lines += [f"measure q[{i}] -> c[{i}];" for i in range(n)]
    return {"qasm": "\n".join(lines) + "\n", "qubits": n, "gates": len(instructions),
            "bit_order": metadata["bit_order"],
            "note": "OpenQASM 2.0 text; shots, seed and readout error are not exported. "
                    "No hardware."}


_QASM_SWAP = "gate swap a,b { cx a,b; cx b,a; cx a,b; }"
_QASM_REG = re.compile(r"([a-z]+)\[([0-9]{1,2})\]")
_QASM_QUBIT = re.compile(r"q\[([0-9]{1,2})\]")
_QASM_MEASURE = re.compile(r"measure q\[([0-9]{1,2})\] -> c\[([0-9]{1,2})\]")


def circuit_from_qasm(qasm: str, shots: StrictInt = 1024,
                      seed: StrictInt = 8142) -> dict[str, Any]:
    """Import OpenQASM 2.0 text (the subset circuit_to_qasm writes) as a circuit request.

    Accepted: the OPENQASM 2.0 header, include "qelib1.inc", the optional swap declaration
    written by circuit_to_qasm, one ``qreg q[n]`` (1 to 8), an optional ``creg c[n]`` of the
    same size, the 12 product gates on ``q[i]`` operands, and optional final
    ``measure q[i] -> c[i]`` lines (ignored: every qubit is always measured). Anything else
    (rotations, parameters, other registers, barrier, reset, if, custom gates, measurements
    before gates) is rejected, never approximated. Up to 20000 characters and 128 gates.
    Returns a request with readout_error 0 and the given shots and seed, ready for the
    other tools. Static parsing: nothing is simulated, no hardware."""
    if type(qasm) is not str or len(qasm) > 20000:
        raise ValueError("qasm must be text of at most 20000 characters")
    lines = [line.split("//", 1)[0].strip() for line in qasm.splitlines()]
    text = " ".join(" ".join(line.split()) for line in lines if line)
    text = text.replace(_QASM_SWAP, "", 1)
    statements = [part.strip() for part in text.split(";")]
    if statements and statements[-1] == "":
        statements.pop()
    elif statements:
        raise ValueError("the last statement must end with ';'")
    if len(statements) < 3 or statements[0] != "OPENQASM 2.0" \
            or statements[1] != 'include "qelib1.inc"':
        raise ValueError('expected OPENQASM 2.0; then include "qelib1.inc"; at the start')
    qubits = None
    creg = None
    gates: list[dict[str, Any]] = []
    measured = False
    for statement in statements[2:]:
        if statement.startswith("qreg "):
            match = _QASM_REG.fullmatch(statement[5:].strip())
            if qubits is not None or not match or match.group(1) != "q":
                raise ValueError("expected exactly one register declared as qreg q[n]")
            qubits = int(match.group(2))
        elif statement.startswith("creg "):
            match = _QASM_REG.fullmatch(statement[5:].strip())
            if creg is not None or not match or match.group(1) != "c":
                raise ValueError("expected at most one classical register declared as creg c[n]")
            creg = int(match.group(2))
        elif qubits is None:
            raise ValueError("qreg q[n] must be declared before any other statement")
        elif statement.startswith("measure "):
            match = _QASM_MEASURE.fullmatch(statement)
            if creg is None or not match or match.group(1) != match.group(2):
                raise ValueError("only 'measure q[i] -> c[i];' after a creg is accepted")
            measured = True
        else:
            if measured:
                raise ValueError("gates after a measurement are not supported")
            name, _, operands = statement.partition(" ")
            if name not in circuits.GATE_ARITY:
                raise ValueError(f"unsupported statement or gate: {name[:20]!r}")
            wires = []
            for operand in operands.split(","):
                match = _QASM_QUBIT.fullmatch(operand.strip())
                if not match:
                    raise ValueError(f"operands of {name} must be q[i] references")
                wires.append(int(match.group(1)))
            gates.append({"gate": name, "qubits": wires})
    if qubits is None:
        raise ValueError("qreg q[n] is missing")
    if creg is not None and creg != qubits:
        raise ValueError("creg c[n] must have the same size as qreg q[n]")
    request = {"schema_version": 1, "qubits": qubits, "shots": shots, "seed": seed,
               "readout_error": 0.0, "gates": gates}
    circuits._plan(request)
    return {"request": request, "qubits": qubits, "gates": len(gates),
            "note": "Imported from OpenQASM 2.0; readout_error 0. No hardware."}


def circuit_exact_probabilities(request: dict[str, Any]) -> dict[str, Any]:
    """Exact outcome probabilities of the ideal circuit (no sampling, no readout noise).

    Runs the gates on a local state vector and returns every bitstring with probability above
    1e-12 (qubit zero is the rightmost character, as in circuit_simulate counts). Compare with
    the sampled histogram of circuit_simulate to see how far shots and noise move it. Local
    exact calculation: not a measurement, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    probs = {format(i, f"0{n}b"): float(abs(a) ** 2) for i, a in enumerate(vec)
             if abs(a) ** 2 > 1e-12}
    return {"qubits": n, "gates": len(ins), "probabilities": probs,
            "total": float(sum(probs.values())),
            "note": "Ideal state vector, readout_error ignored. Simulation only, no hardware."}


def circuit_shots_to_see_all(request: dict[str, Any],
                             confidence: float = 0.99) -> dict[str, Any]:
    """Smallest number of shots that sees every possible outcome at least once.

    Takes the exact outcome probabilities of the ideal circuit (outcomes above 1e-12) and
    returns the smallest N for which the union bound on missing any outcome,
    sum((1 - p)^N), is at most ``1 - confidence`` (a conservative, guaranteed N). Also says
    whether that N fits the 4096-shot limit and which outcome is the rarest. Readout noise is
    ignored. Local exact calculation: not a measurement, no hardware."""
    if (isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            or not 0.5 <= confidence < 1.0):
        raise ValueError("confidence must be a number in 0.5..0.999999")
    probs = circuit_exact_probabilities(request)["probabilities"]

    def miss(shots: int) -> float:
        return sum((1.0 - p) ** shots for p in probs.values())

    target = 1.0 - confidence
    low, high = 1, 1
    while miss(high) > target and high < 10 ** 12:
        high *= 2
    while low < high:  # miss() decreases with the shot count
        mid = (low + high) // 2
        if miss(mid) <= target:
            high = mid
        else:
            low = mid + 1
    rarest = min(probs, key=lambda k: (probs[k], k))
    return {"qubits": len(rarest), "outcomes": len(probs), "confidence": confidence,
            "shots_needed": low, "within_shot_limit": low <= 4096,
            "rarest_outcome": rarest, "rarest_probability": probs[rarest],
            "note": "Union bound on the ideal distribution, readout_error ignored. "
                    "Simulation only, no hardware."}


def circuit_deterministic_qubits(request: dict[str, Any]) -> dict[str, Any]:
    """Which qubits always read the same value at the end of the ideal circuit.

    Uses the exact outcome probabilities: a qubit is *deterministic* when its probability of
    reading 1 is within 1e-9 of 0 or 1 (``value`` is then 0 or 1, otherwise null). Useful to
    confirm that scratch qubits end in zero or that a register holds a known result before
    spending shots. Returns one row per qubit (``probability_one`` rounded to 12 decimals),
    plus ``deterministic`` and ``random`` index lists and ``known_bits`` (a string with qubit
    zero rightmost, ``?`` for random qubits). Readout noise ignored. Local exact calculation,
    no hardware."""
    probs = circuit_exact_probabilities(request)["probabilities"]
    n = len(next(iter(probs)))
    rows, fixed, varying, bits = [], [], [], []
    for q in range(n):
        p1 = sum(p for label, p in probs.items() if label[n - 1 - q] == "1")
        value = 0 if p1 <= 1e-9 else 1 if p1 >= 1 - 1e-9 else None
        rows.append({"qubit": q, "probability_one": round(p1, 12),
                     "deterministic": value is not None, "value": value})
        (fixed if value is not None else varying).append(q)
        bits.append("?" if value is None else str(value))
    return {"qubits": n, "per_qubit": rows, "deterministic": fixed, "random": varying,
            "known_bits": "".join(reversed(bits)),
            "note": "Exact ideal distribution, readout_error ignored. "
                    "Simulation only, no hardware."}


def circuit_postselect(request: dict[str, Any], qubit: StrictInt,
                       value: StrictInt) -> dict[str, Any]:
    """Exact result of keeping only the runs where one qubit reads ``value`` (0 or 1).

    From the exact outcome probabilities of the ideal circuit it returns ``probability`` of that
    reading, ``conditional`` (the distribution of the full bitstrings given the reading, qubit
    zero rightmost) and, for every other qubit, ``probability_one`` given the reading plus
    whether it becomes deterministic. Use it to see how a heralded or post-selected result
    behaves before spending shots; a reading with probability below 1e-9 is rejected. Readout
    noise is ignored. Local exact calculation, no hardware."""
    for name, item in (("qubit", qubit), ("value", value)):
        if isinstance(item, bool) or not isinstance(item, int):
            raise ValueError(f"{name} must be an integer")
    if value not in (0, 1):
        raise ValueError("value must be 0 or 1")
    probs = circuit_exact_probabilities(request)["probabilities"]
    n = len(next(iter(probs)))
    if not 0 <= qubit < n:
        raise ValueError(f"qubit must be between 0 and {n - 1}")
    keep = {label: p for label, p in probs.items() if label[n - 1 - qubit] == str(value)}
    total = sum(keep.values())
    if total < 1e-9:
        raise ValueError(f"qubit {qubit} never reads {value} in the ideal circuit")
    conditional = {label: round(p / total, 12) for label, p in sorted(keep.items())}
    rows = []
    for q in range(n):
        if q == qubit:
            continue
        p1 = sum(p for label, p in keep.items() if label[n - 1 - q] == "1") / total
        rows.append({"qubit": q, "probability_one": round(p1, 12),
                     "deterministic": p1 <= 1e-9 or p1 >= 1 - 1e-9})
    return {"qubits": n, "qubit": qubit, "value": value, "probability": round(total, 12),
            "conditional": conditional, "other_qubits": rows,
            "note": "Exact ideal distribution, readout_error ignored. "
                    "Simulation only, no hardware."}


def circuit_exact_marginal(request: dict[str, Any],
                           qubits: list[StrictInt]) -> dict[str, Any]:
    """Exact ideal distribution over a chosen subset of qubits, with no shots.

    ``qubits`` are distinct indices (qubit zero is the rightmost bit); the marginal states
    are written over the selected qubits in descending index order, like ``circuit_marginal``
    does for a measured histogram, so the exact answer and a sample can be read side by side.
    Also returns ``parity_expectation``, the exact mean of the product of Z over those qubits.
    Readout noise is ignored. Local exact calculation, no hardware."""
    probs = circuit_exact_probabilities(request)["probabilities"]
    n = len(next(iter(probs)))
    if (not isinstance(qubits, list) or not 1 <= len(qubits) <= n
            or any(type(q) is not int or not 0 <= q < n for q in qubits)
            or len(set(qubits)) != len(qubits)):
        raise ValueError(f"qubits must be distinct integers from 0 to {n - 1}")
    chosen = sorted(qubits, reverse=True)
    merged: dict[str, float] = {}
    for label, p in probs.items():
        key = "".join(label[n - 1 - q] for q in chosen)
        merged[key] = merged.get(key, 0.0) + p
    parity = sum(p if key.count("1") % 2 == 0 else -p for key, p in merged.items())
    return {"qubits": chosen, "marginal": {k: round(merged[k], 12) for k in sorted(merged)},
            "parity_expectation": round(parity, 12) + 0.0,
            "bit_order": "Selected qubits in descending index order, qubit zero on the right",
            "note": "Exact ideal distribution, readout_error ignored. "
                    "Simulation only, no hardware."}


def circuit_check_counts(request: dict[str, Any], counts: dict[str, StrictInt],
                         level: str = "0.95") -> dict[str, Any]:
    """Check a measured histogram against the exact distribution of the circuit.

    ``counts`` (width equal to the circuit qubits, 1 to 8) is compared with the ideal outcome
    probabilities. Reports ``impossible`` outcomes (ideal probability 0 but counted: readout
    noise or a device fault, since the ideal circuit cannot produce them), and ``outside``
    outcomes whose count differs from the binomial expectation by more than the two-sided
    ``level`` z-score ("0.90", "0.95" or "0.99", per outcome, no multiple-comparison
    correction, so a few at 0.95 are expected by chance). Also the ``total_variation`` distance
    between the sample and the ideal distribution. ``consistent`` is true when nothing is
    impossible or outside. Descriptive check of a sample: it does not prove a device works or
    which error caused a deviation. Local exact calculation, no hardware."""
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    probs = circuit_exact_probabilities(request)["probabilities"]
    width = len(next(iter(probs)))
    n, observed, total = _histogram("counts", counts)
    if n != width:
        raise ValueError(f"counts must have the circuit width ({width} bits)")
    zcrit = _WILSON_Z[level]
    impossible, outside = [], []
    tv = 0.0
    for state in sorted(set(probs) | set(observed)):
        p = probs.get(state, 0.0)
        c = observed.get(state, 0)
        tv += abs(c / total - p)
        if p == 0.0:
            if c > 0:
                impossible.append({"state": state, "count": c})
            continue
        sd = sqrt(total * p * (1.0 - p))
        expected = total * p
        if sd == 0.0:
            if c != total:
                outside.append({"state": state, "count": c, "expected": round(expected, 6),
                                "z": None})
            continue
        z = (c - expected) / sd
        if abs(z) > zcrit:
            outside.append({"state": state, "count": c, "expected": round(expected, 6),
                            "z": round(z, 4)})
    outside.sort(key=lambda r: (-abs(r["z"]) if r["z"] is not None else -1e18, r["state"]))
    return {"qubits": width, "shots": total, "level": level, "impossible": impossible,
            "outside": outside, "total_variation": round(tv / 2, 6),
            "consistent": not impossible and not outside,
            "note": "Per-outcome binomial check against the ideal distribution; descriptive, "
                    "not proof of device quality. Simulation only, no hardware."}


def circuit_gate_effect(request: dict[str, Any], index: StrictInt) -> dict[str, Any]:
    """What one gate changes in the exact output: with it versus the circuit without it.

    ``index`` is the zero based position of the gate (as in circuit_remove_gate). Returns the
    exact probabilities of the full circuit (``with_gate``) and of the circuit without that
    gate (``without_gate``), the signed ``delta`` (with minus without) per bitstring with
    |delta| above 1e-12 (qubit zero is the rightmost character), the ``total_variation``
    distance and ``changes_output`` (false when the gate does not alter the probabilities,
    although it may still change phases). Exact local calculation, readout_error ignored;
    not a measurement, no hardware."""
    without = circuit_remove_gate(request, index)
    full = circuit_exact_probabilities(request)["probabilities"]
    base = circuit_exact_probabilities(without["request"])["probabilities"]
    delta = {}
    for key in sorted(set(full) | set(base)):
        d = full.get(key, 0.0) - base.get(key, 0.0)
        if abs(d) > 1e-12:
            delta[key] = round(d, 12) + 0.0
    tv = round(sum(abs(v) for v in delta.values()) / 2, 12) + 0.0
    return {"index": index, "gate": without["removed"], "with_gate": full,
            "without_gate": base, "delta": delta, "total_variation": tv,
            "changes_output": bool(delta),
            "note": "Exact ideal probabilities, readout_error ignored. "
                    "Simulation only, no hardware."}


def circuit_gate_ranking(request: dict[str, Any]) -> dict[str, Any]:
    """Rank every gate by how much its removal moves the exact output distribution.

    For each gate (zero based ``index``) it applies circuit_gate_effect and keeps the
    ``total_variation`` between the circuit with and without that gate. ``ranking`` lists all
    gates from the largest effect to the smallest (ties keep circuit order); ``inert`` lists the
    indices whose removal leaves every probability unchanged (they may still change phases, so
    removing them is not necessarily equivalent: use circuit_equivalent to confirm). Each gate is
    measured on its own against the full circuit, effects are not additive. Exact local
    calculation, readout_error ignored; not a measurement, no hardware."""
    n_gates = len(circuits._plan(request)[1])
    rows = []
    for index in range(n_gates):
        effect = circuit_gate_effect(request, index)
        rows.append({"index": index, "gate": effect["gate"],
                     "total_variation": effect["total_variation"]})
    ranking = sorted(rows, key=lambda row: (-row["total_variation"], row["index"]))
    return {"gates": n_gates, "ranking": ranking,
            "inert": [row["index"] for row in rows if row["total_variation"] == 0.0],
            "note": "Each gate removed on its own, exact ideal probabilities, readout_error "
                    "ignored. Simulation only, no hardware."}


MAX_PRUNE_GATES = 24


def circuit_prune(request: dict[str, Any],
                  tolerance: StrictFloat | StrictInt) -> dict[str, Any]:
    """Approximate a circuit by dropping the gates that matter least to the exact output.

    Greedy: at each step it removes the gate whose removal leaves the output distribution
    closest to that of the ORIGINAL circuit (ties: lowest position), as long as the total
    variation distance to the original stays at most ``tolerance`` (0 to 1). ``tolerance`` 0
    only drops gates that leave every probability unchanged (they may still change phases, so
    this is not an equivalence). Returns the pruned ``request``, the ``removed`` gates with
    their original positions, ``total_variation`` of the result against the original and the
    gate counts. At most 24 gates (cost grows with the square of the gate count). Exact ideal
    probabilities, readout_error ignored; an approximation of the distribution, not of the
    unitary; no hardware."""
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) \
            or not 0 <= tolerance <= 1:
        raise ValueError("tolerance must be a number from 0 to 1")
    _, ins = circuits._plan(request)
    if len(ins) > MAX_PRUNE_GATES:
        raise ValueError(f"prune supports at most {MAX_PRUNE_GATES} gates")
    original = circuit_exact_probabilities(request)["probabilities"]

    def distance(gates):
        probs = circuit_exact_probabilities({**request, "gates": gates})["probabilities"]
        return round(sum(abs(probs.get(k, 0.0) - original.get(k, 0.0))
                         for k in set(probs) | set(original)) / 2, 12) + 0.0

    current = [{"gate": g, "qubits": list(w), "origin": i} for i, (g, w) in enumerate(ins)]
    removed, tv, steps, next_removal = [], 0.0, [], None
    while current:
        best = None
        for pos in range(len(current)):
            rest = current[:pos] + current[pos + 1:]
            d = distance([{"gate": r["gate"], "qubits": r["qubits"]} for r in rest])
            if best is None or d < best[0] - 1e-12:
                best = (d, pos)
        if best[0] > tolerance + 1e-12:
            # The cheapest further removal that the tolerance did not allow.
            next_removal = {"index": current[best[1]]["origin"], "total_variation": best[0]}
            break
        tv = best[0]
        steps.append(tv)
        gone = current.pop(best[1])
        removed.append({"index": gone["origin"], "gate": {"gate": gone["gate"],
                                                         "qubits": gone["qubits"]}})
    kept = [{"gate": r["gate"], "qubits": r["qubits"]} for r in current]
    pruned_probs = circuit_exact_probabilities({**request, "gates": kept})["probabilities"]
    return {"request": {**request, "gates": kept}, "removed": removed,
            "kept": [r["origin"] for r in current],
            "probabilities": {"original": original, "pruned": pruned_probs},
            "steps": steps, "next_removal": next_removal,
            "total_variation": tv, "gates_before": len(ins), "gates_after": len(kept),
            "note": "Greedy removal against the original exact ideal probabilities, "
                    "readout_error ignored. Simulation only, no hardware."}


MAX_STATEVECTOR_QUBITS = 6


def circuit_statevector(request: dict[str, Any]) -> dict[str, Any]:
    """Exact complex amplitudes of the ideal circuit output from |0...0> (phases included).

    circuit_exact_probabilities drops the phases; this returns ``amplitudes`` as a map from
    bitstring (qubit zero is the rightmost character) to ``[re, im]`` rounded to 12 decimals,
    for every state with |amplitude|^2 above 1e-12, plus its ``magnitude`` and ``phase_radians``
    in (-pi, pi]. Phases are those of the gate definitions (global phase kept). At most 6
    declared qubits. Shots, seed and readout noise are ignored; exact local calculation, not
    a measurement, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    if n > MAX_STATEVECTOR_QUBITS:
        raise ValueError(f"statevector supports at most {MAX_STATEVECTOR_QUBITS} declared qubits")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    amplitudes, magnitude, phase = {}, {}, {}
    for i, a in enumerate(vec):
        if abs(a) ** 2 > 1e-12:
            label = format(i, f"0{n}b")
            amplitudes[label] = [round(a.real, 12) + 0.0, round(a.imag, 12) + 0.0]
            magnitude[label] = round(abs(a), 12)
            phase[label] = round(cmath.phase(a), 12) + 0.0
    return {"qubits": n, "gates": len(ins), "amplitudes": amplitudes, "magnitude": magnitude,
            "phase_radians": phase,
            "note": "Ideal state vector with phases, readout_error ignored. "
                    "Simulation only, no hardware."}


def circuit_check_state(request: dict[str, Any], amplitudes: dict[str, list[float]],
                        tolerance: StrictFloat = 1e-9) -> dict[str, Any]:
    """Check the ideal output state of a circuit against a target state you supply.

    ``amplitudes`` maps bitstrings (one character per declared qubit, qubit 0 rightmost, as in
    ``circuit_statevector``) to ``[re, im]``; states you omit have amplitude 0. Returns
    ``matches`` (every amplitude within ``tolerance``, global phase included),
    ``matches_up_to_phase``, the ``global_phase_radians`` found, ``fidelity`` |<target|state>|^2
    with the normalised target, the target norm and whether it is normalised. ``tolerance`` is in
    (0, 0.1]. At most 6 declared qubits. Exact local calculation, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    if n > MAX_STATEVECTOR_QUBITS:
        raise ValueError(f"state check supports at most {MAX_STATEVECTOR_QUBITS} "
                         "declared qubits")
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float))
            or not 0 < tolerance <= 0.1):
        raise ValueError("tolerance must be a number in (0, 0.1]")
    if not isinstance(amplitudes, dict) or not amplitudes:
        raise ValueError("amplitudes must be a non-empty map of bitstring to [re, im]")
    target = [0j] * 2 ** n
    for label, entry in amplitudes.items():
        if (not isinstance(label, str) or len(label) != n or set(label) - {"0", "1"}):
            raise ValueError(f"amplitude labels must be bitstrings of {n} characters")
        if (not isinstance(entry, list) or len(entry) != 2
                or any(isinstance(v, bool) or not isinstance(v, (int, float))
                       or not math.isfinite(v) for v in entry)):
            raise ValueError("each amplitude must be [re, im] of finite numbers")
        target[int(label, 2)] = complex(entry[0], entry[1])
    norm = math.sqrt(sum(abs(a) ** 2 for a in target))
    if norm < 1e-12:
        raise ValueError("target state must not be the zero vector")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    exact = max(abs(t - a) for t, a in zip(target, vec))
    overlap = sum(t.conjugate() * a for t, a in zip(target, vec))
    phase = overlap.conjugate() / abs(overlap) if abs(overlap) > 1e-12 else 1 + 0j
    free = max(abs(t - phase * a) for t, a in zip(target, vec))
    return {"qubits": n, "matches": exact <= tolerance,
            "matches_up_to_phase": free <= tolerance,
            "max_deviation": round(exact, 12),
            "max_deviation_up_to_phase": round(free, 12),
            "global_phase_radians": round(cmath.phase(phase), 12) + 0.0,
            "fidelity": round(abs(overlap) ** 2 / norm ** 2, 12),
            "target_norm": round(norm, 12),
            "target_is_normalised": abs(norm - 1) <= max(tolerance, 1e-9),
            "tolerance": tolerance,
            "note": "Exact comparison with the ideal state vector; no simulator shots, "
                    "no hardware."}


def circuit_pauli_expectation(request: dict[str, Any], pauli: str) -> dict[str, Any]:
    """Exact expectation value of a Pauli string on the ideal circuit output (no sampling).

    ``pauli`` has one character per qubit from I, X, Y, Z (case-insensitive); like the bitstrings
    of circuit_simulate, the leftmost character acts on the highest qubit and the rightmost on
    qubit zero. For sampled X or Y observables, compile the measurement basis first with
    circuit_pauli_measurement. This ideal calculation ignores readout_error and shots."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    if not isinstance(pauli, str) or len(pauli) != n or any(c not in "IXYZ" for c in pauli.upper()):
        raise ValueError(f"pauli must be a string of {n} characters from I, X, Y, Z")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    return {"qubits": n, "gates": len(ins), "pauli": pauli.upper(),
            "expectation": _pauli_mean(vec, pauli.upper()),
            "note": "Ideal state vector, readout_error ignored. Simulation only, no hardware."}


def _pauli_readout_basis(active):
    """Map each non-identity Pauli factor to a Z measurement on its own wire."""
    for q, axis in active:
        if axis == "Y":
            yield "sdg", [q]
        if axis in "XY":
            yield "h", [q]


def _measurement_word(pauli, n):
    if not isinstance(pauli, str) or len(pauli) != n or not re.fullmatch("[IXYZixyz]+", pauli):
        raise ValueError(f"pauli must be a string of {n} letters from I, X, Y, Z")
    return pauli.upper()


def circuit_pauli_measurement(request: dict[str, Any], pauli: str) -> dict[str, Any]:
    """Compile a Pauli measurement for circuit_simulate, without running it.

    Supply one I/X/Y/Z letter per qubit, with qubit zero on the right. X adds H,
    Y adds S-dagger then H. The resulting v1 request must fit in 128 gates.
    Pass its counts and parity_qubits as qubits to circuit_parity. For all I,
    constant_expectation is +1 and neither sampling nor a parity call is needed.
    Shots, seed and readout errors are preserved. No hardware is used.
    """
    metadata = circuits.prepare(request)
    n = metadata["qubits"]
    word = _measurement_word(pauli, n)
    active = [(q, axis) for q, axis in enumerate(reversed(word)) if axis != "I"]
    measured = deepcopy(request)
    measured["gates"].extend({"gate": g, "qubits": wires}
                             for g, wires in _pauli_readout_basis(active))
    checked = circuits.prepare(measured)
    return {"request": measured, "pauli": word, "qubits": n,
            "gate_count": checked["gate_count"],
            "added_gates": checked["gate_count"] - metadata["gate_count"],
            "parity_qubits": [q for q, _ in active],
            "constant_expectation": None if active else 1}


def circuit_measurement_plan(request: dict[str, Any], paulis: list[str]) -> dict[str, Any]:
    """Group 1 to 64 Pauli words for shared local readout, without running a simulator.

    Use I, X, Y or Z per qubit, qubit zero on the right. Run circuit_simulate
    once per group request. For each term in input order, look up its zero-based
    group and pass that histogram and parity_qubits to circuit_parity. All-I
    terms have a null group and constant_expectation +1. Estimates from the
    same histogram may be correlated. First fit by compatible axes and the
    128-gate limit per circuit is deterministic but need not be optimal.
    """
    metadata = circuits.prepare(request)
    n = metadata["qubits"]
    if not isinstance(paulis, list) or not 1 <= len(paulis) <= 64:
        raise ValueError("paulis must be a list of 1 to 64 Pauli words")
    words = [_measurement_word(p, n) for p in paulis]
    bases = []
    assignment = {}
    # Place the most constrained words first, breaking ties independently of input order.
    for word in sorted(set(words) - {"I" * n}, key=lambda w: (w.count("I"), w)):
        for index, basis in enumerate(bases):
            if any(a != b and "I" not in (a, b) for a, b in zip(basis, word)):
                continue
            merged = "".join(b if a == "I" else a for a, b in zip(basis, word))
            if metadata["gate_count"] + merged.count("X") + 2 * merged.count("Y") <= 128:
                bases[index] = merged
                assignment[word] = index
                break
        else:
            assignment[word] = len(bases)
            bases.append(word)

    groups = []
    for basis in bases:
        compiled = circuit_pauli_measurement(request, basis)
        groups.append({"basis": basis, "request": compiled["request"],
                       "gate_count": compiled["gate_count"], "added_gates": compiled["added_gates"]})
    terms = []
    for word in words:
        wires = [q for q, axis in enumerate(reversed(word)) if axis != "I"]
        terms.append({"pauli": word, "group": assignment.get(word), "parity_qubits": wires,
                      "constant_expectation": None if wires else 1})
    return {"qubits": n, "groups": groups, "terms": terms, "circuit_count": len(groups),
            "shots_per_circuit": metadata["shots"], "total_shots": metadata["shots"] * len(groups)}


def _pauli_mean(vec, word):
    """Evaluate a validated Pauli word on an already prepared state."""
    rotated = list(vec)
    for position, letter in enumerate(reversed(word)):
        if letter != "I":
            _apply_gate(rotated, letter.lower(), [position])
    return float(sum(a.conjugate() * b for a, b in zip(vec, rotated)).real)


def _pauli_terms(terms, n=None):
    """Validate a Hamiltonian against a circuit width or infer it from the first term."""
    if not isinstance(terms, list) or not 1 <= len(terms) <= 64:
        raise ValueError("terms must be a list of 1 to 64 items")
    parsed = []
    for term in terms:
        if not isinstance(term, dict) or set(term) != {"pauli", "coefficient"}:
            raise ValueError("each term needs exactly pauli and coefficient")
        pauli, coef = term["pauli"], term["coefficient"]
        if n is None:
            if not isinstance(pauli, str) or not 1 <= len(pauli) <= 8:
                raise ValueError("pauli must have 1 to 8 characters")
            n = len(pauli)
        if not isinstance(pauli, str) or len(pauli) != n or any(c not in "IXYZ" for c in pauli.upper()):
            raise ValueError(f"pauli must be a string of {n} characters from I, X, Y, Z")
        if isinstance(coef, bool) or not isinstance(coef, (int, float)) or coef != coef \
                or abs(coef) == float("inf"):
            raise ValueError("coefficient must be a finite number")
        parsed.append((pauli.upper(), coef))
    return parsed


def circuit_pauli_rotation(pauli: str, numerator: StrictInt, denominator: StrictInt = 1,
                           shots: StrictInt = 1024, seed: StrictInt = 8142) -> dict[str, Any]:
    """Build exp(-i theta P / 2) up to global phase for a Pauli word P.

    Use 1 to 8 letters I/X/Y/Z with qubit zero on the right. Set theta to pi times
    numerator/denominator with signed safe integers and a positive denominator.
    Only multiples of pi/4 are accepted, without rounding. For the exact operator,
    multiply the returned request's unitary by exp(i pi phase_correction_pi_over_8 / 8).
    The correction matters when controlling a block. No simulator or hardware is used.
    """
    if not isinstance(pauli, str) or not re.fullmatch("[IXYZixyz]{1,8}", pauli):
        raise ValueError("pauli must have 1 to 8 letters from I, X, Y, Z")
    limit = 2**53 - 1
    circuits._integer(numerator, "numerator", -limit, limit)
    circuits._integer(denominator, "denominator", 1, limit)
    quarters, remainder = divmod(4 * numerator, denominator)
    if remainder:
        raise ValueError("theta must be an integer multiple of pi/4")

    word = pauli.upper()
    active = [(q, axis) for q, axis in enumerate(reversed(word)) if axis != "I"]
    residue = quarters % 8
    gates = []
    if residue == 4:
        gates = [{"gate": axis.lower(), "qubits": [q]} for q, axis in active]
    elif active and residue:
        # Map the Pauli eigenvalue to the parity bit on the lowest active wire.
        target = active[0][0]
        prefix = list(_pauli_readout_basis(active))
        prefix.extend(("cx", [q, target]) for q, _ in active[1:])
        # diag(1, exp(i theta)) contributes a global factor exp(i theta / 2).
        phases = {3: ("s", "t"), 5: ("sdg", "tdg")}
        sequence = phases[residue] if residue in phases else (_EIGHTHS_GATE[residue],)
        gates = [{"gate": g, "qubits": wires} for g, wires in prefix]
        gates.extend({"gate": g, "qubits": [target]} for g in sequence)
        gates.extend({"gate": _DAGGER.get(g, g), "qubits": wires.copy()}
                     for g, wires in reversed(prefix))

    built = {"schema_version": 1, "qubits": len(word), "shots": shots, "seed": seed,
             "readout_error": 0.0, "gates": gates}
    circuits._plan(built)
    return {"request": built, "qubits": len(word), "gate_count": len(gates), "pauli": word,
            "numerator": numerator, "denominator": denominator,
            "phase_correction_pi_over_8": (-quarters) % 16,
            "note": "Multiply the request unitary by exp(i pi phase_correction_pi_over_8 / 8) "
                    "to recover exp(-i theta P / 2). Qubit zero is on the right."}


def _trotter_angles(terms, time_numerator, time_denominator):
    """Full-time rotation angles in units of pi/4, before dividing into steps."""
    parsed = _pauli_terms(terms)
    limit = 2**53 - 1
    circuits._integer(time_numerator, "time_numerator", -limit, limit)
    circuits._integer(time_denominator, "time_denominator", 1, limit)
    scale = Fraction(8 * time_numerator, time_denominator)
    angles = []
    for index, (word, coefficient) in enumerate(parsed):
        if not terms[index]["pauli"].isascii():
            raise ValueError(f"terms[{index}].pauli must contain only I, X, Y, Z")
        if type(coefficient) is int and abs(coefficient) > limit:
            raise ValueError(f"terms[{index}].coefficient integer is outside the JSON safe range")
        angles.append((word, scale * Fraction(str(coefficient))))
    return angles


def circuit_trotter_synthesis(terms: list[dict[str, Any]], time_numerator: StrictInt,
                              time_denominator: StrictInt, steps: StrictInt,
                              shots: StrictInt = 1024, seed: StrictInt = 8142) -> dict[str, Any]:
    """Build a first-order Lie-Trotter circuit for H = sum(c P), with hbar = 1.

    Supply 1 to 64 terms like {"pauli": "XZ", "coefficient": -0.5}, qubit 0 on
    the right. Time t is pi * time_numerator / time_denominator. Each step runs
    exp(-i t c P / steps) in list order. Every angle 2 t c / steps must be a
    multiple of pi/4. The full request must fit 128 gates. No rounding or sampling.
    Multiply its unitary by exp(i pi phase_correction_pi_over_8 / 8) to get the
    ordered product, which may differ from exp(-i t H) for noncommuting terms.
    """
    angles = _trotter_angles(terms, time_numerator, time_denominator)
    circuits._integer(steps, "steps", 1, 2**53 - 1)
    built = _trotter_product(angles, time_numerator, time_denominator, steps, shots, seed)
    if built is None:
        raise ValueError("ordered product exceeds 128 gates")
    return built


def _trotter_product(angles, time_numerator, time_denominator, steps, shots, seed):
    """Return None on gate overflow so the planner can try the next divisor."""
    gates, rotations = [], []
    correction = 0
    for index, (word, total) in enumerate(angles):
        quarters = total / steps
        if quarters.denominator != 1:
            raise ValueError(f"terms[{index}] rotation per step must be a multiple of pi/4")
        # A 4*pi rotation is exactly identity. Reducing modulo 2*pi would lose a sign.
        k = quarters.numerator % 16
        block = circuit_pauli_rotation(word, k, 4, shots, seed)
        if (len(gates) + block["gate_count"]) * steps > 128:
            return None
        gates.extend(block["request"]["gates"])
        correction += block["phase_correction_pi_over_8"]
        rotations.append({"pauli": word, "angle_quarters_mod_16": k,
                          "gate_count": block["gate_count"]})

    request = {"schema_version": 1, "qubits": len(angles[0][0]), "gates": gates,
               "shots": shots, "seed": seed, "readout_error": 0.0}
    # Empty steps can carry phase. Avoid iterating a potentially enormous step count.
    if gates and steps > 1:
        request = circuit_repeat(request, steps)["request"]
    circuits._plan(request)
    return {"request": request, "qubits": request["qubits"], "steps": steps,
            "time_numerator": time_numerator, "time_denominator": time_denominator,
            "rotations_per_step": rotations, "gates_per_step": len(gates),
            "gate_count": len(request["gates"]),
            "phase_correction_pi_over_8": (steps * correction) % 16,
            "note": "Apply terms in list order. Multiply the request unitary by "
                    "exp(i pi phase_correction_pi_over_8 / 8) for the first-order product. "
                    "Noncommuting terms may introduce splitting error. No hardware."}


def _evolution_decimal(value, field):
    if type(value) not in (int, float) or not -math.inf < value < math.inf:
        raise ValueError(f"{field} must be a finite number")
    if type(value) is int and abs(value) > 2**53 - 1:
        raise ValueError(f"{field} integer is outside the JSON safe range")
    return Fraction(str(value))


def _evolution_target(target_error):
    target = _evolution_decimal(target_error, "target_error")
    if not 0 < target <= 2:
        raise ValueError("target_error must be in (0, 2]")
    return target


def _anticommuting_weight(weighted):
    # The 1/2 in the first-order bound cancels the 2 in ||[aP,bQ]|| for
    # anticommuting Pauli strings. Commuting pairs contribute zero.
    weight = Fraction(0)
    pairs = 0
    for (p, a), (q, b) in itertools.combinations(weighted, 2):
        if sum(x != y and "I" not in (x, y) for x, y in zip(p, q)) % 2:
            weight += abs(a * b)
            pairs += 1
    return weight, pairs


def _evolution_bound(numerator, steps):
    # Never display a smaller decimal bound, even for a subnormal result.
    bound = min(Fraction(2), numerator / steps)
    shown = float(bound)
    if Fraction(str(shown)) < bound:
        shown = math.nextafter(shown, math.inf)
    return shown


def _sufficient_steps(numerator, target):
    return 1 if target == 2 else max(1, math.ceil(numerator / target))


def circuit_trotter_bound(terms: list[dict[str, Any]], time: StrictInt | StrictFloat,
                          steps: StrictInt, target_error: StrictInt | StrictFloat) -> dict[str, Any]:
    """Plan first-order Lie-Trotter steps for a time-independent Pauli Hamiltonian.

    Supply 1 to 64 terms like {"pauli": "XZ", "coefficient": -0.5} of equal width
    (1 to 8 qubits), signed evolution time in reciprocal energy units, a positive
    integer step count and a target operator-norm error in (0, 2]. Each step applies
    one exponential per listed term. Reports a sufficient step count, not actual
    error or optimal cost. Purely analytical, no circuit execution or hardware.
    """
    parsed = _pauli_terms(terms)
    max_steps = 2**53 - 1
    if type(steps) is not int or not 1 <= steps <= max_steps:
        raise ValueError(f"steps must be an integer from 1 to {max_steps}")

    duration = _evolution_decimal(time, "time")
    target = _evolution_target(target_error)
    weighted = [(p, _evolution_decimal(c, "coefficient")) for p, c in parsed if c]
    weight, pairs = _anticommuting_weight(weighted)
    numerator = duration**2 * weight
    required = _sufficient_steps(numerator, target)
    return {"qubits": len(parsed[0][0]), "terms": len(parsed), "steps": steps,
            "nonzero_anticommuting_pairs": pairs, "error_bound": _evolution_bound(numerator, steps),
            "target_error": target_error, "target_met": steps >= required,
            "steps_for_target": required if required <= max_steps else None,
            "exceeds_step_limit": required > max_steps,
            "note": "First-order operator-norm upper bound for ideal Pauli evolution. "
                    "A missed target is inconclusive. No hardware or sampling."}


def _trotter_numerator(angles):
    # Full rotation a means t*c = a*pi/8. Use an upper enclosure for pi
    # so binary rounding cannot certify a marginal miss.
    pi_upper = Fraction("3.1415926535897932384626433832795028841972")
    weight, _ = _anticommuting_weight([(p, a) for p, a in angles if a])
    return weight * (pi_upper / 8)**2


def circuit_trotter_plan(terms: list[dict[str, Any]], time_numerator: StrictInt,
                         time_denominator: StrictInt, target_error: StrictInt | StrictFloat,
                         shots: StrictInt = 1024, seed: StrictInt = 8142) -> dict[str, Any]:
    """Find the first executable Lie-Trotter product certified by the ideal error bound.

    Provide 1 to 64 terms like {"pauli": "X", "coefficient": 1}, time as pi times
    time_numerator/time_denominator and an operator-norm tolerance in (0, 2].
    Search 1 to 128 steps in order, with exact pi/4 rotations and at most 128 gates.
    A ready result includes a reusable request and global phase correction.
    Otherwise status reports angle_grid, bound or gate_limit and request is null.
    A failed bound is inconclusive about the actual error. No sampling or hardware.
    """
    angles = _trotter_angles(terms, time_numerator, time_denominator)
    target = _evolution_target(target_error)
    circuits._integer(shots, "shots", 1, 4096)
    circuits._integer(seed, "seed", 0, 2**32 - 1)
    numerator = _trotter_numerator(angles)
    required = _sufficient_steps(numerator, target)
    info = {"target_error": target_error, "request": None, "steps": None,
            "error_bound": None, "steps_for_target": required if required < 2**53 else None,
            "exceeds_step_limit": required >= 2**53}
    # Dividing a noninteger number of quarters by a positive integer cannot
    # put it on the grid. Otherwise a step count must divide every total.
    for i, (_, total) in enumerate(angles):
        if total.denominator != 1:
            return {**info, "status": "angle_grid", "term_index": i,
                    "note": f"terms[{i}] is off the pi/4 grid even for one step."}
    common = math.gcd(*(a.numerator for _, a in angles))
    # A longer product would need empty steps. Such a product also fits at
    # one step, and any active anticommuting pair then saturates the cap of 2.
    candidates = [r for r in range(1, 129) if common % r == 0]
    if required > candidates[-1]:
        return {**info, "status": "bound", "largest_grid_steps": candidates[-1],
                "note": "No on-grid count through 128 steps certifies the target. "
                        "The actual splitting error may be smaller."}
    for steps in candidates:
        if steps < required:
            continue
        built = _trotter_product(angles, time_numerator, time_denominator, steps, shots, seed)
        if built is not None:
            return {**info, **built, "status": "ready",
                    "error_bound": _evolution_bound(numerator, steps)}
    return {**info, "status": "gate_limit",
            "note": "Every on-grid count meeting the bound through 128 steps "
                    "exceeds 128 gates in this ordered synthesis."}


def circuit_trotter_error(terms: list[dict[str, Any]], time_numerator: StrictInt,
                           time_denominator: StrictInt, steps: StrictInt,
                           target_error: StrictInt | StrictFloat, shots: StrictInt = 1024,
                           seed: StrictInt = 8142) -> dict[str, Any]:
    """Check a synthesized product against continuous ideal evolution on up to 6 qubits.

    Supply Pauli terms as in circuit_trotter_synthesis, signed time in multiples
    of pi, 1 to 128 steps and a target operator error in (0, 2]. Requires pi/4
    rotations, at most 128 gates and sum(abs(time * coefficient)) <= 32*pi.
    The numerical decision is null within 1e-9 of the target. Only the separate
    analytical bound certifies accuracy. No sampling, noise or hardware.
    """
    angles = _checked_evolution_angles(terms, time_numerator, time_denominator, steps)
    target = _evolution_target(target_error)
    built = _trotter_product(angles, time_numerator, time_denominator, steps, shots, seed)
    if built is None:
        raise ValueError("ordered product exceeds 128 gates")
    numerator = _trotter_numerator(angles)
    return {**built, **_evolution_error(angles, built, target_error),
            "error_bound": _evolution_bound(numerator, steps),
            "bound_certifies_target": steps >= _sufficient_steps(numerator, target),
            "note": "Numerical spectral norm of the phase-corrected circuit minus exp(-i t H). "
                    "A null numerical result is too close to the target to decide. "
                    "Only the analytical bound certifies ideal error. No noise or hardware."}


def _checked_evolution_angles(terms, time_numerator, time_denominator, steps):
    circuits._integer(steps, "steps", 1, 128)
    return _bounded_evolution_angles(terms, time_numerator, time_denominator)


def _bounded_evolution_angles(terms, time_numerator, time_denominator):
    angles = _trotter_angles(terms, time_numerator, time_denominator)
    width = len(angles[0][0])
    if width > MAX_UNITARY_QUBITS:
        raise ValueError(f"evolution check supports at most {MAX_UNITARY_QUBITS} qubits")
    # Keep phases small before diagonalization. Reducing individual terms
    # modulo a period would change the exponential of a noncommuting sum.
    if sum(abs(a) for _, a in angles) > 256:
        raise ValueError("sum of absolute time-weighted coefficients exceeds 32*pi")
    return angles


def _evolution_reference(angles):
    import numpy as np

    width = len(angles[0][0])

    # Each full rotation a stands for t*c = a*pi/8. Keep the sign, identity
    # terms and full angles. An arbitrary candidate can be checked off the grid.
    generator = np.zeros((1 << width, 1 << width), dtype=np.complex128)
    for word, a in angles:
        if a:
            generator += float(a) * np.asarray(_pauli_matrix(word))
    eigenvalues, basis = np.linalg.eigh(generator)
    phases = np.exp((-1j * math.pi / 8) * eigenvalues)
    return (basis * phases) @ basis.conj().T


def _evolution_error(angles, built, target_error, *, continuous=None):
    import numpy as np

    if continuous is None:
        continuous = _evolution_reference(angles)

    # _unitary returns columns. Use the actual compiled gates at full precision.
    _, instructions = circuits._plan(built["request"])
    compiled = np.asarray(_unitary(instructions, built["qubits"])).T
    phase = cmath.exp(1j * math.pi * built["phase_correction_pi_over_8"] / 8)
    error = float(np.linalg.norm(phase * compiled - continuous, ord=2))
    return {"operator_error": error, **_evolution_decision(error, target_error)}


def _evolution_decision(error, target_error):
    if not math.isfinite(error):
        raise ValueError("nonfinite evolution error")
    margin = 1e-9
    numerical = None if abs(error - target_error) <= margin else error < target_error
    return {"target_error": target_error, "numerical_target_met": numerical,
            "decision_margin": margin}


def circuit_observable_bias(request: dict[str, Any], terms: list[dict[str, Any]],
                            time_numerator: StrictInt, time_denominator: StrictInt,
                            pauli: str, target_error: StrictInt | StrictFloat,
                            preparation: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check an observable on a candidate circuit against continuous ideal evolution.

    Prepare the all-zero state with the optional preparation circuit, then
    independently apply request and exp(-i t H) to that same state. Use 1 to 6
    qubits, 1 to 64 Pauli terms and t = pi * time_numerator / time_denominator.
    The sum of |t * coefficient| must be at most 32*pi. Off-grid times are valid.
    Qubit zero is on the right in pauli. Bias is circuit minus continuous mean.
    Compare its absolute value with target_error in (0, 2], undecided within 1e-9.
    This checks one state and observable. Global phase cancels. No sampling or noise.
    """
    angles = _bounded_evolution_angles(terms, time_numerator, time_denominator)
    _evolution_target(target_error)
    n = len(angles[0][0])
    if (not isinstance(pauli, str) or len(pauli) != n or not pauli.isascii()
            or any(c not in "IXYZ" for c in pauli.upper())):
        raise ValueError(f"pauli must be a string of {n} characters from I, X, Y, Z")
    word = pauli.upper()
    meta, gates = circuits._plan(request)
    if meta["qubits"] != n:
        raise ValueError("request and Hamiltonian must have the same width")
    prep = []
    if preparation is not None:
        initial, prep = circuits._plan(preparation)
        if initial["qubits"] != n:
            raise ValueError("preparation and request must have the same width")

    vec = [0j] * (1 << n)
    vec[0] = 1 + 0j
    for gate, wires in prep:
        _apply_gate(vec, gate, wires)
    reference = _pauli_mean(_evolution_reference(angles) @ vec, word)
    for gate, wires in gates:
        _apply_gate(vec, gate, wires)
    candidate = _pauli_mean(vec, word)
    bias = candidate - reference
    return {"qubits": n, "pauli": word, "preparation_gates": len(prep), "gates": len(gates),
            "time_numerator": time_numerator, "time_denominator": time_denominator,
            "continuous_expectation": reference, "circuit_expectation": candidate,
            "bias": bias, "absolute_bias": abs(bias),
            **_evolution_decision(abs(bias), target_error),
            "note": "Circuit minus continuous mean for this state and Pauli only. "
                    "Ideal numerical result. Shots, seed and readout noise are ignored."}


def _strang_schedule(angles, steps):
    """Yield signed grid angles, joining the two outer halves at each step boundary."""
    half = []
    for i, (word, total) in enumerate(angles[:-1]):
        k = total / (2 * steps)
        if k.denominator != 1:
            raise ValueError(f"terms[{i}] half-step rotation must be a multiple of pi/4")
        if k:
            half.append((word, k.numerator))
    word, total = angles[-1]
    center = total / steps
    if center.denominator != 1:
        raise ValueError(f"terms[{len(angles)-1}] center rotation must be a multiple of pi/4")
    if half:
        outer, angle = half[0]
        yield outer, angle
    for step in range(steps):
        yield from half[1:]
        if center:
            yield word, center.numerator
        yield from reversed(half[1:])
        if half:
            yield outer, angle if step == steps - 1 else 2 * angle


def circuit_strang_synthesis(terms: list[dict[str, Any]], time_numerator: StrictInt,
                             time_denominator: StrictInt, steps: StrictInt,
                             target_error: StrictInt | StrictFloat, shots: StrictInt = 1024,
                             seed: StrictInt = 8142) -> dict[str, Any]:
    """Build and check a second-order symmetric splitting on 1 to 6 qubits.

    Use 1 to 64 Pauli terms and time pi * time_numerator / time_denominator.
    Each of 1 to 128 steps applies half rotations in list order, the last term
    in full, then the half rotations in reverse. All must be on the pi/4 grid.
    At most 128 gates after joining outer halves and sum(abs(time*c)) <= 32*pi.
    Estimate ideal operator error for a target in (0, 2]. No analytical guarantee,
    measurement or hardware. The request is returned even when the target is missed.
    """
    angles = _checked_evolution_angles(terms, time_numerator, time_denominator, steps)
    _evolution_target(target_error)
    circuits._integer(shots, "shots", 1, 4096)
    circuits._integer(seed, "seed", 0, 2**32 - 1)
    built = _strang_product(angles, time_numerator, time_denominator, steps, shots, seed)
    if built is None:
        raise ValueError("symmetric product exceeds 128 gates")
    return {**built, **_evolution_error(angles, built, target_error),
            "note": "Multiply the request unitary by exp(i pi phase_correction_pi_over_8 / 8) "
                    "for the symmetric product. Error is numerical only. Null means within "
                    "1e-9 of the target. No device noise or hardware."}


def _strang_product(angles, time_numerator, time_denominator, steps, shots, seed):
    """Compile in the supplied order. A planner can skip overlong products."""
    width = len(angles[0][0])
    gates, rotations = [], []
    correction = 0
    for word, quarters in _strang_schedule(angles, steps):
        block = circuit_pauli_rotation(word, quarters, 4, shots, seed)
        if len(gates) + block["gate_count"] > 128:
            return None
        gates.extend(block["request"]["gates"])
        correction += block["phase_correction_pi_over_8"]
        rotations.append({"pauli": word, "angle_quarters": quarters,
                          "gate_count": block["gate_count"]})

    request = {"schema_version": 1, "qubits": width, "gates": gates,
               "shots": shots, "seed": seed, "readout_error": 0.0}
    return {"request": request, "qubits": width, "steps": steps, "gate_count": len(gates),
            "time_numerator": time_numerator, "time_denominator": time_denominator,
            "rotations": rotations, "phase_correction_pi_over_8": correction % 16}


def _strang_step_counts(ordered):
    # All half steps must be integral quarters. Only the last term is a full step.
    units = [a / 2 for _, a in ordered[:-1]] + [ordered[-1][1]]
    if any(k.denominator != 1 for k in units):
        return
    common = math.gcd(*(k.numerator for k in units))
    for steps in range(1, 129):
        if common % steps == 0:
            yield steps


def _simplify_strang(built, cache):
    """Remove verified identities, preserving the phase of the ordered product."""
    request = built["request"]
    _, ins = circuits._plan(request)
    reduced = _identity_blocks(request, ins, MAX_IDENTITY_WINDOW, cache)
    original = built["phase_correction_pi_over_8"]
    correction = original
    for block in reduced["blocks"]:
        # circuit_is_identity reports the phase taking the block to I.
        # The shortened circuit already carries this change, so undo it.
        units = block["global_phase_radians"] * 8 / math.pi
        if abs(units - round(units)) > 1e-9:
            raise ValueError("identity phase is outside the pi/8 grid")
        correction -= round(units)
    return {**built, "request": reduced["request"], "gate_count": len(reduced["request"]["gates"]),
            "phase_correction_pi_over_8": correction % 16,
            "simplification": {"original_gate_count": built["gate_count"],
                               "original_phase_correction_pi_over_8": original,
                               "removed_gates": reduced["removable_gates"],
                               "blocks": reduced["blocks"]}}


def circuit_strang_plan(terms: list[dict[str, Any]], time_numerator: StrictInt,
                        time_denominator: StrictInt, target_error: StrictInt | StrictFloat,
                        max_gates: StrictInt = 128, shots: StrictInt = 1024,
                        seed: StrictInt = 8142, simplify: StrictBool = False) -> dict[str, Any]:
    """Choose the cheapest numerically passing symmetric product within a gate budget.

    Supply 1 to 4 terms like {"pauli": "XZ", "coefficient": 1} on 1 to 6 qubits,
    time pi * time_numerator / time_denominator, target in (0, 2] and budget 0 to 128.
    Try all permutations of the original indices and 1 to 128 steps on the pi/4 grid.
    Rank by gate count, steps, then zero-based index order. A result within 1e-9
    of the target is undecided. Only ready includes a request. minimum_match can
    explain how many gates would be needed above budget, up to the 128-gate limit.
    With simplify=true, scan each compiled candidate once for identity blocks of
    up to eight gates. Correct its phase before checking error and budget. The
    128-gate compiler limit still applies before this optional pass.
    Ideal numerical error only. No analytical guarantee, sampling or hardware.
    """
    angles = _bounded_evolution_angles(terms, time_numerator, time_denominator)
    if len(angles) > 4:
        raise ValueError("symmetric search supports at most 4 terms")
    if type(simplify) is not bool:
        raise ValueError("simplify must be a boolean")
    _evolution_target(target_error)
    circuits._integer(max_gates, "max_gates", 0, 128)
    circuits._integer(shots, "shots", 1, 4096)
    circuits._integer(seed, "seed", 0, 2**32 - 1)

    search = {"orders": math.factorial(len(angles)), "step_limit": 128,
              "grid_pairs": 0, "within_gate_limit": 0, "within_budget": 0,
              "uncertain_within_budget": 0}
    continuous = None
    best = match = selected = None
    best_rank = match_rank = None
    window_cache = {}
    for order in itertools.permutations(range(len(angles))):
        ordered = [angles[i] for i in order]
        for steps in _strang_step_counts(ordered):
            search["grid_pairs"] += 1
            built = _strang_product(ordered, time_numerator, time_denominator, steps, shots, seed)
            if built is None:
                continue
            search["within_gate_limit"] += 1
            if simplify:
                built = _simplify_strang(built, window_cache)
            if continuous is None:
                continuous = _evolution_reference(angles)
            check = _evolution_error(angles, built, target_error, continuous=continuous)
            gates = built["gate_count"]
            summary = {"order": list(order), "steps": steps, "gate_count": gates,
                       "operator_error": check["operator_error"]}
            rank = (gates, steps, order)
            if gates <= max_gates:
                search["within_budget"] += 1
                if check["numerical_target_met"] is None:
                    search["uncertain_within_budget"] += 1
                error_rank = (check["operator_error"], rank)
                if best_rank is None or error_rank < best_rank:
                    best_rank, best = error_rank, summary
            if check["numerical_target_met"] and (match_rank is None or rank < match_rank):
                match_rank, match = rank, summary
                if gates <= max_gates:
                    selected = {**built, **check, "order": list(order)}

    info = {"max_gates": max_gates, "target_error": target_error, "search": search,
            "best_in_budget": best, "minimum_match": match,
            "note": "All index permutations and 1..128 steps, pi/4 grid, up to 128 gates. "
                    "Numerical ideal error only, undecided within 1e-9. For a ready request "
                    "multiply its unitary by exp(i pi phase_correction_pi_over_8 / 8)."}
    if simplify:
        info["simplify"] = True
        info["note"] += (" Budget and error follow one identity scan up to eight gates. "
                         "Rotation costs and block positions refer to the direct circuit.")
    if selected is not None:
        return {**info, **selected, "status": "ready"}
    if not search["grid_pairs"]:
        status = "angle_grid"
    elif search["uncertain_within_budget"]:
        status = "inconclusive"
    elif match or not search["within_budget"]:
        status = "gate_limit"
    else:
        status = "target_missed"
    return {**info, "status": status, "request": None}


def circuit_hamiltonian_expectation(request: dict[str, Any],
                                    terms: list[dict[str, Any]]) -> dict[str, Any]:
    """Exact energy <H> of a weighted sum of Pauli strings on the ideal circuit output.

    ``terms`` is a list (1 to 64) of ``{"pauli": "ZZ", "coefficient": -1.5}``; each pauli has one
    character from I, X, Y, Z per qubit with the same convention as circuit_pauli_expectation
    (rightmost character acts on qubit zero). Returns the total ``energy`` and the contribution
    of each term, computed on one state vector. Local exact calculation: readout_error and shots
    are ignored, not a measurement, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    parsed = [(p, float(c)) for p, c in _pauli_terms(terms, n)]
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    contributions = []
    for pauli, coef in parsed:
        rotated = list(vec)
        for position, letter in enumerate(reversed(pauli)):
            if letter != "I":
                _apply_gate(rotated, letter.lower(), [position])
        value = float(sum(a.conjugate() * b for a, b in zip(vec, rotated)).real)
        contributions.append({"pauli": pauli, "coefficient": coef, "expectation": value,
                              "contribution": coef * value})
    return {"qubits": n, "gates": len(ins), "terms": contributions,
            "energy": float(fsum(c["contribution"] for c in contributions)),
            "note": "Ideal state vector, readout_error ignored. Simulation only, no hardware."}


def circuit_state_overlap(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Exact overlap |<a|b>|^2 between the ideal output states of two circuits.

    Both circuits start from all zeros and must have the same number of qubits (1 to 8, like
    any circuit). Shots, seed and readout noise are ignored. Unlike circuit_equivalent, which
    compares whole unitaries, this only compares the two output states, so circuits that differ
    on inputs never reached (for example a gate acting on a qubit still in zero) can still give
    1. Returns ``overlap`` (1 means the same state up to a global phase, 0 orthogonal) and
    ``same_state``. Local exact calculation on state vectors: not a measurement, no hardware."""
    meta_a, ins_a = circuits._plan(first)
    meta_b, ins_b = circuits._plan(second)
    n = meta_a["qubits"]
    if meta_b["qubits"] != n:
        raise ValueError("both circuits must have the same number of qubits")
    vectors = []
    for ins in (ins_a, ins_b):
        vec = [0j] * 2 ** n
        vec[0] = 1 + 0j
        for gate, wires in ins:
            _apply_gate(vec, gate, wires)
        vectors.append(vec)
    amplitude = sum(a.conjugate() * b for a, b in zip(*vectors))
    overlap = min(1.0, float(abs(amplitude) ** 2))
    return {"qubits": n, "gate_counts": {"first": len(ins_a), "second": len(ins_b)},
            "overlap": round(overlap, 12), "same_state": overlap > 1 - 1e-9,
            "note": "Ideal state vectors, readout_error ignored. Simulation only, no hardware."}


def _hermitian_eigenvalues(matrix: list[list[complex]]) -> list[float]:
    """Eigenvalues of a small Hermitian matrix (Jacobi on its real symmetric embedding)."""
    size = len(matrix)
    big = [[0.0] * (2 * size) for _ in range(2 * size)]
    for i in range(size):
        for j in range(size):
            re, im = matrix[i][j].real, matrix[i][j].imag
            big[i][j] = big[i + size][j + size] = re
            big[i][j + size], big[i + size][j] = -im, im
    dim = 2 * size
    for _ in range(100):
        off = sum(big[i][j] ** 2 for i in range(dim) for j in range(dim) if i != j)
        if off < 1e-24:
            break
        for p in range(dim - 1):
            for q in range(p + 1, dim):
                if abs(big[p][q]) < 1e-15:
                    continue
                theta = (big[q][q] - big[p][p]) / (2 * big[p][q])
                t = (1.0 if theta >= 0 else -1.0) / (abs(theta) + sqrt(theta * theta + 1))
                c = 1 / sqrt(t * t + 1)
                s = t * c
                for k in range(dim):
                    kp, kq = big[k][p], big[k][q]
                    big[k][p], big[k][q] = c * kp - s * kq, s * kp + c * kq
                for k in range(dim):
                    pk, qk = big[p][k], big[q][k]
                    big[p][k], big[q][k] = c * pk - s * qk, s * pk + c * qk
    values = sorted(big[i][i] for i in range(dim))
    return values[::2]  # the embedding duplicates every eigenvalue


def circuit_entanglement_entropy(request: dict[str, Any],
                                 qubits: list[StrictInt]) -> dict[str, Any]:
    """Exact entanglement entropy (bits) between a chosen set of qubits and the rest.

    Runs the ideal circuit on a local state vector and returns the von Neumann entropy of the
    reduced state of ``qubits``: 0 for a product (unentangled) split, 1 for a Bell pair, at most
    min(len(qubits), qubits - len(qubits)). The output is a pure state, so both sides give the
    same value. Shots, seed and readout noise are ignored. Not a measurement, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    chosen = list(qubits)
    if (not chosen or len(set(chosen)) != len(chosen)
            or any(isinstance(q, bool) or not isinstance(q, int) or not 0 <= q < n
                   for q in chosen)):
        raise ValueError(f"qubits must be distinct indices in 0..{n - 1}")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    rest = [q for q in range(n) if q not in chosen]
    if len(rest) < len(chosen):  # pure state: either side gives the same entropy
        side, other = rest, chosen
    else:
        side, other = chosen, rest

    def split(index: int, wires: list[int]) -> int:
        return sum(((index >> w) & 1) << pos for pos, w in enumerate(wires))

    dim_a, dim_b = 2 ** len(side), 2 ** len(other)
    psi = [[0j] * dim_b for _ in range(dim_a)]
    for index, amp in enumerate(vec):
        if amp:
            psi[split(index, side)][split(index, other)] = amp
    rho = [[sum(psi[i][k] * psi[j][k].conjugate() for k in range(dim_b))
            for j in range(dim_a)] for i in range(dim_a)]
    eigenvalues = _hermitian_eigenvalues(rho) if dim_a > 1 else [1.0]
    entropy = -sum(v * log2(v) for v in eigenvalues if v > 1e-12)
    return {"qubits": n, "subset": sorted(chosen), "entropy_bits": round(max(entropy, 0.0), 9),
            "entangled": entropy > 1e-9,
            "note": "Ideal pure state, readout_error ignored. Simulation only, no hardware."}


def circuit_bloch_vector(request: dict[str, Any], qubit: StrictInt) -> dict[str, Any]:
    """Exact Bloch vector (x, y, z) of one qubit of the ideal output state.

    Runs the ideal circuit on a local state vector, traces out every other qubit and returns
    the Bloch vector of the reduced state, its length and purity. Length 1 means the qubit is
    in a pure state on its own (product with the rest); length 0 means maximally entangled
    (a Bell-pair half). Qubit 0 is the least significant bit, as in the rest of the tools.
    Shots, seed and readout noise are ignored. Not a measurement, no hardware."""
    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    if isinstance(qubit, bool) or not isinstance(qubit, int) or not 0 <= qubit < n:
        raise ValueError(f"qubit must be an index in 0..{n - 1}")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    r00 = r11 = 0.0
    r01 = 0j
    for index in range(2 ** n):
        if (index >> qubit) & 1:
            continue
        a, b = vec[index], vec[index | (1 << qubit)]
        r00 += abs(a) ** 2
        r11 += abs(b) ** 2
        r01 += a * b.conjugate()
    x, y, z = 2 * r01.real, -2 * r01.imag, r00 - r11
    length = sqrt(x * x + y * y + z * z)
    return {"qubits": n, "qubit": qubit,
            "bloch": {"x": round(x, 9) + 0.0, "y": round(y, 9) + 0.0, "z": round(z, 9) + 0.0},
            "length": round(length, 9), "purity": round((1 + length * length) / 2, 9),
            "pure_on_its_own": length > 1 - 1e-9,
            "note": "Ideal pure state, readout_error ignored. Simulation only, no hardware."}


def circuit_quantum_mutual_information(request: dict[str, Any], qubit_a: StrictInt,
                                       qubit_b: StrictInt) -> dict[str, Any]:
    """Exact quantum mutual information (bits) between two qubits of the ideal output state.

    I(A:B) = S(A) + S(B) - S(AB) from the exact reduced states. It counts every correlation,
    classical and quantum: a Bell pair gives 2, a 3-qubit GHZ pair gives 1 (only classical
    correlation), a product state gives 0. Not the same as ``circuit_mutual_information``,
    which works on measured counts. Shots, seed and readout noise are ignored. No hardware."""
    metadata, _ = circuits._plan(request)
    n = metadata["qubits"]
    for q in (qubit_a, qubit_b):
        if isinstance(q, bool) or not isinstance(q, int) or not 0 <= q < n:
            raise ValueError(f"qubits must be indices in 0..{n - 1}")
    if qubit_a == qubit_b:
        raise ValueError("qubit_a and qubit_b must be different")

    def entropy(subset: list[int]) -> float:
        return circuit_entanglement_entropy(request, subset)["entropy_bits"]

    s_a, s_b, s_ab = entropy([qubit_a]), entropy([qubit_b]), entropy([qubit_a, qubit_b])
    mutual = max(s_a + s_b - s_ab, 0.0)
    return {"qubits": n, "qubit_a": qubit_a, "qubit_b": qubit_b,
            "entropy_a_bits": s_a, "entropy_b_bits": s_b, "entropy_ab_bits": s_ab,
            "mutual_information_bits": round(mutual, 9),
            "correlated": mutual > 1e-9,
            "note": "Ideal pure state, readout_error ignored. Simulation only, no hardware."}


def circuit_concurrence(request: dict[str, Any], qubit_a: StrictInt,
                        qubit_b: StrictInt) -> dict[str, Any]:
    """Exact Wootters concurrence (0..1) of two qubits of the ideal output state.

    Traces out every other qubit and returns the concurrence of the two-qubit reduced state:
    0 means the pair is separable (no quantum entanglement, even if classically correlated, e.g.
    two qubits of a GHZ state), 1 means a maximally entangled pair (Bell). Also gives the
    entanglement of formation in bits. Unlike ``circuit_quantum_mutual_information`` it ignores
    classical correlation. Shots, seed and readout noise are ignored. Not a measurement, no
    hardware."""
    import numpy as np

    metadata, ins = circuits._plan(request)
    n = metadata["qubits"]
    for q in (qubit_a, qubit_b):
        if isinstance(q, bool) or not isinstance(q, int) or not 0 <= q < n:
            raise ValueError(f"qubits must be indices in 0..{n - 1}")
    if qubit_a == qubit_b:
        raise ValueError("qubit_a and qubit_b must be different")
    vec = [0j] * 2 ** n
    vec[0] = 1 + 0j
    for gate, wires in ins:
        _apply_gate(vec, gate, wires)
    rest = [q for q in range(n) if q not in (qubit_a, qubit_b)]
    psi = np.zeros((4, 2 ** len(rest)), dtype=complex)
    for index, amp in enumerate(vec):
        if amp:
            row = ((index >> qubit_a) & 1) + 2 * ((index >> qubit_b) & 1)
            col = sum(((index >> w) & 1) << pos for pos, w in enumerate(rest))
            psi[row, col] = amp
    rho = psi @ psi.conj().T
    yy = np.array([[0, 0, 0, -1], [0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0]], dtype=complex)
    tilde = yy @ rho.conj() @ yy
    roots = np.sqrt(np.clip(np.sort(np.linalg.eigvals(rho @ tilde).real)[::-1], 0.0, None))
    value = float(max(0.0, roots[0] - roots[1] - roots[2] - roots[3]))
    value = min(value, 1.0)
    x = (1 + sqrt(max(1 - value * value, 0.0))) / 2
    eof = 0.0 if value < 1e-9 else -(x * log2(x) + (1 - x) * log2(1 - x) if x < 1 else 0.0)
    return {"qubits": n, "qubit_a": qubit_a, "qubit_b": qubit_b,
            "concurrence": round(value, 9), "entanglement_of_formation_bits": round(eof, 9),
            "entangled": value > 1e-9,
            "note": "Ideal pure state, readout_error ignored. Simulation only, no hardware."}


def circuit_correlation_groups(request: dict[str, Any]) -> dict[str, Any]:
    """Split the qubits into groups that are exactly uncorrelated with each other.

    Computes the exact quantum mutual information of every qubit pair of the ideal output
    state and joins qubits whose pair value is above 1e-9 bits into connected groups. Qubits in
    different groups share no pairwise correlation; a group of one is a qubit with no partner.
    Pairwise only: a correlation that appears only among three or more qubits at once and not in
    any pair is not detected. Shots, seed and readout noise are ignored. No hardware."""
    metadata, _ = circuits._plan(request)
    n = metadata["qubits"]
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    pairs = []
    for a in range(n):
        for b in range(a + 1, n):
            value = circuit_quantum_mutual_information(request, a, b)["mutual_information_bits"]
            if value > 1e-9:
                pairs.append({"qubits": [a, b], "mutual_information_bits": value})
                parent[find(a)] = find(b)
    groups: dict[int, list[int]] = {}
    for q in range(n):
        groups.setdefault(find(q), []).append(q)
    ordered = sorted(groups.values())
    return {"qubits": n, "groups": ordered, "isolated": [g[0] for g in ordered if len(g) == 1],
            "correlated_pairs": pairs,
            "note": "Ideal pure state, pairwise correlation only, readout_error ignored. "
                    "Simulation only, no hardware."}


def circuit_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Measure the circuit on a local CPU with the requested seed and readout noise."""
    return runtime.execute_sync("circuit_simulate", request)


MAX_TOTAL = 2**31 - 1


def _histogram(name, counts):
    """Validate one measured histogram and return (width, counts, total)."""
    if not isinstance(counts, dict) or not counts:
        raise ValueError(f"{name} must be a non-empty object of bitstring counts")
    widths = {len(k) if isinstance(k, str) else -1 for k in counts}
    width = widths.pop()
    if widths or not 1 <= width <= 8:
        raise ValueError(f"{name} states must be bitstrings of one width from 1 to 8")
    for state, value in counts.items():
        if set(state) - {"0", "1"}:
            raise ValueError(f"{name} states must contain only 0 and 1")
        if type(value) is not int or value < 0:
            raise ValueError(f"{name} counts must be non-negative integers")
    total = sum(counts.values())
    if not 1 <= total <= MAX_TOTAL:
        raise ValueError(f"{name} total must be from 1 to {MAX_TOTAL}")
    return width, counts, total


def circuit_compare_histograms(first: dict[str, StrictInt], second: dict[str, StrictInt],
                               top: StrictInt = 5) -> dict[str, Any]:
    """Compare two measured histograms without running any circuit.

    Each histogram is normalised by its own total. Deltas are second minus first, in the
    circuit server's bit order (qubit zero on the right). The result is descriptive only.
    """
    if type(top) is not int or not 1 <= top <= 256:
        raise ValueError("top must be an integer from 1 to 256")
    n1, a, total_a = _histogram("first", first)
    n2, b, total_b = _histogram("second", second)
    if n1 != n2:
        raise ValueError("Both histograms must have the same bitstring width")
    rows = []
    for state in sorted(a.keys() | b.keys()):
        p, q = Fraction(a.get(state, 0), total_a), Fraction(b.get(state, 0), total_b)
        rows.append((state, p, q, q - p))
    distance = sum(abs(r[3]) for r in rows) / 2
    rows.sort(key=lambda r: (-abs(r[3]), r[0]))
    return {"schema_version": 1, "qubits": n1, "totals": {"first": total_a, "second": total_b},
            "total_variation_distance": float(distance),
            "largest_changes": [{"state": s, "first": float(p), "second": float(q),
                                 "delta": float(d)} for s, p, q, d in rows[:top] if d != 0],
            "bit_order": "Qubit zero on the right",
            "note": "Descriptive comparison of two samples; it does not show physical "
                    "equivalence or hardware improvement."}


def circuit_fidelity(first: dict[str, StrictInt], second: dict[str, StrictInt]) -> dict[str, Any]:
    """Classical (Bhattacharyya) fidelity between two measured histograms, no circuit run.

    Each histogram is normalised by its own total. ``fidelity`` is (sum sqrt(p q))^2, 1 for
    equal distributions and 0 for disjoint ones; ``hellinger_distance`` is sqrt(1 - sum sqrt(p q)).
    It compares measurement outcomes only: it is not quantum state fidelity.
    """
    n1, a, total_a = _histogram("first", first)
    n2, b, total_b = _histogram("second", second)
    if n1 != n2:
        raise ValueError("Both histograms must have the same bitstring width")
    overlap = fsum(sqrt(Fraction(a[s], total_a) * Fraction(b[s], total_b))
                   for s in a.keys() & b.keys())
    overlap = min(1.0, max(0.0, overlap))
    return {"schema_version": 1, "qubits": n1, "totals": {"first": total_a, "second": total_b},
            "bhattacharyya_coefficient": overlap, "fidelity": overlap * overlap,
            "hellinger_distance": sqrt(1.0 - overlap),
            "shared_states": len(a.keys() & b.keys()),
            "note": "Classical overlap of two samples' outcome distributions; not quantum "
                    "state fidelity and no proof of physical equivalence."}


def circuit_divergence(first: dict[str, StrictInt], second: dict[str, StrictInt]) -> dict[str, Any]:
    """Jensen-Shannon divergence (bits) between two measured histograms, no circuit run.

    Each histogram is normalised by its own total. The divergence is 0 for equal
    distributions and 1 bit for disjoint ones; ``js_distance`` is its square root (a metric).
    It compares measurement outcomes only: it is not a quantum state distance.
    """
    n1, a, total_a = _histogram("first", first)
    n2, b, total_b = _histogram("second", second)
    if n1 != n2:
        raise ValueError("Both histograms must have the same bitstring width")
    terms = []
    for state in a.keys() | b.keys():
        p = Fraction(a.get(state, 0), total_a)
        q = Fraction(b.get(state, 0), total_b)
        m = (p + q) / 2
        for x in (p, q):
            if x:
                terms.append(float(x / 2) * log2(float(x / m)))
    divergence = min(1.0, max(0.0, fsum(terms)))
    return {"schema_version": 1, "qubits": n1, "totals": {"first": total_a, "second": total_b},
            "js_divergence_bits": divergence, "js_distance": sqrt(divergence),
            "shared_states": len(a.keys() & b.keys()),
            "note": "Descriptive Jensen-Shannon divergence of two samples' outcome "
                    "distributions; not a quantum state distance and no proof of physical "
                    "equivalence."}


def circuit_heavy_output(ideal: dict[str, StrictInt], measured: dict[str, StrictInt],
                         level: str | None = None) -> dict[str, Any]:
    """Heavy-output fraction of a measured histogram against an ideal one, no circuit run.

    Optional ``level`` ("0.90", "0.95" or "0.99") adds ``measured_heavy_interval`` (Wilson score
    interval of the measured heavy share) and ``two_thirds_check``: "above" if the whole interval
    lies over 2/3, "below" if under it, else "inconclusive" (with ``shots_to_decide``). Without
    ``level`` the output is unchanged; ``above_two_thirds`` stays a point comparison.

    The heavy set is every bitstring of the width (absent ones count as probability 0) whose
    ``ideal`` probability is strictly above the median of all 2**width ideal probabilities.
    Returns ``heavy_states``, ``ideal_heavy_probability``, the share of ``measured`` shots on
    the heavy set (``measured_heavy_probability``) and ``above_two_thirds`` (exact comparison
    with the 2/3 mark of heavy-output tests). A uniform ideal has no heavy state. Descriptive of
    two samples; it does not certify any quantum volume or hardware."""
    if level is not None and (not isinstance(level, str) or level not in _WILSON_Z):
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    n1, a, total_a = _histogram("ideal", ideal)
    n2, b, total_b = _histogram("measured", measured)
    if n1 != n2:
        raise ValueError("Both histograms must have the same bitstring width")
    probs = sorted(Fraction(a.get(format(i, f"0{n1}b"), 0), total_a) for i in range(2 ** n1))
    mid = len(probs) // 2
    median = probs[mid] if len(probs) % 2 else (probs[mid - 1] + probs[mid]) / 2
    heavy = sorted(s for s in a if Fraction(a[s], total_a) > median)
    ideal_p = sum((Fraction(a[s], total_a) for s in heavy), Fraction(0))
    hits = sum(b.get(s, 0) for s in heavy)
    measured_p = Fraction(hits, total_b)
    result = {"schema_version": 1, "qubits": n1, "totals": {"ideal": total_a, "measured": total_b},
              "median_probability": float(median), "heavy_states": heavy,
              "ideal_heavy_probability": float(ideal_p), "heavy_shots": hits,
              "measured_heavy_probability": float(measured_p),
              "above_two_thirds": measured_p > Fraction(2, 3),
              "bit_order": "Qubit zero on the right",
              "note": "Descriptive heavy-output share of one sample against an ideal histogram; "
                      "it is not a quantum volume certificate or a hardware claim."}
    if level is not None:
        low, high = _wilson_bounds(hits, total_b, _WILSON_Z[level])
        result["measured_heavy_interval"] = {"level": level, "method": "Wilson score interval",
                                             "low": low, "high": high}
        two_thirds = 2 / 3
        verdict = "above" if low > two_thirds else "below" if high < two_thirds else "inconclusive"
        result["two_thirds_check"] = {"verdict": verdict, "level": level}
        if verdict == "inconclusive":
            result["two_thirds_check"]["shots_to_decide"] = _shots_to_decide(
                hits / total_b, two_thirds, _WILSON_Z[level], total_b)
    return result


def circuit_linear_xeb(ideal: dict[str, StrictInt], measured: dict[str, StrictInt],
                       level: str | None = None) -> dict[str, Any]:
    """Linear cross-entropy benchmark of a measured histogram against an ideal one, no circuit run.

    Optional ``level`` ("0.90", "0.95" or "0.99") adds ``linear_xeb_interval`` (normal interval
    from the sample standard error of the per-shot score 2**width * p_ideal(x) - 1, needs at
    least 2 measured shots) and ``zero_check``: "above" if the whole interval is over 0
    (the uniform reference), "below" if under it, else "inconclusive". Without ``level`` the
    output is unchanged.

    ``linear_xeb`` = 2**width * sum_x p_measured(x) * p_ideal(x) - 1, computed exactly with
    fractions. It is 0 for a uniform measured sample and equals 2**width * sum p_ideal**2 - 1
    when ``measured`` has the same distribution as ``ideal``. Descriptive only; not a quantum
    advantage or hardware claim."""
    if level is not None and (not isinstance(level, str) or level not in _WILSON_Z):
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    n1, a, total_a = _histogram("ideal", ideal)
    n2, b, total_b = _histogram("measured", measured)
    if n1 != n2:
        raise ValueError("Both histograms must have the same bitstring width")
    overlap = sum((Fraction(a[s], total_a) * Fraction(b[s], total_b)
                   for s in a.keys() & b.keys()), Fraction(0))
    xeb = overlap * 2 ** n1 - 1
    result = {"schema_version": 1, "qubits": n1,
              "totals": {"ideal": total_a, "measured": total_b},
              "linear_xeb": float(xeb), "mean_ideal_probability_of_measured": float(overlap),
              "uniform_reference": 1 / 2 ** n1, "bit_order": "Qubit zero on the right",
              "note": "Descriptive linear cross-entropy of one sample against an ideal histogram; "
                      "it is not a fidelity estimate for hardware or a quantum advantage claim."}
    if level is not None:
        if total_b < 2:
            raise ValueError("level needs at least 2 measured shots")
        # per-shot score s(x) = 2**n * p_ideal(x) - 1; its mean over shots is linear_xeb
        second = sum((Fraction(b[s], total_b) * (Fraction(a.get(s, 0), total_a) * 2 ** n1 - 1) ** 2
                      for s in b), Fraction(0))
        variance = (second - xeb * xeb) * total_b / (total_b - 1)
        error = sqrt(max(float(variance), 0.0) / total_b)
        half = _WILSON_Z[level] * error
        low, high = float(xeb) - half, float(xeb) + half
        result["linear_xeb_interval"] = {"level": level, "method": "Normal interval, sample "
                                         "standard error", "low": low, "high": high}
        result["zero_check"] = {"verdict": "above" if low > 0 else "below" if high < 0
                                else "inconclusive", "level": level}
        if result["zero_check"]["verdict"] == "inconclusive":
            # planning estimate: the standard error shrinks as 1/sqrt(shots) while the score
            # variance and the XEB are assumed to hold; None if the XEB is exactly 0
            needed = None
            if xeb != 0 and variance > 0:
                needed = max(int(_WILSON_Z[level] ** 2 * float(variance) / float(xeb) ** 2) + 1,
                             total_b + 1)
            result["zero_check"]["shots_to_decide"] = needed
    return result


MAX_MERGE = 16


def circuit_success_rate(counts: dict[str, StrictInt], expected: list[str],
                         level: str | None = None,
                         threshold: StrictFloat | StrictInt | None = None) -> dict[str, Any]:
    """Share of a measured histogram that falls on the states the caller expects, no circuit run.

    Optional ``threshold`` (0 to 1) adds ``threshold_check``: "above" if the whole interval lies
    over it, "below" if under it, else "inconclusive" (level defaults to "0.95" then).

    ``expected`` lists 1 to 256 distinct bitstrings of the histogram width (qubit zero on the
    right), e.g. the ideal outcomes of an algorithm. Returns the exact shots and probability
    inside the set, those outside, each expected state's count and the most frequent
    unexpected state (ties: smallest bitstring). Descriptive only: not a hardware claim.
    Optional ``level`` ("0.90", "0.95" or "0.99") adds a Wilson score interval of the success
    probability (``success_interval``), so the sampling noise of the rate is visible.
    """
    if threshold is not None:
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) \
                or not 0 <= threshold <= 1:
            raise ValueError("threshold must be a number between 0 and 1")
        if level is None:
            level = "0.95"
    if level is not None and level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    width, hist, total = _histogram("counts", counts)
    if not isinstance(expected, list) or not 1 <= len(expected) <= 256:
        raise ValueError("expected must be a list of 1 to 256 bitstrings")
    for state in expected:
        if not isinstance(state, str) or len(state) != width or set(state) - {"0", "1"}:
            raise ValueError(f"expected states must be bitstrings of width {width}")
    if len(set(expected)) != len(expected):
        raise ValueError("expected states must be distinct")
    inside = sum(hist.get(s, 0) for s in expected)
    outside = {s: v for s, v in hist.items() if s not in set(expected) and v > 0}
    worst = min(outside.items(), key=lambda kv: (-kv[1], kv[0])) if outside else None
    result = {"schema_version": 1, "qubits": width, "total": total,
              "expected_shots": inside, "unexpected_shots": total - inside,
              "success_probability": float(Fraction(inside, total)),
              "unexpected_probability": float(Fraction(total - inside, total)),
              "per_expected": {s: hist.get(s, 0) for s in sorted(expected)},
              "top_unexpected": None if worst is None else {"state": worst[0], "count": worst[1]},
              "bit_order": "Qubit zero on the right",
              "note": "Share of measured shots on the expected set; descriptive of this sample "
                      "only, no hardware-quality claim. No circuit was run."}
    if level is not None:
        low, high = _wilson_bounds(inside, total, _WILSON_Z[level])
        result["success_interval"] = {"level": level, "method": "Wilson score interval",
                                      "low": low, "high": high}
        if threshold is not None:
            verdict = "above" if low > threshold else "below" if high < threshold \
                else "inconclusive"
            result["threshold_check"] = {"threshold": float(threshold), "verdict": verdict,
                                         "level": level}
            if verdict == "inconclusive":
                result["threshold_check"]["shots_to_decide"] = _shots_to_decide(
                    inside / total, float(threshold), _WILSON_Z[level], total)
    return result


def circuit_compare_success_rate(first: dict[str, StrictInt], second: dict[str, StrictInt],
                                 expected: list[str],
                                 level: str | None = None) -> dict[str, Any]:
    """Change in the share of shots on the expected states between two measured histograms.

    Reuses ``circuit_success_rate`` on each sample (each normalised by its own total) and
    returns both success probabilities and the signed delta ``second - first``. Optional
    ``level`` ("0.90", "0.95" or "0.99") adds both Wilson intervals and ``verdict``:
    "second_higher" or "first_higher" if the intervals are disjoint, else "inconclusive".
    Widths must match. Descriptive of the samples only; no circuit was run, and it does not
    infer physical equivalence or hardware improvement.
    """
    a = circuit_success_rate(first, expected, level)
    b = circuit_success_rate(second, expected, level)
    result = {"schema_version": 1, "qubits": a["qubits"],
              "first_total": a["total"], "second_total": b["total"],
              "first_success_probability": a["success_probability"],
              "second_success_probability": b["success_probability"],
              "delta_success_probability": b["success_probability"] - a["success_probability"],
              "bit_order": a["bit_order"],
              "note": "Descriptive comparison of two samples; no circuit was run."}
    if a["qubits"] != b["qubits"]:
        raise ValueError("first and second must have the same bit width")
    if level is not None:
        fi, si = a["success_interval"], b["success_interval"]
        result["first_interval"], result["second_interval"] = fi, si
        result["verdict"] = ("second_higher" if si["low"] > fi["high"]
                             else "first_higher" if fi["low"] > si["high"] else "inconclusive")
    return result


def _shots_to_decide(p, threshold, z, total, cap=1 << 24):
    """Smallest total shot count (> ``total``) at which a Wilson interval centred on the same
    observed rate ``p`` stops straddling ``threshold``; None if p equals it or beyond ``cap``.
    A planning estimate that assumes the rate holds; not a guarantee."""
    if p == threshold:
        return None

    def decides(n):
        z2 = z * z
        denominator = 1 + z2 / n
        center = (p + z2 / (2 * n)) / denominator
        half = z * (p * (1 - p) / n + z2 / (4 * n * n)) ** 0.5 / denominator
        return center - half > threshold or center + half < threshold

    low, high = total, total * 2
    while not decides(high):
        low, high = high, high * 2
        if high > cap:
            return None
    while high - low > 1:
        mid = (low + high) // 2
        low, high = (low, mid) if decides(mid) else (mid, high)
    return high


def circuit_rank_histograms(reference: dict[str, StrictInt],
                            candidates: list[dict[str, StrictInt]]) -> dict[str, Any]:
    """Rank 1 to 16 measured histograms by closeness to a reference, no circuit run.

    Each histogram is normalised by its own total. Closeness is the total variation distance
    to the reference (smaller is closer); ties keep the lowest candidate index. The ranking
    is descriptive only: it does not show physical equivalence or hardware quality.
    """
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= MAX_MERGE:
        raise ValueError(f"candidates must be a list of 1 to {MAX_MERGE} count objects")
    width, ref, ref_total = _histogram("reference", reference)
    rows = []
    for index, cand in enumerate(candidates):
        n, counts, total = _histogram(f"candidates[{index}]", cand)
        if n != width:
            raise ValueError("All histograms must have the same bitstring width")
        distance = sum(abs(Fraction(ref.get(s, 0), ref_total) - Fraction(counts.get(s, 0), total))
                       for s in ref.keys() | counts.keys()) / 2
        rows.append((distance, index, total))
    rows.sort(key=lambda r: (r[0], r[1]))
    return {"schema_version": 1, "qubits": width, "reference_total": ref_total,
            "ranking": [{"rank": rank, "index": i, "total": t,
                         "total_variation_distance": float(d)}
                        for rank, (d, i, t) in enumerate(rows, 1)],
            "closest_index": rows[0][1],
            "bit_order": "Qubit zero on the right",
            "note": "Descriptive ordering of samples by distance to the reference; it does "
                    "not show physical equivalence or hardware quality. No circuit was run."}


def circuit_merge_counts(histograms: list[dict[str, StrictInt]]) -> dict[str, Any]:
    """Pool 2 to 16 measured histograms of one circuit width into one, no circuit run.

    Counts are added state by state. The pooled ``counts`` can be passed to the other
    histogram tools. Pooling is only meaningful when the runs measured the same circuit
    under the same conditions; that is the caller's responsibility and is not checked.
    """
    if not isinstance(histograms, list) or not 2 <= len(histograms) <= MAX_MERGE:
        raise ValueError(f"histograms must be a list of 2 to {MAX_MERGE} count objects")
    pooled: dict[str, int] = {}
    totals = []
    width = None
    for index, hist in enumerate(histograms):
        n, counts, total = _histogram(f"histograms[{index}]", hist)
        if width is not None and n != width:
            raise ValueError("All histograms must have the same bitstring width")
        width = n
        totals.append(total)
        for state, value in counts.items():
            pooled[state] = pooled.get(state, 0) + value
    grand = sum(totals)
    if grand > MAX_TOTAL:
        raise ValueError(f"pooled total must not exceed {MAX_TOTAL}")
    return {"schema_version": 1, "qubits": width, "inputs": len(totals), "totals": totals,
            "total": grand, "counts": dict(sorted(pooled.items())),
            "bit_order": "Qubit zero on the right",
            "note": "Counts added state by state; the caller must ensure the runs measured "
                    "the same circuit under the same conditions. No circuit was run."}


def circuit_top_states(counts: dict[str, StrictInt], top: StrictInt = 5) -> dict[str, Any]:
    """Most frequent outcomes of a measured histogram, no circuit run.

    States are ranked by count (ties by state text, ascending) and limited to ``top`` (1 to
    16). ``other_probability`` is the mass outside the listed states and ``margin`` the
    probability gap between the first and second state (the first alone when only one state
    was observed). Descriptive of one sample; qubit zero is the rightmost bit.
    """
    width, hist, total = _histogram("counts", counts)
    if type(top) is not int or not 1 <= top <= 16:
        raise ValueError("top must be an integer from 1 to 16")
    ranked = sorted(((s, v) for s, v in hist.items() if v > 0), key=lambda item: (-item[1], item[0]))
    listed = ranked[:top]
    rest = total - sum(v for _, v in listed)
    gap = ranked[0][1] - (ranked[1][1] if len(ranked) > 1 else 0)
    return {"schema_version": 1, "qubits": width, "total": total,
            "observed_states": len(ranked),
            "states": [{"state": s, "count": v, "probability": float(Fraction(v, total))}
                       for s, v in listed],
            "other_probability": float(Fraction(rest, total)),
            "margin": float(Fraction(gap, total)),
            "bit_order": "Qubit zero on the right",
            "note": "Descriptive ranking of one sample; no circuit was run."}


def circuit_compare_top_states(first: dict[str, StrictInt], second: dict[str, StrictInt],
                               top: StrictInt = 5) -> dict[str, Any]:
    """Change in the leading outcomes between two measured histograms, no circuit run.

    Takes the ``top`` most frequent states (1 to 16, ties by state text) of each sample and
    lists their union with each state's probability in both samples (each normalised by its
    own total, including states outside the other top list), the 1-based rank in each sample
    (null when outside its top list) and the signed delta ``second - first``. ``leader_changed``
    tells whether the most frequent state differs. Widths must match. Descriptive of the
    samples only; it does not infer physical equivalence or hardware improvement.
    """
    width_a, hist_a, total_a = _histogram("first", first)
    width_b, hist_b, total_b = _histogram("second", second)
    if width_a != width_b:
        raise ValueError("first and second must have the same bit width")
    if type(top) is not int or not 1 <= top <= 16:
        raise ValueError("top must be an integer from 1 to 16")

    def ranking(hist):
        ranked = sorted(((s, v) for s, v in hist.items() if v > 0),
                        key=lambda item: (-item[1], item[0]))
        return [s for s, _ in ranked[:top]]

    rank_a, rank_b = ranking(hist_a), ranking(hist_b)
    rows = []
    for state in sorted(set(rank_a) | set(rank_b)):
        p_a = Fraction(hist_a.get(state, 0), total_a)
        p_b = Fraction(hist_b.get(state, 0), total_b)
        rows.append((state, p_a, p_b,
                     rank_a.index(state) + 1 if state in rank_a else None,
                     rank_b.index(state) + 1 if state in rank_b else None))
    rows.sort(key=lambda r: (-max(r[1], r[2]), r[0]))
    return {"schema_version": 1, "qubits": width_a,
            "first_total": total_a, "second_total": total_b,
            "states": [{"state": s, "first_probability": float(p_a),
                        "second_probability": float(p_b), "delta": float(p_b - p_a),
                        "first_rank": r_a, "second_rank": r_b}
                       for s, p_a, p_b, r_a, r_b in rows],
            "leader_first": rank_a[0], "leader_second": rank_b[0],
            "leader_changed": rank_a[0] != rank_b[0],
            "bit_order": "Qubit zero on the right",
            "note": "Descriptive comparison of two samples; no circuit was run."}


def circuit_marginal(counts: dict[str, StrictInt], qubits: list[StrictInt]) -> dict[str, Any]:
    """Marginal distribution and Z-parity expectation of a measured histogram, no circuit run.

    ``qubits`` are distinct indices (qubit zero is the rightmost bit). Marginal states are
    written over the selected qubits in descending index order. ``parity_expectation`` is the
    sample mean of the product of Z over those qubits (+1 for even ones, -1 for odd).
    Descriptive of the sample only.
    """
    width, hist, total = _histogram("counts", counts)
    if (not isinstance(qubits, list) or not 1 <= len(qubits) <= width
            or any(type(q) is not int or not 0 <= q < width for q in qubits)
            or len(set(qubits)) != len(qubits)):
        raise ValueError(f"qubits must be distinct integers from 0 to {width - 1}")
    chosen = sorted(qubits, reverse=True)
    merged: dict[str, int] = {}
    for state, value in hist.items():
        key = "".join(state[width - 1 - q] for q in chosen)
        merged[key] = merged.get(key, 0) + value
    signed = sum(v if key.count("1") % 2 == 0 else -v for key, v in merged.items())
    return {"schema_version": 1, "qubits": chosen, "total": total,
            "marginal": {k: float(Fraction(merged[k], total)) for k in sorted(merged)},
            "parity_expectation": float(Fraction(signed, total)),
            "bit_order": "Selected qubits in descending index order, qubit zero on the right",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_compare_marginal(first: dict[str, StrictInt], second: dict[str, StrictInt],
                             qubits: list[StrictInt],
                             level: str | None = None) -> dict[str, Any]:
    """Change in the marginal distribution of chosen qubits between two measured histograms.

    Reuses ``circuit_marginal`` on each sample (each normalised by its own total). Returns the
    signed deltas ``second - first`` per marginal state in sorted order and the total variation
    distance of the marginals. Widths must match. Descriptive of the samples only; no circuit
    was run, and it does not infer physical equivalence or hardware improvement.

    With ``level`` ("0.90", "0.95" or "0.99") each state also gets ``delta_interval`` (Newcombe
    hybrid score interval of the difference of two proportions) and ``verdict``: "differs" when
    it excludes 0, otherwise "inconclusive". Never "equal"; no correction for multiple states.
    """
    if level is not None and (not isinstance(level, str) or level not in _WILSON_Z):
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    a = circuit_marginal(first, qubits)
    b = circuit_marginal(second, qubits)
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    states = sorted(a["marginal"].keys() | b["marginal"].keys())
    rows = [{"state": s, "first": a["marginal"].get(s, 0.0), "second": b["marginal"].get(s, 0.0),
             "delta": b["marginal"].get(s, 0.0) - a["marginal"].get(s, 0.0)} for s in states]
    if level is not None:
        z = _WILSON_Z[level]
        n1, n2 = a["total"], b["total"]
        for row in rows:
            k1, k2 = round(row["first"] * n1), round(row["second"] * n2)
            l1, u1 = _wilson_bounds(k1, n1, z)
            l2, u2 = _wilson_bounds(k2, n2, z)
            p1, p2 = k1 / n1, k2 / n2
            low = (p2 - p1) - sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2)
            high = (p2 - p1) + sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2)
            row["delta_interval"] = {"level": level, "low": low, "high": high,
                                     "method": "Newcombe hybrid score interval"}
            row["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    distance = sum(abs(r["delta"]) for r in rows) / 2
    return {"schema_version": 1, "qubits": a["qubits"],
            "first_total": a["total"], "second_total": b["total"],
            "total_variation_distance": distance, "changes": rows,
            "bit_order": a["bit_order"],
            "note": "Descriptive comparison of two samples; no circuit was run."}


def circuit_conditional(counts: dict[str, StrictInt], given_qubit: StrictInt,
                        given_value: StrictInt, qubits: list[StrictInt]) -> dict[str, Any]:
    """Distribution of ``qubits`` among the shots where ``given_qubit`` read ``given_value``.

    Works on a histogram already measured (no circuit run). Qubit zero is the rightmost bit;
    conditional states are written over ``qubits`` in descending index order. ``remaining`` is
    the number of shots that satisfy the condition; an empty event is rejected. Descriptive of
    the sample only: it does not prove causality or physical correlation.
    """
    width, hist, total = _histogram("counts", counts)
    if type(given_qubit) is not int or not 0 <= given_qubit < width:
        raise ValueError(f"given_qubit must be an integer from 0 to {width - 1}")
    if type(given_value) is not int or given_value not in (0, 1):
        raise ValueError("given_value must be the integer 0 or 1")
    if (not isinstance(qubits, list) or not 1 <= len(qubits) <= width - 1
            or any(type(q) is not int or not 0 <= q < width or q == given_qubit for q in qubits)
            or len(set(qubits)) != len(qubits)):
        raise ValueError("qubits must be distinct integers in range and different from given_qubit")
    chosen = sorted(qubits, reverse=True)
    merged: dict[str, int] = {}
    for state, value in hist.items():
        if state[width - 1 - given_qubit] == str(given_value):
            key = "".join(state[width - 1 - q] for q in chosen)
            merged[key] = merged.get(key, 0) + value
    remaining = sum(merged.values())
    if remaining == 0:
        raise ValueError("No shots satisfy the condition; the conditional distribution is undefined")
    return {"schema_version": 1, "given": {"qubit": given_qubit, "value": given_value},
            "qubits": chosen, "total": total, "remaining": remaining,
            "conditional": {k: float(Fraction(merged[k], remaining)) for k in sorted(merged)},
            "bit_order": "Selected qubits in descending index order, qubit zero on the right",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_compare_conditional(first: dict[str, StrictInt], second: dict[str, StrictInt],
                                given_qubit: StrictInt, given_value: StrictInt,
                                qubits: list[StrictInt],
                                level: str | None = None) -> dict[str, Any]:
    """Change in a conditional distribution between two measured histograms.

    Reuses ``circuit_conditional`` on each sample (same condition on both). Returns both
    ``remaining`` sizes, signed deltas ``second - first`` per conditional state in sorted order
    and the total variation distance. If either sample has no shot satisfying the condition the
    call is rejected. Widths must match. Descriptive of the samples only; no circuit was run.

    With ``level`` ("0.90", "0.95" or "0.99") each state also gets ``delta_interval`` (Newcombe
    hybrid score interval; each sample sized by its own ``remaining``) and ``verdict``:
    "differs" when it excludes 0, otherwise "inconclusive". Never "equal"; no correction for
    multiple states.
    """
    if level is not None and (not isinstance(level, str) or level not in _WILSON_Z):
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    a = circuit_conditional(first, given_qubit, given_value, qubits)
    b = circuit_conditional(second, given_qubit, given_value, qubits)
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    states = sorted(a["conditional"].keys() | b["conditional"].keys())
    rows = [{"state": s, "first": a["conditional"].get(s, 0.0),
             "second": b["conditional"].get(s, 0.0),
             "delta": b["conditional"].get(s, 0.0) - a["conditional"].get(s, 0.0)}
            for s in states]
    if level is not None:
        z = _WILSON_Z[level]
        n1, n2 = a["remaining"], b["remaining"]
        for row in rows:
            k1, k2 = round(row["first"] * n1), round(row["second"] * n2)
            l1, u1 = _wilson_bounds(k1, n1, z)
            l2, u2 = _wilson_bounds(k2, n2, z)
            p1, p2 = k1 / n1, k2 / n2
            low = (p2 - p1) - sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2)
            high = (p2 - p1) + sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2)
            row["delta_interval"] = {"level": level, "low": low, "high": high,
                                     "method": "Newcombe hybrid score interval"}
            row["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    return {"schema_version": 1, "given": a["given"], "qubits": a["qubits"],
            "first_remaining": a["remaining"], "second_remaining": b["remaining"],
            "total_variation_distance": sum(abs(r["delta"]) for r in rows) / 2,
            "changes": rows, "bit_order": a["bit_order"],
            "note": "Descriptive comparison of two samples; no circuit was run."}


def circuit_qubit_summary(counts: dict[str, StrictInt]) -> dict[str, Any]:
    """Per-qubit view of a histogram already measured: P(1), <Z> and a Wilson 95% interval.

    One call replaces one ``circuit_marginal`` call per qubit. Qubit zero is the rightmost
    bit and is listed first. ``p_one`` is the share of shots that read 1; ``expectation_z``
    is P(0) - P(1). Descriptive of the sample only; no circuit was run.
    """
    width, hist, total = _histogram("counts", counts)
    z = _WILSON_Z["0.95"]
    rows = []
    for qubit in range(width):
        ones = sum(v for s, v in hist.items() if s[width - 1 - qubit] == "1")
        p = Fraction(ones, total)
        pf = float(p)
        centre = (pf + z * z / (2 * total)) / (1 + z * z / total)
        half = z * sqrt(pf * (1 - pf) / total + z * z / (4 * total * total)) / (
            1 + z * z / total)
        rows.append({"qubit": qubit, "ones": ones, "zeros": total - ones,
                     "p_one": pf, "expectation_z": float(1 - 2 * p),
                     "wilson_95": [max(0.0, centre - half), min(1.0, centre + half)]})
    return {"schema_version": 1, "total": total, "qubits": rows,
            "bit_order": "Qubit zero is the rightmost bit and is listed first",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_compare_qubit_summary(first: dict[str, StrictInt],
                                  second: dict[str, StrictInt],
                                  level: str | None = None) -> dict[str, Any]:
    """Per-qubit change between two measured histograms, no circuit run.

    Each histogram is normalised by its own total. For every qubit (qubit zero first, the
    rightmost bit) returns both P(1), the signed delta ``second - first`` and whether the two
    Wilson 95% intervals overlap. Widths must match. Descriptive of the samples only: it does
    not infer physical equivalence or hardware improvement.

    With ``level`` ("0.90", "0.95" or "0.99") each qubit also gets ``delta_interval`` (Newcombe
    hybrid score interval of the difference of two proportions, sound at 0 and 1) and
    ``verdict``: "differs" when it excludes 0, otherwise "inconclusive". Never "equal".
    """
    if level is not None and (not isinstance(level, str) or level not in _WILSON_Z):
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    a = circuit_qubit_summary(first)
    b = circuit_qubit_summary(second)
    if len(a["qubits"]) != len(b["qubits"]):
        raise ValueError("first and second must have the same bit width")
    rows = []
    for ra, rb in zip(a["qubits"], b["qubits"]):
        (lo_a, hi_a), (lo_b, hi_b) = ra["wilson_95"], rb["wilson_95"]
        rows.append({"qubit": ra["qubit"], "first_p_one": ra["p_one"],
                     "second_p_one": rb["p_one"],
                     "delta_p_one": float(Fraction(rb["ones"], b["total"])
                                          - Fraction(ra["ones"], a["total"])),
                     "wilson_overlap": lo_a <= hi_b and lo_b <= hi_a})
        if level is not None:
            z = _WILSON_Z[level]
            p1, p2 = Fraction(ra["ones"], a["total"]), Fraction(rb["ones"], b["total"])
            l1, u1 = _wilson_bounds(ra["ones"], a["total"], z)
            l2, u2 = _wilson_bounds(rb["ones"], b["total"], z)
            delta = float(p2 - p1)
            low = delta - sqrt((float(p2) - l2) ** 2 + (u1 - float(p1)) ** 2)
            high = delta + sqrt((u2 - float(p2)) ** 2 + (float(p1) - l1) ** 2)
            rows[-1]["delta_interval"] = {"level": level, "low": low, "high": high,
                                          "method": "Newcombe hybrid score interval"}
            rows[-1]["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    return {"schema_version": 1, "first_total": a["total"], "second_total": b["total"],
            "qubits": rows,
            "bit_order": "Qubit zero is the rightmost bit and is listed first",
            "note": "Descriptive comparison of two samples; no circuit was run."}


def circuit_correlation(counts: dict[str, StrictInt], qubit_a: StrictInt,
                        qubit_b: StrictInt) -> dict[str, Any]:
    """Z correlation of two qubits in a measured histogram, no circuit run.

    Returns the joint distribution (states ``ba``: qubit_b then qubit_a), the Z expectations
    (+1 for 0, -1 for 1), their product expectation and the covariance
    ``<ZaZb> - <Za><Zb>`` (zero for an independent sample). Descriptive of the sample only.
    """
    width, hist, total = _histogram("counts", counts)
    for name, q in (("qubit_a", qubit_a), ("qubit_b", qubit_b)):
        if type(q) is not int or not 0 <= q < width:
            raise ValueError(f"{name} must be an integer from 0 to {width - 1}")
    if qubit_a == qubit_b:
        raise ValueError("qubit_a and qubit_b must be different")
    joint = {"00": 0, "01": 0, "10": 0, "11": 0}
    for state, value in hist.items():
        joint[state[width - 1 - qubit_b] + state[width - 1 - qubit_a]] += value
    za = Fraction(joint["00"] + joint["10"] - joint["01"] - joint["11"], total)
    zb = Fraction(joint["00"] + joint["01"] - joint["10"] - joint["11"], total)
    zz = Fraction(joint["00"] + joint["11"] - joint["01"] - joint["10"], total)
    return {"schema_version": 1, "qubits": {"a": qubit_a, "b": qubit_b}, "total": total,
            "joint": {k: float(Fraction(v, total)) for k, v in joint.items()},
            "expectation_a": float(za), "expectation_b": float(zb),
            "expectation_product": float(zz), "covariance": float(zz - za * zb),
            "bit_order": "Joint states written qubit_b then qubit_a",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_compare_correlation(first: dict[str, StrictInt], second: dict[str, StrictInt],
                                qubit_a: StrictInt, qubit_b: StrictInt,
                                level: str | None = None) -> dict[str, Any]:
    """Change in the Z correlation of two qubits between two measured histograms.

    Reuses ``circuit_correlation`` on each sample (each normalised by its own total) and
    returns both covariances and ZZ expectations plus the signed deltas ``second - first``.
    Widths must match. Descriptive of the samples only; no circuit was run, and it does not
    infer physical equivalence or hardware improvement.

    With ``level`` ("0.90", "0.95" or "0.99") it also adds ``delta_interval`` (normal interval
    of the ZZ-expectation delta from the two standard errors sqrt((1 - zz^2) / n)) and
    ``verdict``: "differs" when the interval excludes 0, otherwise "inconclusive".
    """
    if level is not None and level not in _WILSON_Z:
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    a = circuit_correlation(first, qubit_a, qubit_b)
    b = circuit_correlation(second, qubit_a, qubit_b)
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    out = _compare_correlation_body(a, b)
    if level is not None:
        delta = out["delta_expectation_product"]
        se2 = sum((1 - r["expectation_product"] ** 2) / r["total"] for r in (a, b))
        half = _WILSON_Z[level] * sqrt(max(se2, 0.0))
        low, high = delta - half, delta + half
        out["delta_interval"] = {"level": level, "low": low, "high": high,
                                 "method": "normal approximation of the ZZ-expectation delta"}
        out["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    return out


def _compare_correlation_body(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    return {"schema_version": 1, "qubits": a["qubits"],
            "first_total": a["total"], "second_total": b["total"],
            "first_covariance": a["covariance"], "second_covariance": b["covariance"],
            "delta_covariance": b["covariance"] - a["covariance"],
            "first_expectation_product": a["expectation_product"],
            "second_expectation_product": b["expectation_product"],
            "delta_expectation_product": (b["expectation_product"]
                                          - a["expectation_product"]),
            "note": "Descriptive comparison of two samples; no circuit was run."}


def circuit_entropy(counts: dict[str, StrictInt],
                    qubits: list[StrictInt] | None = None) -> dict[str, Any]:
    """Shannon entropy (bits) of a measured histogram over ``qubits`` (default all), no circuit run.

    Qubit zero is the rightmost bit. Returns the entropy of the marginal, its maximum
    (one bit per selected qubit) and the ratio between them (``normalized``), plus the
    number of distinct outcomes seen. Descriptive of the sample only: it does not
    measure entanglement or hardware quality.
    """
    width, hist, total = _histogram("counts", counts)
    if qubits is None:
        qubits = list(range(width))
    if (not isinstance(qubits, list) or not 1 <= len(qubits) <= width
            or any(type(q) is not int or not 0 <= q < width for q in qubits)
            or len(set(qubits)) != len(qubits)):
        raise ValueError(f"qubits must be distinct integers from 0 to {width - 1}")
    chosen = sorted(qubits, reverse=True)
    merged: dict[str, int] = {}
    for state, value in hist.items():
        key = "".join(state[width - 1 - q] for q in chosen)
        merged[key] = merged.get(key, 0) + value
    entropy = fsum(-(v / total) * log2(v / total) for v in merged.values() if v)
    entropy = max(entropy, 0.0)
    return {"schema_version": 1, "qubits": chosen, "total": total,
            "entropy_bits": entropy, "max_entropy_bits": float(len(chosen)),
            "normalized": entropy / len(chosen), "distinct_outcomes": len(merged),
            "bit_order": "Selected qubits in descending index order, qubit zero on the right",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def _entropy_standard_error(counts: dict[str, int], chosen: list[int]) -> float:
    """Delta-method standard error of the plug-in entropy of the marginal over ``chosen``.

    sqrt((sum p log2(p)^2 - H^2) / n), never below sqrt(k - 1) / (sqrt(2) n ln 2) with k the
    distinct outcomes seen: the spread of the plug-in estimate when the sample is uniform.
    """
    width, hist, total = _histogram("counts", counts)
    merged: dict[str, int] = {}
    for state, value in hist.items():
        key = "".join(state[width - 1 - q] for q in chosen)
        merged[key] = merged.get(key, 0) + value
    probs = [v / total for v in merged.values() if v]
    entropy = fsum(-p * log2(p) for p in probs)
    second = fsum(p * log2(p) ** 2 for p in probs)
    floor_ = sqrt(len(probs) - 1) / (sqrt(2) * total * log(2))
    return max(sqrt(max(second - entropy ** 2, 0.0) / total), floor_)


def circuit_compare_entropy(first: dict[str, StrictInt], second: dict[str, StrictInt],
                            qubits: list[StrictInt] | None = None,
                            level: str | None = None) -> dict[str, Any]:
    """Change in the Shannon entropy (bits) of chosen qubits between two measured histograms.

    Reuses ``circuit_entropy`` on each sample (each normalised by its own total) and returns
    both entropies and the signed delta ``second - first``. Widths must match. Descriptive
    of the samples only; no circuit was run, and it does not infer physical equivalence or
    hardware improvement.

    With ``level`` ("0.90", "0.95" or "0.99") it also adds ``delta_interval`` (normal
    interval of the delta using the delta-method standard error of each plug-in entropy) and
    ``verdict``: "differs" when the interval excludes 0, otherwise "inconclusive". Plug-in
    entropy is biased downward for small samples.
    """
    if level is not None and level not in _WILSON_Z:
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    a = circuit_entropy(first, qubits)
    b = circuit_entropy(second, qubits)
    out = {"schema_version": 1, "qubits": a["qubits"],
           "first_total": a["total"], "second_total": b["total"],
           "first_entropy_bits": a["entropy_bits"], "second_entropy_bits": b["entropy_bits"],
           "delta_entropy_bits": b["entropy_bits"] - a["entropy_bits"],
           "max_entropy_bits": a["max_entropy_bits"],
           "note": "Descriptive comparison of two samples; no circuit was run."}
    if level is not None:
        chosen = a["qubits"]
        half = _WILSON_Z[level] * sqrt(_entropy_standard_error(first, chosen) ** 2
                                       + _entropy_standard_error(second, chosen) ** 2)
        delta = out["delta_entropy_bits"]
        low, high = delta - half, delta + half
        out["delta_interval"] = {"level": level, "low": low, "high": high,
                                 "method": "normal approximation of the entropy delta"}
        out["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    return out


def circuit_mutual_information(counts: dict[str, StrictInt], qubit_a: StrictInt,
                               qubit_b: StrictInt) -> dict[str, Any]:
    """Mutual information (bits) between two qubits in a measured histogram, no circuit run.

    ``sum p(a,b) log2(p(a,b) / (p(a) p(b)))`` over the sample; 0 for an independent
    sample, 1 for perfectly correlated or anti-correlated fair bits. Descriptive of the
    sample only: it is not an entanglement or hardware-quality measure.
    """
    width, hist, total = _histogram("counts", counts)
    for name, q in (("qubit_a", qubit_a), ("qubit_b", qubit_b)):
        if type(q) is not int or not 0 <= q < width:
            raise ValueError(f"{name} must be an integer from 0 to {width - 1}")
    if qubit_a == qubit_b:
        raise ValueError("qubit_a and qubit_b must be different")
    joint = {"00": 0, "01": 0, "10": 0, "11": 0}
    for state, value in hist.items():
        joint[state[width - 1 - qubit_b] + state[width - 1 - qubit_a]] += value
    na = (joint["00"] + joint["10"], joint["01"] + joint["11"])   # qubit_a = 0, 1
    nb = (joint["00"] + joint["01"], joint["10"] + joint["11"])   # qubit_b = 0, 1
    terms = []
    for key, n in joint.items():
        if n:
            ratio = (n * total) / (na[int(key[1])] * nb[int(key[0])])  # exact integers first
            terms.append((n / total) * log2(ratio))
    mutual = max(fsum(terms), 0.0)
    return {"schema_version": 1, "qubits": {"a": qubit_a, "b": qubit_b}, "total": total,
            "mutual_information_bits": mutual, "max_bits": 1.0,
            "joint": {k: float(Fraction(v, total)) for k, v in joint.items()},
            "bit_order": "Joint states written qubit_b then qubit_a",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_compare_mutual_information(first: dict[str, StrictInt], second: dict[str, StrictInt],
                                       qubit_a: StrictInt, qubit_b: StrictInt,
                                       level: str | None = None) -> dict[str, Any]:
    """Change in the mutual information (bits) of two qubits between two measured histograms.

    Reuses ``circuit_mutual_information`` on each sample (each normalised by its own total)
    and returns both values plus the signed delta ``second - first``. Widths must match.
    Descriptive of the samples only; no circuit was run, and it does not infer entanglement,
    physical equivalence or hardware improvement.

    With ``level`` ("0.90", "0.95" or "0.99") it also adds ``delta_interval`` (normal interval
    of the delta; each standard error is the delta-method value sqrt((sum p t^2 - I^2) / n),
    t = log2(p / (pa pb)), but never below 1 / (sqrt(2) n ln 2), the spread of the plug-in
    estimate under independence) and ``verdict``: "differs" when the interval excludes 0,
    otherwise "inconclusive". Plug-in mutual information is biased upward for small samples.
    """
    if level is not None and level not in _WILSON_Z:
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    a = circuit_mutual_information(first, qubit_a, qubit_b)
    b = circuit_mutual_information(second, qubit_a, qubit_b)
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    out = _compare_mutual_information_body(a, b)
    if level is not None:
        def error(r: dict[str, Any]) -> float:
            n, joint = r["total"], r["joint"]
            pa = (joint["00"] + joint["10"], joint["01"] + joint["11"])
            pb = (joint["00"] + joint["01"], joint["10"] + joint["11"])
            second_moment = fsum(p * log2(p / (pa[int(k[1])] * pb[int(k[0])])) ** 2
                                 for k, p in joint.items() if p > 0)
            var = max(second_moment - r["mutual_information_bits"] ** 2, 0.0) / n
            return max(sqrt(var), 1 / (sqrt(2) * n * log(2)))
        delta = out["delta_mutual_information_bits"]
        half = _WILSON_Z[level] * sqrt(error(a) ** 2 + error(b) ** 2)
        low, high = delta - half, delta + half
        out["delta_interval"] = {"level": level, "low": low, "high": high,
                                 "method": "normal approximation of the mutual-information delta"}
        out["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    return out


def _compare_mutual_information_body(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    return {"schema_version": 1, "qubits": a["qubits"],
            "first_total": a["total"], "second_total": b["total"],
            "first_mutual_information_bits": a["mutual_information_bits"],
            "second_mutual_information_bits": b["mutual_information_bits"],
            "delta_mutual_information_bits": (b["mutual_information_bits"]
                                              - a["mutual_information_bits"]),
            "max_bits": 1.0,
            "note": "Descriptive comparison of two samples; no circuit was run."}


def _nearest_distribution(vec):
    """Euclidean projection of a vector summing to 1 onto the probability simplex."""
    ordered = sorted(vec, reverse=True)
    running, theta = 0.0, 0.0
    for rank, value in enumerate(ordered, 1):
        running += value
        candidate = (running - 1.0) / rank
        if value - candidate > 0:
            theta = candidate
    return [max(v - theta, 0.0) for v in vec]


def circuit_readout_correct(counts: dict[str, StrictInt],
                            readout_error: StrictFloat | StrictInt,
                            nearest_valid: StrictBool = False,
                            readout_error_one: StrictFloat | StrictInt | None = None,
                            readout_error_by_qubit: dict[str, StrictFloat | StrictInt] | None = None,
                            readout_error_one_by_qubit: dict[str, StrictFloat | StrictInt] | None = None,
                            level: str | None = None,
                            ) -> dict[str, Any]:
    """Undo a known symmetric readout bit-flip on a measured histogram, no circuit run.

    With ``level`` ("0.90", "0.95" or "0.99") it also adds ``uncertainty``: for every
    listed corrected state the sampling standard error (multinomial propagation through the
    inverse flip matrix, the readout rates taken as exactly known) and a normal interval.
    The interval is not clipped to [0, 1] and says nothing about a wrong readout model.

    ``readout_error_by_qubit`` (qubit index -> symmetric flip, 0 to below 0.5) replaces
    ``readout_error`` on those qubits and ``readout_error_one_by_qubit`` (qubit index ->
    P(read 0 | true 1)) replaces the second rate alone, as the simulator applies them;
    neither can be combined with ``readout_error_one``. Qubit zero is the rightmost bit.

    ``readout_error_one`` (optional, 0 to below 0.5) makes the flip asymmetric: it is then
    the probability of reading 0 when the true bit is 1, while ``readout_error`` is the
    probability of reading 1 when the true bit is 0. Omitted, both are ``readout_error``.

    Applies the inverse of the independent per-qubit flip matrix ``[[1-p, p], [p, 1-p]]``
    (``p`` = ``readout_error``, from 0 to below 0.5) to the normalised histogram. The
    result is a quasi-distribution: it sums to 1 but statistical noise can make entries
    slightly negative; ``negative_mass`` reports it and nothing is clipped. Valid only if
    the flip really is symmetric, independent and equal in every qubit.
    ``nearest_valid`` (default false) also returns ``valid_distribution``: the closest
    (Euclidean) true probability distribution, with no negative entries, and its
    ``l1_adjustment`` from the quasi-distribution; ``corrected`` itself stays unclipped.
    """
    if not isinstance(nearest_valid, bool):
        raise ValueError("nearest_valid must be true or false")
    if level is not None and level not in _WILSON_Z:
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    width, hist, total = _histogram("counts", counts)
    if (isinstance(readout_error, bool) or not isinstance(readout_error, (int, float))
            or not 0.0 <= readout_error < 0.5):
        raise ValueError("readout_error must be a number from 0 to below 0.5")
    p = float(readout_error)
    q = p
    if readout_error_one is not None:
        if (isinstance(readout_error_one, bool) or not isinstance(readout_error_one, (int, float))
                or not 0.0 <= readout_error_one < 0.5):
            raise ValueError("readout_error_one must be a number from 0 to below 0.5")
        q = float(readout_error_one)
    per_qubit = {}
    for field, mapping in (("readout_error_by_qubit", readout_error_by_qubit),
                           ("readout_error_one_by_qubit", readout_error_one_by_qubit)):
        if mapping is None:
            continue
        if readout_error_one is not None:
            raise ValueError(f"{field} cannot be combined with readout_error_one")
        if type(mapping) is not dict or not mapping:
            raise ValueError(f"{field} must be a non-empty object")
        for key, value in mapping.items():
            if (type(key) is not str or not key.isascii() or not key.isdigit()
                    or str(int(key)) != key or int(key) >= width):
                raise ValueError(f"{field} keys must be qubit indices from 0 to {width - 1}")
            if (type(value) not in (int, float) or not 0.0 <= value < 0.5):
                raise ValueError(f"{field} values must be numbers from 0 to below 0.5")
        per_qubit[field] = mapping
    size = 1 << width
    vec = [0.0] * size
    for state, value in hist.items():
        vec[int(state, 2)] = value / total
    inverse = []  # per qubit: inverse[bit][out][in]
    for bit in range(width):  # inverse flip matrix, one qubit at a time
        bit_p, bit_q = circuits._bit_rates(bit, p, readout_error_one,
                                           per_qubit.get("readout_error_by_qubit"),
                                           per_qubit.get("readout_error_one_by_qubit"))
        scale = 1.0 / (1.0 - bit_p - bit_q)
        inverse.append(((scale * (1.0 - bit_q), -scale * bit_q),
                        (-scale * bit_p, scale * (1.0 - bit_p))))
        step = 1 << bit
        for index in range(size):
            if not index & step:
                a, b = vec[index], vec[index | step]
                vec[index] = scale * ((1.0 - bit_q) * a - bit_q * b)
                vec[index | step] = scale * ((1.0 - bit_p) * b - bit_p * a)
    corrected = {format(i, f"0{width}b"): v for i, v in enumerate(vec) if abs(v) > 1e-12}
    report = {"schema_version": 1, "total": total, "readout_error": p,
              "corrected": corrected,
              "negative_mass": fsum(-v for v in corrected.values() if v < 0),
              "bit_order": "Qubit zero on the right",
              "note": "Quasi-distribution from a matrix inverse of one sample; assumes a "
                      "symmetric independent flip. No circuit was run."}
    if level is not None:
        z = _WILSON_Z[level]
        probs = [(int(s, 2), v / total) for s, v in hist.items() if v]
        rows = {}
        for state, mean in corrected.items():
            i = int(state, 2)
            second = 0.0
            for s, ps in probs:
                weight = 1.0
                for bit in range(width):
                    weight *= inverse[bit][(i >> bit) & 1][(s >> bit) & 1]
                second += weight * weight * ps
            error = sqrt(max(0.0, second - mean * mean) / total)
            rows[state] = {"standard_error": error, "low": mean - z * error,
                           "high": mean + z * error}
        report["uncertainty"] = {"level": level, "states": rows,
                                 "method": "multinomial error propagation, normal "
                                           "approximation, rates assumed exact; not clipped"}
    if readout_error_one is not None:
        report["readout_error_one"] = q
    for field, mapping in per_qubit.items():
        report[field] = {str(k): mapping[str(k)] for k in sorted(int(key) for key in mapping)}
    if nearest_valid:
        valid = _nearest_distribution(vec)
        report["valid_distribution"] = {format(i, f"0{width}b"): v
                                        for i, v in enumerate(valid) if v > 1e-12}
        report["l1_adjustment"] = fsum(abs(a - b) for a, b in zip(vec, valid))
    return report


_WILSON_Z = {"0.90": 1.6448536269514722, "0.95": 1.959963984540054,
             "0.99": 2.5758293035489004}


def _wilson_bounds(wrong, trials, z):
    """Wilson score interval of a proportion; exactly 0 / 1 at 0 / all."""
    p = wrong / trials
    z2 = z * z
    denominator = 1 + z2 / trials
    center = (p + z2 / (2 * trials)) / denominator
    half = z * (p * (1 - p) / trials + z2 / (4 * trials * trials)) ** 0.5 / denominator
    return (0.0 if wrong == 0 else max(0.0, center - half),
            1.0 if wrong == trials else min(1.0, center + half))


def circuit_readout_estimate(zeros: dict[str, StrictInt], ones: dict[str, StrictInt],
                             level: str = "0.95") -> dict[str, Any]:
    """Estimate the readout flip rates from two calibration histograms, no circuit run.

    ``zeros`` is the measured histogram of a circuit that prepares all zeros (no gates) and
    ``ones`` the one that flips every qubit with X; both must have the same width and be
    obtained with the same readout. ``readout_error`` is the share of bits read 1 in
    ``zeros`` (P(read 1 | true 0)) and ``readout_error_one`` the share read 0 in ``ones``
    (P(read 0 | true 1)), each with a Wilson interval (``level`` "0.90", "0.95" or "0.99")
    that treats every bit as an independent trial. The per-qubit rates (qubit zero on the
    right) show whether the equal-in-every-qubit assumption of ``circuit_readout_correct``
    holds; ``correct_with`` gives the pooled values ready for it, or null if either rate is
    not below 0.5. Describes this sample only; nothing about hardware is inferred.
    """
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    width_z, hist_z, total_z = _histogram("zeros", zeros)
    width_o, hist_o, total_o = _histogram("ones", ones)
    if width_z != width_o:
        raise ValueError("zeros and ones must have the same width")
    z = _WILSON_Z[level]

    def rates(hist, total, wrong_bit):
        per_qubit = []
        for qubit in range(width_z):
            wrong = sum(v for s, v in hist.items() if s[width_z - 1 - qubit] == wrong_bit)
            per_qubit.append(wrong)
        pooled = sum(per_qubit)
        return per_qubit, pooled, total * width_z

    wrong_z, pooled_z, trials_z = rates(hist_z, total_z, "1")
    wrong_o, pooled_o, trials_o = rates(hist_o, total_o, "0")
    p, q = pooled_z / trials_z, pooled_o / trials_o
    low_p, high_p = _wilson_bounds(pooled_z, trials_z, z)
    low_q, high_q = _wilson_bounds(pooled_o, trials_o, z)
    per_qubit = {str(i): {"readout_error": wrong_z[i] / total_z,
                          "readout_error_one": wrong_o[i] / total_o}
                 for i in range(width_z)}
    spread = max(max(v["readout_error"] for v in per_qubit.values())
                 - min(v["readout_error"] for v in per_qubit.values()),
                 max(v["readout_error_one"] for v in per_qubit.values())
                 - min(v["readout_error_one"] for v in per_qubit.values()))
    usable = p < 0.5 and q < 0.5
    # Symmetric per-qubit flip (mean of both measured rates) ready for the simulator's
    # readout_error_by_qubit; null if any qubit would reach 0.5.
    by_qubit = {k: (v["readout_error"] + v["readout_error_one"]) / 2 for k, v in per_qubit.items()}
    return {"schema_version": 1, "level": level, "width": width_z,
            "total_zeros": total_z, "total_ones": total_o,
            "readout_error": p, "readout_error_interval": [low_p, high_p],
            "readout_error_one": q, "readout_error_one_interval": [low_q, high_q],
            "per_qubit": per_qubit, "max_qubit_spread": spread,
            "simulate_with": ({"readout_error_by_qubit": by_qubit}
                              if all(v < 0.5 for v in by_qubit.values()) else None),
            "correct_with": ({"readout_error": p, "readout_error_one": q} if usable else None),
            "bit_order": "Qubit zero on the right",
            "note": "Sampling estimate from two calibration histograms; no circuit was run. "
                    "The Wilson interval assumes independent bits; a large max_qubit_spread "
                    "means the equal-in-every-qubit correction does not fit."}


def circuit_readout_estimate_mixed(counts: dict[str, StrictInt], prepared: str,
                                   level: str = "0.95") -> dict[str, Any]:
    """Estimate the readout flip rates from ONE calibration histogram, no circuit run.

    ``prepared`` is the known basis state the calibration circuit prepared with X gates
    (qubit zero on the right) and must contain at least one 0 and one 1. Bits prepared as 0
    give ``readout_error`` (P(read 1 | true 0)); bits prepared as 1 give
    ``readout_error_one`` (P(read 0 | true 1)), each with a Wilson interval that treats every
    bit as an independent trial. Returns ``correct_with`` for ``circuit_readout_correct``
    (null if a rate is not below 0.5). Describes this sample only; nothing about hardware is
    inferred.
    """
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    width, hist, total = _histogram("counts", counts)
    if (not isinstance(prepared, str) or len(prepared) != width
            or set(prepared) - {"0", "1"}):
        raise ValueError("prepared must be a bitstring of the same width as counts")
    zero_bits = [i for i in range(width) if prepared[width - 1 - i] == "0"]
    one_bits = [i for i in range(width) if prepared[width - 1 - i] == "1"]
    if not zero_bits or not one_bits:
        raise ValueError("prepared must contain at least one 0 and one 1")
    z = _WILSON_Z[level]

    def wrong(bits, wrong_bit):
        return sum(v for s, v in hist.items() for i in bits if s[width - 1 - i] == wrong_bit)

    wrong_p, trials_p = wrong(zero_bits, "1"), total * len(zero_bits)
    wrong_q, trials_q = wrong(one_bits, "0"), total * len(one_bits)
    p, q = wrong_p / trials_p, wrong_q / trials_q
    low_p, high_p = _wilson_bounds(wrong_p, trials_p, z)
    low_q, high_q = _wilson_bounds(wrong_q, trials_q, z)
    usable = p < 0.5 and q < 0.5
    return {"schema_version": 1, "level": level, "width": width, "total": total,
            "prepared": prepared, "qubits_prepared_zero": len(zero_bits),
            "qubits_prepared_one": len(one_bits),
            "readout_error": p, "readout_error_interval": [low_p, high_p],
            "readout_error_one": q, "readout_error_one_interval": [low_q, high_q],
            "correct_with": ({"readout_error": p, "readout_error_one": q} if usable else None),
            "bit_order": "Qubit zero on the right",
            "note": "Sampling estimate from one calibration histogram; no circuit was run. "
                    "Pools the qubits prepared in each state, so it cannot show per-qubit "
                    "differences; the Wilson interval assumes independent bits."}


def _calibrated_noise_args(request: dict[str, Any], zeros: dict[str, StrictInt],
                           ones: dict[str, StrictInt], level: str,
                           asymmetric: StrictBool = False) -> tuple[dict, dict, dict | None]:
    """Estimate per-qubit readout flips from two calibration histograms for ``request``.

    Returns the estimate, the per-qubit P(read 1 | true 0) map and, when ``asymmetric``, the
    per-qubit P(read 0 | true 1) map (otherwise None and the first map is the symmetric mean)."""
    if type(asymmetric) is not bool:
        raise ValueError("asymmetric must be true or false")
    estimate = circuit_readout_estimate(zeros, ones, level)
    qubits = request.get("qubits") if isinstance(request, dict) else None
    if estimate["width"] != qubits:
        raise ValueError("calibration width must equal the circuit qubits")
    if estimate["simulate_with"] is None:
        raise ValueError("a per-qubit flip rate reaches 0.5; the calibration cannot drive "
                         "a simulation")
    if not asymmetric:
        return estimate, estimate["simulate_with"]["readout_error_by_qubit"], None
    per_qubit = estimate["per_qubit"]
    if any(v["readout_error"] >= 0.5 or v["readout_error_one"] >= 0.5
           for v in per_qubit.values()):
        raise ValueError("a per-qubit flip rate reaches 0.5; the calibration cannot drive "
                         "a simulation")
    return (estimate, {k: v["readout_error"] for k, v in per_qubit.items()},
            {k: v["readout_error_one"] for k, v in per_qubit.items()})


def circuit_compare_noise_calibrated(request: dict[str, Any], zeros: dict[str, StrictInt],
                                     ones: dict[str, StrictInt], top: int = 5,
                                     level: str = "0.95",
                                     asymmetric: StrictBool = False,
                                     correct_readout: StrictBool = False,
                                     nearest_valid: StrictBool = False,
                                     benchmark: StrictBool = False,
                                     benchmark_level: str | None = None,
                                     significance_level: str | None = None,
                                     significance_top: int | None = None) -> dict[str, Any]:
    """Compare a circuit ideally and under the readout noise measured by a calibration.

    ``significance_level`` ("0.90", "0.95" default, "0.99") and ``significance_top`` (1 to
    256, adds ``largest_contributions``) tune the ``significance`` test as in
    circuit_compare_noise.

    ``benchmark_level`` ("0.90", "0.95" or "0.99"; needs ``benchmark``) adds intervals and
    verdicts to ``benchmark`` (see circuit_compare_noise).

    ``benchmark`` (strict boolean) adds ``benchmark``: heavy-output share and linear XEB of the
    noisy histogram against the sampled ideal one (see circuit_compare_noise).

    One step instead of ``circuit_readout_estimate`` followed by ``circuit_compare_noise``:
    ``zeros`` and ``ones`` (same width as the circuit) give a symmetric flip per qubit (mean
    of both measured rates); the noisy side uses it on every qubit. Returns the noise
    comparison plus the ``calibration`` estimate. Refuses a width mismatch or a rate of 0.5
    or more. With ``asymmetric`` true each qubit instead keeps its own measured
    P(read 1 | true 0) and P(read 0 | true 1). ``correct_readout`` adds ``readout_correction``:
    the noisy histogram corrected with those same per-qubit rates (``nearest_valid`` also
    adds the closest valid distribution). Local simulation only."""
    estimate, by_qubit, one_by_qubit = _calibrated_noise_args(request, zeros, ones, level,
                                                              asymmetric)
    _check_benchmark_level(benchmark, benchmark_level)
    sig = _check_significance(significance_level, significance_top)
    _check_correction(0.01, correct_readout, nearest_valid, None, by_qubit)
    ideal, noisy = _noise_requests(request, 0.01, None, by_qubit, one_by_qubit)
    # The global rate must be in (0, 0.5]; it has no effect because every qubit is covered.
    report = _noise_report(ideal, noisy, circuit_simulate(ideal), circuit_simulate(noisy), top,
                           None, correct_readout, nearest_valid, benchmark=benchmark,
                           benchmark_level=benchmark_level, sig=sig)
    return {**report, "calibration": estimate}


def circuit_readout_calibrate_correct(counts: dict[str, StrictInt],
                                      calibration: dict[str, StrictInt], prepared: str,
                                      level: str = "0.95",
                                      nearest_valid: StrictBool = False,
                                      correction_uncertainty: StrictBool = False,
                                      rate_sensitivity: StrictBool = False,
                                      ) -> dict[str, Any]:
    """Correct a measured histogram with the readout rates estimated from a calibration one.

    With ``rate_sensitivity`` true the report also carries ``rate_sensitivity``: the
    corrected values re-computed at the corners of the calibrated-rate intervals (min and max
    per state), showing how much the correction moves with the calibration's own noise.

    With ``correction_uncertainty`` true the report also carries ``uncertainty`` (sampling
    standard error and normal interval per corrected state, at ``level``) as in
    ``circuit_readout_correct``. It covers the sampling noise of ``counts`` only: the
    estimated rates are treated as exact, so their own uncertainty is not propagated.

    One step instead of ``circuit_readout_estimate_mixed`` followed by
    ``circuit_readout_correct``: ``calibration`` (with its known ``prepared`` basis state,
    at least one 0 and one 1) gives the asymmetric flip rates, which are then undone on
    ``counts`` (same width). Returns the correction report plus the ``calibration``
    estimate. Refuses when a rate is not below 0.5. No circuit is run; the estimate
    describes the calibration sample only and the correction is a quasi-distribution.
    """
    if not isinstance(correction_uncertainty, bool):
        raise ValueError("correction_uncertainty must be true or false")
    if not isinstance(rate_sensitivity, bool):
        raise ValueError("rate_sensitivity must be true or false")
    estimate = circuit_readout_estimate_mixed(calibration, prepared, level)
    width, _, _ = _histogram("counts", counts)
    if width != estimate["width"]:
        raise ValueError("counts and calibration must have the same width")
    rates = estimate["correct_with"]
    if rates is None:
        raise ValueError("A calibrated readout rate is not below 0.5; cannot correct")
    report = circuit_readout_correct(counts, rates["readout_error"], nearest_valid,
                                     rates["readout_error_one"],
                                     level=level if correction_uncertainty else None)
    report["calibration"] = estimate
    if rate_sensitivity:
        report["rate_sensitivity"] = _rate_sensitivity(counts, estimate,
                                                       level if correction_uncertainty else None)
        combined = report["rate_sensitivity"].get("combined")
        if combined is not None:
            # Which noise dominates each state: counts sampling (nominal half-width) or the
            # calibration rates (half the min-max spread over the corners).
            for state, row in combined["states"].items():
                nominal = report["uncertainty"]["states"][state]
                sampling = (nominal["high"] - nominal["low"]) / 2
                spread = report["rate_sensitivity"]["states"][state]
                calibration_half = (spread["max"] - spread["min"]) / 2
                row["sampling_half_width"] = sampling
                row["calibration_half_width"] = calibration_half
                row["dominant_source"] = "counts" if sampling >= calibration_half else "calibration"
            rows = combined["states"]
            widest = max(sorted(rows), key=lambda s: rows[s]["high"] - rows[s]["low"])
            combined["summary"] = {
                "widest_state": widest,
                "widest_state_source": rows[widest]["dominant_source"],
                "states_by_source": {
                    source: sum(r["dominant_source"] == source for r in rows.values())
                    for source in ("counts", "calibration")}}
            combined["note"] += (" dominant_source says whether more counts (sampling) or a "
                                 "larger calibration run (rates) would narrow the state more; "
                                 "descriptive, not a power calculation.")
    return report


def _rate_sensitivity(counts: dict[str, int], estimate: dict[str, Any],
                      level: str | None = None) -> dict[str, Any]:
    """Re-correct ``counts`` at the corners of the two calibrated-rate intervals.

    Each corner pairs one end of ``readout_error_interval`` with one end of
    ``readout_error_one_interval``; corners with a rate of 0.5 or more are skipped. Per
    state it reports the smallest and largest corrected value among the corners used. These
    are corner values, not a guaranteed envelope, and the sampling noise of ``counts`` is not
    included (see ``correction_uncertainty``)."""
    corners, skipped = [], 0
    for p in estimate["readout_error_interval"]:
        for q in estimate["readout_error_one_interval"]:
            if p >= 0.5 or q >= 0.5:
                skipped += 1
                continue
            corners.append({"readout_error": p, "readout_error_one": q})
    if not corners:
        raise ValueError("Every calibrated-rate interval corner is 0.5 or more; no sensitivity")
    values: dict[str, list[float]] = {}
    lows: dict[str, list[float]] = {}
    highs: dict[str, list[float]] = {}
    for corner in corners:
        out = circuit_readout_correct(counts, corner["readout_error"], False,
                                      corner["readout_error_one"], level=level)
        for state, value in out["corrected"].items():
            values.setdefault(state, []).append(value)
            if level is not None:
                row = out["uncertainty"]["states"][state]
                lows.setdefault(state, []).append(row["low"])
                highs.setdefault(state, []).append(row["high"])
    report = {"level": estimate["level"], "corners_used": len(corners),
              "corners_skipped": skipped,
              "states": {s: {"min": min(v), "max": max(v)} for s, v in sorted(values.items())},
              "note": "Corner values of the calibration-rate intervals, not a guaranteed envelope; "
                      "counts sampling noise not included. Descriptive, local simulation only."}
    if level is not None:
        report["combined"] = {
            "level": level,
            "states": {s: {"low": min(lows[s]), "high": max(highs[s])} for s in sorted(lows)},
            "note": "Widest sampling interval (normal approximation, not clipped) over the "
                    "calibration-rate corners: sampling noise of counts plus corner "
                    "sensitivity. Not a guaranteed envelope; no joint coverage claimed."}
        report["note"] = ("Corner values of the calibration-rate intervals, not a guaranteed "
                          "envelope; min/max exclude counts sampling noise (see combined). "
                          "Descriptive, local simulation only.")
    return report


def circuit_parity(counts: dict[str, StrictInt], qubits: list[StrictInt]) -> dict[str, Any]:
    """Expectation of the Z product (parity) over chosen qubits of a measured histogram.

    Each outcome counts +1 when an even number of the chosen qubits read 1 and -1 when odd,
    so a single qubit gives ``<Z>`` and two give ``<ZZ>``. Returns the even and odd counts,
    the expectation and its standard error ``sqrt((1 - e^2) / total)``. No circuit is run.
    """
    width, hist, total = _histogram("counts", counts)
    if not isinstance(qubits, list) or not 1 <= len(qubits) <= width:
        raise ValueError("qubits must be a list of one to width indices")
    if any(type(q) is not int or not 0 <= q < width for q in qubits):
        raise ValueError(f"qubits must be integers from 0 to {width - 1}")
    if len(set(qubits)) != len(qubits):
        raise ValueError("qubits must be distinct")
    chosen = sorted(qubits)
    even = sum(v for s, v in hist.items()
               if sum(s[width - 1 - q] == "1" for q in chosen) % 2 == 0)
    odd = total - even
    mean = Fraction(even - odd, total)
    error = sqrt(float((1 - mean * mean) / total))
    return {"schema_version": 1, "qubits": chosen, "total": total, "even": even, "odd": odd,
            "expectation": float(mean), "standard_error": error,
            "convention": "+1 for an even number of ones among the chosen qubits, -1 for odd; "
                          "qubit zero is the rightmost bit",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_hamming_weight(counts: dict[str, StrictInt]) -> dict[str, Any]:
    """Distribution of the number of ones (Hamming weight) of a measured histogram.

    Returns, for every weight from 0 to the width, its count and probability, plus the mean
    weight and the variance. Useful to check a conserved excitation number (for example a W
    state or a cardinality-constrained selection). No circuit is run.
    """
    width, hist, total = _histogram("counts", counts)
    per_weight = [0] * (width + 1)
    for state, value in hist.items():
        per_weight[state.count("1")] += value
    mean = Fraction(sum(w * c for w, c in enumerate(per_weight)), total)
    second = Fraction(sum(w * w * c for w, c in enumerate(per_weight)), total)
    return {"schema_version": 1, "width": width, "total": total,
            "weights": [{"weight": w, "count": c, "probability": float(Fraction(c, total))}
                        for w, c in enumerate(per_weight)],
            "mean_weight": float(mean), "variance": float(second - mean * mean),
            "convention": "weight is the number of ones in the bitstring",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_compare_hamming_weight(first: dict[str, StrictInt],
                                   second: dict[str, StrictInt]) -> dict[str, Any]:
    """Change in the Hamming-weight distribution between two measured histograms.

    Reuses ``circuit_hamming_weight`` on each sample (each normalised by its own total) and
    returns, per weight, both probabilities and the signed delta ``second - first``, the
    delta of the mean weight and the total variation distance between the two weight
    distributions. Widths must match. Descriptive of the samples only; no circuit was run,
    and it does not infer physical equivalence or hardware improvement.
    """
    a = circuit_hamming_weight(first)
    b = circuit_hamming_weight(second)
    if a["width"] != b["width"]:
        raise ValueError("first and second must have the same bit width")
    weights = [{"weight": x["weight"], "first_probability": x["probability"],
                "second_probability": y["probability"],
                "delta_probability": y["probability"] - x["probability"]}
               for x, y in zip(a["weights"], b["weights"])]
    tv = sum(abs(Fraction(y["count"], b["total"]) - Fraction(x["count"], a["total"]))
             for x, y in zip(a["weights"], b["weights"])) / 2
    return {"schema_version": 1, "width": a["width"],
            "first_total": a["total"], "second_total": b["total"], "weights": weights,
            "first_mean_weight": a["mean_weight"], "second_mean_weight": b["mean_weight"],
            "delta_mean_weight": b["mean_weight"] - a["mean_weight"],
            "total_variation_distance": float(tv),
            "convention": a["convention"],
            "note": "Descriptive comparison of two samples; no circuit was run."}


def circuit_compare_parity(first: dict[str, StrictInt], second: dict[str, StrictInt],
                           qubits: list[StrictInt], level: str | None = None) -> dict[str, Any]:
    """Change in the Z-product parity of chosen qubits between two measured histograms.

    Reuses ``circuit_parity`` on each sample (each normalised by its own total) and returns
    both expectations and the signed delta ``second - first``. Widths must match. Descriptive
    of the samples only; no circuit was run, and it does not infer physical equivalence or
    hardware improvement.

    With ``level`` ("0.90", "0.95" or "0.99") it also adds ``delta_interval`` (normal interval
    of the delta from the two standard errors) and ``verdict``: "differs" when the interval
    excludes 0, otherwise "inconclusive". Never "equal": a wide interval proves nothing.
    """
    if level is not None and level not in _WILSON_Z:
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    a = circuit_parity(first, qubits)
    b = circuit_parity(second, qubits)
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    out = {"schema_version": 1, "qubits": a["qubits"],
           "first_total": a["total"], "second_total": b["total"],
           "first_expectation": a["expectation"], "second_expectation": b["expectation"],
           "delta_expectation": b["expectation"] - a["expectation"],
           "convention": a["convention"],
           "note": "Descriptive comparison of two samples; no circuit was run."}
    if level is not None:
        delta = out["delta_expectation"]
        half = _WILSON_Z[level] * sqrt(a["standard_error"] ** 2 + b["standard_error"] ** 2)
        low, high = delta - half, delta + half
        out["delta_interval"] = {"level": level, "low": low, "high": high,
                                 "method": "normal approximation of the difference"}
        out["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    return out


def circuit_ising_energy(counts: dict[str, StrictInt],
                         terms: list[dict[str, Any]],
                         cvar_alpha: StrictFloat | StrictInt | None = None) -> dict[str, Any]:
    """Mean Ising/MaxCut-style energy of a measured histogram, no circuit run.

    ``terms`` is a list of ``{"qubits": [...], "weight": number}``; each shot scores
    ``sum(weight * z)`` where ``z`` is +1 for an even number of ones among the term's qubits
    and -1 for odd (``circuit_parity`` convention, so ``[i, j]`` is a ZZ coupling).
    Returns the mean energy, its standard error (sample std / sqrt(total)) and the
    lowest and highest energy seen with their counts. Optional ``cvar_alpha`` in (0, 1]
    adds ``cvar``: the mean energy of the lowest ``alpha`` fraction of shots (conditional
    value at risk, used to score variational minimisation); 1 gives the mean.
    """
    width, hist, total = _histogram("counts", counts)
    if cvar_alpha is not None and (type(cvar_alpha) not in (int, float)
                                   or not isclose(cvar_alpha, cvar_alpha)
                                   or not 0 < cvar_alpha <= 1):
        raise ValueError("cvar_alpha must be a number greater than 0 and at most 1")
    if not isinstance(terms, list) or not 1 <= len(terms) <= 64:
        raise ValueError("terms must be a list of one to 64 objects")
    parsed = []
    for term in terms:
        if not isinstance(term, dict) or set(term) != {"qubits", "weight"}:
            raise ValueError("each term needs exactly the keys qubits and weight")
        qs, w = term["qubits"], term["weight"]
        if not isinstance(qs, list) or not 1 <= len(qs) <= width:
            raise ValueError("term qubits must be a list of one to width indices")
        if any(type(q) is not int or not 0 <= q < width for q in qs):
            raise ValueError(f"term qubits must be integers from 0 to {width - 1}")
        if len(set(qs)) != len(qs):
            raise ValueError("term qubits must be distinct")
        if type(w) not in (int, float) or not isclose(w, w) or abs(w) > 1e9:
            raise ValueError("term weight must be a finite number with |weight| <= 1e9")
        parsed.append((sorted(qs), float(w)))
    energies = {}
    for s, v in hist.items():
        energies[s] = fsum(w * (1 if sum(s[width - 1 - q] == "1" for q in qs) % 2 == 0 else -1)
                           for qs, w in parsed)
    mean = fsum(energies[s] * v for s, v in hist.items()) / total
    var = fsum(v * (energies[s] - mean) ** 2 for s, v in hist.items()) / total
    low, high = min(energies.values()), max(energies.values())
    extra = {}
    if cvar_alpha is not None:
        budget = Fraction(repr(float(cvar_alpha))) * total
        taken, parts = Fraction(0), []
        for state, v in sorted(hist.items(), key=lambda kv: (energies[kv[0]], kv[0])):
            use = min(Fraction(v), budget - taken)
            if use <= 0:
                break
            parts.append(energies[state] * float(use))
            taken += use
        extra = {"cvar": {"alpha": float(cvar_alpha), "shots_used": float(taken),
                          "energy": fsum(parts) / float(taken)}}
    return {**extra, "schema_version": 1, "total": total, "mean_energy": mean,
            "standard_error": sqrt(var / total),
            "lowest": {"energy": low, "count": sum(v for s, v in hist.items() if energies[s] == low)},
            "highest": {"energy": high, "count": sum(v for s, v in hist.items() if energies[s] == high)},
            "convention": "each term adds weight * (+1 for an even number of ones among its "
                          "qubits, -1 for odd); qubit zero is the rightmost bit",
            "note": "Descriptive statistic of one sample; no circuit was run."}


def circuit_compare_ising_energy(first: dict[str, StrictInt], second: dict[str, StrictInt],
                                 terms: list[dict[str, Any]],
                                 level: str | None = None) -> dict[str, Any]:
    """Change in mean Ising/MaxCut energy between two measured histograms, no circuit run.

    Reuses ``circuit_ising_energy`` on each sample (each normalised by its own total) with
    the same ``terms`` and returns both mean energies, their standard errors and the signed
    delta ``second - first``. Widths must match. Descriptive of the samples only; it does not
    infer physical equivalence or hardware improvement.

    With ``level`` ("0.90", "0.95" or "0.99") it also adds ``delta_interval`` (normal interval
    of the delta from the two standard errors) and ``verdict``: "differs" when the interval
    excludes 0, otherwise "inconclusive". Never "equal": a wide interval proves nothing.
    """
    if level is not None and level not in _WILSON_Z:
        raise ValueError('level must be null or one of "0.90", "0.95", "0.99"')
    a = circuit_ising_energy(first, terms)
    b = circuit_ising_energy(second, terms)
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    out = {"schema_version": 1, "first_total": a["total"], "second_total": b["total"],
           "first_mean_energy": a["mean_energy"], "second_mean_energy": b["mean_energy"],
           "first_standard_error": a["standard_error"],
           "second_standard_error": b["standard_error"],
           "delta_mean_energy": b["mean_energy"] - a["mean_energy"],
           "convention": a["convention"],
           "note": "Descriptive comparison of two samples; no circuit was run."}
    if level is not None:
        delta = out["delta_mean_energy"]
        half = _WILSON_Z[level] * sqrt(a["standard_error"] ** 2 + b["standard_error"] ** 2)
        low, high = delta - half, delta + half
        out["delta_interval"] = {"level": level, "low": low, "high": high,
                                 "method": "normal approximation of the difference"}
        out["verdict"] = "differs" if low > 0 or high < 0 else "inconclusive"
    return out


def circuit_confidence(counts: dict[str, StrictInt], level: str = "0.95") -> dict[str, Any]:
    """Wilson score interval of each outcome probability in a measured histogram, no circuit run.

    ``level`` is one of "0.90", "0.95", "0.99" (normal quantile of the two-sided interval).
    Shows how much sampling noise a count carries, so a difference between two histograms
    can be judged against it. States are listed in ascending bitstring order. The interval
    describes sampling of this sample only; it says nothing about hardware or the circuit.
    """
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    width, hist, total = _histogram("counts", counts)
    z = _WILSON_Z[level]
    z2 = z * z
    outcomes = {}
    for state in sorted(hist):
        p = hist[state] / total
        denominator = 1 + z2 / total
        center = (p + z2 / (2 * total)) / denominator
        half = z * (p * (1 - p) / total + z2 / (4 * total * total)) ** 0.5 / denominator
        outcomes[state] = {"count": hist[state], "probability": p,
                           # the Wilson bounds are exactly 0 / 1 at k=0 / k=n; avoid float residue
                           "low": 0.0 if hist[state] == 0 else max(0.0, center - half),
                           "high": 1.0 if hist[state] == total else min(1.0, center + half)}
    return {"schema_version": 1, "level": level, "total": total, "width": width,
            "method": "Wilson score interval", "outcomes": outcomes,
            "bit_order": "Qubit zero on the right",
            "note": "Sampling uncertainty of one sample only; no circuit was run."}


def circuit_shots_needed(margin: StrictFloat | StrictInt, level: str = "0.95",
                         probability: StrictFloat | StrictInt | None = None) -> dict[str, Any]:
    """Shots needed so a probability estimate has a normal-approximation half-width <= margin.

    ``margin`` is in (0, 0.5]. ``probability`` (0 to 1) is the expected value of the outcome;
    without it the worst case 0.5 is used. ``level`` as in circuit_confidence. Planning aid
    only: no circuit is run, and the result may exceed the local 4096-shot limit (flagged).
    """
    from math import ceil
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    for name, value in (("margin", margin), ("probability", probability)):
        if value is None and name == "probability":
            continue
        if type(value) not in (int, float) or value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"{name} must be a finite number")
    if not 0 < margin <= 0.5:
        raise ValueError("margin must be in (0, 0.5]")
    if probability is not None and not 0 <= probability <= 1:
        raise ValueError("probability must be in [0, 1]")
    p = 0.5 if probability is None else float(probability)
    z = _WILSON_Z[level]
    # the epsilon guards float residue (z*z*p*(1-p)/margin**2 can land just above an integer)
    shots = max(1, ceil(z * z * p * (1 - p) / (margin * margin) - 1e-9))
    limit = 4096
    return {"schema_version": 1, "level": level, "margin": float(margin), "probability": p,
            "worst_case": probability is None, "shots_needed": shots,
            "local_shot_limit": limit, "within_local_limit": shots <= limit,
            "method": "n = ceil(z^2 p (1-p) / margin^2), normal approximation",
            "note": "Planning aid for one outcome probability; no circuit was run. The "
                    "approximation is poor for p near 0 or 1."}


def _chi2_sf(x, df):
    """Upper tail of the chi-square law, Q(df/2, x/2), by series or continued fraction."""
    from math import exp, lgamma, log
    a, x = df / 2.0, x / 2.0
    if x <= 0:
        return 1.0
    prefix = exp(-x + a * log(x) - lgamma(a))
    if x < a + 1:  # series for the lower tail P
        term = total = 1.0 / a
        n = a
        for _ in range(10000):
            n += 1
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-16:
                break
        return max(0.0, min(1.0, 1.0 - prefix * total))
    tiny = 1e-300  # modified Lentz continued fraction for Q
    b = x + 1 - a
    c, d = 1 / tiny, 1 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-16:
            break
    return max(0.0, min(1.0, prefix * h))


def circuit_significance(first: dict[str, StrictInt], second: dict[str, StrictInt],
                         level: str = "0.95",
                         margin: StrictFloat | StrictInt | None = None,
                         top: StrictInt | None = None) -> dict[str, Any]:
    """Chi-square test of homogeneity between two measured histograms, no circuit run.

    Optional ``top`` (1 to 256) adds ``largest_contributions``: the states that add most to the
    statistic (ties: smallest bitstring), each with its counts, expected counts and share of the
    statistic, so a significant result shows where the samples differ. Descriptive only.

    Optional ``margin`` in (0, 0.5] adds ``sample_size_check``: whether each sample has at
    least the worst-case shots (circuit_shots_needed) for that half-width at ``level``.

    Tells whether the difference between the two samples exceeds what sampling noise
    alone would produce (null: both come from the same outcome distribution). States with
    no counts in either sample are ignored. ``level`` is "0.90", "0.95" or "0.99"; the test
    is significant when p-value < 1 - level. Statistical description of two samples only:
    it does not show physical equivalence, a hardware improvement or its cause.
    """
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    if top is not None and (type(top) is not int or not 1 <= top <= 256):
        raise ValueError("top must be an integer from 1 to 256")
    n1, a, total_a = _histogram("first", first)
    n2, b, total_b = _histogram("second", second)
    if n1 != n2:
        raise ValueError("Both histograms must have the same bitstring width")
    size_check = None
    if margin is not None:
        needed = circuit_shots_needed(margin, level)["shots_needed"]
        size_check = {"margin": float(margin), "shots_needed_each": needed,
                      "first_sufficient": total_a >= needed,
                      "second_sufficient": total_b >= needed,
                      "basis": "worst case p = 0.5, normal approximation"}
    states = sorted(s for s in a.keys() | b.keys() if a.get(s, 0) + b.get(s, 0) > 0)
    grand = total_a + total_b
    statistic = 0.0
    smallest = None
    rows = []
    for state in states:
        pooled = a.get(state, 0) + b.get(state, 0)
        part = 0.0
        exp_pair = []
        for observed, total in ((a.get(state, 0), total_a), (b.get(state, 0), total_b)):
            expected = pooled * total / grand
            part += (observed - expected) ** 2 / expected
            exp_pair.append(expected)
            smallest = expected if smallest is None else min(smallest, expected)
        statistic += part
        rows.append((state, part, exp_pair))
    df = len(states) - 1
    p_value = 1.0 if df == 0 else _chi2_sf(statistic, df)
    alpha = round(1 - float(level), 2)
    extra = {} if size_check is None else {"sample_size_check": size_check}
    if top is not None:
        rows.sort(key=lambda r: (-r[1], r[0]))
        extra["largest_contributions"] = [
            {"state": s, "first_count": a.get(s, 0), "second_count": b.get(s, 0),
             "first_expected": e[0], "second_expected": e[1], "contribution": part,
             "share": part / statistic if statistic > 0 else 0.0}
            for s, part, e in rows[:top] if part > 0]
    return {**extra, "schema_version": 1, "level": level, "alpha": alpha, "qubits": n1,
            "totals": {"first": total_a, "second": total_b}, "method": "Pearson chi-square test "
            "of homogeneity", "statistic": statistic, "degrees_of_freedom": df,
            "p_value": p_value, "significant": df > 0 and p_value < alpha,
            "approximation_reliable": smallest is not None and smallest >= 5,
            "bit_order": "Qubit zero on the right",
            "note": "Statistical difference between two samples only; the chi-square "
                    "approximation is unreliable when approximation_reliable is false. It "
                    "does not show physical equivalence or hardware improvement."}


def circuit_homogeneity(histograms: list[dict[str, StrictInt]],
                        level: str = "0.95", top: StrictInt | None = None) -> dict[str, Any]:
    """Chi-square test that 2 to 16 repeated runs share one outcome distribution, no run.

    Use it before ``circuit_merge_counts``: it says whether the runs differ by more than
    sampling noise. ``run_contributions`` gives each run's share of the statistic (index
    order) so an odd run can be spotted. States with no counts in any run are ignored.
    Optional ``top`` (1 to 256) adds ``largest_contributions``: the states adding most to the
    statistic (ties: smallest bitstring) with their count in each run and their share.
    Statistical description only; it does not show that the runs used the same circuit.
    """
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    if top is not None and (type(top) is not int or not 1 <= top <= 256):
        raise ValueError("top must be an integer from 1 to 256")
    if not isinstance(histograms, list) or not 2 <= len(histograms) <= MAX_MERGE:
        raise ValueError(f"histograms must be a list of 2 to {MAX_MERGE} count objects")
    runs, totals, width = [], [], None
    for index, hist in enumerate(histograms):
        n, counts, total = _histogram(f"histograms[{index}]", hist)
        if width is not None and n != width:
            raise ValueError("All histograms must have the same bitstring width")
        width = n
        runs.append(counts)
        totals.append(total)
    grand = sum(totals)
    if grand > MAX_TOTAL:
        raise ValueError(f"pooled total must not exceed {MAX_TOTAL}")
    states = sorted({s for r in runs for s, v in r.items() if v > 0})
    contributions = [0.0] * len(runs)
    smallest = None
    state_parts = []
    for state in states:
        pooled = sum(r.get(state, 0) for r in runs)
        part = 0.0
        for i, run in enumerate(runs):
            expected = pooled * totals[i] / grand
            term = (run.get(state, 0) - expected) ** 2 / expected
            contributions[i] += term
            part += term
            smallest = expected if smallest is None else min(smallest, expected)
        state_parts.append((state, part))
    statistic = fsum(contributions)
    extra = {}
    if top is not None:
        state_parts.sort(key=lambda r: (-r[1], r[0]))
        extra["largest_contributions"] = [
            {"state": s, "counts": [r.get(s, 0) for r in runs], "contribution": part,
             "share": part / statistic if statistic > 0 else 0.0}
            for s, part in state_parts[:top] if part > 0]
    df = (len(states) - 1) * (len(runs) - 1)
    p_value = 1.0 if df == 0 else _chi2_sf(statistic, df)
    alpha = round(1 - float(level), 2)
    return {**extra, "schema_version": 1, "level": level, "alpha": alpha, "qubits": width,
            "inputs": len(runs), "totals": totals, "method": "Pearson chi-square test of "
            "homogeneity across runs", "statistic": statistic, "degrees_of_freedom": df,
            "p_value": p_value, "homogeneous": not (df > 0 and p_value < alpha),
            "run_contributions": contributions,
            "approximation_reliable": smallest is not None and smallest >= 5,
            "bit_order": "Qubit zero on the right",
            "note": "Statistical check of repeated samples only; not evidence that the runs "
                    "measured the same circuit. The chi-square approximation is unreliable "
                    "when approximation_reliable is false."}


def circuit_independence(counts: dict[str, StrictInt], qubit_a: StrictInt, qubit_b: StrictInt,
                         level: str = "0.95", cells: StrictBool = False) -> dict[str, Any]:
    """Chi-square test that two qubits are independent in one measured histogram, no run.

    ``circuit_correlation`` gives the covariance of the sample; this says whether it is larger
    than sampling noise (2x2 table, 1 degree of freedom). If either qubit is constant in the
    sample the table is degenerate: statistic 0, 0 degrees of freedom, ``independent`` true.
    With ``cells`` true, ``cell_contributions`` lists the four joint states (qubit_b then
    qubit_a, ascending) with observed, expected and their share of the statistic (empty when
    degenerate). Statistical description only; it does not show entanglement or a physical cause.
    """
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    if type(cells) is not bool:
        raise ValueError("cells must be true or false")
    width, hist, total = _histogram("counts", counts)
    for name, q in (("qubit_a", qubit_a), ("qubit_b", qubit_b)):
        if type(q) is not int or not 0 <= q < width:
            raise ValueError(f"{name} must be an integer from 0 to {width - 1}")
    if qubit_a == qubit_b:
        raise ValueError("qubit_a and qubit_b must be different")
    joint = {"00": 0, "01": 0, "10": 0, "11": 0}
    for state, value in hist.items():
        joint[state[width - 1 - qubit_b] + state[width - 1 - qubit_a]] += value
    rows = {b: joint[b + "0"] + joint[b + "1"] for b in "01"}
    cols = {a: joint["0" + a] + joint["1" + a] for a in "01"}
    degenerate = 0 in rows.values() or 0 in cols.values()
    statistic, smallest = 0.0, None
    cell_rows = []
    if not degenerate:
        parts = []
        for b in "01":
            for a in "01":
                expected = rows[b] * cols[a] / total
                parts.append((joint[b + a] - expected) ** 2 / expected)
                cell_rows.append((b + a, expected, parts[-1]))
                smallest = expected if smallest is None else min(smallest, expected)
        statistic = fsum(parts)
    extra = {}
    if cells:
        extra["cell_contributions"] = [
            {"state": s, "observed": joint[s], "expected": e, "contribution": part,
             "share": part / statistic if statistic > 0 else 0.0}
            for s, e, part in cell_rows]
    df = 0 if degenerate else 1
    p_value = 1.0 if df == 0 else _chi2_sf(statistic, df)
    alpha = round(1 - float(level), 2)
    return {**extra, "schema_version": 1, "level": level, "alpha": alpha, "qubits": {"a": qubit_a,
            "b": qubit_b}, "total": total, "joint_counts": joint, "method": "Pearson "
            "chi-square test of independence (2x2)", "statistic": statistic,
            "degrees_of_freedom": df, "p_value": p_value,
            "independent": not (df > 0 and p_value < alpha),
            "approximation_reliable": smallest is not None and smallest >= 5,
            "bit_order": "Joint states written qubit_b then qubit_a",
            "note": "Statistical check of one sample only; not evidence of entanglement. The "
                    "chi-square approximation is unreliable when approximation_reliable is "
                    "false."}


def circuit_compare_independence(first: dict[str, StrictInt], second: dict[str, StrictInt],
                                 qubit_a: StrictInt, qubit_b: StrictInt,
                                 level: str = "0.95", cells: StrictBool = False) -> dict[str, Any]:
    """Whether the dependence between two qubits changed between two measured histograms.

    Reuses ``circuit_independence`` on each sample (own total, same level) and returns both
    chi-square statistics and p-values, the signed ``delta_statistic`` (second - first) and
    whether the independence verdict differs. Widths must match. With ``cells`` true,
    ``cell_changes`` lists the four joint states (qubit_b then qubit_a) with each sample's
    contribution to its statistic and the signed ``delta_contribution`` (empty if either
    table is degenerate). Statistical description of the two samples only; no circuit was
    run, and it does not show entanglement, physical equivalence or hardware improvement.
    """
    a = circuit_independence(first, qubit_a, qubit_b, level, cells)
    b = circuit_independence(second, qubit_a, qubit_b, level, cells)
    if _histogram("first", first)[0] != _histogram("second", second)[0]:
        raise ValueError("first and second must have the same bit width")
    extra = {}
    if cells:
        ra, rb = a["cell_contributions"], b["cell_contributions"]
        extra["cell_changes"] = [
            {"state": x["state"], "first_contribution": x["contribution"],
             "second_contribution": y["contribution"],
             "delta_contribution": y["contribution"] - x["contribution"]}
            for x, y in zip(ra, rb)] if ra and rb else []
    return {**extra, "schema_version": 1, "level": level, "alpha": a["alpha"], "qubits": a["qubits"],
            "first_total": a["total"], "second_total": b["total"],
            "first_statistic": a["statistic"], "second_statistic": b["statistic"],
            "delta_statistic": b["statistic"] - a["statistic"],
            "first_p_value": a["p_value"], "second_p_value": b["p_value"],
            "first_independent": a["independent"], "second_independent": b["independent"],
            "verdict_changed": a["independent"] != b["independent"],
            "first_approximation_reliable": a["approximation_reliable"],
            "second_approximation_reliable": b["approximation_reliable"],
            "note": "Descriptive comparison of two samples; no circuit was run. The statistic "
                    "grows with sample size, so compare verdicts and p-values, not raw "
                    "statistics, when totals differ."}


def circuit_chsh(ab: dict[str, StrictInt], ab_prime: dict[str, StrictInt],
                a_prime_b: dict[str, StrictInt], a_prime_b_prime: dict[str, StrictInt],
                qubit_a: StrictInt = 0, qubit_b: StrictInt = 1,
                level: str = "0.95") -> dict[str, Any]:
    """CHSH value S from four measured histograms (one per setting pair), no circuit run.

    ``level`` ("0.90", "0.95" or "0.99") sets the two-sided normal interval S +/- z*SE and
    ``violation_significant``: true only when |S| - z*SE is above 2 (whole interval beyond the
    classical bound). Normal approximation; it assumes independent shots.

    For each histogram the correlator is E = P(bits equal) - P(bits differ) over ``qubit_a`` and
    ``qubit_b``; S = E(ab) - E(ab') + E(a'b) + E(a'b'). Local-realist models give |S| <= 2 and
    quantum states reach at most 2*sqrt(2). The standard error assumes independent shots.
    Descriptive only: the caller must have measured the right bases; nothing is checked about
    them, and a value above 2 is not a hardware or physical claim.
    """
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    named = (("ab", ab), ("ab_prime", ab_prime), ("a_prime_b", a_prime_b),
             ("a_prime_b_prime", a_prime_b_prime))
    parsed = [(name,) + _histogram(name, hist) for name, hist in named]
    width = parsed[0][1]
    if any(item[1] != width for item in parsed):
        raise ValueError("All histograms must have the same bitstring width")
    for label, q in (("qubit_a", qubit_a), ("qubit_b", qubit_b)):
        if type(q) is not int or not 0 <= q < width:
            raise ValueError(f"{label} must be an integer from 0 to {width - 1}")
    if qubit_a == qubit_b:
        raise ValueError("qubit_a and qubit_b must be different")
    correlators, variances = {}, []
    for name, _, hist, total in parsed:
        diff = sum((1 if state[width - 1 - qubit_a] == state[width - 1 - qubit_b] else -1) * v
                   for state, v in hist.items())
        e = Fraction(diff, total)
        correlators[name] = {"value": float(e), "total": total}
        variances.append((1 - float(e) ** 2) / total)
    e = [correlators[n]["value"] for n, *_ in parsed]
    s = e[0] - e[1] + e[2] + e[3]
    stderr = sqrt(fsum(variances))
    margin = abs(s) - 2.0
    totals = [item[3] for item in parsed]
    ratio = max(totals) / min(totals)
    # Shots per setting (equal split) that would make |S| - z*SE > 2 if these correlators held.
    unit = fsum(1 - float(v["value"]) ** 2 for v in correlators.values())
    if margin <= 0:
        needed = None
    else:
        needed = max(1, floor((_WILSON_Z[level] ** 2) * unit / margin ** 2) + 1)
    # Extra shots each setting still lacks to reach ``needed`` (0 when it already has enough).
    missing = (None if needed is None else
               {name: max(0, needed - v["total"]) for name, v in correlators.items()})
    return {"schema_version": 1, "qubits": {"a": qubit_a, "b": qubit_b}, "correlators": correlators,
            "shots_per_setting_for_significance": needed,
            "additional_shots_per_setting": missing,
            "totals": {"smallest": min(totals), "largest": max(totals), "ratio": ratio,
                       "comparable": ratio <= 2.0,
                       "note": "comparable means the largest shot total is at most twice the "
                               "smallest; a wider gap makes the four terms very unequally precise"},
            "s": s, "standard_error": stderr, "level": level,
            "confidence_interval": [s - _WILSON_Z[level] * stderr, s + _WILSON_Z[level] * stderr],
            "violation_significant": abs(s) - _WILSON_Z[level] * stderr > 2.0,
            "classical_bound": 2.0,
            "tsirelson_bound": 2 * sqrt(2), "exceeds_classical_bound": margin > 0,
            "standard_errors_beyond_bound": margin / stderr if stderr > 0 else None,
            "exceeds_tsirelson_bound": abs(s) > 2 * sqrt(2),
            "standard_errors_beyond_tsirelson":
                (abs(s) - 2 * sqrt(2)) / stderr if stderr > 0 else None,
            "tsirelson_note": "A value beyond the Tsirelson bound cannot come from quantum "
                              "states; with the given histograms it points to a wrong setting "
                              "pairing, mislabelled bits, or a statistical fluctuation (see "
                              "standard_errors_beyond_tsirelson). Negative means inside the bound.",
            "bit_order": "Qubit zero on the right",
            "note": "S = E(ab) - E(ab') + E(a'b) + E(a'b'). Descriptive of the four given "
                    "histograms only; the measurement bases are not checked and this is not a "
                    "hardware or physical claim. No circuit was run."}


_CHSH_SETTINGS = ("ab", "ab_prime", "a_prime_b", "a_prime_b_prime")


def circuit_compare_chsh(first: dict[str, dict[str, StrictInt]],
                         second: dict[str, dict[str, StrictInt]],
                         qubit_a: StrictInt = 0, qubit_b: StrictInt = 1,
                         level: str = "0.95") -> dict[str, Any]:
    """Change in the CHSH value S between two already measured sets of four histograms.

    ``first`` and ``second`` are objects with exactly the keys ``ab``, ``ab_prime``,
    ``a_prime_b`` and ``a_prime_b_prime``, each a measured histogram as in ``circuit_chsh``.
    Reuses ``circuit_chsh`` on each set (same qubits and level) and returns both S values,
    standard errors, significance flags, the signed ``delta_s`` (second - first) and whether
    the significance verdict changed. Descriptive of the two samples only; no circuit was run
    and the measurement bases are not checked, so it is not a hardware or physical claim.
    """
    results = []
    for label, sets in (("first", first), ("second", second)):
        if not isinstance(sets, dict) or set(sets) != set(_CHSH_SETTINGS):
            raise ValueError(f"{label} must have exactly the keys {', '.join(_CHSH_SETTINGS)}")
        results.append(circuit_chsh(*(sets[name] for name in _CHSH_SETTINGS),
                                    qubit_a=qubit_a, qubit_b=qubit_b, level=level))
    a, b = results
    return {"schema_version": 1, "level": level, "qubits": a["qubits"],
            "first_s": a["s"], "second_s": b["s"], "delta_s": b["s"] - a["s"],
            "first_standard_error": a["standard_error"],
            "second_standard_error": b["standard_error"],
            "first_exceeds_classical_bound": a["exceeds_classical_bound"],
            "second_exceeds_classical_bound": b["exceeds_classical_bound"],
            "first_violation_significant": a["violation_significant"],
            "second_violation_significant": b["violation_significant"],
            "verdict_changed": a["violation_significant"] != b["violation_significant"],
            "first_exceeds_tsirelson_bound": a["exceeds_tsirelson_bound"],
            "second_exceeds_tsirelson_bound": b["exceeds_tsirelson_bound"],
            "bit_order": "Qubit zero on the right",
            "note": "Descriptive comparison of two measured sets; no circuit was run. The "
                    "measurement bases are not checked; not a hardware or physical claim."}


_CHSH_ALICE ={"a": [], "a_prime": ["h"]}
# Gate sequences in application order. Each one maps the measured Z axis onto cos(t)Z + sin(t)X.
_CHSH_BOB = {"b": ["s", "h", "t", "h"],                # t = pi/4: (Z + X)/sqrt(2)
             "b_prime": ["s", "h", "s", "t", "h"]}     # t = 3pi/4: (X - Z)/sqrt(2)


def circuit_chsh_circuits(shots: StrictInt = 1024, seed: StrictInt = 0) -> dict[str, Any]:
    """Build the four Bell-pair circuits whose histograms feed ``circuit_chsh``.

    Returns ``settings`` with one ready-to-simulate request per ``circuit_chsh`` argument
    (``ab``, ``ab_prime``, ``a_prime_b``, ``a_prime_b_prime``). Each prepares (|00> + |11>)/sqrt(2)
    on qubits 0 (Alice) and 1 (Bob); Alice measures Z (a) or X (a'), Bob measures (Z + X)/sqrt(2)
    (b) or (X - Z)/sqrt(2) (b'). Ideal S is 2*sqrt(2) with the signs of ``circuit_chsh``. Seeds are
    ``seed`` .. ``seed + 3``. Nothing is simulated here; run each request with ``circuit_simulate``
    and pass the four counts to ``circuit_chsh``. Local simulation only, no hardware claim.
    """
    for label, value, low, high in (("shots", shots, 1, 4096), ("seed", seed, 0, 2**32 - 5)):
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{label} must be an integer in [{low}, {high}]")
    settings = {}
    for index, (key, alice, bob) in enumerate((
            ("ab", "a", "b"), ("ab_prime", "a", "b_prime"),
            ("a_prime_b", "a_prime", "b"), ("a_prime_b_prime", "a_prime", "b_prime"))):
        gates = [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]}]
        gates += [{"gate": g, "qubits": [0]} for g in _CHSH_ALICE[alice]]
        gates += [{"gate": g, "qubits": [1]} for g in _CHSH_BOB[bob]]
        request = {"schema_version": 1, "qubits": 2, "shots": shots, "seed": seed + index,
                   "readout_error": 0.0, "gates": gates}
        circuits.prepare(request)
        settings[key] = request
    return {"schema_version": 1, "settings": settings, "bit_order": "Qubit zero on the right",
            "observables": {"a": "Z", "a_prime": "X", "b": "(Z+X)/sqrt(2)",
                            "b_prime": "(X-Z)/sqrt(2)"},
            "ideal_s": 2 * sqrt(2),
            "note": "Run each request with circuit_simulate, then pass the four counts to "
                    "circuit_chsh. Local ideal simulation; not a hardware or physical claim."}


def _chsh_noise_requests(shots, seed, readout_error, readout_error_one=None):
    """Return the ideal and readout-noisy CHSH requests (same seeds, shots and gates)."""
    if (type(readout_error) not in (int, float) or isinstance(readout_error, bool)
            or not 0 < readout_error <= 0.5):
        raise ValueError("readout_error must be a number in (0, 0.5]")
    if readout_error_one is not None and (
            type(readout_error_one) not in (int, float)
            or not 0 <= readout_error_one <= 0.5):
        raise ValueError("readout_error_one must be a number in [0, 0.5]")
    ideal = circuit_chsh_circuits(shots, seed)["settings"]
    noisy = {key: {**request, "readout_error": float(readout_error),
                   **({"readout_error_one": float(readout_error_one)}
                      if readout_error_one is not None else {})}
             for key, request in ideal.items()}
    for request in noisy.values():
        circuits.prepare(request)
    return ideal, noisy


def _chsh_noise_report(ideal_counts, noisy_counts, readout_error, level,
                       readout_error_one=None):
    ideal = circuit_chsh(**ideal_counts, level=level)
    noisy = circuit_chsh(**noisy_counts, level=level)

    def brief(report):
        keys = ("s", "standard_error", "confidence_interval", "violation_significant",
                "exceeds_classical_bound")
        return {**{k: report[k] for k in keys},
                "correlators": {n: c["value"] for n, c in report["correlators"].items()}}
    p = float(readout_error)
    q = p if readout_error_one is None else float(readout_error_one)
    # Per qubit E[s_read] = (1-p-q) E[s] + (q-p); Bell marginals are zero, so each
    # correlator becomes a^2 E + d^2 and S = e0 - e1 + e2 + e3 gains 2 d^2.
    attenuation = (1 - p - q) ** 2
    offset = 2 * (q - p) ** 2
    extra = {} if readout_error_one is None else {"readout_error_one": q,
                                                  "correlator_offset": (q - p) ** 2}
    return {"schema_version": 1, "readout_error": p, **extra, "level": level,
            "ideal": brief(ideal), "noisy": brief(noisy),
            "s_change": noisy["s"] - ideal["s"],
            "expected_noisy_s": 2 * sqrt(2) * attenuation + offset,
            "correlator_attenuation": attenuation,
            "classical_bound": 2.0, "bit_order": "Qubit zero on the right",
            "note": "Same four CHSH circuits and seeds simulated ideally and with symmetric "
                    "readout bit flips on both qubits; each correlator shrinks by about "
                    "(1 - 2p)^2, so expected_noisy_s = 2*sqrt(2)*(1 - 2p)^2 is an analytic "
                    "reference for a large sample, not a measurement. Local simulation only; "
                    "not a hardware claim."}


def _chsh_check_correction(correct_readout, readout_error, readout_error_one):
    if not isinstance(correct_readout, bool):
        raise ValueError("correct_readout must be true or false")
    if correct_readout and (readout_error >= 0.5
                            or (readout_error_one is not None and readout_error_one >= 0.5)):
        raise ValueError("correct_readout needs readout errors below 0.5")


def _chsh_corrected(noisy_counts, readout_error, readout_error_one, report):
    """Undo the known readout flip on each noisy histogram and recompute S (unclipped)."""
    values = {}
    for name, counts in noisy_counts.items():
        fixed = circuit_readout_correct(counts, readout_error,
                                        readout_error_one=readout_error_one)["corrected"]
        values[name] = fsum((1 if state[0] == state[1] else -1) * v
                            for state, v in fixed.items())
    s = values["ab"] - values["ab_prime"] + values["a_prime_b"] + values["a_prime_b_prime"]
    report["corrected"] = {"correlators": values, "s": s, "ideal_s": 2 * sqrt(2),
                           "s_error_vs_ideal": s - 2 * sqrt(2),
                           "note": "Matrix-inverse readout correction of each noisy histogram "
                                   "with the known flip probabilities; unclipped, so it can "
                                   "exceed 2*sqrt(2) by statistical noise. Local simulation."}
    return report


def circuit_chsh_noise(readout_error: float, shots: StrictInt = 1024, seed: StrictInt = 0,
                       level: str = "0.95",
                       readout_error_one: float | None = None,
                       correct_readout: StrictBool = False) -> dict[str, Any]:
    """Simulate the four CHSH circuits ideally and with readout noise and compare S.

    Runs the ``circuit_chsh_circuits`` settings twice (same seeds, shots 1 to 4096): with no
    noise and with symmetric readout flips of probability ``readout_error`` (above 0, up to
    0.5). Returns both ``circuit_chsh`` summaries, ``s_change`` and the analytic
    ``expected_noisy_s``. Optional ``readout_error_one`` (0 to 0.5) makes the flip asymmetric:
    P(read 0 | true 1), with ``readout_error`` as P(read 1 | true 0); the reference becomes
    2*sqrt(2)*(1-p-q)^2 + 2*(q-p)^2. Local simulation only; no hardware claim."""
    if level not in _WILSON_Z:
        raise ValueError('level must be one of "0.90", "0.95", "0.99"')
    ideal, noisy = _chsh_noise_requests(shots, seed, readout_error, readout_error_one)
    _chsh_check_correction(correct_readout, readout_error, readout_error_one)
    first = {k: circuit_simulate(r)["counts"] for k, r in ideal.items()}
    second = {k: circuit_simulate(r)["counts"] for k, r in noisy.items()}
    report = _chsh_noise_report(first, second, readout_error, level, readout_error_one)
    if correct_readout:
        _chsh_corrected(second, readout_error, readout_error_one, report)
    return report


def _noise_requests(request, readout_error, readout_error_one=None, by_qubit=None,
                    one_by_qubit=None):
    """Return the ideal and noisy requests (same seed, shots and gates) after validation.

    ``readout_error_one`` (optional, [0, 0.5]) makes the simulated flip asymmetric: it is
    P(read 0 | true 1) and ``readout_error`` stays P(read 1 | true 0)."""
    if not isinstance(request, dict):
        raise ValueError("request must be a circuit object")
    if (type(readout_error) not in (int, float) or isinstance(readout_error, bool)
            or not 0 < readout_error <= 0.5):
        raise ValueError("readout_error must be a number in (0, 0.5]")
    if readout_error_one is not None and (
            type(readout_error_one) not in (int, float)
            or not 0 <= readout_error_one <= 0.5):
        raise ValueError("readout_error_one must be a number in [0, 0.5]")
    if by_qubit is not None and readout_error_one is not None:
        raise ValueError("readout_error_by_qubit cannot be combined with readout_error_one")
    if one_by_qubit is not None and readout_error_one is not None:
        raise ValueError("readout_error_one_by_qubit cannot be combined with readout_error_one")
    base = {k: v for k, v in request.items()
            if k not in ("readout_error_one", "readout_error_by_qubit",
                         "readout_error_one_by_qubit")}
    ideal = {**base, "readout_error": 0.0}
    noisy = {**base, "readout_error": float(readout_error)}
    if readout_error_one is not None:
        noisy["readout_error_one"] = float(readout_error_one)
    if by_qubit is not None:  # per-qubit flips only on the noisy side; validated by prepare
        noisy["readout_error_by_qubit"] = by_qubit
    if one_by_qubit is not None:  # per-qubit P(read 0 | true 1); validated by prepare
        noisy["readout_error_one_by_qubit"] = one_by_qubit
    circuits.prepare(ideal)
    circuits.prepare(noisy)
    return ideal, noisy


def _check_correction(readout_error, correct_readout, nearest_valid=False,
                      readout_error_one=None, by_qubit=None, one_by_qubit=None):
    if correct_readout is True and isinstance(one_by_qubit, dict) and any(
            isinstance(v, (int, float)) and v >= 0.5 for v in one_by_qubit.values()):
        raise ValueError("correct_readout needs readout_error_one_by_qubit values below 0.5")
    if not isinstance(correct_readout, bool):
        raise ValueError("correct_readout must be true or false")
    if not isinstance(nearest_valid, bool):
        raise ValueError("nearest_valid must be true or false")
    if nearest_valid and not correct_readout:
        raise ValueError("nearest_valid needs correct_readout true")
    if correct_readout and isinstance(by_qubit, dict) and any(
            isinstance(v, (int, float)) and v >= 0.5 for v in by_qubit.values()):
        raise ValueError("correct_readout needs readout_error_by_qubit values below 0.5")
    if correct_readout and readout_error >= 0.5:
        raise ValueError("correct_readout needs readout_error below 0.5")
    if correct_readout and readout_error_one is not None and readout_error_one >= 0.5:
        raise ValueError("correct_readout needs readout_error_one below 0.5")


def _correction_report(ideal_counts, noisy_counts, readout_error, nearest_valid=False,
                       readout_error_one=None, by_qubit=None, one_by_qubit=None):
    fixed = circuit_readout_correct(noisy_counts, readout_error, nearest_valid,
                                    readout_error_one, by_qubit, one_by_qubit)
    total = sum(ideal_counts.values())

    def gap_to_ideal(dist):
        return max(abs(dist.get(s, 0.0) - ideal_counts.get(s, 0) / total)
                   for s in set(dist) | set(ideal_counts))

    report = {"corrected": fixed["corrected"], "negative_mass": fixed["negative_mass"],
              "max_abs_gap_to_ideal": gap_to_ideal(fixed["corrected"]),
              "note": "Noisy counts passed through circuit_readout_correct with the known "
                      "flip probability; the gap to the ideal sample is statistical."}
    if nearest_valid:
        report["valid_distribution"] = fixed["valid_distribution"]
        report["l1_adjustment"] = fixed["l1_adjustment"]
        report["max_abs_gap_valid_to_ideal"] = gap_to_ideal(fixed["valid_distribution"])
    return report


def _noise_report(ideal, noisy, ideal_result, noisy_result, top, energy_terms=None,
                  correct_readout=False, nearest_valid=False, cvar_alpha=None,
                  rank_states=False, benchmark=False, benchmark_level=None,
                  expected=None, expected_level=None, parity_qubits=None, parity_level=None,
                  entropy_qubits=None, entropy_level=None, mutual_information_qubits=None,
                  mutual_information_level=None, correlation_qubits=None,
                  correlation_level=None, marginal_qubits=None, marginal_level=None,
                  conditional=None, independence=None, summary=None,
                  sig=("0.95", None)):
    one = noisy.get("readout_error_one")
    ranking = None
    if rank_states:
        ranking = {"ideal": circuit_top_states(ideal_result["counts"], top),
                   "noisy": circuit_top_states(noisy_result["counts"], top),
                   "note": "Most frequent outcomes of each side, same ``top`` limit; "
                           "descriptive local simulation, no hardware claim"}
    energy = None
    if energy_terms is not None:
        first = circuit_ising_energy(ideal_result["counts"], energy_terms, cvar_alpha)
        second = circuit_ising_energy(noisy_result["counts"], energy_terms, cvar_alpha)
        energy = {"ideal": first, "noisy": second,
                  "difference": second["mean_energy"] - first["mean_energy"],
                  **({"cvar_difference": second["cvar"]["energy"] - first["cvar"]["energy"]}
                     if cvar_alpha is not None else {}),
                  "note": "noisy minus ideal mean energy with the same terms; descriptive "
                          "local simulation, no hardware claim"}
    comparison = circuit_compare_histograms(ideal_result["counts"], noisy_result["counts"], top)
    return {"schema_version": 1, "seed": ideal["seed"], "shots": ideal["shots"],
            "ideal": {"readout_error": 0.0, "counts": ideal_result["counts"]},
            "noisy": {"readout_error": noisy["readout_error"],
                      **({"readout_error_one": one} if one is not None else {}),
                      **({"readout_error_by_qubit": noisy["readout_error_by_qubit"]}
                         if "readout_error_by_qubit" in noisy else {}),
                      **({"readout_error_one_by_qubit": noisy["readout_error_one_by_qubit"]}
                         if "readout_error_one_by_qubit" in noisy else {}),
                      "counts": noisy_result["counts"]},
            "comparison": comparison,
            "significance": circuit_significance(ideal_result["counts"], noisy_result["counts"],
                                                 sig[0], None, sig[1]),
            "fidelity": circuit_fidelity(ideal_result["counts"], noisy_result["counts"]),
            "divergence": circuit_divergence(ideal_result["counts"], noisy_result["counts"]),
            "hamming_weight": circuit_compare_hamming_weight(ideal_result["counts"],
                                                             noisy_result["counts"]),
            **({"success_rate": circuit_compare_success_rate(
                ideal_result["counts"], noisy_result["counts"], expected, expected_level)}
               if expected is not None else {}),
            **({"parity": circuit_compare_parity(
                ideal_result["counts"], noisy_result["counts"], parity_qubits, parity_level)}
               if parity_qubits is not None else {}),
            **({"entropy": circuit_compare_entropy(
                ideal_result["counts"], noisy_result["counts"], entropy_qubits, entropy_level)}
               if entropy_qubits is not None else {}),
            **({"mutual_information": circuit_compare_mutual_information(
                ideal_result["counts"], noisy_result["counts"], *mutual_information_qubits,
                mutual_information_level)}
               if mutual_information_qubits is not None else {}),
            **({"correlation": circuit_compare_correlation(
                ideal_result["counts"], noisy_result["counts"], *correlation_qubits,
                correlation_level)}
               if correlation_qubits is not None else {}),
            **({"marginal": circuit_compare_marginal(
                ideal_result["counts"], noisy_result["counts"], marginal_qubits,
                marginal_level)}
               if marginal_qubits is not None else {}),
            **({"conditional": circuit_compare_conditional(
                ideal_result["counts"], noisy_result["counts"], *conditional)}
               if conditional is not None else {}),
            **({"independence": circuit_compare_independence(
                ideal_result["counts"], noisy_result["counts"], *independence)}
               if independence is not None else {}),
            **({"qubit_summary": circuit_compare_qubit_summary(
                ideal_result["counts"], noisy_result["counts"], summary[0])}
               if summary is not None else {}),
            **({"energy": energy} if energy is not None else {}),
            **({"state_ranking": ranking} if ranking is not None else {}),
            **({"benchmark": {"heavy_output": circuit_heavy_output(ideal_result["counts"],
                                                                   noisy_result["counts"],
                                                                   benchmark_level),
                              "linear_xeb": circuit_linear_xeb(ideal_result["counts"],
                                                               noisy_result["counts"],
                                                               benchmark_level),
                              "note": "Ideal side is the sampled ideal histogram of the same "
                                      "seed, not the exact distribution; descriptive local "
                                      "simulation, no hardware claim"}} if benchmark else {}),
            **({"readout_correction": _correction_report(
                ideal_result["counts"], noisy_result["counts"], noisy["readout_error"],
                nearest_valid, one, noisy.get("readout_error_by_qubit"),
                noisy.get("readout_error_one_by_qubit"))}
               if correct_readout else {}),
            "execution_kind": "local simulation",
            "note": "Same circuit and seed with and without simulated readout bit flips; "
                    "a descriptive local simulation, not a hardware measurement."}


def _check_benchmark_level(benchmark, benchmark_level):
    if type(benchmark) is not bool:
        raise ValueError("benchmark must be a boolean")
    if benchmark_level is not None:
        if not benchmark:
            raise ValueError("benchmark_level needs benchmark")
        if not isinstance(benchmark_level, str) or benchmark_level not in _WILSON_Z:
            raise ValueError('benchmark_level must be one of "0.90", "0.95", "0.99"')


def _check_expected(ideal, expected, expected_level):
    if expected is None:
        if expected_level is not None:
            raise ValueError("expected_level needs expected")
        return
    circuit_success_rate({"0" * ideal["qubits"]: 1}, expected, expected_level)


def _check_parity(ideal, parity_qubits, parity_level):
    if parity_qubits is None:
        if parity_level is not None:
            raise ValueError("parity_level needs parity_qubits")
        return
    circuit_compare_parity({"0" * ideal["qubits"]: 1}, {"0" * ideal["qubits"]: 1},
                           parity_qubits, parity_level)


def _check_mutual_information(ideal, qubits, level):
    if qubits is None:
        if level is not None:
            raise ValueError("mutual_information_level needs mutual_information_qubits")
        return
    if not isinstance(qubits, list) or len(qubits) != 2:
        raise ValueError("mutual_information_qubits must be a list of two qubit indices")
    zero = {"0" * ideal["qubits"]: 1}
    circuit_compare_mutual_information(zero, zero, qubits[0], qubits[1], level)


def _check_correlation(ideal, qubits, level):
    if qubits is None:
        if level is not None:
            raise ValueError("correlation_level needs correlation_qubits")
        return
    if not isinstance(qubits, list) or len(qubits) != 2:
        raise ValueError("correlation_qubits must be a list of two qubit indices")
    zero = {"0" * ideal["qubits"]: 1}
    circuit_compare_correlation(zero, zero, qubits[0], qubits[1], level)


def _check_marginal(ideal, qubits, level):
    if qubits is None:
        if level is not None:
            raise ValueError("marginal_level needs marginal_qubits")
        return
    zero = {"0" * ideal["qubits"]: 1}
    circuit_compare_marginal(zero, zero, qubits, level)


def _check_conditional(ideal, given_qubit, given_value, qubits, level):
    if given_qubit is None and given_value is None and qubits is None:
        if level is not None:
            raise ValueError("conditional_level needs the conditional_* parameters")
        return
    if given_qubit is None or given_value is None or qubits is None:
        raise ValueError("conditional_given_qubit, conditional_given_value and "
                         "conditional_qubits must be given together")
    width = ideal["qubits"]
    # A sample that satisfies the condition, so only the arguments are validated here.
    bits = ["0"] * width
    if (type(given_qubit) is int and 0 <= given_qubit < width
            and type(given_value) is int and given_value in (0, 1)):
        bits[width - 1 - given_qubit] = str(given_value)
    sample = {"".join(bits): 1}
    circuit_compare_conditional(sample, sample, given_qubit, given_value, qubits, level)


def _check_independence(ideal, qubits, level):
    """Return the (qubit_a, qubit_b, level) tuple for the report, or None; validate first."""
    if qubits is None:
        if level is not None:
            raise ValueError("independence_level needs independence_qubits")
        return None
    if not isinstance(qubits, list) or len(qubits) != 2:
        raise ValueError("independence_qubits must be a list of two qubit indices")
    level = "0.95" if level is None else level
    zero = {"0" * ideal["qubits"]: 1}
    circuit_compare_independence(zero, zero, qubits[0], qubits[1], level)
    return (qubits[0], qubits[1], level)


def _check_significance(level, top):
    """Return ``(level, top)`` for the chi-square test; defaults keep the old report."""
    if level is None:
        level = "0.95"
    one = {"0": 1}
    circuit_significance(one, one, level, None, top)
    return (level, top)


def _check_qubit_summary(qubit_summary, level):
    """Return ``(level,)`` when the per-qubit summary is requested, else None."""
    if type(qubit_summary) is not bool:
        raise ValueError("qubit_summary must be a boolean")
    if not qubit_summary:
        if level is not None:
            raise ValueError("qubit_summary_level needs qubit_summary")
        return None
    one = {"0": 1}
    circuit_compare_qubit_summary(one, one, level)
    return (level,)


def _check_entropy(ideal, entropy_qubits, entropy_level):
    if entropy_qubits is None:
        if entropy_level is not None:
            raise ValueError("entropy_level needs entropy_qubits")
        return
    zero = {"0" * ideal["qubits"]: 1}
    circuit_compare_entropy(zero, zero, entropy_qubits, entropy_level)


def _check_energy(ideal, energy_terms, cvar_alpha):
    if cvar_alpha is not None and energy_terms is None:
        raise ValueError("cvar_alpha needs energy_terms")
    if energy_terms is not None:
        circuit_ising_energy({"0" * ideal["qubits"]: 1}, energy_terms, cvar_alpha)


def circuit_compare_noise(request: dict[str, Any], readout_error: float,
                          top: int = 5,
                          energy_terms: list[dict[str, Any]] | None = None,
                          correct_readout: StrictBool = False,
                          nearest_valid: StrictBool = False,
                          readout_error_one: float | None = None,
                          cvar_alpha: float | None = None,
                          rank_states: StrictBool = False,
                          readout_error_by_qubit: dict[str, float] | None = None,
                          readout_error_one_by_qubit: dict[str, float] | None = None,
                          benchmark: StrictBool = False,
                          benchmark_level: str | None = None,
                          expected: list[str] | None = None,
                          expected_level: str | None = None,
                          parity_qubits: list[int] | None = None,
                          parity_level: str | None = None,
                          entropy_qubits: list[int] | None = None,
                          entropy_level: str | None = None,
                          mutual_information_qubits: list[int] | None = None,
                          mutual_information_level: str | None = None,
                          correlation_qubits: list[int] | None = None,
                          correlation_level: str | None = None,
                          marginal_qubits: list[int] | None = None,
                          marginal_level: str | None = None,
                          conditional_given_qubit: int | None = None,
                          conditional_given_value: int | None = None,
                          conditional_qubits: list[int] | None = None,
                          conditional_level: str | None = None,
                          independence_qubits: list[int] | None = None,
                          independence_level: str | None = None,
                          qubit_summary: StrictBool = False,
                          qubit_summary_level: str | None = None,
                          significance_level: str | None = None,
                          significance_top: int | None = None
                          ) -> dict[str, Any]:
    """Simulate the circuit ideally and with readout noise (same seed) and compare them.

    ``significance_level`` ("0.90", "0.95" default, "0.99") sets the level of the always
    present ``significance`` test and ``significance_top`` (1 to 256) adds its
    ``largest_contributions``: the states that drive the difference (see circuit_significance).

    ``qubit_summary`` (strict boolean) adds ``qubit_summary``: P(1) of every qubit, ideal
    against noisy, signed deltas and Wilson overlap and, with ``qubit_summary_level`` ("0.90",
    "0.95", "0.99"; needs ``qubit_summary``), delta intervals and verdicts (see
    circuit_compare_qubit_summary).

    ``independence_qubits`` (exactly two distinct qubit indices) adds ``independence``: the
    chi-square independence test of that pair on each side, with both statistics and p-values,
    the signed statistic delta and whether the verdict changed, at ``independence_level``
    ("0.90", "0.95" default, "0.99"; see circuit_compare_independence).

    ``conditional_given_qubit``, ``conditional_given_value`` (0 or 1) and ``conditional_qubits``
    (given together) add ``conditional``: the distribution of those qubits among the shots where
    the given qubit read the given value, ideal against noisy, with both ``remaining`` sizes,
    signed deltas and total variation distance and, with ``conditional_level`` ("0.90", "0.95",
    "0.99"), intervals and verdicts (see circuit_compare_conditional). If the ideal or the noisy
    sample has no shot satisfying the condition the call is rejected after simulating.

    ``marginal_qubits`` (distinct qubit indices) adds ``marginal``: the marginal distribution
    of those qubits, ideal against noisy, signed deltas per state and total variation distance
    and, with ``marginal_level`` ("0.90", "0.95", "0.99"), intervals and verdicts (see
    circuit_compare_marginal).

    ``correlation_qubits`` (exactly two distinct qubit indices) adds ``correlation``: the Z
    covariance and ZZ expectation of that pair, ideal against noisy and signed deltas and,
    with ``correlation_level`` ("0.90", "0.95", "0.99"), an interval and verdict (see
    circuit_compare_correlation).

    ``mutual_information_qubits`` (exactly two distinct qubit indices) adds
    ``mutual_information``: the mutual information in bits of that pair, ideal against noisy
    and signed delta (noisy minus ideal) and, with ``mutual_information_level`` ("0.90",
    "0.95", "0.99"), an interval and verdict (see circuit_compare_mutual_information).

    ``entropy_qubits`` (distinct qubit indices) adds ``entropy``: the Shannon entropy in bits
    of those qubits, ideal against noisy and signed delta (noisy minus ideal) and, with
    ``entropy_level`` ("0.90", "0.95", "0.99"), an interval and verdict (see
    circuit_compare_entropy).

    ``parity_qubits`` (distinct qubit indices) adds ``parity``: the Z-product expectation of
    those qubits, ideal against noisy, signed delta and, with ``parity_level`` ("0.90",
    "0.95", "0.99"), an interval and verdict (see circuit_compare_parity).

    ``expected`` (bitstrings of the circuit width) adds ``success_rate``: the share of shots on
    those states, ideal against noisy, signed delta and, with ``expected_level`` ("0.90",
    "0.95", "0.99"), Wilson intervals and verdict (see circuit_compare_success_rate).

    ``benchmark_level`` ("0.90", "0.95" or "0.99"; needs ``benchmark``) adds the heavy-output
    Wilson interval and verdict and the XEB interval and zero check to ``benchmark``.

    ``benchmark`` (strict boolean) adds ``benchmark``: heavy-output share and linear XEB of the
    noisy histogram against the sampled ideal one (see circuit_heavy_output, circuit_linear_xeb).

    ``readout_error_one_by_qubit`` (qubit index string -> 0 to 0.5) sets P(read 0 | true 1)
    per qubit on the noisy side (with ``readout_error_by_qubit`` as P(read 1 | true 0));
    it excludes ``readout_error_one`` and corrects with both per-qubit rates.

    ``rank_states`` (strict boolean) adds ``state_ranking``: the ``top`` most frequent
    outcomes of the ideal and of the noisy histogram (see circuit_top_states).

    Optional ``energy_terms`` (see circuit_ising_energy) adds ideal and noisy mean energies.
    ``cvar_alpha`` (needs energy_terms) also adds each side's CVaR and their difference.
    ``correct_readout`` adds the noisy histogram corrected with the known flip probability;
    with ``nearest_valid`` it also adds the closest valid distribution (needs correct_readout).
    ``readout_error_one`` (0 to 0.5) simulates an asymmetric flip: P(read 0 | true 1), with
    ``readout_error`` as P(read 1 | true 0); the correction then uses both.
    ``readout_error_by_qubit`` (qubit index string -> flip probability, 0 to 0.5) replaces
    ``readout_error`` only on those qubits of the noisy side; it excludes ``readout_error_one``
    and ``correct_readout``."""
    ideal, noisy = _noise_requests(request, readout_error, readout_error_one,
                                   readout_error_by_qubit, readout_error_one_by_qubit)
    _check_correction(readout_error, correct_readout, nearest_valid, readout_error_one,
                      readout_error_by_qubit, readout_error_one_by_qubit)
    _check_energy(ideal, energy_terms, cvar_alpha)  # validate before simulating
    if type(rank_states) is not bool:
        raise ValueError("rank_states must be a boolean")
    _check_benchmark_level(benchmark, benchmark_level)
    _check_expected(ideal, expected, expected_level)
    _check_parity(ideal, parity_qubits, parity_level)
    _check_entropy(ideal, entropy_qubits, entropy_level)
    _check_mutual_information(ideal, mutual_information_qubits, mutual_information_level)
    _check_correlation(ideal, correlation_qubits, correlation_level)
    _check_marginal(ideal, marginal_qubits, marginal_level)
    _check_conditional(ideal, conditional_given_qubit, conditional_given_value,
                       conditional_qubits, conditional_level)
    independence = _check_independence(ideal, independence_qubits, independence_level)
    summary = _check_qubit_summary(qubit_summary, qubit_summary_level)
    sig = _check_significance(significance_level, significance_top)
    conditional = (None if conditional_qubits is None else
                   (conditional_given_qubit, conditional_given_value, conditional_qubits,
                    conditional_level))
    return _noise_report(ideal, noisy, circuit_simulate(ideal), circuit_simulate(noisy), top,
                         energy_terms, correct_readout, nearest_valid, cvar_alpha, rank_states,
                         benchmark, benchmark_level, expected, expected_level,
                         parity_qubits, parity_level, entropy_qubits, entropy_level,
                         mutual_information_qubits, mutual_information_level,
                         correlation_qubits, correlation_level, marginal_qubits,
                         marginal_level, conditional, independence, summary, sig)


def _sweep_levels(request, levels, qubits=None):
    """Validate the readout-error levels and return the ideal and one noisy request each.

    ``qubits`` (optional) limits the flips to those qubit indices: every other qubit gets a
    flip of 0 through ``readout_error_by_qubit``."""
    if (not isinstance(levels, list) or not 2 <= len(levels) <= 8
            or any(type(v) not in (int, float) or not 0 < v <= 0.5 for v in levels)
            or len({float(v) for v in levels}) != len(levels)
            or [float(v) for v in levels] != sorted(float(v) for v in levels)):
        raise ValueError("readout_errors must be 2 to 8 distinct increasing numbers in (0, 0.5]")
    if qubits is None:
        pairs = [_noise_requests(request, level) for level in levels]
        return pairs[0][0], [noisy for _, noisy in pairs]
    width = request.get("qubits") if isinstance(request, dict) else None
    if (type(width) is not int or not isinstance(qubits, list) or not 1 <= len(qubits) <= width
            or any(type(q) is not int or not 0 <= q < width for q in qubits)
            or len(set(qubits)) != len(qubits)):
        raise ValueError("qubits must be distinct qubit indices of the circuit")
    pairs = [_noise_requests(request, level,
                             by_qubit={str(q): (float(level) if q in qubits else 0.0)
                                       for q in range(width)})
             for level in levels]
    return pairs[0][0], [noisy for _, noisy in pairs]


def _check_sweep_tolerance(tolerance):
    """Accept None or a real number strictly between 0 and 1 (booleans and strings rejected)."""
    if tolerance is not None and (type(tolerance) not in (int, float)
                                  or not 0 < tolerance < 1):
        raise ValueError("tolerance must be a number in (0, 1)")
    return tolerance


def _check_divergence_tolerance(value):
    """Accept None or a real number in (0, 1] bits (booleans and strings rejected)."""
    if value is not None and (type(value) not in (int, float) or not 0 < value <= 1):
        raise ValueError("divergence_tolerance must be a number in (0, 1]")
    return value


def _check_sweep_expected(ideal, expected):
    """Accept None or 1 to 256 distinct bitstrings of the circuit width."""
    if expected is None:
        return None
    width = ideal["qubits"]
    if (not isinstance(expected, list) or not 1 <= len(expected) <= 256
            or any(not isinstance(s, str) or len(s) != width or set(s) - {"0", "1"}
                   for s in expected)
            or len(set(expected)) != len(expected)):
        raise ValueError(f"expected must be 1 to 256 distinct bitstrings of width {width}")
    return expected


def _check_sweep_min_success(min_success, expected):
    """Accept None or a real number in (0, 1]; it needs ``expected`` to mean anything."""
    if min_success is None:
        return None
    if type(min_success) not in (int, float) or not 0 < min_success <= 1:
        raise ValueError("min_success must be a number in (0, 1]")
    if expected is None:
        raise ValueError("min_success requires expected")
    return min_success


def _check_rank_qubits(rank_qubits, expected, qubits):
    """Accept False/None or True; ranking needs ``expected`` and cannot be mixed with ``qubits``."""
    if rank_qubits is None or rank_qubits is False:
        return False
    if rank_qubits is not True:
        raise ValueError("rank_qubits must be true or false")
    if expected is None:
        raise ValueError("rank_qubits requires expected")
    if qubits is not None:
        raise ValueError("rank_qubits cannot be combined with qubits")
    return True


def _rank_level(rank_level, rank, levels):
    """Level used for the ranking: the highest one, or ``rank_level`` if it is one of them."""
    if rank_level is None:
        return levels[-1]
    if not rank:
        raise ValueError("rank_level requires rank_qubits")
    if type(rank_level) not in (int, float) or float(rank_level) not in {float(v) for v in levels}:
        raise ValueError("rank_level must be one of readout_errors")
    return rank_level


def _rank_requests(request, level):
    """One noisy request per qubit, flipping only that qubit at the highest level."""
    width = request["qubits"]
    return [_noise_requests(request, level,
                            by_qubit={str(q): (float(level) if q == only else 0.0)
                                      for q in range(width)})[1]
            for only in range(width)]


def _rank_report(ideal_success, level, results):
    """Qubits ordered by how much success each one alone costs (ties: lower index first)."""
    rows = [{"qubit": q, "success_probability": s,
             "success_drop": round(ideal_success - s, 12)}
            for q, s in enumerate(results)]
    rows.sort(key=lambda r: (-r["success_drop"], r["qubit"]))
    return {"readout_error": level, "qubits": rows}


def _sweep_report(ideal, results, noisy_requests, tolerance=None, expected=None,
                  min_success=None, qubits=None, divergence_tolerance=None):
    """Fidelity and total variation distance of each noisy sample against the ideal one."""
    rows = []
    for noisy, result in zip(noisy_requests, results[1:]):
        cmp_ = circuit_compare_histograms(results[0]["counts"], result["counts"], 1)
        fid = circuit_fidelity(results[0]["counts"], result["counts"])
        row = {"readout_error": noisy["readout_error"],
               "total_variation_distance": cmp_["total_variation_distance"],
               "fidelity": fid["fidelity"],
               "js_divergence_bits": circuit_divergence(
                   results[0]["counts"], result["counts"])["js_divergence_bits"]}
        if expected is not None:
            row["success_probability"] = circuit_success_rate(
                result["counts"], expected)["success_probability"]
        rows.append(row)
    report = {"schema_version": 1, "seed": ideal["seed"], "shots": ideal["shots"],
              "levels": rows, "execution_kind": "local-simulation",
              "note": "Same circuit and seed at each readout-error level, compared with the "
                      "noiseless sample. Descriptive classical overlap of simulated samples; "
                      "not a hardware result and not quantum state fidelity."}
    if qubits is not None:
        report["noisy_qubits"] = sorted(qubits)  # the other qubits were read without flips
    if expected is not None:
        report["expected_states"] = list(expected)
        # Baseline: success of the noiseless sample, to read each level against it.
        report["ideal_success_probability"] = circuit_success_rate(
            results[0]["counts"], expected)["success_probability"]
        # Signed loss per level against that baseline (negative if the noisy sample scored
        # higher by sampling chance); rounded to hide float noise.
        for r in rows:
            r["success_drop"] = round(
                report["ideal_success_probability"] - r["success_probability"], 12)
    if min_success is not None:
        # Scan up to the first level whose success probability falls below the minimum.
        kept = []
        first_below = None
        for r in rows:
            if r["success_probability"] < min_success:
                first_below = r["readout_error"]
                break
            kept.append(r["readout_error"])
        report["success_check"] = {
            "min_success": min_success,
            "highest_level_meeting": kept[-1] if kept else None,
            "first_level_below": first_below}
    if tolerance is not None:
        # Levels are increasing: scan up to the first one that exceeds the tolerance.
        within = []
        first_over = None
        for r in rows:
            if r["total_variation_distance"] > tolerance:
                first_over = r["readout_error"]
                break
            within.append(r["readout_error"])
        report["tolerance_check"] = {
            "tolerance": tolerance,
            "highest_level_within": within[-1] if within else None,
            "first_level_exceeding": first_over}
    if divergence_tolerance is not None:
        within = []
        first_over = None
        for r in rows:
            if r["js_divergence_bits"] > divergence_tolerance:
                first_over = r["readout_error"]
                break
            within.append(r["readout_error"])
        report["divergence_check"] = {
            "divergence_tolerance": divergence_tolerance,
            "highest_level_within": within[-1] if within else None,
            "first_level_exceeding": first_over}
    return report


def circuit_noise_sweep(request: dict[str, Any], readout_errors: list[float],
                        tolerance: float | None = None,
                        expected: list[str] | None = None,
                        min_success: float | None = None,
                        qubits: list[int] | None = None,
                        rank_qubits: StrictBool = False,
                        rank_level: float | None = None,
                        divergence_tolerance: float | None = None) -> dict[str, Any]:
    """Show how a circuit's output degrades as readout error grows (local simulation).

    Optional ``divergence_tolerance`` in (0, 1] bits adds ``divergence_check``: the highest
    level whose Jensen-Shannon divergence stays within it and the first level exceeding it.

    Optional ``rank_level`` (needs ``rank_qubits``; must equal one of ``readout_errors``)
    makes the ranking use that level instead of the highest.

    Optional ``rank_qubits`` (requires ``expected``, not with ``qubits``) adds
    ``qubit_ranking``: at the highest level, each qubit flipped alone, ordered by the success
    it costs (largest ``success_drop`` first, ties by lower index).

    Optional ``qubits`` (distinct indices, qubit zero on the right) applies the flips only to
    those qubits, to see which one the result depends on; the report adds ``noisy_qubits``.

    Optional ``min_success`` in (0, 1] (requires ``expected``) adds ``success_check``: the
    highest level whose success probability stays at or above it and the first level below.

    Optional ``expected`` (1 to 256 distinct bitstrings of the circuit width, qubit zero on
    the right) adds ``success_probability`` to each level: the share of that level's noisy
    shots that land on the expected outcomes, plus ``ideal_success_probability`` for the
    noiseless sample and ``success_drop`` per level (ideal minus that level, signed).

    ``readout_errors`` are 2 to 8 distinct increasing flip probabilities in (0, 0.5]. The
    circuit is simulated once ideally and once per level with the same seed; each level
    reports the total variation distance and classical fidelity against the ideal sample.
    Optional ``tolerance`` in (0, 1) adds ``tolerance_check``: the highest level whose
    distance stays within it and the first level that exceeds it."""
    tolerance = _check_sweep_tolerance(tolerance)
    divergence_tolerance = _check_divergence_tolerance(divergence_tolerance)
    ideal, noisy_requests = _sweep_levels(request, readout_errors, qubits)
    _check_sweep_expected(ideal, expected)  # validate before simulating
    min_success = _check_sweep_min_success(min_success, expected)
    rank = _check_rank_qubits(rank_qubits, expected, qubits)
    at = _rank_level(rank_level, rank, readout_errors)
    extra = _rank_requests(request, at) if rank else []
    results = [circuit_simulate(r) for r in [ideal, *noisy_requests, *extra]]
    return _finish_sweep(ideal, results, noisy_requests, tolerance, expected, min_success,
                         qubits, extra, at, divergence_tolerance)


def _finish_sweep(ideal, results, noisy_requests, tolerance, expected, min_success, qubits,
                  extra, rank_at, divergence_tolerance=None):
    """Build the sweep report; ``extra`` holds the per-qubit ranking requests (maybe none)."""
    cut = 1 + len(noisy_requests)
    report = _sweep_report(ideal, results[:cut], noisy_requests, tolerance, expected,
                           min_success, qubits, divergence_tolerance)
    if extra:
        report["qubit_ranking"] = _rank_report(
            report["ideal_success_probability"], rank_at,
            [circuit_success_rate(r["counts"], expected)["success_probability"]
             for r in results[cut:]])
    return report


def check_result(metadata, result, engines=("qiskit", "qiskit_aer")):
    """Reject incomplete or impossible measurements at the process boundary."""
    n = metadata["qubits"]
    states = {format(i, f"0{n}b") for i in range(1 << n)}
    counts = result.get("counts")
    if (not isinstance(counts, dict) or not counts.keys() <= states
            or any(type(v) is not int or v <= 0 for v in counts.values())
            or sum(counts.values()) != metadata["shots"]):
        raise RuntimeError("Incomplete circuit histogram")
    for field in ("ideal_probabilities", "expected_probabilities"):
        values = result.get(field)
        if (not isinstance(values, dict) or values.keys() != states
                or any(type(p) not in (float, int) or not 0 <= p <= 1 for p in values.values())
                or not isclose(fsum(values.values()), 1, rel_tol=0, abs_tol=1e-10)):
            raise RuntimeError("Incomplete circuit probabilities")
    versions = result.get("versions")
    if not isinstance(versions, dict) or not all(versions.get(k) for k in engines):
        raise RuntimeError("Missing circuit engine versions")
    return result


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=True, allow_nan=False,
                             separators=(",", ":")).encode("ascii")).hexdigest()


def receipt(request):
    """Return the full request and measured result with a digest to save separately."""
    result = circuit_simulate(request)
    record = {"receipt_version": 1, "quantum_mcp": __version__, "request": request,
              "result": result, "result_sha256": _digest(result)}
    return {**record, "receipt_sha256": _digest(record)}


def verify(record, pin):
    """Verify the external digest before replaying in an equivalent local environment."""
    if not isinstance(record, dict) or record.get("receipt_sha256") != pin:
        raise ValueError("Supply the original circuit receipt digest")
    body = {k: v for k, v in record.items() if k != "receipt_sha256"}
    if (_digest(body) != pin or body.get("quantum_mcp") != __version__
            or _digest(body.get("result")) != body.get("result_sha256")):
        raise ValueError("Circuit receipt or version mismatch")
    replay = receipt(body.get("request"))
    if replay["receipt_sha256"] != pin:
        raise ValueError("Circuit replay differs from the original result")
    return {"valid": True, "receipt_sha256": pin}


def serve():
    """Expose a dedicated circuit server without loading any provider client."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    # Windows: loading numpy's DLLs for the first time inside a running asyncio loop can hang
    # the call (circuit_eigenphases), so load it before the server starts.
    import numpy  # noqa: F401

    service = FastMCP("Polisplexity Quantum MCP · Circuits",
                      instructions="Use circuit_example to get the gate list format. "
                                   "Only local Qiskit Aer CPU simulation is available.",
                      log_level="WARNING")

    async def circuit_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Sample a validated circuit on a local Aer CPU simulator. No hardware submission."""
        return await runtime.execute("circuit_simulate", request)

    async def circuit_noise_sweep(request: dict[str, Any],
                                  readout_errors: list[StrictFloat | StrictInt],
                                  tolerance: StrictFloat | None = None,
                                  expected: list[str] | None = None,
                                  min_success: StrictFloat | None = None,
                                  qubits: list[StrictInt] | None = None,
                                  rank_qubits: StrictBool = False,
                                  rank_level: StrictFloat | None = None,
                                  divergence_tolerance: StrictFloat | None = None
                                  ) -> dict[str, Any]:
        """Show how a circuit's output degrades as readout error grows: 2 to 8 distinct
        increasing flip probabilities in (0, 0.5], same seed at each level; per level the
        total variation distance and classical fidelity against the ideal sample. Optional
        tolerance in (0, 1) adds tolerance_check: highest level within it and first level
        exceeding it. Optional expected (distinct bitstrings of the circuit width, qubit
        zero on the right) adds success_probability per level; optional min_success in
        (0, 1] (needs expected) adds success_check: highest level meeting it and first
        level below. Optional qubits (distinct indices) flips only those qubits and adds
        noisy_qubits. Optional rank_qubits (true; needs expected, not with qubits) adds
        qubit_ranking: each qubit flipped alone at the highest level, ordered by the
        success it costs; optional rank_level (one of readout_errors, needs rank_qubits)
        ranks at that level instead of the highest. Optional divergence_tolerance in
        (0, 1] bits adds divergence_check: highest level whose Jensen-Shannon divergence
        stays within it and first level exceeding it. Local simulation; no hardware."""
        tolerance = _check_sweep_tolerance(tolerance)
        divergence_tolerance = _check_divergence_tolerance(divergence_tolerance)
        ideal, noisy_requests = _sweep_levels(request, readout_errors, qubits)
        _check_sweep_expected(ideal, expected)
        min_success = _check_sweep_min_success(min_success, expected)
        rank = _check_rank_qubits(rank_qubits, expected, qubits)
        at = _rank_level(rank_level, rank, readout_errors)
        extra = _rank_requests(request, at) if rank else []
        results = [await runtime.execute("circuit_simulate", r)
                   for r in [ideal, *noisy_requests, *extra]]
        return _finish_sweep(ideal, results, noisy_requests, tolerance, expected, min_success,
                             qubits, extra, at, divergence_tolerance)

    async def circuit_compare_noise(request: dict[str, Any],
                                    readout_error: StrictFloat | StrictInt,
                                    top: StrictInt = 5,
                                    energy_terms: list[dict[str, Any]] | None = None,
                                    correct_readout: StrictBool = False,
                                    nearest_valid: StrictBool = False,
                                    readout_error_one: StrictFloat | StrictInt | None = None,
                                    cvar_alpha: StrictFloat | StrictInt | None = None,
                                    rank_states: StrictBool = False,
                                    readout_error_by_qubit: dict[str, StrictFloat | StrictInt]
                                    | None = None,
                                    readout_error_one_by_qubit: dict[str, StrictFloat | StrictInt]
                                    | None = None,
                                    benchmark: StrictBool = False,
                                    benchmark_level: str | None = None,
                                    expected: list[str] | None = None,
                                    expected_level: str | None = None,
                                    parity_qubits: list[StrictInt] | None = None,
                                    parity_level: str | None = None,
                                    entropy_qubits: list[StrictInt] | None = None,
                                    entropy_level: str | None = None,
                                    mutual_information_qubits: list[StrictInt] | None = None,
                                    mutual_information_level: str | None = None,
                                    correlation_qubits: list[StrictInt] | None = None,
                                    correlation_level: str | None = None,
                                    marginal_qubits: list[StrictInt] | None = None,
                                    marginal_level: str | None = None,
                                    conditional_given_qubit: StrictInt | None = None,
                                    conditional_given_value: StrictInt | None = None,
                                    conditional_qubits: list[StrictInt] | None = None,
                                    conditional_level: str | None = None,
                                    independence_qubits: list[StrictInt] | None = None,
                                    independence_level: str | None = None,
                                    qubit_summary: StrictBool = False,
                                    qubit_summary_level: str | None = None,
                                    significance_level: str | None = None,
                                    significance_top: StrictInt | None = None
                                    ) -> dict[str, Any]:
        """Simulate a circuit ideally and with readout noise (same seed) and compare them.
        significance_level ("0.90", "0.95" default, "0.99") sets the level of significance;
        significance_top (1 to 256) adds largest_contributions: the states driving the difference.
        qubit_summary (boolean) adds qubit_summary: P(1) of every qubit, ideal vs noisy, deltas
        and Wilson overlap; qubit_summary_level ("0.90", "0.95", "0.99") adds delta intervals.
        independence_qubits (exactly two distinct indices) adds independence: chi-square test
        of that pair on each side, statistics, p-values, delta and whether the verdict changed;
        independence_level ("0.90", "0.95" default, "0.99").
        conditional_given_qubit, conditional_given_value (0/1) and conditional_qubits (together)
        add conditional: distribution of those qubits among shots where the given qubit read the
        value, ideal vs noisy, remaining sizes, deltas, total variation; conditional_level adds
        intervals. Rejected if either sample has no shot with that condition.
        marginal_qubits (distinct indices) adds marginal: distribution of those qubits, ideal
        vs noisy, signed deltas per state and total variation; marginal_level adds intervals.
        correlation_qubits (exactly two distinct indices) adds correlation: Z covariance and
        ZZ expectation of that pair, ideal vs noisy, deltas; correlation_level adds interval.
        mutual_information_qubits (exactly two distinct indices) adds mutual_information: bits
        shared by that pair, ideal vs noisy, delta; mutual_information_level adds interval.
        entropy_qubits (distinct indices) adds entropy: Shannon entropy in bits of those qubits,
        ideal vs noisy, delta; entropy_level ("0.90", "0.95", "0.99") adds interval and verdict.
        parity_qubits (distinct indices) adds parity: Z-product expectation of those qubits,
        ideal vs noisy, delta; parity_level ("0.90", "0.95", "0.99") adds interval and verdict.
        expected (bitstrings) adds success_rate: shots on those states, ideal vs noisy, delta;
        expected_level ("0.90", "0.95", "0.99") adds Wilson intervals and a verdict.
        benchmark (boolean) adds heavy-output share and linear XEB of noisy vs sampled ideal;
        benchmark_level ("0.90", "0.95", "0.99"; needs benchmark) adds their intervals/verdicts.
        readout_error_one_by_qubit (qubit -> 0 to 0.5) sets P(read 0 | true 1) per qubit.
        Optional energy_terms add ideal and noisy mean Ising energy; correct_readout adds
        the noisy histogram corrected with the known flip probability; nearest_valid (needs
        correct_readout) also adds the closest valid distribution; readout_error_one (0 to
        0.5) makes the simulated flip asymmetric (P(read 0 | true 1))."""
        ideal, noisy = _noise_requests(request, readout_error, readout_error_one,
                                       readout_error_by_qubit, readout_error_one_by_qubit)
        _check_correction(readout_error, correct_readout, nearest_valid, readout_error_one,
                          readout_error_by_qubit, readout_error_one_by_qubit)
        _check_energy(ideal, energy_terms, cvar_alpha)
        if type(rank_states) is not bool:
            raise ValueError("rank_states must be a boolean")
        _check_benchmark_level(benchmark, benchmark_level)
        _check_expected(ideal, expected, expected_level)
        _check_parity(ideal, parity_qubits, parity_level)
        _check_entropy(ideal, entropy_qubits, entropy_level)
        _check_mutual_information(ideal, mutual_information_qubits, mutual_information_level)
        _check_correlation(ideal, correlation_qubits, correlation_level)
        _check_marginal(ideal, marginal_qubits, marginal_level)
        _check_conditional(ideal, conditional_given_qubit, conditional_given_value,
                           conditional_qubits, conditional_level)
        independence = _check_independence(ideal, independence_qubits, independence_level)
        summary = _check_qubit_summary(qubit_summary, qubit_summary_level)
        sig = _check_significance(significance_level, significance_top)
        conditional = (None if conditional_qubits is None else
                       (conditional_given_qubit, conditional_given_value, conditional_qubits,
                        conditional_level))
        first = await runtime.execute("circuit_simulate", ideal)
        second = await runtime.execute("circuit_simulate", noisy)
        return _noise_report(ideal, noisy, first, second, top, energy_terms, correct_readout,
                             nearest_valid, cvar_alpha, rank_states, benchmark, benchmark_level,
                             expected, expected_level, parity_qubits, parity_level,
                             entropy_qubits, entropy_level, mutual_information_qubits,
                             mutual_information_level, correlation_qubits, correlation_level,
                             marginal_qubits, marginal_level, conditional, independence,
                             summary, sig)

    async def circuit_compare_noise_calibrated(request: dict[str, Any],
                                               zeros: dict[str, StrictInt],
                                               ones: dict[str, StrictInt],
                                               top: StrictInt = 5, level: str = "0.95",
                                               asymmetric: StrictBool = False,
                                               correct_readout: StrictBool = False,
                                               nearest_valid: StrictBool = False,
                                               benchmark: StrictBool = False,
                                               benchmark_level: str | None = None,
                                               significance_level: str | None = None,
                                               significance_top: StrictInt | None = None
                                               ) -> dict[str, Any]:
        """Compare a circuit ideally and under the readout noise measured by two calibration
        histograms (all-zeros and all-ones, same width as the circuit): per-qubit symmetric
        flip from the mean of both measured rates, plus the calibration estimate. Local
        simulation; refuses a width mismatch or a rate of 0.5 or more. correct_readout adds
        readout_correction: the noisy histogram corrected with those same per-qubit rates
        (with asymmetric, both rates of each qubit); nearest_valid also adds the closest
        valid distribution. significance_level ("0.90", "0.95" default, "0.99") sets the level
        of the significance test; significance_top (1 to 256) adds largest_contributions."""
        if level not in _WILSON_Z:
            raise ValueError('level must be one of "0.90", "0.95", "0.99"')
        sig = _check_significance(significance_level, significance_top)
        estimate, by_qubit, one_by_qubit = _calibrated_noise_args(request, zeros, ones, level,
                                                                  asymmetric)
        _check_correction(0.01, correct_readout, nearest_valid, None, by_qubit)
        ideal, noisy = _noise_requests(request, 0.01, None, by_qubit,
                                       one_by_qubit)  # global unused: all covered
        first = await runtime.execute("circuit_simulate", ideal)
        second = await runtime.execute("circuit_simulate", noisy)
        _check_benchmark_level(benchmark, benchmark_level)
        report = _noise_report(ideal, noisy, first, second, top, None, correct_readout,
                               nearest_valid, None, False, benchmark, benchmark_level,
                               sig=sig)
        return {**report, "calibration": estimate}

    async def circuit_chsh_noise(readout_error: StrictFloat | StrictInt, shots: StrictInt = 1024,
                                 seed: StrictInt = 0, level: str = "0.95",
                                 readout_error_one: StrictFloat | StrictInt | None = None,
                                 correct_readout: StrictBool = False
                                 ) -> dict[str, Any]:
        """Simulate the four CHSH circuits ideally and with readout noise (same seeds) and
        compare S: both circuit_chsh summaries, s_change and the analytic expected_noisy_s.
        readout_error_one (0 to 0.5) makes the flip asymmetric: P(read 0 | true 1).
        correct_readout (needs errors below 0.5) also returns `corrected`: S recomputed after
        undoing the known flip, to compare with 2*sqrt(2)."""
        if level not in _WILSON_Z:
            raise ValueError('level must be one of "0.90", "0.95", "0.99"')
        ideal, noisy = _chsh_noise_requests(shots, seed, readout_error, readout_error_one)
        _chsh_check_correction(correct_readout, readout_error, readout_error_one)
        first = {k: (await runtime.execute("circuit_simulate", r))["counts"]
                 for k, r in ideal.items()}
        second = {k: (await runtime.execute("circuit_simulate", r))["counts"]
                  for k, r in noisy.items()}
        report = _chsh_noise_report(first, second, readout_error, level, readout_error_one)
        if correct_readout:
            _chsh_corrected(second, readout_error, readout_error_one, report)
        return report

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for operation in (circuit_capabilities, circuit_example, circuit_validate, circuit_simulate,
                      circuit_compare_histograms, circuit_fidelity, circuit_compare_noise,
                      circuit_marginal,
                      circuit_conditional, circuit_compare_marginal, circuit_correlation,
                      circuit_qubit_summary,
                      circuit_compare_qubit_summary, circuit_compare_correlation,
                      circuit_compare_mutual_information, circuit_compare_parity,
                      circuit_compare_entropy, circuit_compare_ising_energy, circuit_compare_conditional,
                      circuit_confidence, circuit_significance, circuit_entropy,
                      circuit_mutual_information, circuit_parity, circuit_ising_energy,
                      circuit_hamming_weight, circuit_compare_hamming_weight,
                      circuit_readout_correct, circuit_top_states, circuit_shots_needed,
                      circuit_merge_counts, circuit_homogeneity, circuit_independence,
                      circuit_compare_independence, circuit_compare_top_states, circuit_chsh,
                      circuit_compare_chsh,
                      circuit_chsh_circuits, circuit_chsh_noise, circuit_readout_estimate,
                      circuit_readout_estimate_mixed, circuit_readout_calibrate_correct,
                      circuit_compare_noise_calibrated, circuit_rank_histograms,
                      circuit_success_rate, circuit_compare_success_rate,
                      circuit_coupling_check, circuit_heavy_output,
                      circuit_linear_xeb, circuit_noise_sweep, circuit_divergence,
                      circuit_simplify, circuit_equivalent, circuit_decompose,
                      circuit_rebase_cz, circuit_route, circuit_inverse, circuit_layers,
                      circuit_light_cone, circuit_compact, circuit_expand_counts,
                      circuit_canonical, circuit_resources,
                      circuit_diff, circuit_commute, circuit_move_gate,
                      circuit_relabel, circuit_concat, circuit_repeat,
                      circuit_slice, circuit_insert, circuit_remove_gate,
                      circuit_replace_gate, circuit_find_gates, circuit_swap_gates,
                      circuit_reverse_gates, circuit_exact_probabilities,
                      circuit_pauli_expectation, circuit_pauli_measurement, circuit_measurement_plan,
                      circuit_state_overlap,
                      circuit_entanglement_entropy, circuit_hamiltonian_expectation,
                      circuit_components, circuit_split, circuit_split_verify,
                      circuit_clifford_check, circuit_basis_check,
                      circuit_rebase, circuit_orient_cx, circuit_directed_check,
                      circuit_compile_for_device, circuit_qubit_usage, circuit_lint,
                      circuit_to_qasm, circuit_from_qasm, circuit_draw,
                      circuit_idle_windows, circuit_critical_path,
                      circuit_gate_slack, circuit_error_budget, circuit_route_cost,
                      circuit_max_repeats, circuit_max_two_qubit_error,
                      circuit_check_limits, circuit_max_prefix, circuit_mirror, circuit_conjugate,
                      circuit_tensor, circuit_basis_state, circuit_ghz,
                      circuit_is_identity, circuit_unitary, circuit_permutation,
                      circuit_diagonal, circuit_order, circuit_statevector,
                      circuit_gate_effect, circuit_gate_ranking, circuit_prune,
                      circuit_remove_gates, circuit_replace_gates, circuit_is_inverse,
                      circuit_blocks_commute, circuit_swap_blocks,
                      circuit_replace_block, circuit_find_identity_blocks,
                      circuit_is_involution, circuit_is_symmetric, circuit_symmetric_pairs,
                      circuit_commutes_with_pauli, circuit_pauli_propagate,
                      circuit_clifford_tableau, circuit_stabilizers,
                      circuit_stabilizer_group, circuit_t_depth,
                      circuit_entangling_layers, circuit_ancilla_check,
                      circuit_uncompute, circuit_find_ancillas,
                      circuit_equivalent_with_ancillas, circuit_suggest_uncompute,
                      circuit_check_permutation, circuit_fixed_states,
                      circuit_control_check, circuit_is_controlled_version,
                      circuit_is_power_of, circuit_is_real, circuit_is_hermitian,
                      circuit_is_transpose_symmetric, circuit_process_fidelity, circuit_operator_schmidt_rank,
                      circuit_unitary_factors,
                      circuit_as_pauli, circuit_transition_amplitude, circuit_pauli_spectrum, circuit_stabilizer_renyi,
                      circuit_device_preflight, circuit_bloch_vector,
                      circuit_quantum_mutual_information, circuit_correlation_groups,
                      circuit_concurrence, circuit_shots_to_see_all,
                      circuit_deterministic_qubits, circuit_check_counts,
                      circuit_check_unitary, circuit_check_state, circuit_postselect,
                      circuit_exact_marginal, circuit_validate_batch, circuit_compile_batch,
                      circuit_compare_devices, circuit_compare_resources,
                      circuit_resource_diff, circuit_depth_blame,
                      circuit_interaction_graph, circuit_utilization, circuit_cut_gates, circuit_best_cut,
                      circuit_line_layout, circuit_wire_reuse, circuit_entangling_power,
                      circuit_trace,
                      circuit_eigenphases, circuit_equivalent_up_to_wires,
                      circuit_restore_layout, circuit_measurement_dead_gates,
                      circuit_inert_controls, circuit_fold_known_controls,
                      circuit_elide_swaps, circuit_defer_flips,
                      circuit_fault_reach, circuit_controlled, circuit_product_blocks,
                      circuit_schmidt_spectrum, circuit_commutator_norm,
                      circuit_trotter_bound, circuit_pauli_rotation,
                      circuit_trotter_synthesis, circuit_trotter_plan,
                      circuit_trotter_error, circuit_strang_synthesis,
                      circuit_strang_plan, circuit_observable_bias,
                      circuit_determinant, circuit_sparsity,
                      circuit_flatness, circuit_input_collisions,
                      circuit_worst_case_distance, circuit_check_rewrite,
                      circuit_shrink, circuit_fuse_single_qubit,
                      circuit_duration, circuit_dependencies,
                      circuit_soft_dependencies, circuit_reorder,
                      circuit_reorder_duration, circuit_shorten_order,
                      circuit_best_layout, circuit_choose_basis,
                      circuit_choose_target, circuit_adapt_target):
        service.tool(annotations=hints)(operation)
    service.run(transport="stdio")
