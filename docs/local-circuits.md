# Quantum MCP · Local circuit experiments

Development build 0.2.0.dev41 includes a dedicated Qiskit Aer CPU server.
It accepts a bounded list of gates with a single final measurement of every
qubit. A separate benchmark server handles two-site optimization.

## Reproduce a circuit

Use a fresh CPython 3.11 environment with the project wheel and its
dependencies installed. In a source checkout with local build dependencies,
run `python -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir wheels .`.
Use a fresh wheel directory for this checkout. Add compatible dependency wheels
for your platform and the selected extras, then run
`python -m pip install --no-index --find-links wheels polisplexity-quantum-mcp==0.2.0.dev41`.
For development from source, run the commands from the project root.
Use the same interpreter for the tests and the CLI. To check discovery and
two local simulations with the `qutip-local` extra installed, run these commands.

```sh
python -m quantum_mcp --help
python -m unittest discover -s tests -p "test_qutip_ergotropy.py" -v
python -m unittest discover -s tests -p "test_qutip_restart_policy.py" -v
```

A skipped test leaves that path unverified. Separate SDK tests use
`QUANTUM_MCP_IQM_ENV`, `QUANTUM_MCP_MITIQ_ENV` and `QUANTUM_MCP_PERCEVAL_ENV`.
Set each variable to the absolute root of the corresponding trusted virtual
environment. Leave it unset when that SDK is unavailable. For the offline
Qiskit source comparison, `QUANTUM_MCP_WHEEL_DIR` selects the directory
containing the reference wheel. A missing or incompatible SDK or reference
wheel at an explicitly configured location fails its test.

```sh
python -m quantum_mcp circuit-capabilities
python -m quantum_mcp circuit-example | python -m quantum_mcp circuit-validate
python -m quantum_mcp circuit-example | python -m quantum_mcp circuit-simulate
```

The example prepares the Bell state with an H gate on qubit 0 and a CX
from 0 to 1. In the ideal model, 00 and 11 each have probability 0.5.
Use the following three-qubit request to create a GHZ state. Supply the
object as UTF-8 JSON on standard input to `circuit-simulate`.

```json
{
  "schema_version": 1,
  "qubits": 3,
  "gates": [
    {"gate": "h", "qubits": [0]},
    {"gate": "cx", "qubits": [0, 1]},
    {"gate": "cx", "qubits": [1, 2]}
  ],
  "shots": 4096,
  "seed": 237,
  "readout_error": 0.0
}
```

The only ideal GHZ outcomes are 000 and 111. For an ordering check,
replace the gates with a single X on qubit zero. Every ideal measurement
should read 001. A positive `readout_error` flips each measured bit
independently with the supplied probability. The measurement model assumes
perfect gates and does not use device calibration.

## Interface

Configure your MCP client with the installed environment's absolute Python
executable and arguments `["-B","-I","-m","quantum_mcp","circuit-serve"]`.
When running from source use the repository as working directory and omit
`-I`. No provider account, data download or external submission is involved.

| Tool | Arguments | Result |
| --- | --- | --- |
| `circuit_capabilities` | {} | Supported gates, bounds, measurement convention |
| `circuit_example` | {} | Complete Bell request |
| `circuit_validate` | Object under `request` | Input digest and local execution settings, plus `resources` (statevector bytes, gate counts, depth, `multi_qubit_gates`, `entangling_depth` (layers counting only multi-qubit gates), `interaction_pairs` (sorted unordered qubit pairs joined by a multi-qubit gate, for checking a coupling map), `idle_qubits`; an estimate, nothing is run) |
| `circuit_route` | `request`, `coupling_map` or `topology`, optional `verify`, `share_swaps`, `max_swaps`, `restore` | Inserts SWAPs so each two-qubit gate lands on an edge. With `restore` false the moved qubits stay put (fewer SWAPs) and `final_layout` says which wire holds each logical qubit; the result is equivalent up to that relabeling (up to 4 qubits with `verify`) and `circuit_restore_layout` undoes it. Optional `max_swaps` (integer of 0 or more) never changes the routing: `swap_budget` reports `limit`, `actual`, `ok`. Example: `h(0) cx(0,2)` on a line inserts 2 SWAPs, so `max_swaps` 1 gives `ok` false. Naive routing, no hardware |
| `circuit_compile_for_device` | `request`, `directed_map` (allowed `[control, target]` pairs), optional `basis`, `verify`, `cleanup`, `decompose_ccx`, `max_two_qubit_gates`, `max_depth` | Static compilation (route, rebase, orient cx) with before/after counts. The optional budgets (integers of 0 or more) never alter the circuit: `budget` reports `limit`, `actual` and `ok` for each one given plus `within_budget`. Example: `h(0) cx(0,2)` on `[[1,0],[1,2]]` with basis `h,cx` ends with 7 two-qubit gates, so `max_two_qubit_gates` 6 gives `within_budget` false. Naive routing, no hardware |
| `circuit_simulate` | Object under `request` | Counts, ideal probabilities, probabilities after readout, versions and settings |
| `circuit_compare_histograms` | `first` and `second` count objects (bitstring to integer, one width from 1 to 8), optional `top` (1-256, default 5) | Total variation distance and the largest signed changes (second minus first) after normalising each sample by its own total; runs no circuit. Example: `{"00":50,"11":50}` against `{"00":150,"11":50}` gives 0.25 (00 +0.25, 11 -0.25). Qubit zero is the right-hand bit. Descriptive only: it does not show physical equivalence or hardware improvement |
| `circuit_marginal` | `counts` object (as above) and `qubits`, distinct indices (qubit zero is the right-hand bit) | Marginal distribution over the chosen qubits (written in descending index order) and the Z-parity expectation (+1 even ones, -1 odd); runs no circuit. Example: `{"00":50,"11":50}` with `[0]` gives 0:0.5, 1:0.5, expectation 0; with `[1,0]` the expectation is +1. Descriptive of one sample only |
| `circuit_fidelity` | `first` and `second` count objects (same width) | Classical (Bhattacharyya) fidelity `(sum sqrt(p q))^2`, the coefficient and the Hellinger distance between the two samples' outcome distributions, each normalised by its own total; runs no circuit. Example: `{"00":50,"11":50}` against `{"00":150,"11":50}` gives fidelity about 0.933; equal distributions give 1 and disjoint ones 0. Not quantum state fidelity and no proof of equivalence. Also from the CLI: `circuit-fidelity` |
| `circuit_conditional` | `counts`, `given_qubit`, `given_value` (0 or 1) and `qubits` | Distribution of the chosen qubits among the shots where `given_qubit` read `given_value`, with `remaining` shots; an empty event is rejected; runs no circuit. Example: `{"00":50,"11":50}`, qubit 0 equal to 1, target `[1]` gives `{"1":1.0}` with 50 remaining. Descriptive of one sample only. Also from the CLI: `echo '{"counts":{"00":50,"11":50},"given_qubit":0,"given_value":1,"qubits":[1]}' \| python -m quantum_mcp circuit-conditional` (the same JSON-object form works for `circuit-marginal` and `circuit-compare-histograms`; unknown or missing keys and non-integer counts exit with code 2) |
| `circuit_correlation` | `counts` object (as above), `qubit_a` and `qubit_b` (different indices; also CLI `circuit-correlation`) | Joint distribution (states written qubit_b then qubit_a), Z expectations, `expectation_product` and `covariance` (zero for an independent sample). Example `{"00": 50, "11": 50}`, 0 and 1: covariance 1. Descriptive of the sample; no circuit run |
| `circuit_ising_energy` | `counts` object (as above) and `terms`, a list of up to 64 `{"qubits": [...], "weight": number}`, optional `cvar_alpha` in (0, 1] (also CLI `circuit-ising-energy`) | With `cvar_alpha`, adds a `cvar` block: mean energy of the lowest `alpha` fraction of shots (fractional boundary shot; 1 equals the mean), e.g. energies -3, 1, 3 with counts 50, 30, 20 and alpha 0.8 give -1.5. Mean energy of a measured histogram as the weighted sum of Z-parity terms (`[i, j]` is a ZZ coupling), with standard error and lowest/highest energy seen. Example: `{"00": 50, "11": 50}` with one term `[0, 1]`, weight -0.5 gives -0.5. Descriptive; no circuit is run |
| `circuit_shots_needed` | `margin` in (0, 0.5], optional `level` (`"0.90"`, `"0.95"` default, `"0.99"`) and optional `probability` (0 to 1; default worst case 0.5; also CLI `circuit-shots-needed`) | Shots `ceil(z^2 p (1-p) / margin^2)` for that half-width on one outcome probability (normal approximation), and whether it fits the local 4096-shot limit. Planning aid, no circuit run. Example: margin 0.05 gives 385 |
| `circuit_merge_counts` | `histograms`, a list of 2 to 16 count objects (as above, same width; also CLI `circuit-merge-counts`) | Pooled `counts` added state by state, `totals` of each input and the grand `total` (at most 2³¹−1). Pool only runs of the same circuit under the same conditions; this is not checked. No circuit is run |
| `circuit_rank_histograms` | `reference` count object and `candidates`, a list of 1 to 16 count objects (same width; also CLI `circuit-rank-histograms`) | Candidates ordered by total variation distance to the reference (each sample normalised by its own total; ties keep the lowest index): `ranking` with `rank`, `index`, `total`, `total_variation_distance`, and `closest_index`. Example: reference `{"00":50,"11":50}` against `{"00":150,"11":50}`, `{"00":50,"11":50}`, `{"00":100,"11":100}`, `{"01":100}` ranks indexes 1, 2, 0, 3. Descriptive only, no hardware claim. No circuit is run |
| `circuit_linear_xeb` | `ideal` and `measured` histograms of the same width (also CLI `circuit-linear-xeb`) | Linear cross-entropy `2^width * sum p_measured * p_ideal - 1`, exact. Example: ideal `{"00":40,"01":30,"10":20,"11":10}`, measured `{"00":50,"01":20,"10":20,"11":10}` gives `0.24`; a uniform measured sample gives 0, a measured sample only on states the ideal never produces gives -1. Descriptive only: not a hardware fidelity or an advantage claim. No circuit is run |
| `circuit_heavy_output` | `ideal` and `measured` histograms of the same width (also CLI `circuit-heavy-output`) | Heavy set: bitstrings whose ideal probability is strictly above the median of all 2^width ideal probabilities (absent ones count 0). Returns `heavy_states`, `ideal_heavy_probability`, `heavy_shots`, `measured_heavy_probability` and exact `above_two_thirds`. Example: ideal `{"00":40,"01":30,"10":20,"11":10}`, measured `{"00":50,"01":20,"10":20,"11":10}` gives heavy `["00","01"]`, 70 of 100 shots (0.7, above 2/3). A uniform ideal has no heavy state. Descriptive only: not a quantum volume certificate. No circuit is run |
| `circuit_success_rate` | `counts` and `expected`, 1 to 256 distinct bitstrings of the histogram width (also CLI `circuit-success-rate`) | Share of shots on the expected set: `expected_shots`, `unexpected_shots`, `success_probability`, `unexpected_probability`, `per_expected` and `top_unexpected` (ties: smallest bitstring). Example: `{"00":450,"11":430,"01":70,"10":50}` with expected `["00","11"]` gives 880 of 1000 (0.88), top unexpected `01` (70). Optional `level` (`"0.90"`, `"0.95"`, `"0.99"`) adds `success_interval`, the Wilson interval of the rate (880 of 1000 at 0.95: about 0.858 to 0.899). Optional `threshold` (0 to 1; level defaults to `"0.95"`) adds `threshold_check` with verdict `above` (whole interval over it), `below` or `inconclusive` (880 of 1000: 0.8 above, 0.88 inconclusive, 0.95 below). When `inconclusive`, `threshold_check.shots_to_decide` estimates the total shots at which the same observed rate would clear the threshold (880 of 1000 vs 0.895: more than 1000; `null` if the rate equals the threshold or exceeds 16 million shots); a planning estimate that assumes the rate holds. Descriptive of the sample only, no hardware claim. No circuit is run |
| `circuit_uncompute` | `request`, `start`, `stop` (compute block `[start, stop)`, non-empty) and optional `ancillas` | Appends the inverse of the block at the end (compute-use-uncompute); with `ancillas` adds `ancilla_check` (`clean`, `max_leak`, `dirty_ancillas`) of the new circuit. Example: `cx(0,2) cx(2,1)` with block `[0,1)` becomes `cx(0,2) cx(2,1) cx(0,2)` and ancilla 2 is clean. Static rewrite, up to 6 qubits for the check; no circuit is run |
| `circuit_find_ancillas` | `request` (2 to 6 qubits) | Tests each qubit alone as scratch space: `clean_ancillas` (touched and back to zero for every input of the others), `dirty_qubits` and `idle_qubits` (no gate touches them). Example: `cx(0,2) cx(2,1) cx(0,2)` on 4 qubits gives clean `[0,2]`, dirty `[1]`, idle `[3]`; dropping the last gate makes 2 dirty. Static linear algebra; no circuit is run |
| `circuit_suggest_uncompute` | `request` (at most 16 gates, 2 to 6 qubits) and `ancillas` | Tries every compute block `[start, stop)` with its inverse appended and lists up to 5 that leave the ancillas clean (shortest first) with `data_unchanged`; `already_clean` when nothing is needed. Example: `cx(0,2) cx(2,1)` with ancilla 2 gives blocks `[0,1)` and `[0,2)`. Static linear algebra; no circuit is run |
| `circuit_check_permutation` | `request` (2 to 6 qubits) and `mapping` (rows `{"input","output"}` of n-bit labels, qubit 0 rightmost) | Checks that each listed input goes to its output with probability 1 (global phase ignored); `matches`, `checked`, `unlisted` and up to 5 `mismatches` with the `actual` state or `superposition`. Example: `cx(0,1)` maps `01`→`11`. Static linear algebra; no circuit is run |
| `circuit_fixed_states` | `request` (2 to 6 qubits) and optional `states` (n-bit labels, qubit 0 rightmost) | Lists which basis states the circuit leaves unchanged (probability 1, global phase ignored): `fixed`, `preserved`, up to 8 `moved` rows with the output label or `superposition`, `total_moved`. Example: `cx(0,1)` fixes `00` and `10` and moves `01`→`11`. Static linear algebra; no circuit is run |
| `circuit_control_check` | `request` (2 to 6 qubits) and `control` (qubit index) | Decides whether that qubit is a true control: every input with it at 0 must come out unchanged, phase included. Returns `controlled`, `acts_when_one`, or `first_violating_input`, `max_deviation` and `phase_only`. Example: `cx(0,1)` is controlled by qubit 0 but not by qubit 1 (`01`→`11`). Exact unitary; no circuit is run |
| `circuit_is_controlled_version` | `controlled`, `base` (same 2 to 6 qubits) and `control` | Decides whether `controlled` is exactly `base` controlled by that qubit (identity with it at 0, `base` with it at 1, relative phase included; `base` must not touch the control). Returns `is_controlled_version` or `reason` (`controlled_acts_on_zero`, `base_moves_control`, `differs_when_one`) with `first_differing_input`. Example: `cx(0,1)` is `x(1)` controlled by qubit 0; `ccx(0,1,2)` is `cx(0,2)` controlled by qubit 1. Exact unitary; no circuit is run |
| `circuit_operator_schmidt_rank` | `request` (2 to 4 qubits) and `qubits` (non-empty proper subset, the cut) | Operator Schmidt rank across the cut: 1 = the circuit is a product of operations and can never entangle across it; CX and CZ give 2, SWAP across a 1-versus-1 cut gives 4. Exact, no simulator |
| `circuit_pauli_spectrum` | `request` (up to 4 qubits) | Expands the unitary in Pauli strings (qubit 0 first): term count, largest Pauli weight and the 16 heaviest weights `\|c\|^2` (X gives 1 term, H gives X and Z at 0.5, CX gives 4 at 0.25). Ignores global phase. Exact, no simulator |
| `circuit_stabilizer_renyi` | `request` (up to 4 qubits) | Stabilizer 2-Renyi entropy `M2` of the output state from \|0...0>: 0 for Clifford circuits (Bell), `log2(4/3)` for H then T. Also `nonzero_paulis` and `is_stabilizer`. Exact, descriptive, no simulator |
| `circuit_trace` | `request` (at most 4 qubits) | Phase-free trace of the circuit's unitary: `trace_magnitude`, `normalized_trace` (`\|tr U\|/2^n`; 1 for the identity, CX on 2 qubits gives 0.5) and `traceless` (H, X, Z). Its square is the process fidelity with the empty circuit. Exact, no simulator |
| `circuit_elide_swaps` | `request` | Removes swap gates by renaming the wires of every later gate. Returns the rewritten `request`, `removed`, `output_map` (original bit w is bit `output_map[w]` of the new circuit's result; qubit 0 is the rightmost character) and `verified` (exact probabilities agree through the map). X(0),SWAP(0,1),CX(1,0) becomes X(0),CX(0,1) with output_map [1,0]. A swap-only circuit is rejected. No sampling, no hardware |
| `circuit_defer_flips` | `request` | Moves x gates to the end as a classical readout flip: x commutes through swap and the target of cx, and an x on a cx control also flips the target. Returns the rewritten `request`, `flips`, `flip_mask` (qubit 0 rightmost; XOR it with every measured string), `removed` and `verified` (exact probabilities agree after the XOR). H(0),X(1),CX(0,1) becomes H(0),CX(0,1) with flip_mask `10`. Any other gate on a flipped wire puts the x back; if nothing gets shorter the original is kept. An x-only circuit is rejected. No sampling, no hardware |
| `circuit_light_cone` (`z_basis`) | `request`, `qubits`, `z_basis` | Keeps only the gates that can change the marginal of the chosen qubits. With `z_basis: true` a wire read only by its value is not disturbed by z/s/t/cz or a cx/ccx control, so H(0),CX(0,1),CX(0,2) read on qubit 0 keeps just H(0) (default keeps all three). Phases read by a later H stay. Static, no hardware |
| `circuit_fault_reach` | `request`, `qubit`, `after`, `error` | With `error` `x`, `z` or `y` the fault is that Pauli and follows the gate rules (a `z` on a CX control reaches nothing else; default `any` is the conservative reading below). Which qubits an error on one wire can reach, placed just before gate position `after` (default 0). Any gate with a reached wire spreads the fault to all its wires. Returns `reached`, `safe` (marginals no such error can change), `spread` (gate positions) and `first_reach`. H(0),CX(0,1),H(2),CX(2,3) with a fault on 0 reaches `[0,1]` and leaves `[2,3]` safe. Conservative (ignores gates that stop an error); static, no simulation, no hardware |
| `circuit_product_blocks` | `request` | Finest partition of the qubits into blocks whose ideal output state is an exact tensor product (at most 6 declared qubits; a subset splits off when its reduced state has purity 1). It tests whole subsets, not pairs as `circuit_correlation_groups` does, so it certifies the factorization itself: H(0),CX(0,1),H(2) gives blocks [[0,1],[2]]; a three-qubit even-parity state stays in one block. Returns `blocks`, `is_product`, `largest_block`. Readout noise ignored; simulation only, no hardware |
| `circuit_trotter_bound` | `terms`, `time`, `steps`, `target_error` | [Plan a first-order evolution](#plan-a-first-order-evolution). Get an operator-norm error bound for a proposed step count and a sufficient count for a requested tolerance. |
| `circuit_pauli_measurement` | `request`, `pauli` | [Measure a Pauli word with final Z readout](#measure-a-pauli-word-with-final-z-readout). Compile basis changes and select parity qubits for a local sampling run. |
| `circuit_measurement_plan` | `request`, `paulis` | [Share a measurement across Pauli words](#share-a-measurement-across-pauli-words). Reuse one histogram per compatible local basis. |
| `circuit_pauli_rotation` | `pauli`, `numerator`, optional `denominator`, `shots`, `seed` | [Build a Pauli rotation](#build-a-pauli-rotation). Get a reusable circuit and the exact global phase correction for angles on the π/4 grid. |
| `circuit_trotter_synthesis` | `terms`, `time_numerator`, `time_denominator`, `steps`, optional `shots`, `seed` | [Build an ordered evolution circuit](#build-an-ordered-evolution-circuit). Compile a first-order product of Pauli rotations and return a reusable request. |
| `circuit_trotter_plan` | `terms`, `time_numerator`, `time_denominator`, `target_error`, optional `shots`, `seed` | [Find a feasible step count](#find-a-feasible-step-count). Get a circuit that meets the error bound and gate budget or find out which constraint failed. |
| `circuit_trotter_error` | `terms`, `time_numerator`, `time_denominator`, `steps`, `target_error`, optional `shots`, `seed` | [Check a fixed step count against continuous evolution](#check-a-fixed-step-count-against-continuous-evolution). Estimate the operator error of a phase-corrected circuit on up to six qubits. |
| `circuit_strang_synthesis` | `terms`, `time_numerator`, `time_denominator`, `steps`, `target_error`, optional `shots`, `seed` | [Build a symmetric evolution circuit](#build-a-symmetric-evolution-circuit). Compile a second-order product and check its numerical operator error. |
| `circuit_strang_plan` | `terms`, `time_numerator`, `time_denominator`, `target_error`, optional `max_gates`, `shots`, `seed`, `simplify` | [Choose an order and step count](#choose-an-order-and-step-count). Optionally simplify each candidate before checking the gate budget and numerical tolerance. |
| `circuit_observable_bias` | `request`, `terms`, `time_numerator`, `time_denominator`, `pauli`, `target_error`, optional `preparation` | [Check an observable against continuous evolution](#check-an-observable-against-continuous-evolution). Find how far a specific Pauli mean shifts for a given input state. |
| `circuit_commutator_norm` | `first`, `second` | How far two blocks are from commuting, keeping the global phase (`circuit_blocks_commute` forgives it): `max_entry` and `frobenius` of the exact first;second minus second;first, and `commute_exactly`. x then z gives max_entry 2 and frobenius 2.828427 (they only commute up to a phase of pi); z on qubit 0 with x on qubit 1 gives 0. At most 6 declared qubits; no simulator, no hardware |
| `circuit_schmidt_spectrum` | `request`, `qubits` | Schmidt spectrum of the ideal output state across a cut (chosen qubits versus the rest; at most 6 declared qubits, at least one qubit left outside): `weights` (squared Schmidt coefficients, descending, sum 1), `rank` and `max_weight`. Where `circuit_entanglement_entropy` gives one number, this shows the whole spectrum: H(0),CX(0,1) gives [0.5, 0.5], rank 2; H,T,H on qubit 0 then CX(0,1) gives [0.853553, 0.146447], same rank but not maximally entangled. Readout noise ignored; simulation only, no hardware |
| `circuit_controlled` | `request`, `verify` | Builds the version of a circuit controlled by one new last qubit (index n, at most 7 declared qubits in the source). x→cx, z→cz, y→sdg,cx,s, cx→ccx, cz→h,ccx,h, swap→cx,ccx,cx, s/sdg→t,cx,tdg,cx,t (and its mirror); h, t, tdg and ccx are rejected by name (no exact controlled form here). With the control at 0 it is the identity. Returns `request`, `control`, `source_gates`, `gate_count`; `verify` adds an exact `verified.controlled_version` (result up to 6 qubits). X(0),CX(0,1) on 2 qubits gives CX(2,0),CCX(2,0,1): with the control set to 1 the target flips as before, with 0 nothing happens. Static rewrite; no hardware |
| `circuit_fold_known_controls` | `request` | Tracks wires holding a known classical bit (start \|0\>; x, y, swap and fully known controlled gates update it; h makes it unknown) and folds controls that are known: a control at 1 is dropped (CX->X, CCX->CX or X, CZ->Z on the other wire), a control at 0 drops the gate. Returns `folded` (index, gate, `becomes`, wires), `folded_count`, the rewritten `request` and `verified` (exact probabilities agree). X(0),CX(0,1) becomes X(0),X(1). Output state unchanged. No simulator sampling |
| `circuit_inert_controls` | `request` | Finds cx/cz/ccx gates with a control (cz: either wire) still exactly in \|0\> (no x, y, h or swap from a live wire has touched it) and returns `inert` (index, gate, wire), the reduced `request` and `verified` (exact probabilities agree). X(0),CCX(0,1,2) drops the CCX; H(0),CX(1,0),CX(0,1) drops the first CX. Output state unchanged. No simulator sampling |
| `circuit_measurement_dead_gates` | `request` | Finds z/s/sdg/t/tdg/cz gates whose phases the final measurement cannot see (every later gate on their wires only controls or phases them) and returns `dead` positions, the reduced `request` and `verified` (exact output probabilities agree). A phase gate on a wire still in |0> (never a target, no H/X/Y/swap before it; for `cz`, either wire) is also dead: Z,H drops the Z. H,Z,H keeps its Z; X,T,CX(ctrl) drops the T. Distribution-preserving, not unitary-equivalent. No simulator sampling |
| `circuit_restore_layout` | `first`, `second` (same qubits, at most 4) | Appends to `second` the SWAPs that undo its final layout so it equals `first` (CX vs CX,SWAP gives `swaps` [[0,1]]). Returns `equivalent`, corrected `request` (null if no permutation helps), `swaps`, `wire_map`, `verified` (exact check). No simulator |
| `circuit_equivalent_up_to_wires` | `first`, `second` (same qubits, at most 4), `relabel` (`output` default, or `all`) | Whether the circuits agree up to a global phase and a relabeling of wires: `output` permutes only the outputs (final layout after routing: CX vs CX,SWAP gives map [1,0]); `all` renames qubits on input and output (X(0) vs X(1) on 2 qubits). Returns `equivalent`, first `wire_map` (`wire_map[q]` = qubit of `second` playing qubit `q` of `first`), `identity_map`, `max_deviation`. Exact, no simulator |
| `circuit_determinant` | `request` (at most 4 qubits) | Phase of det U in (-pi, pi], `special_unitary` (det U = 1) and `su_phase_radians`, a global phase that makes it 1 (X: pi, not special; S,S,S,S: identity, special). Exact (numpy), no simulator |
| `circuit_eigenphases` | `request` (at most 4 qubits) | Spectrum of the circuit's unitary: `eigenphases` in (-pi, pi], sorted, and `distinct` phases with `multiplicity` (CX on 2 qubits: 0, 0, 0, pi). Phases include the gates' global phase; gaps do not. Exact (numpy), no simulator |
| `circuit_entangling_power` | `request` (exactly 2 qubits) | Zanardi entangling power: average entanglement the circuit creates from random product inputs. CX/CZ give `2/9` (the maximum), local circuits and SWAP give 0. Also `can_entangle`. Exact, descriptive, no simulator |
| `circuit_shrink` | `request` (at most 4 qubits, 24 gates), `tolerance` (0 to 2, default 0) | Greedy shorter rewrite: drops gates while the worst-case distance to the original stays within the tolerance; returns the shrunk `request`, `removed`, `kept`, `distance` and `next_removal` (T, X, T with 0.4 drops one T at 0.3902, 0.3 drops none). Heuristic, not the minimum. Exact (numpy), no simulator |
| `circuit_fuse_single_qubit` | `request` | Fuses runs of 2+ one-qubit gates on a wire into the single gate (or nothing) they equal up to a global phase: `t t t t` gives `z`, `s t tdg` gives `s`, `h z h` gives `x`; returns the rewritten `request`, `fused`, `unfused` (runs that match no single gate) and gate counts. Exact 2x2 arithmetic, no simulator |
| `circuit_duration` | `request`, `durations`, optional `coherence_time` | ASAP schedule with a time per gate kind you supply (none guessed): `makespan`, per-gate `start`/`end`, per-qubit `busy`/`idle`, one `critical_path`; with `coherence_time` also `makespan_over_coherence`, `within_coherence` and qubits whose idle time alone reaches it. A slow gate can move the critical path away from the depth path. Planning figure, no noise model, no simulator |
| `circuit_check_rewrite` | `original`, `rewrite` (same qubits, at most 4), `tolerance` (0 to 2, default 0) | Accepts or rejects a rewrite: `accepted` when the worst-case distance of `circuit_worst_case_distance` is within the tolerance, plus `margin` and `gates_saved` (T vs empty: distance 0.3902, accepted at 0.4, rejected at 0.3). Exact (numpy), descriptive, no simulator |
| `circuit_worst_case_distance` | `first`, `second` (same qubits, at most 4) | Operator-norm distance between two circuits minimised over global phase (0 = equal, 2 = maximum; S vs empty: 0.7654, Z vs empty: 1.4142) and the phase spread; the worst error over all inputs, where `circuit_process_fidelity` is an average. Exact (numpy), no simulator |
| `circuit_process_fidelity` | `first`, `second` (same qubits, at most 4) | Process fidelity `abs(tr(U1†U2))² / 4ⁿ` (global phase ignored; 1.0 = equal) and average gate fidelity between two circuits, to judge approximate rewrites where `circuit_equivalent` only says no. Exact linear algebra, no simulator, no hardware. |
| `circuit_as_pauli` | `request` (at most 4 qubits) | Decides whether the exact unitary is one Pauli string times a global phase and, if so, returns it (`pauli`, qubit 0 first) with the exact `coefficient` and `phase_radians`. Example: `h z h` is `XI` with coefficient 1; `x` then `y` is `ZI` with coefficient −i; `h`, `cx`, `s` are not Pauli (`pauli` null, `best_weight` < 1). No circuit is run |
| `circuit_shots_to_see_all` | `request`, `confidence` (default 0.99) | Smallest shot count that sees every possible outcome at least once, by the union bound on the exact ideal distribution (a Bell pair needs 8 at 0.99). Reports whether it fits the 4096-shot limit and the rarest outcome. Readout noise ignored; local calculation, no hardware. |
| `circuit_concurrence` | `request`, `qubit_a`, `qubit_b` | Exact Wootters concurrence (0 to 1) and entanglement of formation (bits) of the reduced two-qubit state. Counts only quantum entanglement: a Bell pair gives 1, two qubits of a 3-qubit GHZ give 0 (classically correlated, separable). `circuit_quantum_mutual_information` counts both kinds. Shots, seed and noise ignored; local simulation, no hardware |
| `circuit_check_counts` | `request`, `counts`, `level` | Checks a measured histogram against the exact ideal distribution of the circuit: lists `impossible` outcomes (ideal probability 0 but counted), `outside` outcomes beyond the per-outcome binomial z-score of `level`, `total_variation` and `consistent`. A Bell circuit with `00:500, 11:500, 01:24` flags `01` as impossible. Descriptive; per-outcome, no multiple-comparison correction; local calculation, no hardware |
| `circuit_validate_batch` | `requests` | Validates 1 to 20 circuit requests in one call without simulating: per circuit `valid` plus qubits, gates and depth, or the error text; summary with `valid_count`, `invalid_count` and `first_invalid`. A bad candidate does not hide the others; an empty or oversized list is rejected. Static check, no hardware. |
| `circuit_cut_gates` | `request`, `side` | Gates that cross a split of the qubits (`side` = group A, the rest = group B): `crossing` (`index`, `gate`, `qubits`, `ebits`), `count`, `by_gate`, `local_a`, `local_b` and `ebit_bound` (upper bound by convention: 1 per crossing gate, 2 for swap, capped at min(\|A\|, \|B\|)). Example: `cx(0,1), cx(1,2), h(3)` on 4 qubits with `side=[0,1]` gives 1 crossing (`cx(1,2)`), 1 local in A, 1 in B. Static count; not the real entanglement; no simulation, no hardware. |
| `circuit_best_cut` | `request`, `min_group` | Finds the split of the qubits into two groups crossed by the fewest gates (exhaustive, at most 12 qubits; `min_group` = smallest allowed group, default 1; ties go to the most balanced split, then the lowest `side`). Returns `side` (group with qubit 0), `other`, `count`, `crossing`, `local_a`, `local_b`, `ebit_bound`, `candidates`, `zero_cut`. Example: `cx(0,1), cx(1,2), h(3)` with `min_group=2` gives `side=[0,1]`, 1 crossing; with `min_group=1` gives `side=[0,1,2]`, 0 crossings. Static count; no simulation, no hardware. |
| `circuit_wire_reuse` | `request`, optional `schedule` (`asap` default, `alap`, `best`) | `alap` places every gate as late as the same depth allows and `best` keeps whichever of the two fixed schedules needs fewer wires (`asap_width`, `alap_width`, `schedule` in the result); e.g. `cx(0,1), h(1), h(2)` needs 3 wires ASAP and 2 ALAP. Not a search over every gate order. Says how few physical wires the circuit needs if a finished qubit can be reset and reused. Each used qubit is live from its first to its last ASAP layer; a qubit may take over a wire only when the previous holder's last layer is strictly earlier than its own first layer. Returns `min_width`, `saved`, `wires`, `assignment`, `live`, `unused`. Example: the chain `cx(0,1), cx(1,2), cx(2,3)` gives `min_width=2`, `saved=2` (wires `[0,2]` and `[1,3]`); two parallel `cx` need 4. The greedy sweep is optimal for these intervals. Reuse needs mid-circuit measurement and reset: not checked. Static; no simulation, no hardware. |
| `circuit_sparsity` | `request` (at most 4 qubits) | How many basis states each basis input spreads to: `nonzero_entries`, `density`, `max_branching`, `branching_inputs` (q0 is the rightmost bit, as in counts) and `monomial` (every column and row has one nonzero entry, so computational-basis output is deterministic). Example: `cx(0,1)` on 2 qubits is monomial; `h(0)` gives `max_branching=2`. Exact; no simulator, no hardware. |
| `circuit_flatness` | `request` (at most 4 qubits) | Which basis inputs become a uniform superposition: `uniform_inputs` (every outcome with probability 1/2^n), `flat` (all inputs are uniform: readout says nothing about the input), `min_probability`, `max_probability`. Example: `h(0), h(1)` on 2 qubits is `flat` with `uniform_probability=0.25`; `h(0)` alone is not (the extremes are 0 and 0.5). Exact; no simulator, no hardware. |
| `circuit_input_collisions` | `request` (at most 4 qubits) | Which basis inputs a computational-basis readout cannot tell apart: `groups` (inputs with identical outcome probabilities), `distinguishable_classes`, `injective` (the statistics reveal the input). Example: `h(0)` on 2 qubits groups `00`/`01` and `10`/`11` (inputs written like counts, rightmost bit is qubit 0; H turns 0 and 1 into +/-, same probabilities); `cx(0,1)` is injective. Exact; no simulator, no hardware. |
| `circuit_unitary_factors` | `request` | Splits the circuit's unitary into the finest independent qubit groups (exact operator Schmidt rank 1 of every cut, 2 to 4 declared qubits). Example: `cx(0,1), cx(0,1), h(2)` on 3 qubits gives `factors=[[0],[1],[2]]` although the gates connect 0 and 1. Static exact check; no simulator, no hardware. |
| `circuit_symmetric_pairs` | `request` | Lists every pair of qubits the circuit treats interchangeably (exact unitary check of `circuit_is_symmetric` on each pair, at most 6 touched qubits) and the `groups` they form. Example: `cx(0,1), cx(0,2)` on 3 qubits gives `pairs=[[1,2]]`, `groups=[[1,2]]`. Static exact check; no simulator, no hardware. |
| `circuit_line_layout` | `request`, `order` | Judges or finds a placement of the qubits on a line so interacting qubits sit close. With `order` (left to right, a permutation) it scores that placement; without it tries every placement (at most 8 qubits; ties go to the lowest `order`). A multi-qubit gate has `stretch` = distance between its farthest wires; `excess` = sum of `stretch - 1`, `max_stretch`, `far_gates`, `identity_excess` (natural order, for comparison). Example: `cx(0,2), cx(1,3)` has `identity_excess=2`; `order=[0,2,1,3]` gives `excess=0`. Needs no device description; inserts no swaps. Static; no simulation, no hardware. |
| `circuit_utilization` | `request` | How full the ASAP schedule is: `depth`, `mean_width` (gates per layer), `utilization` (occupied wire-slots / depth x qubits), `per_qubit` (`gates`, `busy`) and `least_busy` / `most_busy` (`null` without gates). Example: `cx(0,1), h(0), cx(1,0), cx(1,2)` on 3 qubits gives depth 4, utilization 0.583333, qubit 2 least busy. Static count; says nothing about whether empty slots are removable; no simulation, no hardware. |
| `circuit_interaction_graph` | `request` | How many times each qubit pair interacts: `pairs` (`qubits` [a, b], `count`, most used first), `degree` per qubit, `busiest` (`null` without multi-qubit gates) and `isolated` qubits. Example: `cx(0,1), h(0), cx(1,0), cx(1,2)` gives 0-1 twice, 1-2 once, busiest `[0, 1]`. A ccx counts its three pairs. Static count; no simulation, no hardware. |
| `circuit_depth_blame` | `request` (up to 200 gates) | Which single gates, if removed, would lower the depth: `gates` (`index`, `gate`, `qubits`, `depth_without`, `reduction`, largest first), `depth` and `blame` (first index, `null` when parallel critical paths make no single gate responsible). Example: `h(0), x(0), cx(0,1)` gives depth 3 and blame 0; `h(0), h(1)` gives `null`. Static recount, the reduced circuits are not equivalent to the original; no simulation, no hardware. |
| `circuit_resource_diff` | `first`, `second` (two circuits) | Where one circuit costs more than the other: `per_gate` (each gate kind with `first`, `second`, `delta` = second minus first, largest change first), `totals` for gates, two_qubit, depth, t_count_with_ccx, `costlier` (`first`, `second` or `tie`, by two-qubit count then gates) and `drivers`, the gate kinds that carry the extra cost. Example: `cx(0,1)` against `swap(0,1)` plus `cx(0,1)` gives costlier `second`, driver `swap`. Static count, no simulation, no hardware; it does not check equivalence or fidelity. |
| `circuit_compare_resources` | `requests` (1 to 10 circuits), optional `metric` (`two_qubit` default, `depth`, `gates`, `t_count_with_ccx`) | Static cost of each candidate with `circuit_resources`: per candidate `gates`, `two_qubit`, `depth`, `t_count_with_ccx` or the error; `best` is the valid index with the smallest value of `metric` (ties: the other metrics, then index) and `ranking` lists valid indices best first. Example: `cx(0,1)` against `swap(0,1)` plus `cx(0,1)` gives best 0. Static count, no simulation, no hardware; it does not check that the candidates are equivalent. |
| `circuit_compare_devices` | `request`, `devices` (1 to 6 objects with `directed_map`, optional `basis` and `name`), optional `max_two_qubit_gates`, `max_depth` | Compiles one circuit for each described device with `circuit_compile_for_device` and ranks them: per device `compiled`, `two_qubit_gates_after`, `depth_after`, `compatible` (and `within_budget` if a budget is given) or the error; `best`/`best_name` is the device with fewest two-qubit gates (ties: depth, then index; only within budget when one is given) and `best_request` the compiled circuit. Devices are those you describe, not real device data; gate and depth count only, not fidelity. Static, naive compilation, no hardware. |
| `circuit_compile_batch` | `requests` (1 to 10), `directed_map`, optional `basis`, `max_two_qubit_gates`, `max_depth` | Compiles each candidate for the same device with `circuit_compile_for_device` and ranks them: per candidate `compiled`, `two_qubit_gates_after`, `depth_after`, `compatible` (and `within_budget` if a budget is given) or the error; `best` is the index with fewest two-qubit gates (ties: depth, then index; only within budget when one is given) and `best_request` its compiled circuit. Gate and depth count only, not fidelity. Static, naive compilation, no hardware. |
| `circuit_exact_marginal` | `request`, `qubits` | Exact ideal distribution over a chosen subset of qubits (no shots), in descending index order like `circuit_marginal`, plus the exact Z-parity expectation. Bell with qubits [1] gives {0: 0.5, 1: 0.5} and parity 0. Readout noise ignored; local exact calculation, no hardware. |
| `circuit_postselect` | `request`, `qubit`, `value` (0 or 1) | Exact post-selection on the ideal circuit: probability that `qubit` reads `value`, the conditional distribution of the full bitstrings and, per other qubit, its probability of reading 1 given that reading. Bell with qubit 0 = 1 gives probability 0.5 and qubit 1 deterministic at 1. Impossible readings are rejected. Readout noise ignored; local exact calculation, no hardware. |
| `circuit_check_state` | `request`, `amplitudes`, `tolerance` (default 1e-9) | Checks the ideal output state of a circuit (up to 6 qubits) against a target you supply as a map bitstring -> `[re, im]` (omitted states are 0, qubit 0 rightmost). Returns `matches` (global phase included), `matches_up_to_phase`, `global_phase_radians`, `fidelity` with the normalised target, `target_norm` and `target_is_normalised`. The Bell circuit matches `00`, `11` at 1/sqrt(2); with a minus sign on `11` fidelity is 0. Exact local calculation, no hardware. |
| `circuit_check_unitary` | `request`, `matrix`, `tolerance` (default 1e-9) | Checks a circuit of 1 to 3 qubits against a target unitary you supply (`matrix[row][column]` = `[re, im]`, same layout as `circuit_unitary`). Returns `matches` (global phase included), `matches_up_to_phase`, `global_phase_radians`, both maximum deviations, `worst_entry` and whether the target is unitary. H on one qubit against the Hadamard matrix matches; against `-H` it matches only up to phase (pi). Exact linear algebra, no simulator, no hardware. |
| `circuit_deterministic_qubits` | `request` | Says which qubits always read the same value at the end of the ideal circuit (exact probability of 1 within 1e-9 of 0 or 1). Returns `per_qubit`, `deterministic`, `random` and `known_bits` (qubit 0 rightmost, `?` for random): H on qubit 0 plus X on qubit 1 gives `1?`; a Bell pair gives `??`. Readout noise ignored; local calculation, no hardware |
| `circuit_correlation_groups` | `request` | Splits the qubits into groups joined by exact pairwise quantum mutual information above 1e-9 bits; returns `groups`, `isolated` and `correlated_pairs`. Two independent Bell pairs give `[[0,1],[2,3]]`. Pairwise only (a purely 3-body correlation is not detected). Shots, seed and noise ignored; local simulation, no hardware |
| `circuit_quantum_mutual_information` | `request`, `qubit_a`, `qubit_b` | Exact quantum mutual information (bits) `S(A)+S(B)-S(AB)` between two qubits of the ideal output state, counting classical and quantum correlation. Bell pair = 2; qubit pair inside a 3-qubit GHZ = 1; product = 0. Differs from `circuit_mutual_information` (measured counts). Shots, seed and noise ignored; local simulation, no hardware |
| `circuit_bloch_vector` | `request`, `qubit` | Exact Bloch vector `x,y,z` of one qubit of the ideal output state (all other qubits traced out), plus `length`, `purity` and `pure_on_its_own`. Length 1 = the qubit is a pure state by itself; 0 = maximally entangled (half of a Bell pair). Example: `h`, `s` on qubit 0 gives `(0, 1, 0)`; `h`, `cx(0,1)` gives length 0 on either qubit. Qubit 0 is the least significant bit. Shots, seed and noise ignored; local simulation, no hardware |
| `circuit_device_preflight` | `request`, `basis`, `directed_map`, optional `max_depth`, `max_two_qubit` | One-call readiness report against a described device before compiling: gates outside the basis, cx reversed or absent from the directed map, and exceeded limits, all listed with gate index (nothing stops at the first problem). `next_step` is `circuit_compile_for_device` when basis or connectivity can be fixed, `null` when ready or when only limits fail. Example: `x`, `cx(1,0)`, `cx(0,2)` on map `[[0,1],[1,2]]` with basis `h,cx` gives 1 basis and 2 connectivity issues. Static, nothing rewritten or run |
| `circuit_transition_amplitude` | `request` (at most 8 qubits), `input_bits`, `output_bits` | Exact amplitude `<output\|U\|input>` and probability between any two basis states (rightmost character is qubit 0), not only from all zeros. Example: `h` then `cx` from `10` reaches `10` and `01` with amplitude 0.7071 each. Bad lengths or characters are rejected. No circuit is sampled |
| `circuit_is_transpose_symmetric` | `request` (at most 4 qubits) | Decides whether the exact unitary equals its transpose (U = Uᵀ), global phase kept: the amplitude a→b equals b→a. Returns `symmetric` and `max_deviation`. Example: `h`, `cx`, `s` are symmetric; `y` is not (Hermitian but not symmetric); `x` then `swap` is a 4-state cycle, not symmetric. No circuit is run |
| `circuit_is_hermitian` | `request` (at most 4 qubits) | Decides whether the exact unitary equals its adjoint (U = U†) keeping the global phase, so the circuit can be read as a ±1 observable. Returns `hermitian` and `max_deviation`. Example: `h`, `cx`, `x` are Hermitian; `s` is not; `y z x` is `-i·I`: an involution up to phase but not Hermitian. No circuit is run |
| `circuit_is_real` | `request` (at most 4 qubits) | Decides whether the exact unitary is a real (orthogonal) matrix up to a global phase, so it needs no complex amplitudes. Returns `real`, `max_imaginary` and the `global_phase_radians` removed. Example: `h` and `cx` are real; `s` or `t` are not, but `s` twice (`z`) is. No circuit is run |
| `circuit_is_power_of` | `circuit`, `base` (same qubits, at most 4) and `power` (1 to 64) | Decides whether `circuit` is `base` repeated `power` times, up to a global phase (reported as `global_phase_radians`, with `exact_phase`). When false, `max_deviation`. Example: `t` repeated 4 times is `z`, 3 times is not. Exact unitary; no circuit is run |
| `circuit_equivalent_with_ancillas` | `first`, `second` (same qubits, 2 to 6) and `ancillas` | Like `circuit_equivalent` but only for inputs with every ancilla at zero (outputs compared in full, one common global phase): `equivalent`, `max_deviation`, `first_differing_input`. Example: `cx(0,2) cx(2,1) cx(0,2)` equals `cx(0,1)` with ancilla 2, though `circuit_equivalent` says no. Static linear algebra; no circuit is run |
| `circuit_homogeneity` | `histograms` (2 to 16 count objects, same width), optional `level` ("0.90", "0.95", "0.99"; also CLI `circuit-homogeneity`) | Chi-square test that the runs share one distribution: `statistic`, `degrees_of_freedom`, `p_value`, `homogeneous`, per-run `run_contributions`, `approximation_reliable`. Statistical only; run it before `circuit_merge_counts`. No circuit is run |
| `circuit_top_states` | `counts` object (as above) and optional `top` (integer 1 to 16, default 5; also CLI `circuit-top-states`) | Most frequent outcomes ranked by count (ties by state text), each with count and probability, plus `other_probability` (mass outside the list), `observed_states` and `margin` (gap between first and second). Example: `{"00":20,"01":40,"10":40,"11":0}` with `top` 2 lists 01 then 10 at 0.4 and other 0.2. Descriptive of one sample; runs no circuit |
| `circuit_hamming_weight` | `counts` object (as above); also CLI `circuit-hamming-weight` | Distribution of the number of ones per outcome: count and probability for every weight from 0 to the width, mean weight and variance; runs no circuit. Example: `{"001":30,"010":40,"100":30}` gives all 100 shots at weight 1 (mean 1, variance 0), a conserved excitation number; `{"000":50,"111":50}` gives 50/50 at weights 0 and 3. Descriptive of one sample |
| `circuit_compare_success_rate` | `first` and `second` histograms, `expected` (as in `circuit_success_rate`), optional `level`; also CLI `circuit-compare-success-rate` | Success probability of each sample (each by its own total) and signed delta `second - first`. With `level`, both Wilson intervals and `verdict`: `second_higher`/`first_higher` only if the intervals are disjoint, else `inconclusive`. Example: `{"00":40,"11":40,"01":20}` against `{"00":90,"11":90,"01":20}`, expected `["00","11"]`: 0.8 to 0.9, delta 0.1 (at 0.95 the intervals overlap: inconclusive). Runs no circuit; descriptive, no hardware claim |
| `circuit_compare_hamming_weight` | `first` and `second` objects (as above, same width); also CLI `circuit-compare-hamming-weight` | Per-weight probabilities of both samples (each normalised by its own total) with signed delta `second - first`, delta of the mean weight and total variation distance; runs no circuit. Example: `{"00":50,"11":50}` against `{"00":150,"11":50}` gives distance 0.25 and mean weight change -0.5; proportional samples give 0. Descriptive, no physical equivalence inferred |
| `circuit_parity` | `counts` object (as above) and `qubits`, a list of distinct indices (also CLI `circuit-parity`) | Expectation of the Z product over those qubits: +1 for an even number of ones among them, -1 for odd (one qubit gives ⟨Z⟩, two give ⟨ZZ⟩), with `even`, `odd` and `standard_error`; runs no circuit. Example: `{"00":50,"11":50}` with qubits `[0,1]` gives +1, with `[0]` gives 0. Descriptive of one sample, not a hardware-quality measure |
| `circuit_mutual_information` | `counts` object (as above) and two distinct qubit indices `qubit_a`, `qubit_b` (also CLI `circuit-mutual-information`) | Mutual information in bits between the two qubits, `max_bits` (1) and the joint distribution (states written qubit_b then qubit_a); runs no circuit. Example: `{"00":50,"11":50}` with qubits 0 and 1 gives 1 bit; `{"00":25,"01":25,"10":25,"11":25}` gives 0. Descriptive of one sample; it is not an entanglement or hardware-quality measure |
| `circuit_entropy` | `counts` object (as above) and optional `qubits` (distinct indices, default all; also CLI `circuit-entropy`) | Shannon entropy in bits of the marginal over the chosen qubits, its maximum (one bit per qubit), the `normalized` ratio and the number of distinct outcomes; runs no circuit. Example: `{"00":50,"11":50}` gives 1 bit of 2 (0.5); with `[0]` 1 bit of 1. Descriptive of one sample; it is not an entanglement or hardware-quality measure |
| `circuit_confidence` | `counts` object (as above) and optional `level` (`"0.90"`, `"0.95"` default, `"0.99"`; also CLI `circuit-confidence`) | Wilson score interval (`low`, `high`) of each outcome probability, ascending state order. Example `{"0": 50, "1": 50}` at 0.95: both about 0.4038 to 0.5962. Sampling uncertainty of one sample only; no circuit run, nothing about hardware |
| `circuit_independence` | `counts`, `qubit_a`, `qubit_b` (different, in range) and optional `level` (also CLI `circuit-independence`) | Chi-square test (2x2, 1 degree of freedom) that two qubits are independent in one measured histogram: `joint_counts`, `statistic`, `p_value`, `independent`, `approximation_reliable`. Example `{"00": 40, "01": 10, "10": 10, "11": 40}`: statistic 36, not independent; a constant qubit gives 0 degrees of freedom. Statistical only, not evidence of entanglement; no circuit is run |
| `circuit_chsh` | `ab`, `ab_prime`, `a_prime_b`, `a_prime_b_prime` (four measured histograms of one width) and optional `qubit_a` (0), `qubit_b` (1) (also CLI `circuit-chsh`) | CHSH value `S = E(ab) - E(ab') + E(a'b) + E(a'b')` with each correlator `E = P(bits equal) - P(bits differ)`; returns `correlators`, `s`, `standard_error`, `exceeds_classical_bound` (|S| > 2), `standard_errors_beyond_bound` and the 2*sqrt(2) bound. Example: three histograms with E = 0.7 and one with E = -0.7 give S = 2.8 (about 5.6 standard errors beyond 2). Descriptive only: measurement bases are not checked and it is not a hardware or physical claim; no circuit is run |
| `circuit_chsh_circuits` | optional `shots` (1024), `seed` (0) (also CLI `circuit-chsh-circuits`) | The four Bell-pair `circuit_simulate` requests (keys `ab`, `ab_prime`, `a_prime_b`, `a_prime_b_prime`, seeds `seed`..`seed+3`) that produce the histograms for `circuit_chsh`: Alice measures Z or X, Bob (Z+X)/sqrt(2) or (X-Z)/sqrt(2), using only h, s, t and cx. Ideal S = 2*sqrt(2). Nothing is simulated by this call; local ideal simulation, not a hardware claim |
| `circuit_chsh_noise` | `readout_error` (above 0, up to 0.5), optional `shots` (1024), `seed` (0), `level` ("0.95"), `readout_error_one` (0 to 0.5: P(read 0 given 1), making the flip asymmetric; the reference becomes `2*sqrt(2)*(1-p-q)^2 + 2*(q-p)^2`), `correct_readout` (false; needs errors below 0.5: adds `corrected` with S recomputed after undoing the known flip, unclipped, to compare with 2*sqrt(2)) (also CLI `circuit-chsh-noise`) | Simulates the four `circuit_chsh_circuits` settings ideally and with readout flips (same seeds) and returns both `circuit_chsh` summaries, `s_change` and the analytic `expected_noisy_s = 2*sqrt(2)*(1-2p)^2` (a large-sample reference, not a measurement). Local simulation, not a hardware claim |
| `circuit_readout_estimate` | `zeros` (histogram of a circuit with no gates), `ones` (same width, every qubit flipped with X) and optional `level` ("0.95") (also CLI `circuit-readout-estimate`) | Estimates `readout_error` (share of bits read 1 in `zeros`) and `readout_error_one` (share read 0 in `ones`) with Wilson intervals, per-qubit rates, `max_qubit_spread` and `correct_with` (ready for `circuit_readout_correct`, null if a rate is 0.5 or more). Sampling estimate only; no circuit is run and nothing is inferred about hardware |
| `circuit_readout_estimate_mixed` | `counts` (histogram of ONE calibration circuit), `prepared` (the known bitstring prepared with X, qubit zero on the right, with at least one 0 and one 1) and optional `level` (also CLI `circuit-readout-estimate-mixed`) | Same rates as `circuit_readout_estimate` from a single run: bits prepared 0 give `readout_error`, bits prepared 1 give `readout_error_one`, with Wilson intervals and `correct_with`. Pools qubits, so no per-qubit spread. Sampling estimate only; no circuit is run |
| `circuit_readout_calibrate_correct` | `counts` (histogram to fix), `calibration` + `prepared` (as in `circuit_readout_estimate_mixed`), optional `level` and `nearest_valid` (also CLI `circuit-readout-calibrate-correct`) | One step: estimates the asymmetric rates from the calibration histogram and undoes them on `counts` (same width); returns the `circuit_readout_correct` report plus the `calibration` estimate. Refuses a rate of 0.5 or more. Quasi-distribution; no circuit is run |
| `circuit_significance` | `first`, `second` histograms (as above, same width) and optional `level` (`"0.90"`, `"0.95"` default, `"0.99"`; also CLI `circuit-significance`) and optional `margin` in (0, 0.5] (adds `sample_size_check`: worst-case shots needed per sample for that half-width and whether each sample has them; samples of 100 and 400 at margin 0.05 need 385, so only the second suffices) | Pearson chi-square test of homogeneity: `statistic`, `degrees_of_freedom`, `p_value`, `significant` (p < 1 - level) and `approximation_reliable` (false when an expected count is below 5). Example `{"00": 50, "11": 50}` vs `{"00": 150, "11": 50}`: statistic 18.75, significant; proportional samples give p = 1. Statistical comparison of two samples only; no circuit run, nothing about hardware |
| `circuit_compare_noise` | Object under `request`, `readout_error` in (0, 0.5], optional `top`, optional strict boolean `rank_states` (adds `state_ranking`: the `top` most frequent outcomes of the ideal and noisy histograms; X on both qubits gives `11` at 1.0 ideal), optional strict boolean `benchmark` (adds `benchmark` with the `circuit_heavy_output` and `circuit_linear_xeb` results of the noisy histogram against the sampled ideal one; X on both qubits with 0.2 gives heavy share and XEB `4*p(11)-1`, about 0.64 and 1.56; descriptive, no hardware claim; `circuit_compare_noise_calibrated` accepts the same strict boolean `benchmark`) | Simulates the same circuit and seed twice, ideal (`readout_error` 0) and with simulated readout bit flips, and returns both histograms plus the `circuit_compare_histograms` comparison and a `significance` field (the `circuit_significance` chi-square verdict on the two samples; descriptive only, `significant` true means the difference exceeds sampling noise, not that hardware improved). Example: Bell with 0.25 gives about 0.375 of 01 or 10 (theory 2e(1-e)). Local simulation only; not a hardware measurement. Also from the CLI: `echo '{"request":{...circuit_example plus shots/seed...},"readout_error":0.25}' \| python -m quantum_mcp circuit-compare-noise` (keys `request`, `readout_error`, optional `top` and `energy_terms`, the same list as `circuit_ising_energy`, which adds an `energy` block with ideal and noisy mean energy and their difference; invalid values exit with code 2 without simulating). |

For Python, import `quantum_mcp.circuit_api` and call the same names with
the request as a positional argument. The SDK creates a QuantumCircuit
from the gate list. Statevector supplies the ideal probabilities. Aer
samples on one CPU thread. The original Qiskit MCP handles QASM and QPY
preparation in the separate Bell pilot. This interface accepts gate lists
only. It has no provider jobs, arbitrary code, file inputs or mid-circuit
measurement.

Use 1–8 qubits initially in zero, 0–128 gates, 1–4096 shots, an integer
seed from 0 to 4294967295 and a readout probability from 0 to 0.5.
Each gate has distinct zero-based operands in control-then-target order
when applicable. Supported single-qubit gates are x, y, z, h, s, sdg, t
and tdg. Two-qubit gates are cx, cz and swap. The three-qubit gate is ccx.
The least significant bit on the right is qubit 0. Probabilities include
all outcomes. Counts omit outcomes that never occurred. At most two
workers run concurrently per server, each with a 30-second deadline.

### Plan a first-order evolution

How many Lie–Trotter steps suffice to approximate evolution under
`H = 2X − 3Z` for half a time unit? Call `circuit_trotter_bound` over MCP
with a trial budget of four steps and an operator-norm tolerance of 0.125.

```json
{
  "terms": [{"pauli": "X", "coefficient": 2}, {"pauli": "Z", "coefficient": -3}],
  "time": 0.5,
  "steps": 4,
  "target_error": 0.125
}
```

The bound is 0.375, so the four-step estimate is inconclusive.
`steps_for_target` gives 12. Retry with 12 steps to obtain
`error_bound = 0.125` and `target_met = true`. Fewer steps might work.
The calculation gives an upper bound without executing a circuit.

For a time-independent Hamiltonian, each of the `r` steps applies one
ideal exponential per listed term for time `t/r`, with ℏ = 1. Each pair
of anticommuting Pauli strings has commutator operator norm twice the
absolute product of its coefficients. The first-order bound is therefore
`min(2, t²/r × sum(abs(a_i × a_j)))`, summed once over such pairs.
The cap follows from unitarity. For `XX` and `ZZ` the two local sign
changes cancel, the bound is zero and one step suffices.

Use the same 1–64 terms as `circuit_hamiltonian_expectation`, all with
1–8 letters per string, qubit zero on the right. Terms keep their
individual weights, including repeats. Use finite coefficients and signed
time, a target in (0, 2] and a positive integer step count. Integer inputs
are limited to ±(2⁵³ − 1). A larger required count yields
`steps_for_target = null` and `exceeds_step_limit = true`. Comparisons
use the decimal representation of the received numbers and the displayed
bound rounds upward when necessary. Gate synthesis, noise and measurement
errors are outside this estimate.

### Measure a Pauli word with final Z readout

Send the following to `circuit_pauli_measurement` over MCP. This example
prepares the Bell state (|00⟩ + |11⟩)/√2 and asks for YY.

```json
{
  "request": {
    "schema_version": 1, "qubits": 2, "shots": 81, "seed": 13, "readout_error": 0,
    "gates": [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]}]
  },
  "pauli": "YY"
}
```

1. Pass the returned `request` to `circuit_simulate`. The compiler adds
   `sdg` followed by `h` on each of qubits 0 and 1. Each of the 81 outcomes
   is now 01 or 10. The original circuit would only give 00 and 11.
2. Pass the simulator's `counts` and the compiler's `parity_qubits` (here
   `[0, 1]`) as `qubits` to `circuit_parity`. All 81 outcomes have odd
   parity, so the estimated expectation is −1. To check the ideal value,
   pass the **original** request and word to `circuit_pauli_expectation`.

The rightmost letter acts on qubit zero. X adds H, Y adds S† then H,
Z needs no change and I excludes the wire from parity. For example,
`XIY` uses qubits 0 and 2. For all I, use `constant_expectation = 1`
directly and skip both calls. For other words this field is null.

The compiled circuit must fit in 128 gates including the basis changes.
Shots, seed and readout settings carry over. Sampling and readout errors
can shift a measured estimate away from the ideal mean. Compilation
uses no simulator or hardware.

### Share a measurement across Pauli words

Send this Bell example to `circuit_measurement_plan` over MCP.

```json
{
  "request": {
    "schema_version": 1, "qubits": 2, "shots": 81, "seed": 13, "readout_error": 0,
    "gates": [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]}]
  },
  "paulis": ["XI", "IX", "XX", "YY", "II"]
}
```

Run `circuit_simulate` once for each `groups[i].request` and keep the counts
under index `i`. Each entry of `terms` corresponds to one input position,
including duplicates. Use its zero-based `group` to select counts and pass
`parity_qubits` as `qubits` to `circuit_parity`.

| Word | Group and basis | Parity qubits | Expected behavior without noise |
|---|---|---|---|
| XI | 0 · XX | [1] | Same sample mean as IX, ideal mean zero |
| IX | 0 · XX | [0] | Same sample mean as XI, ideal mean zero |
| XX | 0 · XX | [0, 1] | +1 |
| YY | 1 · YY | [0, 1] | −1 |
| II | null | [] | Use `constant_expectation` +1 directly |

Here `circuit_count` is 2 and `total_shots` is 162. Sampling each nonconstant
word separately would take 324 shots at the same 81 shots per circuit.
Shared shots can correlate estimates. Each request preserves the original
seed and readout settings. The planner itself performs no sampling.

Supply 1–64 words of the circuit width, qubit zero on the right. I leaves
an axis free. Other letters on a shared qubit must match, so even commuting
words such as XX and YY can require separate local bases. The planner tries
words with more active qubits first, then alphabetical order. It picks the
first compatible group that fits 128 gates, including basis changes. It can
split a group to fit. If a single word cannot fit, the entire request fails.
This rule does not guarantee the fewest possible groups.

### Build a Pauli rotation

To implement a single term `exp(−i t c P)`, choose `θ = 2 t c`.
`circuit_pauli_rotation` takes the angle as `θ = π × numerator / denominator`
and returns a circuit for `exp(−i θ P / 2)` up to global phase.
For a rotation of −3π/4 about Y on qubit 2 and X on qubit 0, call it with

```json
{"pauli": "YIX", "numerator": -3, "denominator": 4, "shots": 81, "seed": 13}
```

Pass the returned `request` directly to `circuit_check_unitary` or
`circuit_simulate`. The middle wire stays idle. Multiplying the circuit
matrix by `exp(i π k / 8)` with `k = phase_correction_pi_over_8` gives the
requested operator. Here `k = 3`. The correction has no effect on counts,
but becomes a relative phase if the block is controlled. A full 2π rotation
returns an empty circuit with `k = 8`. An all-I word also needs no gates.

The word takes 1–8 letters from I, X, Y and Z, with qubit zero on the right.
Both angle fields must be integers within ±(2⁵³ − 1). The denominator
defaults to 1 and must be positive. The tool rejects off-grid angles such
as π/3 without rounding. Change the numerator in the example to 4 for
a π rotation. From 000, all 81 shots then give 101 with zero readout error.
The defaults are 1024 shots and seed 8142.

### Build an ordered evolution circuit

Does the sequence of two noncommuting terms change a simulated observable?
For `H = X + Z` at time π/2, ask `circuit_trotter_synthesis` for two steps.

```json
{
  "terms": [{"pauli": "X", "coefficient": 1}, {"pauli": "Z", "coefficient": 1}],
  "time_numerator": 1, "time_denominator": 2, "steps": 2,
  "shots": 81, "seed": 13
}
```

Starting in zero, each step applies X rotation first and Z rotation second.
The eight gates implement `(Rz(π/2) Rx(π/2))²` up to phase. Pass the
returned `request` and `pauli = "X"` to `circuit_pauli_expectation`.
The result is 0. Reverse the two terms, rebuild and repeat to get 1.
This order effect comes from the first-order approximation. The exact
exponential of the sum is independent of how you list the terms.

Time is `π × time_numerator / time_denominator`, with ℏ = 1.
The bound tool takes numeric time in reciprocal energy units. For synthesis,
provide the exact ratio to π. Use 1–64 equal-width Pauli words of 1–8 letters.
Each term with coefficient c contributes a rotation by `2 t c / steps` in
every step. Repeated terms retain their positions. Decimal coefficients use
their received decimal representation. Integer inputs are bounded by
±(2⁵³ − 1), with positive denominator and step count. A proposed step count
from the bound tool can still fail the grid or gate budget.

`rotations_per_step` reports each angle in units of π/4 modulo 16.
Multiply the returned circuit matrix by `exp(i π phase_correction_pi_over_8 / 8)`
to recover the ordered product. The correction is 8 in the example.
Three steps would need π/3 rotations and are rejected. Requests above
128 gates also fail. For a deterministic retry, set the X coefficient to 2,
time to π/4 and steps to 1. With the same settings, `circuit_simulate`
returns 81 ones on local Aer.

### Find a feasible step count

For `H = X + Z` at time π/2, the ideal bound suggests three steps for
an operator-norm tolerance of 1. Three steps would require π/3 rotations.
To find a circuit you can run, call `circuit_trotter_plan` over MCP with

```json
{
  "terms": [{"pauli": "X", "coefficient": 1}, {"pauli": "Z", "coefficient": 1}],
  "time_numerator": 1, "time_denominator": 2, "target_error": 1,
  "shots": 81, "seed": 13
}
```

The result has `status = "ready"`, `steps_for_target = 3` and `steps = 4`.
Each step applies X and Z rotations of π/4 in that order. The 16 gates
give an ideal splitting error bound of π²/16 (about 0.617). Pass `request`
to `circuit_simulate`. For matrix comparisons, apply the returned phase
correction of 8 eighths of π as in the synthesis example above.

The planner tries 1–128 steps in increasing order. It preserves term order
and uses the same input limits as synthesis. Each step count must divide
every full rotation expressed in units of π/4. The planner evaluates the
first-order bound with a rational upper approximation to π. It returns
the first qualifying circuit, without optimizing gate count. The tolerance
must be in (0, 2]. A missing `request` is represented by JSON null.

| Status | Meaning | Example change |
|---|---|---|
| `angle_grid` | The term at zero-based `term_index` cannot be divided into equal π/4-grid rotations. | Set the time denominator to 3. |
| `bound` | The sufficient step count exceeds the largest compatible count searched. Actual error is unknown. | Set the tolerance to 0.5. Five steps would suffice by the bound, but only 1, 2 and 4 fit the grid. |
| `gate_limit` | Every compatible count that meets the bound exceeds 128 gates in this construction. | Use 64 copies of ZZZ with coefficient 1 at time π/2. |

Invalid inputs such as a zero tolerance raise an error. For a deterministic
retry use `2X + Z`, time π/4 and tolerance 1.5. One step suffices and the
returned request gives 81 ones on ideal local Aer. The bound covers ideal
splitting error only. It does not predict measurement noise or device error.

### Check a fixed step count against continuous evolution

What if the planner returns `bound`? For small systems you can check a
specific circuit numerically. For example, call `circuit_trotter_error`
over MCP with the same terms and time, four steps and a tighter tolerance.

```json
{
  "terms": [{"pauli": "X", "coefficient": 1}, {"pauli": "Z", "coefficient": 1}],
  "time_numerator": 1, "time_denominator": 2, "steps": 4,
  "target_error": 0.5, "shots": 81, "seed": 13
}
```

The 16-gate circuit has `operator_error` of about 0.2302809401. The
analytical `error_bound` is about 0.6168502751. Only the latter provides a
guarantee. Each row uses the same circuit and changes only `target_error`.

| Tolerance | `numerical_target_met` | `bound_certifies_target` |
|---|---|---|
| 1 | true | true |
| 0.5 | true | false |
| 0.2 | false | false |
| 0.230280940108 | null | false |

The tool builds the ordered product, applies its global phase correction
(π here) and measures the largest singular value of the difference from
exp(−i t H). It uses all input states, including idle wires. The reference
comes from diagonalizing the full time-weighted Hamiltonian in complex
double precision. A numerical decision within `decision_margin` (1e−9) of
the threshold is left open. The margin is a precaution for roundoff.
Numerical uncertainty can vary across systems.

Use 1–64 terms on 1–6 qubits, 1–128 steps, at most 128 gates, tolerance
in (0, 2] and the same angle grid as synthesis. To limit phase arguments,
the sum of |t c| over all terms must be at most 32π. Three steps in this
example fail the grid check. For a valid retry use `2X + Z`, time π/4,
one step and tolerance 1.5. Pass the returned `request` to
`circuit_simulate` for 81 ones with the settings above. This checks
execution of the compiled circuit. The operator error itself is independent
of shots and seed and describes ideal evolution only.

### Build a symmetric evolution circuit

For X + Z at time π/2, the first-order circuit above misses a tolerance
of 0.2 even with four steps. Try two steps of second-order Strang splitting
by calling `circuit_strang_synthesis` over MCP with this request.

```json
{
  "terms": [{"pauli": "X", "coefficient": 1}, {"pauli": "Z", "coefficient": 1}],
  "time_numerator": 1, "time_denominator": 2, "steps": 2,
  "target_error": 0.2, "shots": 81, "seed": 13
}
```

| Circuit | Steps | Gates | Ideal operator error, numerical |
|---|---|---|---|
| First order | 2 | 8 | 0.5186714 |
| First order | 4 | 16 | 0.2302809 |
| Symmetric | 2 | 11 | 0.1896493 |

Each symmetric step applies an X rotation by π/4, a Z rotation by π/2
and another X rotation by π/4. The two X rotations at the step boundary
combine into a single π/2 rotation. The returned `rotations` list gives
the signed angle in units of π/4 for each block in execution order.
Pass `request` to `circuit_simulate` as returned. For matrix comparisons,
multiply the circuit unitary by exp(i π `phase_correction_pi_over_8` / 8).
Here the correction is 8, so the factor is −1.

For more terms, apply half steps in list order up to the last term,
the last term for a full step, then the half steps in reverse order.
A single term takes a full step. Each rotation must fit the π/4 grid.
Changing the example to four steps requires X rotations by π/8 and fails.
To retry, use Z followed by 2X at time π/4 in one step, with tolerance 1.5.
The resulting three gates give 81 ones on ideal local Aer.

The same resource and numerical limits as the fixed-step check apply.
The 128-gate limit applies after joining the outer half steps. The
symmetric method has its own numerical error estimate. It carries no
first-order certificate. A valid circuit is returned even when
`numerical_target_met` is false or null. Tightening the example tolerance
to 0.18 yields false. A result within 1e−9 of the threshold yields null.
The improvement in the table is specific to this example.

### Choose an order and step count

Can a circuit for X + Z at time π/2 reach an ideal operator error below 0.2
with nine gates? Send this input to `circuit_strang_plan` over MCP.

```json
{
  "terms": [{"pauli": "X", "coefficient": 1}, {"pauli": "Z", "coefficient": 1}],
  "time_numerator": 1, "time_denominator": 2, "target_error": 0.2,
  "max_gates": 9, "shots": 81, "seed": 13
}
```

The result is `ready` with `order` equal to `[1, 0]` (Z then X) and `steps`
equal to 2. Each step places X between two Z half steps. Combining the
adjacent Z rotations gives nine gates. Keeping the input order takes eleven.
Both orders give numerical error 0.1896493 here. Their matrices differ.
Pass the returned `request` directly to `circuit_simulate`. For a matrix
comparison apply the phase correction described above, here a factor of −1.

Set `max_gates` to 8 and retry. Of four order and step combinations on
the grid, just two fit. The smallest error in budget is 0.9352646.
`status` is `gate_limit` and `minimum_match.gate_count` is 9. The planner
never returns a request over budget. To try a different case after an
invalid budget such as 129, use X + 0.5 Z at the same time with three
gates and tolerance 1.5. One step in order Z, X gives 81 ones on ideal Aer.

The planner checks all permutations of **one to four original term indices**
and counts from 1 through 128 steps. Repeated terms retain separate indices.
The last term must fit a full step and the others must fit half steps on the
π/4 grid. This bounds the search at 24 × 128 pairs. The fixed-order compiler
above still accepts up to 64 terms. Both use at most six qubits and require
the sum of |time × coefficient| over all terms to be at most 32π.

- `max_gates` defaults to 128 and accepts integers from 0 to 128. A zero
  gate circuit may still have a global phase. The tolerance is in (0, 2].
- `minimum_match` minimizes gates, then steps, then the zero-based index
  sequence among numerical passes through the 128-gate compiler limit.
  `best_in_budget` minimizes estimated error within the requested budget.
  Each is null when its candidate set is empty. `search` reports the
  number of pairs on the grid, under the compiler limit and within budget.
- Only `ready` supplies an executable request. Otherwise `angle_grid` means
  no order fits the grid. `inconclusive` means a feasible error falls within
  10⁻⁹ of the target with no clear pass in budget. `gate_limit` means no
  circuit fits or a match requires more gates. `target_missed` means the
  evaluated circuits missed the target. These results cover this compiler
  and search space only. They give no analytical guarantee or hardware data.

**Can three gates meet the same tolerance?** Set `"max_gates": 3` and add
`"simplify": true` to the original X + Z input. The planner selects T, H, T
with two steps in order Z, X. It removes six gates at positions 1 through 6
(zero-based). The correction changes from 8 to 10 units of π/8, so multiply
the shorter matrix by exp(i 10π/8) to recover the same symmetric product.
The ideal operator error remains 0.1896493. With two gates, the planner
returns `gate_limit` and reports three gates in `minimum_match`.

By default the budget applies directly after joining outer halves.
Enabling `simplify` adds one left-to-right pass of
`circuit_find_identity_blocks` with `max_length` set to 8 on each candidate
that compiled within 128 gates. The planner checks the resulting gates and
phase against the continuous evolution before ranking them. The search can
take longer and other rewrites could yield shorter circuits.
For a ready result, `simplification` records the original gate count, phase
correction and removed blocks with exclusive stop positions. Rotation
costs refer to the original decomposition. Use the top-level `gate_count`
and `phase_correction_pi_over_8` with the returned request.

### Check an observable against continuous evolution

The three-gate plan above meets an operator tolerance of 0.2. Does the
expected value of Z also stay within 0.2 of the continuous result?
Send the following to `circuit_observable_bias` over MCP. The `request` is
the evolution circuit alone, exactly as returned by the planner.

```json
{
  "request": {
    "schema_version": 1, "qubits": 1, "shots": 81, "seed": 13,
    "readout_error": 0,
    "gates": [
      {"gate": "t", "qubits": [0]},
      {"gate": "h", "qubits": [0]},
      {"gate": "t", "qubits": [0]}
    ]
  },
  "terms": [{"pauli": "X", "coefficient": 1}, {"pauli": "Z", "coefficient": 1}],
  "time_numerator": 1, "time_denominator": 2,
  "pauli": "Z", "target_error": 0.2
}
```

Starting from zero, the continuous evolution gives
`continuous_expectation` = cos²(π/√2) ≈ 0.3668723. The circuit gives
`circuit_expectation` ≈ 0. Its signed `bias` is the circuit mean minus the
continuous mean, about −0.3668723. Here `absolute_bias` exceeds 0.2 and
`numerical_target_met` is false. A decision within 10⁻⁹ of the requested
tolerance returns null. Global phase cancels in both means.

To start from one, add a separate `preparation` request with the same
settings and a single X gate on qubit zero. Both branches start from that
prepared state. The bias changes sign to +0.3668723. A two-qubit preparation
would fail the width check. For an exact control, omit preparation, keep
only X in `terms` and replace the three gates in `request` with X. Both
means are −1 and the bias vanishes to numerical precision.

Use one to six qubits and 1 to 64 Pauli terms. Qubit zero is the rightmost
letter in each word. Each circuit can have up to 128 gates. Time is
π × numerator / denominator and can be off the synthesis grid. The sum of
|time × coefficient| must stay within 32π. The tolerance is in (0, 2].
The result concerns one ideal input and observable. It ignores the shot
count, seed and readout settings. It gives no sampling or device error.

### Edit a circuit, then simulate it (MCP)

Edit tools (`circuit_remove_gate`, `circuit_replace_gate`, `circuit_insert`,
`circuit_swap_gates`, `circuit_reverse_gates`, `circuit_find_gates`) take
zero-based integer indexes (booleans are rejected) and keep the shots, seed
and readout settings. Take `x(1), cx(1,0)` with 2 qubits, 81 shots, seed 13
and no readout error:

1. `circuit_simulate` gives `{"11": 81}`.
2. `circuit_remove_gate` with `index` 1 removes the `cx`; simulating the
   result gives `{"10": 81}`.
3. `circuit_insert` with `index` 1 and the removed gate restores the original
   gates, and simulating again gives `{"11": 81}` with the same
   `input_sha256`.

Local Aer simulation only: no hardware and no provider. The CLI is not
covered here; `tests/test_circuit_edit_journey.py` runs this path over MCP.

### Inspect an imported circuit, then simulate it (MCP)

Import OpenQASM 2.0 with `circuit_from_qasm` (it returns the circuit under
`request`), then pass that request to the static tools. Take 3 qubits with
`x(1), h(0), x(0), h(0), cx(1,2)` (81 shots, seed 13):

1. `circuit_draw` gives a text diagram with `depth` 3.
2. `circuit_critical_path` returns one longest chain (`length` equals `depth`).
3. `circuit_gate_slack` marks gates 1, 2 and 3 as critical and gates 0 and 4
   as movable without raising the depth; the chain from step 2 is a subset
   of the critical gates.
4. `circuit_simulate` gives `{"110": 81}`: `h, x, h` leaves qubit 0 at 0,
   while `x(1)` and `cx(1,2)` set qubits 1 and 2.

Rotations or parameters in the QASM are rejected, never approximated. Static
analysis plus local Aer only: no hardware and no provider. These tools only
report; they do not move gates. `tests/test_circuit_inspect_journey.py` runs
this path over MCP stdio.

### Simplify and verify a wide circuit (MCP)

`circuit_simplify` with `verify` true compares the original and the simplified
circuit exactly, up to 6 qubits **touched by gates**; idle declared qubits do
not count. With 8 declared qubits and `x(1), h(5), h(5), cx(1,0)` (81 shots,
seed 13), simplify removes the two `h(5)` and `verified.equivalent` is `true`;
simulating either circuit gives `{"00000011": 81}`. If gates touch 7 or more
qubits, the simplified circuit is still returned but `verified.equivalent` is
`null` with a `skipped` reason. Local Aer only; `tests/test_circuit_simplify_journey.py`
runs this over MCP.

Opt-in Pauli rewrites, each one gate shorter, exact, off by default and not part
of `all_rules` (every one must be asked for by name and needs both Paulis to be
the direct neighbours of the two-qubit gate on that wire):

| Option | Rewrite | Report keys |
| --- | --- | --- |
| `z_target` | `z(t) cx(c,t) z(t)` -> `cx(c,t) z(c)` | `shifted`, `shifted_gates` |
| `y_control` | `y(c) cx(c,t) y(c)` -> `cx(c,t) x(t)` | `turned`, `turned_gates` |
| `y_target` | `y(t) cx(c,t) y(t)` -> `cx(c,t) z(c)` | `carried`, `carried_gates` |
| `x_cz` | `x(a) cz(a,b) x(a)` -> `cz(a,b) z(b)` | `crossed`, `crossed_gates` |

Example (2 qubits, 81 shots, seed 13): `x(0), y(1), cx(0,1), y(1)` has 4 gates;
with `y_target` true it becomes `x(0), cx(0,1), z(0)` (3 gates), `verified.equivalent`
is `true` and both circuits simulate to the same single outcome. Without the
option nothing changes. Local Aer only, no hardware; the `uso_` tests are in
`tests/test_circuit_simplify_y_control.py` and `tests/test_circuit_simplify_y_target.py`.

### Read the structure of a Clifford circuit (exact, static)

Five tools answer structure questions without sampling; none uses shots, seed
or noise, and none touches hardware. They take the same `request` as
`circuit_simulate`. With the Bell circuit from `circuit_example` (`h(0)`, `cx(0,1)`):

- `circuit_clifford_tableau`: image of X and Z per qubit (up to 4 declared
  qubits). Qubit 0 gives `x` = `IZ` and `z` = `XX`; `clifford` is `true`. A `t`
  gate makes `clifford` `false` and lists `non_clifford_generators`.
- `circuit_stabilizers`: generators of the prepared state, here `XX` and `ZZ`
  (sign 1). `X` on one qubit gives `-Z`; a non-stabilizer state reports
  `stabilizer_state` `false`.
- `circuit_stabilizer_group`: the whole group with signs, here `XX`, `-YY`,
  `ZZ` (`group_size` 4, identity not listed).
- `circuit_t_depth`: longest chain of `t`/`tdg` gates (`t_depth`), `t_count`
  and `t_layers`. Bell gives 0; `ccx` is not decomposed.
- `circuit_entangling_layers`: which multi-qubit gates run together. Bell gives
  `entangling_depth` 1 and layer 1 with gate position 1 on pair `[0, 1]`. For
  `h(0), cx(0,1), cx(2,3), cx(1,2)` (4 qubits) it gives depth 2: layer 1 holds
  gates 1 and 2, layer 2 holds gate 3. It complements `circuit_resources`,
  which only gives the depth number.

Local and descriptive: it says what the circuit does exactly, not how a device
would run it. `tests/test_circuit_entangling_layers.py` runs the layers over MCP.

### Prune a circuit and simulate it (`circuit_prune`)

`circuit_prune` greedily drops the gates that move the exact output least, up to a
total-variation `tolerance`. It returns `removed` (original positions), `kept`
(original positions that survive), `probabilities` (`original` and `pruned`, exact
and ideal) and the pruned `request`, which `circuit_simulate` accepts as is. With
`h, t, h` on one qubit and tolerance 0.15, `t` (index 1) goes, `kept` is `[0, 2]`
and simulating the pruned circuit (81 shots, seed 13) gives `{"0": 81}`. It is an
approximation of the distribution, not of the unitary; at most 24 gates, local Aer
only. `tests/test_circuit_prune_journey.py` runs this over MCP.

### Review a circuit before running it (`circuit_lint`)

`circuit_lint` is a static review in one call: empty circuit, idle qubits and
gates that cancel exactly. Optional arguments: `fix=true` also returns the
cleaned circuit (`fixed`, without cancelling gates or idle qubits);
`basis=[...]` flags gates outside a device basis; `directed_map=[[0,1]]`
flags `cx` gates that are `reversed` or `absent` in a directed coupling map
(`ccx` outside the map is `unsupported`). Without those arguments the output
is unchanged.

Take 3 qubits with `h(0), h(0), cx(1,0)`, `fix=true` and `directed_map=[[0,1]]`:

- `coupling_violation`: `cx(1,0)` at index 2 is `reversed`; fix with `circuit_orient_cx`.
- `idle_qubit`: qubit 2.
- `removable_gates`: the two `h(0)` at indexes 0 and 1 (2 gates removed).
- `fixed`: 2 qubits and the single gate `cx(1,0)`; `clean` is `false`.

Static analysis only: nothing is simulated and `fix` does not reorient gates.
`tests/test_circuit_lint.py` exercises this over MCP and the documented example
in `test_doc_ejemplo_circuit_lint_docs`.

### Find independent parts of a circuit (`circuit_components`)

`circuit_components` groups the qubits linked by chains of multi-qubit gates
(`cx`, `cz`, `swap`, `ccx`). For `h(0), cx(0,1), h(2), cx(2,3)` on 4 qubits it
returns two components, `[0, 1]` with gates `[0, 1]` and `[2, 3]` with gates
`[2, 3]`, `separable: true` and no idle qubits; adding `cx(1,2)` leaves one
component. Qubits no gate touches are listed in `idle`. Static analysis: no
simulation, no hardware. Verified through the Python API only; the MCP
registration is not exercised over stdio in this environment.

## Receipts and limits

Send the same input to `circuit-receipt`, save the returned JSON in UTF-8
and keep its `receipt_sha256` separately. Pipe that receipt to
`python -m quantum_mcp circuit-verify --sha256 DIGEST` in the same environment.
Verification checks the digest, reruns the simulation and compares all
results, including versions and counts. The digest uses sorted ASCII JSON
with compact separators and excludes the digest field itself. A digest
can detect changes against a trusted copy. It does not certify authorship.
Stochastic samples can differ across engine versions and platforms.

## Optional local SamplerV2

Install the `runtime-local` extra with the project wheel and compatible
dependencies available in the same directory of wheels.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[runtime-local]==0.2.0.dev41"
python -m quantum_mcp runtime-capabilities
python -m quantum_mcp runtime-example | python -m quantum_mcp runtime-sample
```

For MCP, start the installed Python with arguments
`["-B","-I","-m","quantum_mcp","runtime-serve"]`. Call `runtime_capabilities`
and `runtime_example` with empty arguments. Send a circuit under `request`
to `runtime_sample`. The Python entry point is
`quantum_mcp.runtime_sampler.runtime_sample(request)`. Each call starts
a new simulation. The response identifies `SamplerV2`, `local-testing`,
`physical_device: false` and the SDK version. Compare the counts against
`circuit-simulate` on the same input and environment.

This project adapter uses qiskit-ibm-runtime 0.52.1 with an explicit
AerSimulator instance. It checks the local SDK service before sampling.
The worker runs with a temporary profile and a 30-second deadline.
It rejects account and backend arguments. It never accepts a remote
job ID. The original Runtime MCP and the project's local server have
different tool inventories. These simulations test the local software
path only. Physical calibration, service availability, quotas and device
performance cannot be inferred from these results.

## Compare Cirq with Qiskit

Install the optional [cirq-core 1.6.1](https://pypi.org/project/cirq-core/1.6.1/)
SDK from a directory of compatible wheels. The adapter uses its
[CPU simulator](https://github.com/quantumlib/Cirq/blob/v1.6.1/cirq-core/cirq/sim/sparse_simulator.py)
under the [Apache 2.0 license](https://github.com/quantumlib/Cirq/blob/v1.6.1/LICENSE).
The example requests are original project fixtures under the MIT license.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[cirq-local]==0.2.0.dev41"
python -m quantum_mcp cirq-capabilities
python -m quantum_mcp cirq-example | python -m quantum_mcp cirq-simulate
python -m quantum_mcp cirq-example | python -m quantum_mcp circuit-simulate
python -m unittest discover -s tests -p "test_cirq*.py"
```

For MCP, start the installed Python with arguments
`["-B","-I","-m","quantum_mcp","cirq-serve"]`. Call `cirq_capabilities`
and `cirq_example` with empty arguments. Check `sdk_matches` before sending
the example under `request` to `cirq_simulate`. The same three names are
available in Python from `quantum_mcp.cirq_api`. Missing or incompatible
SDKs produce an explicit error on simulation.

Use the same 12 gates and limits as the Aer tool, with `readout_error` set
to zero. This adapter rejects noise and unsupported gates. It maps each
wire to a LineQubit and supplies all wires in descending order to both
the complex128 statevector calculation and the final measurement, including
idle wires. The measurement key is `meas`. The rightmost bit is qubit 0.
Running X on wire 0 of a three-qubit circuit must yield only 001.

Check that `input_sha256` agrees and compare every entry of
`ideal_probabilities` against Qiskit with absolute tolerance 1e-10.
Compare seeded histograms within the same simulator and environment.
The random streams differ between engines. Matching probabilities in
this basis alone cannot establish unitary equivalence. This check does
not model physical devices, routing, noise, speedup or quantum advantage.

## Profile a qsim circuit

The optional [qsimcirq 0.22.1](https://pypi.org/project/qsimcirq/0.22.1/)
adapter uses Cirq 1.6.1 and the [original Apache-2.0 simulator](https://github.com/quantumlib/qsim/tree/v0.22.1/qsimcirq).
Supply compatible wheels for the selected interpreter. This development
build was exercised on CPython 3.11 and Windows x86-64.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[qsim-local]==0.2.0.dev41"
python -m quantum_mcp qsim-capabilities
python -m quantum_mcp qsim-example | python -m quantum_mcp qsim-profile
python -m unittest discover -s tests -p "test_qsim*.py"
```

For MCP, start Python with `["-B","-I","-m","quantum_mcp","qsim-serve"]`.
Inspect `qsim_capabilities` and `qsim_example` with empty arguments. Pass the
example under `request` to `qsim_profile`. Python callers can use the same
names in `quantum_mcp.qsim_api`. The ideal Cirq gate list, bit order, bounds,
measurement key and zero readout error requirement apply. The adapter adds
a terminal identity layer to preserve idle wires. It fixes one qsim CPU
thread, a maximum fused gate size of two and GPU use disabled.

The `profile` object separates the first statevector call from five repeat
calls on the same simulator. Times use a monotonic clock in nanoseconds and
include retrieval of the final vector. The median covers only those five
repeats. Imports, circuit construction, validation and a separately seeded
sampling run are outside those intervals. Each MCP invocation starts a new
worker. End-to-end latency includes that startup cost.

`statevector_bytes` is the size of the returned complex64 array, eight
bytes per amplitude. On Windows, `process_peak_rss_bytes` comes from
[PeakWorkingSetSize](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters)
and includes the interpreter and libraries through the profiling step.
This high-water mark cannot isolate memory owned by qsim. The raw squared
norm must be within 1e-5 of unity before normalization. Compare all ideal
probabilities to complex128 Cirq at absolute tolerance 1e-5, including
after multiplying by `raw_squared_norm` to recover the original weights.
Compare seeded counts against direct qsim using a fresh simulator.

For a reproducible size sweep, use 1, 2, 4, 6 and 8 qubits, seed 237 and
4,096 shots. Apply H, T and H to every wire, then CX from wire i to i+1
in ascending order along the register. This gives 4n−1 input gates.
Record both width and gate count when interpreting the results. Small
circuits cannot establish a speedup or predict hardware performance.

## Compile a circuit with pytket

The optional compiler uses [pytket 2.18.6](https://pypi.org/project/pytket/2.18.6/)
under [Apache 2.0](https://github.com/Quantinuum/tket/blob/v2.18.6/LICENSE).
Use a wheel directory with the project and compatible dependencies.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[tket-local]==0.2.0.dev41"
python -m quantum_mcp tket-capabilities
python -m quantum_mcp tket-example | python -m quantum_mcp tket-compile
python -m unittest discover -s tests -p "test_tket*.py"
```

For MCP, start the installed Python interpreter with arguments
`["-B","-I","-m","quantum_mcp","tket-serve"]`. Check `sdk_matches` in
`tket_capabilities`, then call `tket_example` with empty arguments. Pass
the example under `request` to `tket_compile`. Python callers can use
`quantum_mcp.tket_api.tket_compile(request)`. The worker receives a
temporary profile because pytket creates a configuration file on import.

The original project fixture below contains the complete input. Use 1–6
qubits and at most 128 gates. Compilation is deterministic for the tested
inputs and requires no seed, shots or readout settings. Extra fields are
rejected. The compiler returns both circuits in the native pytket JSON
format, including the global phase in half-turns.

```json
{
  "schema_version": 1,
  "qubits": 2,
  "target": "cx-rz-rx",
  "gates": [
    {"gate": "h", "qubits": [0]},
    {"gate": "cx", "qubits": [0, 1]}
  ]
}
```

| Local target | Accepted inputs | Passes and output |
| --- | --- | --- |
| `cx-rz-rx` | All 12 gates listed above | RemoveRedundancies, then AutoRebase to CX, Rz and Rx |
| `clifford` | x, y, z, h, s, sdg, cx, cz, swap | RemoveRedundancies within the declared set |

The Clifford target rejects t, tdg and ccx before optimization, even when
adjacent gates could cancel. For the Bell fixture, the first target
replaces H with Rz, Rx and Rz, each with parameter 0.5 in half-turn
units (π/2 radians), and preserves the final CX. The global phase parameter
is 0.5. The Clifford target keeps H and CX. An explicit SWAP is a circuit
instruction. The compiler never permits an implicit output permutation.

The worker verifies the output gate set and compares the full unitary,
using one global phase across all columns and absolute tolerance 1e-9.
Wire i remains q[i]. In pytket's ILO-BE matrix order wire 0 is the most
significant. For the same logical gates in Qiskit, compare with
`Operator(qc.reverse_bits()).data`. Use `pytket.Circuit.from_dict` on the
returned `source_circuit` and `compiled_circuit` for a second check.
The request and both programs have separate SHA-256 digests of key-sorted,
compact ASCII JSON. They identify these serializations for the pinned SDK.

These targets describe logical gates only. They do not model topology,
calibration, a provider compiler or physical execution. Gate counts may
increase when translating a circuit to a more restricted set.

## Exchange OpenQASM 3 circuits

The optional adapter uses Qiskit 2.6.2 and its in-memory
[`qasm3.dumps` and `qasm3.loads` API](https://github.com/Qiskit/qiskit/blob/0c26a5a158c4d62b2b303a8c2f3c6eb2b14653b4/qiskit/qasm3/__init__.py).
The parser dependencies are [qiskit-qasm3-import 0.6.0](https://pypi.org/project/qiskit-qasm3-import/0.6.0/),
[openqasm3 1.0.2](https://pypi.org/project/openqasm3/1.0.2/) and
[ANTLR Python runtime 4.13.2](https://pypi.org/project/antlr4-python3-runtime/4.13.2/).
Use a directory containing compatible wheels.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[qasm-local]==0.2.0.dev41"
python -m quantum_mcp qasm-capabilities
python -m quantum_mcp qasm-example | python -m quantum_mcp qasm-export
python -m unittest discover -s tests -p "test_qasm*.py"
```

Start the installed interpreter with arguments
`["-B","-I","-m","quantum_mcp","qasm-serve"]`. Call `qasm_capabilities` and
`qasm_example` with empty arguments. Send the example under `request` to
`qasm_export`. For `qasm_import`, use only the returned `schema_version`,
`program` and `bit_order` under `request`. This is the complete import
request for the Bell fixture, also accepted over standard input by
`python -m quantum_mcp qasm-import`.

```json
{
  "schema_version": 1,
  "program": "OPENQASM 3.0; include \"stdgates.inc\"; qubit[2] q; h q[0]; cx q[0], q[1];",
  "bit_order": "q[n-1]...q[0]"
}
```

The supported dialect requires exactly that header, the single built-in
standard gate include, one register named q of width 1–6 and at most 128
of the 12 unparameterized gates listed above. Use lowercase gate names
and decimal operands such as `q[0]`. Qubit 0 is the least significant bit.
The program limit is 16,384 ASCII bytes. Spaces, tabs, CR and LF are
accepted between tokens. No comments, additional includes, aliases,
parameters, explicit global phase, measurements, resets or control flow
are supported. The adapter rejects unsupported input before SDK dispatch.
The importer resolves the standard gates from its built-in table.

The operation checks register and operand order, verifies the full
unitary up to one global phase with absolute tolerance 1e-9 and requires
the exported text to survive a second import and export unchanged.
`input_sha256` identifies the JSON request, including any program
whitespace. `circuit_sha256` identifies the three-field logical circuit.
Both use compact key-sorted ASCII JSON. `program_sha256` covers the
exact ASCII text returned by the exporter, including its final newline.

Python callers can pass the returned circuit directly to other adapters.
Install the corresponding optional extras for pytket or Cirq.

```python
from quantum_mcp import circuit_api, cirq_api, qasm_api, tket_api

exported = qasm_api.qasm_export(qasm_api.qasm_example())
data = {k: exported[k] for k in ("schema_version", "program", "bit_order")}
source = qasm_api.qasm_import(data)["circuit"]
compiled = tket_api.tket_compile({**source, "target": "cx-rz-rx"})
request = {**source, "shots": 1024, "seed": 8142, "readout_error": 0.0}
aer = circuit_api.circuit_simulate(request)
cirq = cirq_api.cirq_simulate(request)
assert compiled["equivalent"] and aer["input_sha256"] == cirq["input_sha256"]
assert max(abs(p - cirq["ideal_probabilities"][bits])
           for bits, p in aer["ideal_probabilities"].items()) <= 1e-10
```

Both simulators receive the imported source gates. The compiled rotation
sequence is a separate artifact outside this input dialect.

## Generate MQT Bench circuits

Use [MQT Bench 2.4.0](https://pypi.org/project/mqt-bench/2.4.0/) to inspect
how a target-independent compiler represents a GHZ preparation or a quantum
Fourier transform (QFT). This extra needs Python 3.11.5 or later and matching
platform wheels. With the local development wheel and dependencies staged
under `wheels`, install and run the three-qubit GHZ example.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[mqt-local]==0.2.0.dev41"
python -m quantum_mcp mqt-capabilities
python -m quantum_mcp mqt-example | python -m quantum_mcp mqt-generate
python -m quantum_mcp mqt-serve
```

The last command starts an MCP stdio server. Call `mqt_capabilities` and
`mqt_example` without arguments. Call `mqt_generate` with the following
arguments to examine QFT. The CLI reads the inner request from stdin.

```json
{"request":{"schema_version":1,"benchmark":"qft","qubits":3}}
```

Only `ghz` and `qft` with 2–6 qubits are supported. The generator runs both
levels twice, with random parameter binding disabled. The original MIT-licensed
MQT Bench factories supply the circuits. To reproduce them directly, run

```python
from mqt.bench import get_benchmark_alg, get_benchmark_indep
from qiskit.quantum_info import Operator

a = get_benchmark_alg("qft", 3, random_parameters=False)
b = get_benchmark_indep("qft", 3, opt_level=1, compiler="qiskit", random_parameters=False)
for circuit in (a, b):
    print(circuit.size(), circuit.depth(), circuit.num_nonlocal_gates(), circuit.count_ops())
assert Operator(a.remove_final_measurements(inplace=False)).equiv(
    Operator(b.remove_final_measurements(inplace=False)), atol=1e-9, rtol=0)
```

Qiskit 2.6.2 compiles at level 1 with transpiler seed 10, routing disabled
and no device target. MQT Core 4.2.1 is a dependency. This path uses the
Qiskit compiler. Each level reports its program in radians, SHA-256 over
compact key-sorted ASCII JSON, and native Qiskit metrics. `size` includes
measurements and excludes the barrier. `count_ops` includes both. Three-qubit
QFT expands from one compound operation to three H, three controlled phase
and one SWAP operation. With three final measurements the sizes are 4 and 10.
These counts reflect the level of decomposition, without a device cost model.

Both programs retain terminal measurements from q[i] to c[i]. The worker
checks complete matrices on unmeasured copies in little-endian order, with
q[0] least significant, up to a single global phase and maximum absolute
error 1e-9. A mismatch in either generation fails the request. The parent
recounts operations and depth before returning the result. Each server allows
two workers with a 30-second limit per calculation. These measured programs
extend beyond the local OpenQASM subset. This check uses no shots, noise,
hardware access or performance comparison.

## Differentiate a PennyLane circuit

An RY rotation by π/2 radians has a Pauli Z expectation of zero on the
initial zero state. Its derivative is −1 per radian. Changing the angle
to −π/2 leaves the expectation unchanged and reverses the derivative.
The example below tests that sign. Use a local wheel directory containing
the development package and its pinned dependencies.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[pennylane-local]==0.2.0.dev41"
python -m quantum_mcp pennylane-capabilities
python -m quantum_mcp pennylane-example | python -m quantum_mcp pennylane-gradient
python -m quantum_mcp pennylane-serve
```

The last command starts an MCP stdio server. Call `pennylane_capabilities`
and `pennylane_example` with no arguments. To check two independent rotation
angles, pass these arguments to `pennylane_gradient`. The CLI reads just the
inner request from stdin.

```json
{"request":{"schema_version":1,"circuit":"pair-z","angles":[-0.61,1.27]}}
```

| Circuit | Operations on the all-zero state | Observable | Expectation | Derivatives in input order |
|---|---|---|---|---|
| `ry-z` | RY(a) on wire 0 | Z on wire 0 | cos(a) | −sin(a) |
| `pair-z` | RY(a) on 0, RY(b) on 1, CNOT from 0 to 1 | Z on wire 1 | cos(a) cos(b) | −sin(a) cos(b), −cos(a) sin(b) |

Angles must be finite numbers from −2π through 2π radians. Each angle
occurs once. The shift rule uses half the difference of expectations at
offsets +π/2 and −π/2. The bounds apply to input angles only. In the pair
example the first derivative is about +0.16973 and the second is −0.78285.
To reproduce this calculation directly in a clean Python environment, run

```python
import pennylane as qml

def circuit(theta):
    qml.RY(theta[0], wires=0)
    qml.RY(theta[1], wires=1)
    qml.CNOT(wires=[0, 1])
    return qml.expval(qml.PauliZ(1))

theta = qml.numpy.array([-0.61, 1.27], requires_grad=True)
for name in ("default.qubit", "lightning.qubit"):
    node = qml.QNode(circuit, qml.device(name, wires=2), interface="autograd",
                     diff_method="parameter-shift", shots=None,
                     gradient_kwargs={"fallback_fn": None})
    print(name, float(node(theta)), qml.grad(node)(theta))
```

The server uses [PennyLane 0.45.1](https://pypi.org/project/pennylane/0.45.1/),
[Lightning 0.45.0](https://pypi.org/project/pennylane-lightning/0.45.0/)
and Autograd 1.8.0. Both CPU statevectors use complex128. Each response
includes per-device results, the input digest, the closed-form reference
and the largest absolute error against it. Either simulator exceeding
1e-10 on any component fails the request. The server allows two concurrent
workers and 30 seconds per calculation. Each worker uses a temporary
configuration directory. The example circuits were written for this project.

These ideal expectations use no shots or stochastic noise. No seed or
sampling interval applies. GPU, MPI, hardware execution, training and
speed comparisons remain outside this adapter.

## Check two-rank Lightning shifts

Can a pair of workers evaluate opposite angle shifts and recover the serial
derivative? Install the `pennylane-local` extra and start a local comparison.

```sh
python -m quantum_mcp lightning-capabilities
python -m quantum_mcp lightning-example > shifts.json
python -m quantum_mcp lightning-compare < shifts.json
python -m quantum_mcp lightning-serve
```

The example generates analytic values for testing the format. To compare a
measurement, supply a collected record to `lightning_compare` as `request`.
The server runs fresh serial Lightning calculations. It never launches MPI
or authenticates the origin of a supplied record. Preserve the launch
configuration and the unmodified rank output separately.

Use the two circuits above in order. The original fixtures use 0.7 radians
for `ry-z` and −0.4, 0.8 radians for `pair-z`. Each angle may vary within
±2π. On rank 0, add π/2 to one angle at a time. On rank 1, subtract π/2.
Collect one Z expectation per angle on each rank and keep angle order.
For each angle, subtract the negative-shift value from the positive-shift
value and divide by two. These circuits have expectations cos(a) and
cos(a) cos(b). The shift rule is exact for both, up to floating-point
rounding. The absolute tolerance is 1e-10 for each shift and derivative.
An equal bias on both ranks cancels in the derivative and still fails the
individual checks.

The Windows CPU experiment used [mpi4py 4.1.2](https://pypi.org/project/mpi4py/4.1.2/),
[Intel MPI 2021.19.3](https://pypi.org/project/impi-rt/2021.19.3/) and
[modified-libfabric 2.6.14](https://pypi.org/project/modified-libfabric/2.6.14/)
in a separate test environment. The launcher used `-localonly -n 2` and
`I_MPI_FABRICS=shm`. Both ranks shared one host and each used
`lightning.qubit` with a complete complex128 statevector. MPI distributed
independent circuit evaluations. There was no native statevector sharding,
GPU, sampling, physical device or approximation beyond rounding.
The timings include different setup costs and cannot establish speedup.

## Check which device Aer reports

Does enabling a library option prove that an accelerator ran the circuit?
Compare the recorded device and method for two local executions of the
same circuit with Qiskit 2.6.2 and Aer 0.18.4.

```sh
python -m quantum_mcp accelerator-capabilities
python -m quantum_mcp accelerator-example > bell.json
python -m quantum_mcp accelerator-compare < bell.json
python -m quantum_mcp accelerator-serve
```

Call `accelerator_compare` with `request` set to
`{"schema_version":1,"fixture":"bell","angle":null}` or
`{"schema_version":1,"fixture":"ry-cx","angle":1.0471975511965976}`.
The first gate on qubit 0 is H or RY with the supplied angle in radians
within ±2π. CNOT acts on 0 and 1. The probability of 11 is one half for
Bell and sin²(angle/2) for RY. Only 00 and 11 can have nonzero probability.
Each vector uses order 00, 01, 10, 11 with qubit 0 on the right.

The worker hides CUDA devices before importing Aer, explicitly selects
CPU, and checks which devices this process can see. It repeats the
calculation with `cuStateVec_enable` false and true. [Aer documents the
option](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.AerSimulator.html)
and can ignore it in a build without the library. Both records must show
ideal CPU statevector execution. A CPU-only process cannot establish which
hardware exists elsewhere on the host or whether another build uses cuQuantum.

These project fixtures use double precision, one thread, optimization
level 0 and seed 81 for transpilation and simulation. Aer saves the exact
probabilities once without measurements. Its shots field is 1. The
absolute tolerance is 1e-12. Each run reports wall-clock nanoseconds for
transpilation and execution separately. Transfer and sampling are null
because neither is part of this control. Timings do not establish speedup.

Use `accelerator_classify` to inspect a supplied metadata record without
executing anything. For example, use the following as `request`.

```json
{"schema_version":1,"requested_device":"GPU","available_devices":["CPU"],
 "observed_device":null,"cuStateVec_enable":true}
```

| Evidence supplied | Outcome |
|---|---|
| Requested device absent from the exposed list and no execution record | `device_unavailable` |
| GPU requested, CPU observed | `cpu_fallback` |
| CPU requested, CPU observed | `cpu_reported` |
| GPU label alone or exposed device without an observation | `unverified_device` |

The classifier rejects inconsistent labels. A true option cannot certify
library use. Classifier examples are synthetic. The real comparison requests
CPU in both runs. It never dispatches to GPU, HPC or any provider.

## Check archived Bell and GHZ trials

How far can measured frequencies move away from 50% when the circuit is
ideal? Compare Bell and three-qubit GHZ trials with a fresh Aer CPU
calculation. The historical data ship with the package, so this check
works offline.

```sh
python -m quantum_mcp ghz-capabilities
python -m quantum_mcp ghz-example > bell.json
python -m quantum_mcp ghz-compare < bell.json > receipt.json
python -m quantum_mcp ghz-serve
```

Call `ghz_compare` with `request` equal to
`{"schema_version":1,"width":2}` for Bell or
`{"schema_version":1,"width":3}` for GHZ. Call `ghz_verify` with
`schema_version` 1 and the complete prior result in `receipt`, both
inside `request`. Verification checks the original times as strings,
the order and counts of every trial, the source hashes and the statistics.
It also computes a fresh reference. Only the current local duration
`wall_ns` may change.

Start in the all-zero state. Apply H on qubit 0 and a CNOT from each
qubit to its next neighbor in increasing order. The [benchmark
description, section 2.4.1](https://arxiv.org/pdf/2611.18676#page=5)
specifies this circuit. Both endpoints have probability 0.5. All other
outcomes have probability zero. Qubit 0 is rightmost. Local Qiskit 2.6.2
and Aer 0.18.4 use CPU statevectors, double precision, one thread,
optimization level 0 and seed 81. Aer stores a single probability vector
without measurements. The absolute tolerance for this exact control
is 1e-12. This comparison of probabilities alone cannot certify coherence.

Each width has 160 historical observations from four reported targets
and four shot counts, with ten repetitions per combination. The two
endpoint counts sum to the shot count. Check the all-zero fraction once
per observation. For S independent shots with probability 0.5, the
two-sided Hoeffding bound with a union bound over all 320 comparisons
gives a radius of `sqrt(log(2 * 320 / 0.01) / (2 * S))`. This limits
the probability of any false alarm to at most 1% under that model.
The same full family applies when requesting one width. The receipt
identifies any rows outside that band.

### Source and terms for the bundled selection

Anurag K S V, Ashish Kumar Patra and Afra Navas,
[Dataset for CPU/GPU Quantum Simulator Benchmark – Experimental Data,
version 1.0.0](https://doi.org/10.5281/zenodo.21189705),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The selection in `ghz-v1.json` retains experiment 1, widths 2 and 3,
for Aer, qpp-cpu, nvidia:fp32 and nvidia:fp64. The conversion sorts
the rows, adds one-based source CSV line numbers, converts the two
frequencies to integer counts within 1e-8 shot and preserves the original
time text in seconds. The archive and four CSV hashes accompany the data.
The archive lists cuda-quantum-cu12 0.12.0.post1, Qiskit 1.4.2 and
qiskit-aer 0.17.0. The historical records describe targets selected
by the authors. The host GPU field also occurs on CPU rows. These
labels cannot rule out device fallback, prove that a specific library
ran, separate timing phases or establish speedup. The local tool never
launches CUDA-Q, GPU or cluster jobs.

## Check archived annealing results

How many distinct states minimize the energy of a triangle? Install the
`dimod-local` extra, then compare the published D-Wave samples with an
exhaustive local calculation. No account or provider connection is used.

```sh
python -m quantum_mcp leap-capabilities
python -m quantum_mcp leap-example > triangle.json
python -m quantum_mcp leap-compare < triangle.json > receipt.json
python -m quantum_mcp leap-serve
```

Call `leap_compare` with `request` set to
`{"schema_version":1,"fixture":"triangle-ising"}`. The other two fixtures
are `triangle-qubo` and `single-ising`. Each record contains 100 reads
from the archived direct QPU solver `Advantage2_system1.5` on 2025-08-28.
The archive reports physical samples. The current process only runs
dimod 0.12.24 ExactSolver on a CPU and checks the result against elementary
formulas. Its flags `physical_device`, `sampling` and `submitted` describe
the current invocation and are always false.

| Model | Energy | Exact minimum | Number of optimal states |
|---|---|---:|---:|
| Ising triangle | s₀s₁ + s₀s₁₂ + s₁s₁₂ | −1 | 6 |
| Binary triangle | b₀b₁ + b₀b₁₂ + b₁b₁₂ | 0 | 4 |
| Single spin | s₀ | −1 | 1 |

The three-bit words follow active variable order 0, 1, 12 from left to
right. The single spin uses variable 0. Each spin equals 2b − 1. In the
bundled qp records each solution occupies one byte, most significant bit
first, with zero padding. The local decoder checks every energy and
multiplicity. Each absolute gap is the sample energy minus the exact
minimum. All archived samples reach a minimum in these small fixtures.
This observation gives no performance or quantum advantage estimate.

Call `leap_limits` with `request` equal to
`{"schema_version":1,"reads":100}`. This checks the archived read-count
range of 1 through 10,000. Inputs of 0 or 10,001 are rejected. A count
inside this range can still exceed a separate duration limit.
The check never reserves processing time. Call `leap_verify` with
`schema_version` 1 and the complete result as `receipt` inside `request`.
Verification repeats the local enumeration and checks every field except
the current elapsed time in nanoseconds. Reported QPU timings are preserved
in microseconds. These records cannot establish a new live execution or
the behavior of a hosted hybrid solver.

### Source and license for the archived QPU records

[D-Wave Inspector test recordings](https://github.com/dwavesystems/dwave-inspector/tree/7bbb79f48f4b336f3060df3ec97c4c5bd5a75bde/tests/fixtures/cassettes/v3),
Copyright 2019 D-Wave Systems Inc., [Apache License 2.0](https://github.com/dwavesystems/dwave-inspector/blob/7bbb79f48f4b336f3060df3ec97c4c5bd5a75bde/LICENSE).
The package includes `LICENSE.dwave` and `leap-v1.json`. The selection
extracts scientific fields from three archived experiments and solver
properties from a fourth fixture. It converts the requests to compact
quadratic models, normalizes case names and retains the encoded answers,
timing fields and source digests. Transport and identity data are omitted.
The [original test inputs](https://github.com/dwavesystems/dwave-inspector/blob/7bbb79f48f4b336f3060df3ec97c4c5bd5a75bde/tests/test_adapters.py)
and [reference decoder](https://github.com/dwavesystems/dwave-cloud-client/blob/0f596b022cbb6e5718189c22eeb7fbf284b263f4/dwave/cloud/coders.py#L144-L259)
document the data and conventions.

## Check a Bell histogram

The ideal two-qubit circuit applies H on 0 and CX from 0 to 1. Its 1,024-shot
reference has 512 counts on 00 and 512 on 11. The bit on the right is
qubit 0. Include all four outcomes, even when their count is zero.

```sh
python -m quantum_mcp bell-capabilities
python -m quantum_mcp bell-example > simulation.json
python -m quantum_mcp bell-check < simulation.json
python -m quantum_mcp bell-serve
```

The archived example used SamplerV2 in local testing mode on Aer CPU,
with seed 8142 and no readout noise. It produced 507 counts on 00 and 517
on 11. The archive label accepts only that exact histogram. The server
compares counts with a pinned reference. It cannot authenticate an
external measurement or send an experiment to a device.

To explore a boundary case, call `bell_check` with this `request`.

```json
{"schema_version":1,"origin":"synthetic","shots":1024,
 "counts":{"00":308,"01":204,"10":0,"11":512}}
```

The empirical total variation distance is half the sum of absolute count
differences divided by 1,024. A difference of 204 units passes at
0.19921875. Move one more count from 00 to 01 and 205 units fail at
0.2001953125. The implementation checks the exact integer inequality
before rounding. The engineering threshold of 0.20 applies only to the
observed distance.

Total variation also equals the maximum difference in probabilities over
all events. Four outcomes give 14 nonempty proper subsets. Complementary
events have equal absolute differences. For independent, identically
distributed shots, a two-sided Hoeffding bound on each of the seven pairs
and a union bound yield a radius of `sqrt(log(14 / 0.05) / (2 * 1024))`.
By the triangle inequality the observed distance plus or minus this radius,
clipped to [0, 1], covers the true distance with probability at least 95%
under that model. The interval is illustrative for synthetic data.
An empirical pass can coexist with an interval spanning the threshold.
Histograms in a single basis cannot certify entanglement.

For `bell_verify`, supply `schema_version` 1 and the complete result in
`receipt` inside `request`. This repeats the arithmetic and checks all
fields. Both operations use only local arithmetic. The earlier five-qubit
IBM hardware study is outside this diagnostic.

## Simulate dephasing with QuTiP

How much transverse coherence remains after one full rotation? In the
example below, the angular frequency is π radians per microsecond, so the
rotation takes 2 µs. The dephasing rate is 0.5 per microsecond. At 2 µs
the X expectation is about 0.36788, down from 1. The populations remain
equal throughout the calculation.

Use the local development wheel and its dependency wheels in `wheels`.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[qutip-local]==0.2.0.dev41"
python -m quantum_mcp qutip-capabilities
python -m quantum_mcp qutip-example | python -m quantum_mcp qutip-simulate
python -m quantum_mcp qutip-serve
```

The last command starts the isolated MCP stdio server. Inspect
`qutip_capabilities` and `qutip_example` without arguments. Pass the
following arguments to `qutip_simulate`. The CLI reads the inner request.

```json
{"request":{"schema_version":1,"omega_rad_per_us":3.141592653589793,"gamma_per_us":0.5,"times_us":[0,0.5,1,1.5,2]}}
```

The input contains exactly four keys. Use finite numbers for angular
frequency in [−10, 10] rad/µs and dephasing rate in [0, 5] µs⁻¹.
Supply 2–101 observation times in microseconds, starting at zero and
ending at or before 10 µs. Adjacent times must differ by at least 10⁻⁶ µs
in increasing order. The server allows two concurrent workers and 30
seconds per calculation.

The fixed initial density matrix represents the +1 eigenstate of X.
The model uses H/ℏ = ωZ/2 and a single collapse operator √(γ/2) Z for
positive γ. At zero rate the evolution is unitary. For a direct
[QuTiP 5.3.0](https://pypi.org/project/qutip/5.3.0/) reproduction, run

```python
from math import pi, sqrt
import qutip as qt

times = [0, 0.5, 1, 1.5, 2]
rho = qt.ket2dm((qt.basis(2, 0) + qt.basis(2, 1)) / sqrt(2))
z = qt.sigmaz()
opts = dict(method="vern9", atol=1e-12, rtol=1e-12, nsteps=10000,
            store_states=True, normalize_output=False)
out = qt.mesolve(pi * z / 2, rho, times, c_ops=[sqrt(0.5 / 2) * z], options=opts)
for t, state in zip(out.times, out.states, strict=True):
    print(t, qt.expect(qt.sigmax(), state), qt.expect(qt.sigmay(), state),
          qt.expect(z, state), state.purity(), state.tr())
```

The response preserves the grid, units, settings, input SHA-256 and the
five dimensionless series in time order. The transverse components are
X = exp(−γt) cos(ωt) and Y = exp(−γt) sin(ωt). Z stays zero, the trace
stays one and the purity is (1 + exp(−2γt))/2. Reversing ω reverses Y.
The worker checks Hermiticity, unit trace and positive semidefiniteness
before reporting. The server compares every component against its
reference with absolute tolerance 10⁻⁹. Solver tolerances are separate
from the observed error.

These are deterministic model calculations. No finite-shot sampling,
device calibration, energy relaxation, hardware data or performance claim
is included. Changing γ controls pure dephasing only.

### When does the excited population fall to half?

Use `qutip_relaxation` on the local `qutip-serve` endpoint. In this synthetic
model the system starts in the excited state |1⟩. It can lose energy to
reach |0⟩, with no drive or upward transitions. The rate is supplied.
The model predicts probabilities without drawing shots or fitting data.

```json
{"request": {"schema_version": 1, "decay_per_us": 0.6931471805599453, "times_us": [0, 1, 2]}}
```

With the source checkout and QuTiP 5.3.0, the CLI accepts the inner request.

```sh
echo '{"schema_version":1,"decay_per_us":0.6931471805599453,"times_us":[0,1,2]}' | python -m quantum_mcp qutip-relaxation
```

| Time (µs) | Excited | Ground | Purity | Trace |
|---:|---:|---:|---:|---:|
| 0 | 1 | 0 | 1 | 1 |
| 1 | 0.5 | 0.5 | 0.5 | 1 |
| 2 | 0.25 | 0.75 | 0.625 | 1 |

For rate r, QuTiP evolves the density matrix with collapse operator
√r |0⟩⟨1| and a zero Hamiltonian in the rotating frame. The reference
population is exp(−rt). The server checks both populations, purity and
trace at every time to absolute tolerance 10⁻⁹. Only roundoff within
that tolerance can be clipped to the probability range.

- `t1_us` is 1/r, about 1.443 µs here. The excited fraction at T1 is 1/e.
- `half_life_us` is ln(2)/r, exactly 1 µs in this example.
- `first_at_or_below_half_us` is the first requested time at or beyond
  that continuous crossing. A grid of [0, 0.75, 1.5] gives 1.5 µs.
  The field is null when the grid ends before the crossing.

Use zero for a stable state (all three times are null), or a rate from
10⁻⁹ to 5 per µs. Supply 2 to 101 times in [0, 10] µs, starting at zero
and increasing by at least 10⁻⁶ µs. The example is available from
`qutip_capabilities` under `relaxation.example`.

### Compare Ramsey contrast with a Hahn echo

Use `qutip_hahn_echo` on `qutip-serve`. The CLI accepts the inner object
on stdin with `python -m quantum_mcp qutip-hahn-echo`. The full MCP arguments
below also appear in `qutip_capabilities` under `hahn_echo.example`.

```json
{"request":{"schema_version":1,"detuning_rad_per_us":1.5707963267948966,"gamma_per_us":0,"times_us":[0,1,2]}}
```

Start in the +1 eigenstate of X. Half of the ensemble has a fixed angular
frequency offset +δ and half has −δ. Each total duration t is a separate
experiment. Compare free evolution with an instantaneous π rotation around X
at t/2 followed by a second free interval of t/2 under the same offset.
QuTiP evolves each sign separately with Hamiltonian ±δZ/2 in angular units
and collapse operator √(γ/2) Z. There is no energy loss or pulse error.

| Total time (µs) | Ramsey X | Echo X | Ramsey contrast | Echo contrast |
|---|---:|---:|---:|---:|
| 0 | 1 | 1 | 1 | 1 |
| 1 | 0 | 1 | 0 | 1 |
| 2 | −1 | 1 | 1 | 1 |

Values are rounded. In this symmetric ensemble the mean Y vanishes. The
contrast is the magnitude of the signed X signal. A negative X with unit
magnitude means reversed phase at full contrast. The worker returns the
two signed means in `series.ramsey_x` and `series.echo_x`. The host checks
them against exp(−γt) cos(δt) and exp(−γt) before returning their magnitudes
in `contrast.ramsey` and `contrast.echo`. At γ = ln(2) per µs the echo at
1 µs reaches only 0.5. The pulse cancels the static offset but leaves
Markovian dephasing in place.

Use a nonnegative δ up to 10 rad/µs and γ from 0 to 5 per µs. Supply 2–101
increasing total durations from 0 through at most 10 µs, starting at 0
with at least 0.000001 µs between points. This ideal local model returns
expectation values without sampling or device measurements.

### Can the measured T1 and T2 ranges agree?

Call `qutip_coherence_budget` on `qutip-serve` with two closed intervals in
microseconds. Each endpoint must be between 0.01 and 1000, inclusive.
List the lower endpoint first. Repeat a value to specify a single time.
The example is also in `qutip_capabilities` under `coherence_budget.example`.
For the CLI, send the inner object on stdin to
`python -m quantum_mcp qutip-coherence-budget`.

```json
{"request":{"schema_version":1,"t1_interval_us":[2,3],"t2_interval_us":[3,5]}}
```

Assume exponential relaxation to the ground state with time T1 and
independent Markovian pure dephasing at rate Γφ. The transverse coherence
time T2 then satisfies 1/T2 = 1/(2 T1) + Γφ. A nonnegative rate requires
T2 ≤ 2 T1. The tool considers every pair in the supplied rectangle.
It returns `all`, `some` or `none` for the pairs that meet this condition.
The intervals carry no probability weights, correlations or confidence level.

The example gives `some`. At T1 = 2 µs, T2 = 5 µs would require
−0.05 per µs. At T1 = 3 µs that same T2 is possible.
The full `signed_rate_range_per_us` runs from −0.05 to 1/6.
The `pure_dephasing_range_per_us` runs from zero to 1/6. Its lower and
upper `bounds` are attained at (2, 4) and (3, 3) µs, respectively.

For each bound, QuTiP propagates two separate initial states to the shorter
of the two times. The excited population from |1⟩ and X contrast from |+⟩
are checked against exp(−t/T1) and exp(−t/T2) in that order.
A single attainable rate gives two equal endpoints. With T1 fixed at 2 µs,
T2 of 2 µs gives 0.25 per µs and 4 µs gives zero. At 5 µs the status is
`none`. The physical range and `max_abs_error` are then null, the bounds
and series are empty, and `dynamics_checked` is false. This conflict
concerns the supplied intervals and model. It cannot establish whether
a device is miscalibrated or which assumption failed.

### How much contrast survives a switching detuning?

Call `qutip_telegraph_echo` on `qutip-serve`. The same example appears in
`qutip_capabilities` under `telegraph_echo.example`. For the CLI, pass the
inner object on stdin to `python -m quantum_mcp qutip-telegraph-echo`.

```json
{"request":{"schema_version":1,"detuning_rad_per_us":2,"switch_rate_per_us":1,"times_us":[0,0.5,1,1.5,2,3]}}
```

A qubit starts along +X. Its frequency offset is equally likely to start
at +δ or −δ. The sign switches randomly at a rate k out of either state.
At k = 1 per µs the mean time between switches is 1 µs. The sign correlation
decays at twice this rate. For each total duration, compare free evolution
(Ramsey) with an ideal X pulse halfway through (Hahn echo). The pulse flips
the qubit and leaves the noise process running.

| Duration (µs) | Ramsey X | Echo X | Contrast gain (percentage points) |
|---:|---:|---:|---:|
| 0 | 1.0000 | 1.0000 | 0.00 |
| 0.5 | 0.6597 | 0.9445 | 28.48 |
| 1 | 0.1506 | 0.7198 | 56.93 |
| 1.5 | −0.1244 | 0.4278 | 30.34 |
| 2 | −0.1531 | 0.1985 | 4.53 |
| 3 | −0.0023 | 0.0332 | 3.09 |

The largest gain on this grid occurs at 1 µs. A fixed offset would cancel
completely in the echo. A switch can leave different phases in the two halves.
The signed means are in `series.ramsey_x` and `series.echo_x`. Symmetry
cancels the ensemble Y component, so `contrast` gives the absolute values.
The difference `contrast.echo − contrast.ramsey` is `contrast_gain` in units
of one. Multiply by 100 for the last column. The host selects the earliest
sample within 10⁻⁹ of the largest reference gain as `best_gain_time_us`.
This identifies the largest improvement, which can differ from the largest
remaining signal.

QuTiP evolves the joint density matrix with Hamiltonian ℏδ(Z ⊗ Z)/2
and jump operator √k (I ⊗ X). The second two-state system represents the
classical sign. Its initial state is maximally mixed. The host checks the
result analytically. Set h = t/2 and r² = k² − δ². Define
a = exp(−kh) [cosh(rh) + k sinh(rh)/r] and
b = exp(−kh) δ sinh(rh)/r. The Ramsey and echo means are a² − b² and
a² + b². For imaginary r use the corresponding circular functions.
At r = 0 the ratio sinh(rh)/r tends to h. With k = 0 the results agree
with `qutip_hahn_echo` at zero dephasing.

Supply δ from 0 to 10 rad/µs and k from 0 to 10 per µs. Use 2–101
strictly increasing durations starting at 0 and ending at or before 10 µs
with at least 0.000001 µs between samples. This local ensemble model
assumes a single symmetric fluctuator, instantaneous pulses and no other
loss. It uses no sampling, device measurements or calibration.

### Can a second path block transfer?

Start with one excitation on site A. The two paths A–B–D and A–C–D
share the same endpoints. Run `qutip_path_interference` on `qutip-serve`
with `path_interference.example` from `qutip_capabilities`.

```json
{"request":{"schema_version":1,"link_rad_per_us":1,"phase_rad":3.141592653589793,"times_us":[0,0.7853981633974483,1.5707963267948966,2.221441469079183]}}
```

For `python -m quantum_mcp qutip-path-interference`, send the inner
request object on standard input. Repeat with `phase_rad` set to zero.

| Network at g = 1 rad/µs | Observation |
|---|---|
| A–B–D only | The first complete arrival at D occurs at π/√2 µs. |
| Both paths, phase π | D stays empty, even at π/√2 µs. |
| Both paths, phase 0 | All sites have probability 1/4 at π/4 µs. At π/2 µs the excitation is at D with certainty. |

The simulator evolves both paths together. At phase π, A couples only
to the symmetric combination of B and C, while D couples only to their
antisymmetric combination. The two sectors cannot exchange an excitation.
Removing C breaks that cancellation. Each request also evolves A–B–D
alone with unchanged couplings. Compare `site_d` and `one_arm_d` at
the same time. Their difference, in that order, is `arrival_difference`.

The four sites are resonant. In H/ℏ the matrix element in row D,
column C is g exp(iφ), and its reverse is the complex conjugate.
Each other link has value g in both directions. All remaining entries
are zero. The signed D amplitude uses this phase convention. Reversing
φ conjugates the amplitude and preserves the occupation probabilities.
With x = gt, the D amplitude is

```text
exp(iφ/2) [cos(2x cos(φ/4)) − cos(2x sin(φ/4))] / 2
```

The one-arm probability is sin⁴(x/√2). QuTiP evolves each network
by matrix exponentiation. An independent mode calculation checks
each sample within absolute tolerance 10⁻¹². Values near zero have
limited relative precision. Only φ = ±π sets `dark_for_all_times`.
A small or zero `max_sampled_probability` can also reflect the choice
of times. The analytic `one_arm_first_peak_us` may lie outside the grid.

Use 10⁻⁹ ≤ g ≤ 10 rad/µs and −π ≤ φ ≤ π radians. Supply 2 to 101 times
from zero through at most 10 µs, at least 10⁻⁶ µs apart. These are ideal
single-excitation simulations without loss, intermediate measurements
or hardware calibration. They do not establish arbitrary qubit fidelity.

### Can an excitation cross three sites?

Call `qutip_excitation_transfer` on `qutip-serve` with the sample from
`qutip_capabilities` under `excitation_transfer.example`.

```json
{"request":{"schema_version":1,"left_rad_per_us":1,"right_rad_per_us":1,"times_us":[0,1.1107207345395915,2.221441469079183,4.442882938158366]}}
```

For `python -m quantum_mcp qutip-excitation-transfer`, send the inner
request object on standard input. The chain starts with a single
excitation on site 1. Two real couplings connect 1 to 2 and 2 to 3.
There is no direct link from 1 to 3. Equal couplings of 1 rad/µs
give the first complete transfer at T = π/√2 µs.

| Time | Site 1 | Site 2 | Site 3 | Real amplitude at site 3 |
|---|---:|---:|---:|---:|
| 0 | 1 | 0 | 0 | 0 |
| T/2 | 0.25 | 0.5 | 0.25 | −0.5 |
| T | 0 | 0 | 1 | −1 |
| 2T | 1 | 0 | 0 | 0 |

Populations are probabilities. In the stated basis and phase convention,
the final amplitude at T is −1. An occupation measurement alone cannot
resolve that sign. A single excitation arriving with certainty does not
establish faithful transfer of an arbitrary qubit.

For left and right couplings u and v, the only nonzero entries of H/ℏ
are H12/ℏ = H21/ℏ = u and H23/ℏ = H32/ℏ = v. Put ω = hypot(u, v).
The site 3 probability is [2uv/(u² + v²)]² sin⁴(ωt/2) for ω > 0.
If either link is missing, site 3 stays empty and `first_peak_us`
is null. Otherwise the first peak occurs at π/ω. With u = 1 and
v = 2 rad/µs the ceiling is 16/25 even with perfect timing.

Compare `max_transfer_probability` over all times with
`max_sampled_probability` on the supplied grid. With equal links
and samples only at 0 and T/2, these values are 1 and 0.25.
`perfect_transfer_possible` checks for equal, positive inputs directly.
Nearly equal links can give a rounded probability of 1.

Each coupling is zero or between 1e-9 and 10 rad/µs. Supply 2 to 101
times from 0 to 10 µs starting at zero, spaced by at least 1e-6 µs.
All inputs are illustrative. QuTiP 5.3.0 propagates the initial ket at
each time on CPU. The sites are resonant and the model has no loss,
intermediate measurement, sampling or hardware data. The independent
eigenmode calculation checks the three probabilities and the nonzero
amplitude components to absolute tolerance 1e-12.

Run `python -m unittest discover -s tests -p "test_qutip_excitation_transfer.py" -v`
with QuTiP and MCP installed to reproduce the checks.

### Does the receiver preserve a qubit?

An excitation arrives with certainty at T = π/√2 µs in the equal-link
example above. Its amplitude is −1 relative to the stationary vacuum.
That sign exchanges X+ with X− and Y+ with Y−. A Z operation on the
receiver reverses the phase while leaving the measured population alone.

Call `qutip_qubit_transfer` on `qutip-serve` with `qubit_transfer.example`
from `qutip_capabilities`. For `python -m quantum_mcp qutip-qubit-transfer`,
send the inner request object on standard input.

```json
{"request":{"schema_version":1,"left_rad_per_us":1,"right_rad_per_us":1,"times_us":[0,1.1107207345395915,2.221441469079183,4.442882938158366]}}
```

Each time starts a fresh simulation. Encode α|0⟩ + β|1⟩ on the sender
with sites 2 and 3 in |0⟩. QuTiP evolves the three qubits and traces
out the first two. Fidelity is the probability of projecting the
receiver onto the input state. Compare `series.raw_X+` with
`series.corrected_X+`, and repeat for X−, Y± and Z± using ASCII signs.
Z+ denotes |0⟩ and Z− denotes |1⟩. The two means weight all six equally.

| Time | Z+ fidelity | Z− fidelity | Each X or Y fidelity before → after Z | `mean_raw` | `mean_corrected` |
|---|---:|---:|---:|---:|---:|
| 0 | 1 | 0 | 1/2 → 1/2 | 1/2 | 1/2 |
| T/2 | 1 | 1/4 | 1/4 → 3/4 | 3/8 | 17/24 |
| T | 1 | 1 | 0 → 1 | 1/3 | 1 |
| 2T | 1 | 0 | 1/2 → 1/2 | 1/2 | 1/2 |

The signed arrival amplitude c from the three-site solution multiplies
the input coherence. The excited population is multiplied by c².
The simulator measures `coherence_factor` as the receiver's X expectation
for X+. The reference mean is (3 + c² + 2c)/6 before correction and
(3 + c² − 2c)/6 after correction. `max_sampled_corrected_fidelity`
uses only the requested times. The absolute tolerance is 10⁻¹².

Try links of 1 and 2 rad/µs at π/√5 µs. The Z− fidelity remains 16/25
after the correction, and the mean rises from 17/50 to 131/150.
With a missing link the receiver stays in |0⟩ and both means are 1/2.

Use zero or 10⁻⁹ to 10 rad/µs per link and 2 to 101 times starting
at zero, at least 10⁻⁶ µs apart, ending by 10 µs. Each link contributes
its coupling times (XX + YY)/2 to H/ℏ. The reported basis and matrix
cover the occupied subspace, including the vacuum. This illustrative
CPU simulation assumes resonant, lossless transfer and an ideal final
gate. It uses no shared pair, intermediate readout or hardware data.

Run `python -m unittest discover -s tests -p "test_qutip_qubit_transfer.py" -v`
with QuTiP 5.3.0 and MCP to repeat the checks.

### Can pulse order keep the middle site nearly empty?

Start with one excitation on site 1 of a resonant three-site chain. At 8 µs,
with a peak exchange rate of 2 rad/µs, switching on the receiver link first
gives a 96.34% chance of arrival at site 3. The middle site never exceeds
3.79% population. Reversing the pulse order gives 86.99% arrival and a
99.05% middle-site peak. A short pulse can reverse the advantage in arrival.

Call `qutip_adiabatic_passage` on `qutip-serve` with
`adiabatic_passage.example` from `qutip_capabilities`. For
`python -m quantum_mcp qutip-adiabatic-passage`, send the inner request on stdin.

```json
{"request":{"schema_version":1,"peak_rad_per_us":2,"duration_us":8,"times_us":[0,2,4,6,8]}}
```

Set peak g to zero for an idle chain or use 1e-9 to 10 rad/µs. Duration T
ranges from 1e-6 to 10 µs. Include both endpoints in a grid of 2 to 101
times at least 1e-6 µs apart. With θ = πt/(2T), the couplings in H/ℏ
on links 1–2 and 2–3 are g sin θ and g cos θ for `receiver_first`.
The `sender_first` control exchanges those functions. All other entries
vanish apart from the symmetric counterparts. Both schedules have the
same instantaneous sum of squared couplings. The simulation assumes
lossless exchange and no intermediate measurements.

In `series`, each order has suffixes `_1`, `_2` and `_3` for the three
site probabilities. Each order also has a summary with `final_arrival`
and two middle-site peaks. `max_sampled_middle` uses the requested grid.
Taking only the endpoints here would give 12.88% for the sender-first
peak. `max_continuous_middle` uses the analytic maximum over the full pulse.

QuTiP integrates the time-dependent Schrödinger equation in the site
basis. An independent check rotates the outer sites into dark and bright
modes. In dimensionless time x = t/T the rotation rate has magnitude
a = π/2 and the bright mode couples to site 2 with strength k = gT.
With w = √(a² + k²), the middle populations are
[a k (1 − cos(wx))/w²]² for receiver first and [k sin(wx)/w]² for
sender first. Their first maxima on the window occur at min(1, π/w)
and π/(2w), respectively, for nonzero g. At zero coupling both vanish.
All six numerical series must agree with the reference within 1e-9.

Run `python -m unittest discover -s tests -p "test_qutip_adiabatic_passage.py" -v`
with the QuTiP and MCP dependencies available.

### How often is an excitation lost on the way?

Suppose the middle site of the [three-site chain](#can-pulse-order-keep-the-middle-site-nearly-empty)
decays irreversibly to vacuum at a population rate of 0.5 per µs. Under
the same 8 µs pulses, turning on the receiver link first gives 93.77%
arrival and 4.53% loss. Reversing the order gives 12.84% arrival and
85.62% loss. In both cases the remainder is still on sites 1 and 2.
Arrival counts every run, including those that lost the excitation.

Call `qutip_lossy_passage` on `qutip-serve` with
`lossy_passage.example` from `qutip_capabilities`. For
`python -m quantum_mcp qutip-lossy-passage`, send the inner request on stdin.

```json
{"request":{"schema_version":1,"peak_rad_per_us":2,"duration_us":8,"middle_decay_per_us":0.5,"times_us":[0,2,4,6,8]}}
```

Use the same pulse and time limits as for `qutip_adiabatic_passage`.
Set `middle_decay_per_us` to zero for the ideal control or choose γ
from 1e-9 to 5 per µs. For each order, `series` contains the three
site probabilities and a fourth series with suffix `_lost`. This is
the probability of vacuum, initially zero, increasing at rate γ P₂(t).
It accumulates throughout the pulse even with only the endpoints requested.
The summary reports `final_arrival`, `final_loss`, `final_on_sites_1_and_2`
and `ideal_final_arrival` for the same order with γ set to zero.

QuTiP solves the four-state master equation with a single jump from
site 2 to vacuum of amplitude √γ. The vacuum never feeds back. A separate
calculation evolves the unnormalized single-excitation amplitudes in the
rotating dark and bright basis. The middle amplitude decays at rate γ/2.
The missing squared norm gives cumulative loss. All eight series must
agree within 1e-9. The example models a single excitation on resonant
sites without additional noise, measurements or hardware calibration.

Run `python -m unittest discover -s tests -p "test_qutip_lossy_passage.py" -v`
with the QuTiP and MCP dependencies available.

### Which listed pulse is fast enough and loses little enough?

Suppose at least 90% of the excitations must arrive and at most 5%
may be lost. Of the four durations below, **7 µs with the receiver link
first** is the fastest choice that meets both targets. At 6 µs, arrival
already exceeds 90%, but 6.27% is lost. Raising the loss limit to 7%
makes the shorter pulse eligible.

Call `qutip_passage_plan` on `qutip-serve` with `passage_plan.example`
from `qutip_capabilities`. For `python -m quantum_mcp qutip-passage-plan`,
send the inner request on stdin.

```json
{"request":{"schema_version":1,"peak_rad_per_us":2,"middle_decay_per_us":0.5,"durations_us":[8,1,6,7],"min_arrival":0.9,"max_loss":0.05}}
```

| Duration | Receiver first, arrival | Receiver first, loss | Sender first, arrival | Sender first, loss |
|---|---:|---:|---:|---:|
| 8 µs | 93.77% | 4.53% | 12.84% | 85.62% |
| 1 µs | 8.34% | 9.99% | 56.33% | 15.42% |
| 6 µs | 93.16% | 6.27% | 16.70% | 78.24% |
| 7 µs | 93.67% | 4.93% | 0.34% | 81.92% |

Supply 1 to 16 distinct durations from 1e-6 to 10 µs in any order.
The [loss model](#how-often-is-an-excitation-lost-on-the-way) and its
bounds on peak exchange and middle-site decay apply to every candidate.
The solver evaluates both pulse orders for every duration. Arrival can
fall as duration increases. The search covers only the supplied list.

`series` gives endpoint populations in input order. Each row of
`alternatives` checks both limits on the same pulse. Comparisons use
unrounded solver probabilities with inclusive bounds in [0, 1].
`near_boundary` flags values within 1e-9 of either threshold. Such a
decision can be sensitive to numerical error. The solver adds no slack.

`shortest_orders` reports every feasible order at `shortest_us`.
When both qualify, `selected` gives the receiver-first row by convention.
Set `min_arrival` to 0.95 to see `no_feasible_candidate` with null
`selected` and `shortest_us`. The full table remains available.

Run `python -m unittest discover -s tests -p "test_qutip_passage_plan.py" -v`
with the QuTiP and MCP dependencies available.

### Does a midpoint measurement change the correlations?

Call `qutip_leggett_garg` on `qutip-serve` with the example from
`qutip_capabilities` under `leggett_garg.example`.

```json
{"request":{"schema_version":1,"drive_rad_per_us":1.0471975511965976,"detuning_rad_per_us":0,"tau_us":1}}
```

Use the inner request object on standard input for
`python -m quantum_mcp qutip-leggett-garg`. Each run starts in |0⟩ under
a constant drive. The three times are 0, τ and 2τ. Each pair is measured
on a fresh preparation. For the 02 pair the qubit evolves coherently for
2τ. A separate control measures at all three times. It records the middle
outcome even when we later ignore that bit.

Each list in `series` gives joint probabilities in binary order, from
00 through 11 or 000 through 111, earliest bit first. Assign Z = +1 to
zero and −1 to one. The mean product of the two signs is Cij. The
Leggett-Garg combination K3 is C01 + C12 − C02.

| Schedule | C01 | C12 | C02 | K3 | Final zero at 2τ for the endpoint comparison |
|---|---:|---:|---:|---:|---:|
| Separate pairs | 0.5 | 0.5 | −0.5 | 1.5 | 0.25 |
| Three measurements | 0.5 | 0.5 | 0.25 | 0.75 | 0.625 |

The extra observation raises the final zero probability by 0.375.
Compare `final_zero_without_midpoint` with the last ground population of
`qutip_rabi` at times [0, 1, 2] and `final_zero_with_midpoint` with
`qutip_zeno` for duration 2 µs and two measurements. The initial Z
measurement leaves the prepared ground state unchanged.

For any single joint distribution over three signs, K3 ≤ 1 because
each record contributes either 1 or −3. Using separate measurement
schedules changes which interventions occur. The simulated excess
illustrates the effect of those interventions. It does not establish
noninvasive measurement or an experimental violation. The flag
`exceeds_bound_beyond_tolerance` uses a numerical margin of 1e-12.

The input range is 1e-6 to 5 µs for τ, zero or 1e-9 to 10 rad/µs for
the drive Ω and −10 to 10 rad/µs for detuning Δ. With ω = hypot(Ω, Δ),
the transition probability over a gap t is (Ω/ω)² sin²(ωt/2), or zero
without a drive. The control uses two successive transitions. The
endpoint pair uses one transition over 2τ. QuTiP 5.3.0 computes exact
projective branches up to floating-point precision on CPU, without
reset, feedback, noise, sampling or hardware data.

Run `python -m unittest discover -s tests -p "test_qutip_leggett_garg.py" -v`
with QuTiP and MCP installed to reproduce the checks.

### What changes if we measure during the pulse?

Use `qutip_zeno` on `qutip-serve` to model repeated Z measurements on the
**same** qubit. Start in |0⟩, divide one square pulse into N equal intervals
and measure after each interval, including the endpoint. Each observed
state becomes the input to the next interval. There is no reset or feedback.
For the example in `qutip_capabilities` under `zeno.example`, call the tool
with these arguments.

```json
{"request":{"schema_version":1,"drive_rad_per_us":3.141592653589793,"detuning_rad_per_us":0,"duration_us":1,"measurements":2}}
```

Without an intermediate measurement this π pulse takes the qubit to |1⟩.
With a measurement halfway through, the four two-bit records are equally
likely. Both 00 and 10 end at zero. Only 00 stays at zero at every reading.

| Pulse area on resonance | N | Final zero | All readings zero | Returned to zero | Zero without intermediate measurements |
|---|---:|---:|---:|---:|---:|
| π | 1 | 0 | 0 | 0 | 0 |
| π | 2 | 0.5 | 0.25 | 0.25 | 0 |
| π | 4 | 0.625 | 0.530790 | 0.094210 | 0 |
| 2π | 2 | 1 | 0 | 1 | 1 |

The four columns correspond to `final_ground_probability`,
`all_ground_probability`, `returned_ground_probability` and
`uninterrupted_ground_probability`. The third counts histories that visited
|1⟩ at least once before the last zero. All probabilities are unconditional.
Each `series` starts at the first measurement. The uninterrupted control
evaluates a separate coherent evolution at each time. Use `qutip_rabi`
with a time grid starting at zero to check that control.

Set `measurements` to an integer from 1 to 100 and `duration_us` to
1e-6 through 10 µs. Use a drive Ω of zero or 1e-9 through 10 rad/µs
and detuning Δ from −10 through 10 rad/µs. With ω = hypot(Ω, Δ),
the transition probability per step is q = (Ω/ω)² sin²(ωT/(2N)),
or zero with no drive. The independent checks after k measurements are
(1 + (1 − 2q)ᵏ)/2 for a final zero and (1 − q)ᵏ for an all-zero record.
At fixed duration, frequent projections can suppress transitions
(the quantum Zeno effect). The finite-N result depends on pulse area.
Values in the table are rounded. Very small probabilities may round to
zero in floating-point arithmetic. These are ideal local predictions
without measurement duration, readout error, decoherence or hardware data.

To reproduce the checks with QuTiP 5.3.0 and MCP available, run
`python -m unittest discover -s tests -p "test_qutip_zeno.py" -v`.

### How long should a constant pulse last?

Use `qutip_rabi` on `qutip-serve` with the request from
`qutip_capabilities` under `rabi.example`.

```json
{"request":{"schema_version":1,"drive_rad_per_us":3.141592653589793,"detuning_rad_per_us":0,"times_us":[0,1,2]}}
```

Start in |0⟩. A constant drive Ω = π rad/µs on resonance sends the
population to |1⟩ at 1 µs and back to |0⟩ at 2 µs. Repeat with
`detuning_rad_per_us` equal to π and include 0.7071067811865476 µs
between 0 and 1. The first maximum comes earlier, but only half the
population can reach |1⟩ under this detuned pulse.

| Detuning Δ (rad/µs) | First peak (µs) | Peak excitation | Excitation at 1 µs |
|---:|---:|---:|---:|
| 0 | 1 | 100% | 100% |
| π | 0.707107 | 50% | 31.66% |

The isolated rotating-frame model uses H/ℏ = (ΩX + ΔZ)/2. QuTiP
solves for the density matrix at each requested time. Read
`series.excited`, `series.ground`, `series.purity` and `series.trace`.
The host checks those samples against the analytic solution. For
ω = hypot(Ω, Δ) and nonzero drive, excitation is
(Ω/ω)² sin²(ωt/2). Its first peak occurs at π/ω. The continuous
prediction in `first_peak_us` and `peak_excited_probability` is
independent of the sampling grid. `peak_in_window` tells whether the first
peak lies at or before the last time, even between samples. With zero drive,
excitation stays zero, the first peak is null and the flag is false.

Use Ω = 0 or 10⁻⁹ through 10 rad/µs and Δ from −10 through 10 rad/µs.
Supply 2 to 101 increasing times from 0 through at most 10 µs, starting
at 0 with at least 0.000001 µs between times. Compare samples at an
absolute tolerance of 10⁻⁹. Very small predicted probabilities can be
below that resolution. This ideal local model excludes damping, pulse
shaping, sampling noise and device calibration.

For the local CLI, pass the inner request object as JSON on standard
input to `python -B -m quantum_mcp qutip-rabi`.

### How does sweep speed affect excitation?

On `qutip-serve`, call `qutip_frequency_sweep` with the example from
`qutip_capabilities` under `frequency_sweep.example`.

```json
{"request":{"schema_version":1,"drive_rad_per_us":2,"half_span_rad_per_us":8,"duration_us":1,"times_us":[0,0.5,1]}}
```

Prepare |0⟩ and hold the drive Ω at 2 rad/µs. Sweep the detuning from
−8 to +8 rad/µs. For a different duration T, change `duration_us` and
use observation times [0, T/2, T]. Each row starts from the same state.

| T (µs) | Sweep rate (rad/µs²) | Excitation at resonance | Excitation at the end |
|---:|---:|---:|---:|
| 0.25 | 64 | 1.52% | 5.99% |
| 1 | 16 | 15.89% | 53.47% |
| 8 | 2 | 28.15% | 80.90% |
| 10 | 1.6 | 45.64% | 99.24% |

In these examples a slower sweep transfers more population. This ordering
is specific to the parameters. Read `final_excited_probability` for the
outcome at T. The crossing occurs at T/2 even when the grid omits it.
With zero span the drive stays on resonance for the entire pulse and
`resonance_time_us` is null. With zero drive the system stays in |0⟩.

The rotating-frame Hamiltonian is H(t)/ℏ = [ΩX + A(2t/T − 1)Z]/2,
where A is the nonnegative half-span. QuTiP integrates the density
matrix from 0 to T. A separate power series solution of the Bloch
equations checks both populations, the signed X and Y expectations
and the ideal values of trace and purity within 10⁻⁹. The signs help
distinguish opposite sweep directions that give the same populations.
The calculation models a finite pulse without damping, sampling,
device calibration or an infinite-time approximation.

Use Ω = 0 or 10⁻⁹ through 10 rad/µs, A from 0 through 10 rad/µs and
T from 0.000001 through 10 µs. Supply 2 to 101 increasing times at
least 0.000001 µs apart, with the first at zero and the last at T.
The CLI `python -B -m quantum_mcp qutip-frequency-sweep` reads the
inner request object as JSON on standard input.

### How long should the system wait before crossing resonance again?

A sweep from −8 to +8 rad/µs in 1 µs leaves a 53.47% chance of finding
the system in |1⟩. Turn off the drive, wait at +8 rad/µs, then switch
the same drive back on and sweep down to −8 rad/µs in another 1 µs.
The populations stay fixed during the wait while the relative phase
changes. The return sweep converts that phase difference into a change
in population.

Call `qutip_double_passage` on `qutip-serve`. The example is also under
`double_passage.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"drive_rad_per_us":2,"half_span_rad_per_us":8,"duration_us":1,"waits_us":[0,0.2,0.4,0.6,0.8]}}
```

| Wait (µs) | Total time (µs) | Excitation after return | After complete dephasing |
|---:|---:|---:|---:|
| 0 | 2 | 1.81% | 49.76% |
| 0.2 | 2.2 | 37.88% | 49.76% |
| 0.4 | 2.4 | 98.41% | 49.76% |
| 0.6 | 2.6 | 58.80% | 49.76% |
| 0.8 | 2.8 | 0.59% | 49.76% |

Each row starts again from |0⟩. Among these five waits, 0.4 µs yields
the most excitation and 0.8 µs the least. Read `best_sample_wait_us`
and `worst_sample_wait_us` for the earliest supplied waits within 10⁻⁹
of each reference extremum. These choices depend on the grid.
`sampled_range` gives the spread of the simulated probabilities.
`interference` subtracts `series.dephased_excited` from `series.excited`
at each wait. Positive values mean that retaining phase increased
excitation. Both ground probabilities are available as well.

The first ramp uses the Hamiltonian above with half-span A and duration T.
The return reverses the detuning schedule while keeping Ω unchanged.
During a wait w the Hamiltonian is ℏAZ/2. The control removes only the
off-diagonal density matrix entries in the Z basis after the first ramp.
For first-pass excitation p, this gives 2p(1−p) after the return,
independent of w. The coherent result repeats every 2π/A in wait time
and can be flat, for example at zero drive. QuTiP integrates the two
unitary propagators separately. A Bloch calculation checks the results
using the transpose of the forward propagator for the reversed sequence
of real symmetric Hamiltonians. This is an ideal simulation with sudden
switching, no relaxation, no sampling and no device measurements.

Use Ω = 0 or 10⁻⁹ through 10 rad/µs, A from 10⁻⁹ through 10 rad/µs and
`duration_us` from 0.000001 through 10 µs **per ramp**. Supply 2 to 101
increasing waits from 0 through 10 µs, starting at zero, spaced at least
0.000001 µs apart. Total duration is 2T + w. The CLI
`python -B -m quantum_mcp qutip-double-passage` reads the inner request
object as JSON on standard input.

## Should we discard a stored pair and restart both sources?

If one pair arrives much earlier, the memory may lose entanglement
before the other source succeeds. Restarting gives the sources a fresh
chance to arrive together, at the cost of additional attempts.

Use `qutip_restart_policy` on `qutip-serve` with the synthetic example in
`qutip_capabilities` under `restart_policy.example`. The CLI
`python -m quantum_mcp qutip-restart-policy` takes the inner request on stdin.

```json
{"request": {"schema_version": 1, "left_weights": [7, 1, 1, 1],
             "right_weights": [1, 0, 0, 0], "interval_us": 1.25, "rounds": 4,
             "left_success_probability": 0.5, "right_success_probability": 0.5,
             "dephasing_per_us": 1}}
```

Each trial starts with two independent sources. If only one succeeds,
keep its pair for at most the specified number of **additional rounds**.
A match in the last allowed round counts. Otherwise discard the pair and
start both sources again next round, under the original deadline. A zero
limit requires a simultaneous match. The first swap ends the trial, even
if the endpoints are separable. At the deadline a missing link is a
timeout. No restart is charged then.

Here the memory loses entanglement at ln(3) µs, before the next round.
Discarding an unmatched pair immediately gives four chances to get a
simultaneous match. Its success probability is 1 − (3/4)⁴ = 175/256.
Waiting to the deadline completes more links but gives entangled
endpoints only if both first arrivals coincide, with probability 85/256.

| Wait limit in rounds | Both links | Entangled endpoints | Mean source attempts | Mean restarts |
|---:|---:|---:|---:|---:|
| 0 | 175/256 | 175/256 | 5.46875 | 1.15625 |
| 1 | 209/256 | 109/256 | 4.1875 | 0.3125 |
| 2 | 217/256 | 93/256 | 3.875 | 0.125 |
| 3 | 225/256 | 85/256 | 3.75 | 0 |

The best limit depends on the clock. At 0.5 µs per round, waiting two
rounds gives 217/256, compared with 209/256 for waiting to the deadline.
At 0.25 µs the full three-round wait wins with 225/256. These examples
keep the success probabilities per attempt fixed and change total
elapsed time. A real source might behave differently at a higher rate.

- `policies` lists all fixed limits from 0 to rounds − 1. All probabilities
  and costs are per trial, including timeouts. A round costs one attempt
  for each active source. A restart follows a discard before the deadline.
- `best_wait_rounds` lists every limit maximizing entanglement probability.
  Ties are determined before rounding. If all scores are zero, all limits
  tie. `gain_over_wait` is the absolute probability difference between
  `best_entangled_probability` and `wait_entangled_probability` at the full
  wait. Costs are reported separately and do not affect this ranking.
- `wait_us`, Bell populations, negativity and `entangled_by_gap` refer to
  the final pair's storage duration. For limit L and final gap G, the
  unconditional probability of this swap is `series.gap_probability[L * rounds + G]`.
  Each row sums to that policy's link probability.

Inputs and bounds match [simultaneous starts](#what-if-both-links-start-together).
The local QuTiP 5.3.0 worker evolves the final pair for each possible gap
and tracks the waiting sources by age. An independent reference uses
rational arithmetic for the probabilities of fresh starts and an analytic
Bell mixture for each gap. This assumes independent retries without
extra delay, known arrival times and a common dephasing rate. Only
fixed symmetric wait limits are compared. No hardware or sampling is used.

## What if both links start together?

Two independent sources try to create AB and CD in the same rounds.
Each stops at its first success. The earlier pair waits in memory until
the second arrives. A tie needs no storage. How often do we get both
pairs by the deadline, and how often do A and D end up entangled?

Use `qutip_parallel_links` on `qutip-serve` with this synthetic example from
`qutip_capabilities` under `parallel_links.example`. The CLI
`python -m quantum_mcp qutip-parallel-links` reads the inner object on stdin.

```json
{"request": {"schema_version": 1, "left_weights": [7, 1, 1, 1],
             "right_weights": [1, 0, 0, 0], "interval_us": 0.5, "rounds": 4,
             "left_success_probability": 0.5, "right_success_probability": 0.5,
             "dephasing_per_us": 1}}
```

Each source has first-success probabilities 8/16, 4/16, 2/16 and 1/16
in rounds 1 through 4. Its chance of missing all four is 1/16. Of the
16 possible pairs of successful rounds, only (1, 4) and (4, 1) involve
a wait longer than the entanglement lifetime of ln(3) µs.

| Wait in µs | Probability of this gap | AD entangled after the swap |
|---:|---:|---|
| 0 | 85/256 | Yes |
| 0.5 | 84/256 | Yes |
| 1 | 40/256 | Yes |
| 1.5 | 16/256 | No |

The probability of obtaining both links is 225/256. The two endpoints
are entangled in 209/256 of all trials and 209/225 of completed trials.
Halving the interval to 0.25 µs at unchanged success probabilities
preserves entanglement in all 225/256 completed trials. This is a model
assumption. A real change of clock speed could affect the sources too.

- `simultaneous_probability`, `left_waits_probability` (AB arrives first)
  and `right_waits_probability` (CD arrives first) are mutually exclusive.
  Their sum is `link_probability`. Each waiting side contributes 70/256 here.
  `timeout_probability` covers all trials missing at least one link.
- `entangled_probability` and `separable_probability` also sum to
  `link_probability`. `entangled_given_link` is null if completion is
  impossible. These results assume the arrival times are known.
- `wait_us` lists possible storage durations from zero to
  (rounds − 1) × interval. `series.gap_probability` gives their unconditional
  masses. Bell populations, negativity and `entangled_by_gap` describe the
  state for each possible delay, even when its probability is zero.

Provide four integer weights (0 to 1000000 each, positive total) per
independent Bell mixture in Phi+, Phi-, Psi+, Psi- order. Use 1 to 32
rounds, at least 1e−6 µs per round, and at most 10 µs across all rounds.
Success probabilities are constant per side in [0, 1]. Only the waiting
memory dephases, with a common rate of zero or 1e−9 to 5 per µs.

QuTiP 5.3.0 propagates a stored pair per gap and computes the four
corrected Bell measurement branches on BC. A phase error on B or C
has the same effect on AD for these sources. The worker enumerates
first-arrival pairs. The independent reference sums equal-gap diagonals
with rational arithmetic, composes Bell errors and classifies the state
before rounding, as in the memory model below. This is an ideal local
simulation with immediate swapping and correction. There is no retry
after a separable result, no hardware measurement and no sampling.

## Can a second link arrive in time?

Suppose AB is ready, and CD has four chances to connect at half a
microsecond per try. CD connects in 93.75% of trials. Only the first two
arrival times leave A and D entangled, so 75% of trials achieve that goal.
A less reliable Bell source on CD, with weights [9, 1, 0, 0], lowers that
fraction to 50% even if the connection rate stays the same.

Use `qutip_link_window` on `qutip-serve` with this synthetic example from
`qutip_capabilities` under `link_window.example`. The CLI
`python -m quantum_mcp qutip-link-window` reads the inner object on stdin.

```json
{"request": {"schema_version": 1, "left_weights": [7, 1, 1, 1],
             "right_weights": [1, 0, 0, 0], "interval_us": 0.5,
             "attempts": 4, "success_probability": 0.5, "dephasing_per_us": 1}}
```

| Exclusive outcome | Result | Probability |
|---|---|---|
| CD connects in time to entangle AD | `entangled_probability` | 0.75 |
| CD connects but AD is separable | `separable_probability` | 0.1875 |
| CD never connects in the allowed tries | `timeout_probability` | 0.0625 |

The first two rows sum to `link_probability`. Among successful connections
`entangled_given_link` is 0.8 here and null when connection is impossible.
The first success ends the trial, even when the output is separable.
Independent attempts have the same probability p in [0, 1]. At attempt
k (starting at 1), elapsed time is k × `interval_us` and the probability
of first success is p(1−p)^(k−1). Allow 1 to 32 attempts, at least 1e−6 µs
per attempt and at most 10 µs in total.

Both sources are independent Bell mixtures. Use four integer weights
(0 to 1000000 each, positive sum) in Phi+, Phi-, Psi+, Psi- order.
Only B dephases while AB waits, at rate zero or 1e−9 to 5 per µs.
CD is fresh on success. Bell measurement of BC and correction on D are
ideal and immediate. QuTiP 5.3.0 evaluates all four outcomes at every
possible arrival time. The corrected states coincide. `series` reports
the four Bell populations of AD, its negativity and `first_success`.
An independent reference convolves the two error distributions and
decays the within-parity differences exponentially (absolute tolerance 1e−9).

`entangled_by_attempt` tests whether a Bell population would exceed 1/2
at each possible arrival. Equality is separable. Use these flags even if
an arrival has zero probability or a tiny negativity rounds to zero.
`last_entangled_attempt` is one-based or null if no time qualifies.
The probabilities are model predictions without sampling or device data.

## How long can a Bell pair wait in memory?

Suppose a link has to wait for a second link. In this synthetic example,
a wait of 1 µs preserves some entanglement. A wait of 1.2 µs loses it.
The distinction depends on the source and the memory.

On `qutip-serve`, call `qutip_entanglement_memory` with the example in
`qutip_capabilities` under `entanglement_memory.example`. The CLI
`python -m quantum_mcp qutip-entanglement-memory` reads the inner object on stdin.

```json
{"request":{"schema_version":1,"memory_weights":[7,1,1,1],"dephasing_per_us":1,"times_us":[0,0.6931471805599453,1.0986122886681098,2]}}
```

The Bell-diagonal source has four relative integer weights in Φ+, Φ−,
Ψ+, Ψ− order, each from 0 to 1,000,000 with a positive total. Only qubit B
dephases. Its coherence decays as exp(−γt). Give γ in inverse microseconds,
either zero or between 1e−9 and 5 inclusive. Supply 2 to 101 times in µs,
starting at zero, separated by at least 1e−6 µs and ending by 10 µs.

| Wait in µs | Φ+ | Φ− | Ψ+ | Ψ− | Negativity |
|---|---:|---:|---:|---:|---:|
| 0 | 0.70 | 0.10 | 0.10 | 0.10 | 0.20 |
| ln(2) | 0.55 | 0.25 | 0.10 | 0.10 | 0.05 |
| ln(3) | 0.50 | 0.30 | 0.10 | 0.10 | 0 |
| 2 | 0.4406 | 0.3594 | 0.10 | 0.10 | 0 |

Negativity is dimensionless and ranges from 0 for a separable pair to
0.5 for a pure Bell pair. Each parity sector keeps its mass as the
difference between its two populations decays. If the largest initial
weight exceeds half the total, let D be its excess over its partner in
the same sector and M the total in the opposite sector. For M and γ
positive, the pair becomes separable when D exp(−γt) reaches M.

| `status` | `loss_time_us` | Interpretation |
|---|---|---|
| `finite_loss` | ln(D/M)/γ | Continuous crossing, even outside the grid |
| `initially_separable` | 0 | No weight exceeds half the total |
| `constant_entangled` | null | Initially entangled and γ = 0 |
| `asymptotic` | null | Initially entangled, γ > 0 and M = 0 |

`first_separable_sample_us` is the first requested time with no surviving
entanglement, or null if all samples remain entangled. For finite loss,
the test uses D exp(−γt) ≤ M with 70-digit decimal arithmetic on the input
values. The same test applies after an ideal swap with a pure Φ+ link.
The displayed `loss_time_us` is rounded. For [8, 1, 1, 0] at γ = 1 per µs,
the sample at 1.9459101490553132 µs is still below ln(7), even though the
displayed crossing can have that same value. Sampling at 0, that time
and 2 µs gives 2 µs as the first separable sample.
A tiny simulated negativity can round to zero in the solver.
`series` contains the Bell probabilities and `negativity` from QuTiP 5.3.0.
It propagates the density matrix with collapse operator √(γ/2) Z on B and
sums the absolute values of the negative eigenvalues after partial transpose.
The independent `reference` uses the decaying differences and the largest
Bell probability minus 1/2, floored at zero. Absolute tolerance is 1e−9.
This local model assumes no energy relaxation, additional noise or sampling.
The times follow from the assumed rate and source, without device data.

## Which states survive teleportation through a noisy pair?

Two sources can have the same mean transfer fidelity and protect different
states. To choose a source for a particular input, look at `fidelity_by_input`.
For an input chosen from all six states, check `minimum_fidelity` and
`worst_inputs` alongside the equal-weight `mean_fidelity`.

Call `qutip_noisy_teleportation` on `qutip-serve`. The example lives under
`noisy_teleportation.example` in `qutip_capabilities`. The CLI
`python -m quantum_mcp qutip-noisy-teleportation` reads the inner object on stdin.

```json
{"request":{"schema_version":1,"resource_weights":[8,0,2,0]}}
```

Give four relative integers from 0 to 1,000,000 in Φ+, Φ−, Ψ+, Ψ− order.
Their sum must be positive. The tool normalizes the weights. Alice holds
signal S and one half A of a Bell-diagonal pair. She measures SA in the
Bell basis and tells Bob which correction to apply to B. The target is
the original signal. Fidelity is the probability of projecting B onto it.

| Resource weights | X± | Y± | Z± | Mean | Minimum |
|---|---:|---:|---:|---:|---:|
| [8,0,2,0] | 100% | 80% | 80% | 86.67% | 80% |
| [8,2,0,0] | 80% | 80% | 100% | 86.67% | 80% |
| [16,0,1,0] | 100% | 94.12% | 94.12% | 96.08% | 94.12% |
| [17,8,0,0] | 68% | 68% | 100% | 78.67% | 68% |
| [1,1,1,1] | 50% | 50% | 50% | 50% | 50% |

Rows three and four use the retained pairs from one round of the
[parity check](#when-does-a-bilateral-parity-check-improve-a-bell-pair)
on rows one and two. Their expected yields are 34 and 50 pairs per
100 original pairs. The transfer fidelities condition on having a pair.

Each sign is a separate eigenstate preparation. For each input (e.g. Y−,
written `Y-`), `series` gives four entries in `bell_order` for
`probability_Y-`, `raw_Y-` and `corrected_Y-`. Each outcome has probability
1/4. The latter two arrays contain conditional fidelities before and
after I, Z, X or XZ. Ignoring the outcome gives fidelity 1/2. With full
correction, normalized weights a, b, c, d leave Pauli errors I, Z, X, Y.
The predicted X, Y and Z fidelities are a+c, a+d and a+b. QuTiP 5.3.0
checks all branches against this model to absolute tolerance 1e-9.
The summary uses the analytic values to keep ties. This local simulation
assumes ideal operations and classical messages, with no sampling,
postselection during transfer or hardware observations.

## When does a bilateral parity check improve a Bell pair?

Alice and Bob share two independent pairs, AB and CD, with the same
Bell-diagonal state. Alice holds A and C, Bob holds B and D. Should they
consume both pairs for a chance of keeping one closer to Φ+?

Call `qutip_bell_purification` on `qutip-serve`. See
`qutip_capabilities` under `bell_purification.example`. The CLI
`python -m quantum_mcp qutip-bell-purification` takes the inner object on stdin.

```json
{"request":{"schema_version":1,"bell_weights":[8,0,2,0]}}
```

Supply the common relative weights in Φ+, Φ−, Ψ+, Ψ− order as four
integers from 0 to 1,000,000 with a positive total. The tool normalizes
them. Alice applies CNOT from A to C, Bob from B to D. Both measure their
target qubit in Z and compare results. They keep AB for 00 or 11 only.

| Input weights | Initial Φ+ fidelity | Chance of keeping AB | Φ+ fidelity if kept | Kept pairs per 100 input pairs, in expectation |
|---|---:|---:|---:|---:|
| [8,0,2,0] | 80% | 68% | 94.12% | 34 |
| [8,2,0,0] | 80% | 100% | 68% | 50 |
| [72,8,18,2] | 72% | 68% | 77.18% | 34 |
| [1,1,1,1] | 25% | 50% | 25% | 25 |

The first two sources have the same fidelity to Φ+. The check detects
a single bit flip but accepts phase errors. In the second case it always
keeps AB and makes the fidelity worse. Success counts matching outcomes.
Check `effect` and `fidelity_change` separately. The third row models two
independent copies of the corrected output in the swapping example below.
Its yield counts the pairs entering this round, excluding upstream costs.

In `series`, each `joint_*` array gives the joint probabilities of that
Bell label on AB and the four CD readouts in `outcome_order`. They include
rejected outcomes and never divide by the probability of an impossible
readout. QuTiP simulates all four qubits. Exact Bell error propagation
checks the probabilities and determines the conditional result. This is
one ideal round without basis changes, gate errors, loss or sampling.
The model assumes known weights and makes no claim about device performance.

## Will two noisy links leave the ends entangled?

Two independent sources supply pairs AB and CD. A relay measures B and C
in the Bell basis and sends the result to D. Can Alice at A and Dana at D
share entanglement even though their qubits never interacted?

Call `qutip_entanglement_swap` on `qutip-serve`. The example appears in
`qutip_capabilities` under `entanglement_swap.example`. The CLI
`python -m quantum_mcp qutip-entanglement-swap` reads the inner object on stdin.

```json
{"request":{"schema_version":1,"left_weights":[9,1,0,0],"right_weights":[8,0,2,0]}}
```

Each list gives the relative weights of Φ+, Φ−, Ψ+, Ψ− for one
Bell-diagonal source. Use four integers from 0 to 1,000,000 inclusive,
with a positive sum for each link. The tool normalizes each list separately.
These weights specify a model and carry no statistical uncertainty.

| BC result | Probability | Operation on D | AD fidelity to Φ+ before correction | After |
|---|---:|---|---:|---:|
| Φ+ | 25% | I | 72% | 72% |
| Φ− | 25% | Z | 8% | 72% |
| Ψ+ | 25% | X | 18% | 72% |
| Ψ− | 25% | XZ | 2% | 72% |

The last row applies Z first and then X. Fidelity here means squared
overlap with the pure target. The corrected AD distribution is 72%, 8%,
18%, 2% in the input order. If the relay discards its result, the end pair
averages to the maximally mixed state, with 25% fidelity and no entanglement.

For a Bell mixture the negativity is the largest weight after normalization
minus one half, floored at zero. The example gives 0.22. Any positive
value means the pair is entangled in this model. Two perfect Φ+ links give
0.5, the maximum. Using Φ+ on one side and Ψ+ on the other also gives 0.5
even though the corrected fidelity to Φ+ is zero. Two links each described
by `[6,2,1,1]` start entangled but yield a separable end pair.

QuTiP projects the four-qubit state, traces out BC and checks each result
against the composition of independent Pauli errors. The arrays in `series`
follow `outcome_order`. The summary uses the exact integer weights for the
threshold decision. This local simulation assumes a complete ideal Bell
measurement, perfect communication and corrections, and no losses.
It makes no prediction about physical detection rates or network throughput.

## Do the counts show entanglement?

A source emits pairs. Measuring both qubits in Z gives 50 pairs with
outcome 00 and 50 with outcome 11. This fits both the Bell state
Φ⁺ = (|00⟩ + |11⟩)/√2 and a classical 50–50 mixture of |00⟩ and |11⟩.
What happens if we also measure separate pairs in X and in Y?

Call `qutip_bell_witness` on the local development server `qutip-serve`
with `bell_witness.example` from `qutip_capabilities`. Here are synthetic
counts for Φ⁺. Supply all measured pairs, with 0 for the +1 eigenvalue and
1 for −1. Each basis accepts 1 to 1,000,000 observations. Omit zero bins.

```json
{
  "request": {
    "schema_version": 1,
    "xx_counts": {"00": 50, "11": 50},
    "yy_counts": {"01": 50, "10": 50},
    "zz_counts": {"00": 50, "11": 50}
  }
}
```

The CLI `python -m quantum_mcp qutip-bell-witness` takes the inner
request on stdin. To obtain histograms from a local simulation, send
`["XX", "YY", "ZZ"]` as `paulis` to `circuit_measurement_plan`. Run each
group's request with `circuit_simulate` and use each term's group index to
place the returned counts in the corresponding input field.

For each basis, subtract the odd fraction (01 or 10) from the even fraction
(00 or 11). The results here are +1, −1 and +1. The Φ⁺ projector gives
`F = (1 + XX − YY + ZZ) / 4`, where F is the overlap probability. A pure
product state has squared overlap |a₀b₀ + a₁b₁|²/2 ≤ 1/2 by normalization.
Mixing product states preserves this bound.

| Synthetic counts | Estimated F | 95% lower bound | Result |
| --- | ---: | ---: | --- |
| Example above | 1 | 0.8620 | `entanglement_detected` |
| Same ZZ, 25 of each outcome in XX and YY | 0.5 | 0.3620 | `inconclusive` |
| One pair per basis with the example parities | 1 | 0 | `inconclusive` |
| All three bases give 50 each of 00 and 11 | 0.5 | null | `incompatible_counts` |

Only a lower bound strictly above 1/2 detects entanglement. Other entangled
states such as the singlet can give an inconclusive result for this fixed
target. Never infer separability from that result.

The calculation assumes independent identically prepared pairs, trusted
Pauli measurements, sample sizes fixed in advance and no postselection.
A single outcome in basis b changes each Bell estimate by at most
1/(2 n_b). Hoeffding's inequality and the union bound over eight tails
give a simultaneous 95% radius of
`sqrt(ln(160) × (1/n_xx + 1/n_yy + 1/n_zz) / 8)`. The four raw overlaps
can be negative. The tool intersects their intervals with [0, 1] and
checks whether any four allowed populations sum to one. If none do, the
bounds are null. Review the axes, counts and assumptions before drawing
conclusions. This tests joint parities only. It cannot validate individual
qubit marginals, calibrate a device or reconstruct the full two-qubit state.

## Can one measurement distinguish two qubit preparations?

A source sends either |0⟩ (A) or |+⟩ (B) with equal probability. You
receive one qubit and must choose A or B. Guessing from the prior alone
succeeds half the time. Measuring Z and choosing A for +1 succeeds 75%
of the time. Can a different measurement do better?

Call `qutip_helstrom` on the local development server `qutip-serve` with
`helstrom.example` from `qutip_capabilities`.

```json
{
  "request": {
    "schema_version": 1,
    "prior_a": 0.5,
    "state_a": {"real": [[1, 0], [0, 0]], "imag": [[0, 0], [0, 0]]},
    "state_b": {"real": [[0.5, 0.5], [0.5, 0.5]], "imag": [[0, 0], [0, 0]]}
  }
}
```

The optimal measurement points along (−X + Z)/√2. Choose A for +1 and
B for −1. The theoretical success rate is (1 + 1/√2)/2, about **85.36%**.
The remaining 14.64% is the minimum average error under these assumptions.

| States | Prior for A | Decision | Success | Gain over prior alone |
|---|---|---|---|---|
| Identical | 50% | Always A (tie) | 50% | 0 points |
| Orthogonal | 50% | Measure in their common basis | 100% | 50 points |
| Diagonal populations (0.6, 0.4) and (0.4, 0.6) | 59% | Measure Z | 60% | 1 point |
| Same populations | 90% | Always A | 90% | 0 points |

Supply two Hermitian positive semidefinite matrices of trace one in
the |0⟩, |1⟩ basis. Each has 2×2 real and imaginary arrays. The trace
and determinant checks allow 1e−14 for rounding. A non-null
`density_matrix` from `qutip_tomography` can be used directly. The
calculation treats these inputs as known and leaves out estimation
uncertainty, detector errors and differences in error costs.
`prior_a` ranges from zero to one inclusive. B has the remaining probability.

For `decision = measure`, use the signed Pauli direction in `axis`.
For `always_a` or `always_b`, the axis and outcomes are null. The two
conditional probabilities `guess_a_given_a` and `guess_a_given_b` show
how often the decision favors A under either preparation.
`measurement_gain` is the absolute increase in success probability
relative to `prior_only_success`.

QuTiP diagonalizes Δ = pρA − (1 − p)ρB and uses its positive eigenspace
for outcome A. The independent Bloch calculation checks the ideal success
probability (1 + ‖Δ‖₁)/2, where ‖Δ‖₁ is the sum of the absolute eigenvalues.
Gains up to 1e−13 count as ties. The tool then uses the more likely
preparation, favoring A at equal priors. This local prediction runs without
hardware or sampling. For the CLI, pipe the inner request object to
`python -m quantum_mcp qutip-helstrom`.

## Which qubit state fits my Pauli counts?

A balanced Z measurement alone cannot distinguish a coherent superposition
from an equal mixture. Measure X and Y on separate copies prepared in the
same way. Each pair below counts the +1 outcome first and the −1 outcome
second. Each axis can have its own total from 1 to 1,000,000. Counts must
be nonnegative integers.

Call `qutip_tomography` on the local development server `qutip-serve`.
Use this synthetic example from `qutip_capabilities` under
`tomography.example`.

```json
{"request":{"schema_version":1,"x_counts":[80,20],"y_counts":[90,10],"z_counts":[50,50]}}
```

| X counts | Y counts | Z counts | Estimated (X, Y, Z) | Purity | Upper right entry |
|---|---|---|---|---|---|
| 80, 20 | 90, 10 | 50, 50 | (0.6, 0.8, 0) | 1 | 0.3 − 0.4i |
| 80, 20 | 10, 90 | 50, 50 | (0.6, −0.8, 0) | 1 | 0.3 + 0.4i |
| 65, 35 | 70, 30 | 50, 50 | (0.3, 0.4, 0) | 0.625 | 0.15 − 0.2i |
| 50, 50 | 50, 50 | 50, 50 | (0, 0, 0) | 0.5 | 0 |

For each axis, subtract the minus count from the plus count and divide
by their sum. The resulting `linear_bloch` coordinates give the estimate
ρ = (I + xX + yY + zZ) / 2. The two arrays in `density_matrix` give
its real and imaginary parts in the ordered basis |0⟩, |1⟩. The sign
of Y determines the sign of the imaginary part of the coherence.

`status` describes the point estimate. An exact squared length of one
gives `pure`, a smaller value gives `mixed`. Neither classification
establishes the true purity from a finite sample. A larger value gives
`outside_bloch_ball` and a negative `linear_min_eigenvalue`. Both
`density_matrix` and `purity` are then null. The raw diagnostic
`series` retains X, Y, Z and the row-major entries of the linear
estimate. No projection or additional sampling takes place.

**How much could sampling explain?** Try [10, 0] on each axis, then
[10000, 0] on each. Both yield (1, 1, 1), outside the Bloch ball.
With ten shots per axis, `intervals_allow_state` is true. With ten
thousand, the uncertainty box excludes every physical state. Check
preparation stability, basis labels and readout if this happens.

The simultaneous 95% intervals assume independent shots, fixed sample
sizes and ideal Pauli measurements on identical preparations. Hoeffding's
bound and a union bound over the three axes give a conservative half-width
of √(2 ln(120) / N) per axis, clipped at ±1. The box intersects the Bloch
ball exactly when its closest point to the origin has length at most one.
This test neither estimates systematic error nor identifies a cause.

For the CLI, pass just the inner request object on standard input to
`python -B -m quantum_mcp qutip-tomography`.

## How much work can one qubit deliver?

Two qubits can have the same mean energy and different amounts of
extractable work. At 4 GHz the pure +X state and the maximally mixed
state each have an excited population of one half. A quarter turn
about −Y takes +X to the ground state. Every rotation leaves the
maximally mixed state unchanged.

Call `qutip_ergotropy` on the local `qutip-serve` server. This synthetic
example appears in `qutip_capabilities` under `ergotropy.example`.
The CLI `python -m quantum_mcp qutip-ergotropy` reads the inner
`request` object on standard input.

```json
{"request": {"schema_version": 1, "gap_ghz": 4, "bloch": {"x": 1, "y": 0, "z": 0}}}
```

Use an ordinary transition frequency from 0.1 to 20 GHz. A Bloch vector
must have length at most one. Each coordinate must be zero or have
magnitude at least 10⁻¹⁰⁰ to keep even small work values representable.
The check uses decimal representations of the parsed numbers. The tool
rejects vectors outside the sphere without rescaling them. A physical
`linear_bloch` from `qutip_tomography` can serve as a hypothetical input.
This calculation treats the supplied numbers as exact and does not
propagate measurement uncertainty.

The table uses **10⁻²⁴ J** at 4 GHz. The ground state is +Z and has
zero energy. The excited state is −Z and has energy h f.

| Bloch vector | Initial energy | Minimum energy | Extractable work |
|---|---:|---:|---:|
| (1, 0, 0) | 1.32521403 | 0 | 1.32521403 |
| (0, 0, 0) | 1.32521403 | 1.32521403 | 0 |
| (0.3, 0, 0.4) | 0.795128418 | 0.662607015 | 0.132521403 |
| (0, 0, 0.4) | 0.795128418 | 0.795128418 | 0 |
| (0, 0, −1) | 2.65042806 | 0 | 2.65042806 |

The lowest energy reachable by unitary control places the larger
eigenvalue of the density matrix on the ground state. This is the
passive state. For Bloch length r the initial and passive excited
populations are (1 − z)/2 and (1 − r)/2. The difference in energy,
or **ergotropy**, is h f (r − z)/2. Read `ergotropy_j` directly.
Subtracting rounded `initial_energy_j` and `passive_energy_j` can hide
small differences. `is_passive` is true precisely when x and y vanish
and z is nonnegative.

QuTiP 5.3.0 (BSD-3-Clause) runs locally on CPU. It applies a right-handed
rotation about `rotation_axis` through `rotation_angle_rad` and checks the
spectrum at both ends. The axis is +X for an axial input, with zero angle
for a passive state. The dimensionless `series` arrays list the initial
and final states in that order. Their absolute tolerance is 10⁻¹².
The energy summary uses the analytic populations, including for
differences below that numerical resolution.

This single-copy ideal limit assumes unrestricted control with the
same initial and final Hamiltonian. It excludes baths, drive costs,
losses and power estimates. No hardware or new measurements are involved.

## Can one qubit deliver work or cool a bath?

A two-level system alternates between two thermal baths. Changing its
transition frequency changes the energy of every excitation. If the hot
contact increases the excited population, expansion returns more work
than compression costs. Reversing the population change turns the same
cycle into a refrigerator.

Use `qutip_otto_cycle` on the local `qutip-serve` server. Find this
synthetic example under `otto_cycle.example` in `qutip_capabilities`.
The CLI `python -m quantum_mcp qutip-otto-cycle` reads the inner
`request` object from standard input.

```json
{"request": {"schema_version": 1, "cold_gap_ghz": 4, "hot_gap_ghz": 6,
             "cold_temperature_k": 0.1, "hot_temperature_k": 0.2}}
```

Supply ordinary transition frequencies between 0.1 and 20 GHz and
absolute temperatures between 0.02 and 5 K, including the endpoints.
The hot value must exceed the cold one for each quantity. Both energy
gaps are positive. The energy of the ground state is zero.

The table keeps the cold gap at 4 GHz and the cold bath at 0.1 K.
Heat is positive **into** the qubit and work positive **out**.
The three energy columns use units of 10⁻²⁵ J per cycle.

| Hot gap (GHz) | Hot bath (K) | Regime | Hot heat | Cold heat | Net work | Performance |
|---:|---:|---|---:|---:|---:|---|
| 6 | 0.20 | engine | 2.5319 | −1.6879 | 0.8440 | efficiency 1/3 |
| 8 | 0.20 | balanced | 0 | 0 | 0 | undefined |
| 8 | 0.15 | refrigerator | −2.9744 | 1.4872 | −1.4872 | COP 1 |

Read `states` from left to right. Start in cold equilibrium, compress
without changing populations, equilibrate with the hot bath, expand
without changing populations and return to cold equilibrium. QuTiP
5.3.0 (BSD-3-Clause) computes the Gibbs density matrices and expectation
values locally on CPU. `series.energy_ghz` gives the five mean energies
divided by Planck's constant in GHz. `stroke_heat_in_j` and
`stroke_work_out_j` correspond to the four transitions, in joules.
A balanced cycle can have nonzero compression and expansion work.

For an independent check, at frequency f in Hz and temperature T in K
the excited probability is 1 / (1 + exp(h f / (k_B T))). Let d be the
hot equilibrium probability minus the cold one. Then
`hot_heat_in_j` is h f_hot d, `cold_heat_in_j` is −h f_cold d, and
`work_out_j` is their sum. Engine efficiency divides work delivered by
hot heat absorbed. Refrigerator coefficient of performance (COP) divides
cold heat absorbed by work supplied. Inapplicable ratios are null.

The analytic calculation compares frequency-to-temperature ratios
before rounding. Use the returned totals near balance, where subtracting
displayed energies can lose the entire difference. These ideal cycles
assume full equilibration and a fixed energy basis. They give no cycle
duration, power, measured cooling capacity or hardware prediction.

## What temperature fits these transition rates?

Consider a two-level system with a transition frequency of 5 GHz. It
jumps up at 0.1 per µs and down at 0.9 per µs. If a single thermal bath
accounts for both rates, its temperature would be **109.21 mK**. The
stationary excited population is 10%. Starting from the ground state,
the excited population reaches only 6.32% after one microsecond.

On the local development server `qutip-serve`, call `qutip_thermometry`
with this synthetic example from `qutip_capabilities` under
`thermometry.example`.

```json
{"request":{"schema_version":1,"gap_ghz":5,"up_per_us":0.1,"down_per_us":0.9,"initial_excited":0,"times_us":[0,0.5,1,2,5,10]}}
```

| Up per µs | Down per µs | Stationary excited fraction | Time constant (µs) | Temperature or regime |
|---|---|---|---|---|
| 0.1 | 0.9 | 0.1 | 1 | 109.21 mK |
| 0.2 | 1.8 | 0.1 | 0.5 | 109.21 mK |
| 0 | 1 | 0 | 1 | 0 K limit |
| 0.9 | 0.9 | 0.5 | 0.556 | Infinite temperature limit |
| 0.9 | 0.1 | 0.9 | 1 | Inversion |

The **ratio** of the rates sets the temperature. For 0 < up < down,
`temperature_k` is (h f / kB) / ln(down / up). Use ordinary frequency
in GHz, with energy gap h f. The **sum** sets the time constant
`equilibration_time_us` = 1 / (up + down). After each time constant
the distance to equilibrium falls by a factor of e. The asymptote
`steady_excited_probability` is up / (up + down). Compare
`series.excited` from QuTiP's time evolution with `series.steady_excited`
from a separate stationary solve even if the observation window is short.

For equal rates, `regime` is `infinite_temperature`. Faster upward jumps
give `inverted` and exclude a nonnegative thermal interpretation. Both
return JSON null for `temperature_k`. With zero upward rate the limit is
`zero_temperature`. A finite positive estimate has regime
`finite_temperature`. Near equality, small rate errors can change the
temperature dramatically. These rates alone cannot establish the presence
of a thermal bath. The calculation assumes exact inputs and includes no
device readings or uncertainty estimates.

Use a diagonal initial state with `initial_excited` from 0 to 1 and
`gap_ghz` from 0.001 to 100. Each rate is zero or between 10⁻⁹ and 5
per µs. At least one rate must be positive. Supply 2 to 101 times from
0 to 10 µs, starting at zero and increasing by at least 10⁻⁶ µs.
For the CLI, pass the inner request object on standard input to
`python -B -m quantum_mcp qutip-thermometry`.

## Which magnetic fields fit my Ramsey readings?

A single Ramsey phase can correspond to more than one static field. In
this synthetic example the field lies between −4 and +4 µT. At 1 µs the
Pauli expectations are X = 0 and Y = 0.8. The spin points along +Y in
the transverse plane. A turn of +π/2 and a turn of −3π/2 both fit.

Use `qutip_ramsey_field` on the local development server `qutip-serve`.
See `ramsey_field.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"gyro_rad_per_us_per_uT":1.5707963267948966,"field_range_uT":[-4,4],"readings":[{"time_us":1,"x":0,"y":0.8},{"time_us":0.5,"x":0.6,"y":0.6}]}}
```

| Observation at 1 µs | Additional observation | Compatible fields (µT) | Status |
|---|---|---|---|
| (0, 0.8) | None | −3, +1 | ambiguous |
| (0, 0.8) | 2 µs, (−0.2, 0) | −3, +1 | ambiguous |
| (0, 0.8) | 0.5 µs, (0.6, 0.6) | +1 | unique |
| (0, 0.8) | 0.5 µs, (−0.6, −0.6) | −3 | unique |
| (0, 0.8) | 0.5 µs, (1, 0) | None | incompatible |

At twice the first time, the two spins differ by two full turns and
still point the same way. At half the time, their directions are opposite.
The signs of X and Y now select the field. Use `candidate_fields_uT` for
the full list. A single value appears in `field_uT` only for a unique
solution. Otherwise that field is JSON null.

Assume an initial +X state, a constant Z field, a known signed angular
gyromagnetic ratio g and zero additional frequency offset. All trial
fields satisfy g B t = atan2(Y, X) + 2πk for the first reading and some
integer k. The spacing is 2π/|g t|. The first reading is the exact phase
anchor. The optional second reading filters these candidates without
refitting them. Positive contrast may vary between readings. The method
uses directions alone and provides no uncertainty estimate for noisy data.

QuTiP 5.3.0 applies exp(−i g B t Z/2) and evaluates X and Y. The normalized
predictions in `series.x` and `series.y` follow `first_candidates_uT` in
ascending order, then the readings in input order for each field. An
analytic rotation checks every component to absolute tolerance 10⁻⁹.
`max_direction_errors` gives the largest Euclidean distance between the
predicted and observed unit vectors for each trial field. A field passes
at a distance of at most 10⁻⁷. These are numerical tolerances.

Supply one or two distinct positive times from 0.01 to 10 µs. Each X and
Y must lie in [−1, 1] and their vector length must be between 10⁻⁶ and 1.
The absolute value of g must be between 0.001 and 10 rad/µs per µT.
Supply increasing, inclusive limits with |g B| ≤ 10 rad/µs throughout.
The illustrative g above is a synthetic calibration. For the CLI, send
the inner request as JSON on standard input to
`python -B -m quantum_mcp qutip-ramsey-field`.

## When does the emitter get its excitation back?

Start with an excited two-level emitter and an empty cavity. On
`qutip-serve`, call `qutip_cavity_exchange` with the example available
under `cavity_exchange.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"coupling_rad_per_us":1.5707963267948966,"detuning_rad_per_us":0,"times_us":[0,0.5,1,1.5,2]}}
```

At resonance the excitation moves into the light field and back.

| Time (µs) | Excited emitter | One photon | Emitter purity | Entanglement (bits) |
|---:|---:|---:|---:|---:|
| 0 | 100% | 0% | 1 | 0 |
| 0.5 | 50% | 50% | 0.5 | 1 |
| 1 | 0% | 100% | 1 | 0 |
| 1.5 | 50% | 50% | 0.5 | 1 |
| 2 | 100% | 0% | 1 | 0 |

At 0.5 and 1.5 µs the probabilities agree, yet the imaginary part
of the joint coherence ⟨e,0|ρ|g,1⟩ changes from +0.5 to −0.5. The
two points lie on opposite sides of the photon maximum. The joint
state stays pure. The reduced emitter state is diagonal in the ground,
excited basis with entries `one_photon` and `emitter_excited`. Its
entropy in bits measures entanglement for this closed, pure system.

Set the detuning Δ (emitter frequency minus cavity frequency) to π rad/µs
with the same coupling g. The first photon maximum falls to 50% at
about 0.7071 µs. Reversing Δ preserves the populations and reverses
the real part of the coherence. With zero coupling, the photon
probability stays zero and `first_peak_us` is null. For g > 0,
`peak_photon_probability` and `first_peak_us` describe the continuous
solution. Check `peak_in_window` even if the grid misses the maximum.

The lossless Jaynes–Cummings model uses the cavity's rotating frame.
In the ordered basis |e,0⟩, |g,1⟩ the diagonal of H/ℏ is (Δ, 0) and
both off-diagonal entries are g. With one excitation and no drive,
the field can only occupy levels 0 and 1. QuTiP evolves the tensor
product with `sesolve` and traces out each subsystem in turn.
An independent check uses ω = √(g² + Δ²/4) and photon probability
(g/ω)² sin²(ωt) for g > 0. The absolute tolerance is 10⁻⁹.
The example excludes leakage, dissipation, sampling and device calibration.

Use g = 0 or 10⁻⁹ through 10 rad/µs and Δ from −10 through 10 rad/µs.
Supply 2 to 101 times from 0 through 10 µs starting at zero and
increasing by at least 0.000001 µs. The CLI
`python -B -m quantum_mcp qutip-cavity-exchange` reads the inner
request object as JSON on standard input.

## Will the photon leave the cavity in time?

An excited emitter feeds an empty cavity with one output port.
To estimate how often a photon will have left by 3 µs, call
`qutip_cavity_emission` on `qutip-serve`. The example is available in
`qutip_capabilities` under `cavity_emission.example`.

```json
{"request":{"schema_version":1,"coupling_rad_per_us":1,"detuning_rad_per_us":0,"leakage_per_us":4,"times_us":[0,0.5,1,2,3]}}
```

| Time (µs) | Emitter excited | Photon inside | Photon already out |
|---:|---:|---:|---:|
| 0 | 100% | 0% | 0% |
| 0.5 | 82.77% | 9.20% | 8.03% |
| 1 | 54.13% | 13.53% | 32.33% |
| 2 | 16.48% | 7.33% | 76.19% |
| 3 | 3.97% | 2.23% | 93.80% |

The last observation is the deadline. Read `emission_probability_by_deadline`
for the cumulative probability. To count only photons leaving between
1 and 2 µs, use `interval_probability[2]` for this grid. It gives 43.86%
of all preparations, including those where a photon has left before 1 µs
in the denominator. The probabilities in each row sum to one before rounding.

The three columns are `series.emitter_excited`, `series.one_photon` and
`series.emitted`. The instantaneous output density `flux_per_us` equals
κ times the probability of one photon inside. This density can exceed
one per µs. QuTiP obtains the cumulative output from the population of
|g,0⟩, which cannot return to the excited sector. A grid of just [0, 3]
therefore gives the same probability by 3 µs within 10⁻⁹.

The Jaynes–Cummings Hamiltonian is the same as in the closed cavity.
QuTiP evolves a density matrix with `mesolve` and a single collapse
operator √κ a. Here κ is the photon number decay rate. It enters the
field amplitude equation as κ/2. An independent check uses the two
unnormalized amplitudes for no emission. With zero coupling or a closed
port the output stays zero. The model assumes vacuum input, no drive,
no other losses and no detection model. It makes no entanglement claim
from the reduced entropy of a mixed state.

Use `leakage_per_us` = 0 or 10⁻⁹ through 5 per µs. Coupling g is 0 or
10⁻⁹ through 10 rad/µs. Detuning (emitter minus cavity) ranges from
−10 to 10 rad/µs. Supply 2 to 101 times starting at zero, at most 10 µs,
separated by at least 0.000001 µs. For the CLI, pass the inner request
object as JSON on standard input to
`python -B -m quantum_mcp qutip-cavity-emission`.

## How much do photon counts vary between pulses?

Use `qutip_fano` on `qutip-serve` to compare the variance of detected
photon numbers with the mean. Try `fano.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"pulses":10000,"histogram":[2000,8000,0,0],"readout":"bounded"}}
```

For the CLI, send the inner request to `python -m quantum_mcp qutip-fano`
on standard input. Supply 1 to 1,000,000 independent, identically prepared
pulses and 2 to 65 nonnegative integer frequencies. Bin j counts pulses
with j photons, starting at zero. Include all pulses, even those with
no detections. Frequencies must sum to `pulses`.

Choose the readout according to the experiment.

- `bounded` requires a physical upper bound K known in advance. Keep all
  bins through K, including trailing zeros. An observed maximum or a
  detector ceiling alone cannot establish this bound.
- `unbounded` gives a descriptive estimate from exact photon counts when
  the upper bound is unknown. The status is `unknown_support` for a
  positive mean and there is no confidence interval.
- `overflow` means the last bin combines K or more photons. This includes
  a click detector that merges every positive count. The tool withholds
  all moments and limits for this format, even with an empty last bin.

In the example, 8,000 single detections and 2,000 empty pulses give a
mean of 0.8 and variance of 0.16. The empirical Fano factor is the
variance (divisor `pulses`) divided by the mean, here 0.2. A zero mean
leaves the ratio undefined (`zero_mean`). Compare these synthetic
histograms with a known physical maximum of three photons.

| Histogram | Mean | Factor | Conservative 95% limits | Status |
|---|---:|---:|---|---|
| [2000,8000,0,0] | 0.8 | 0.2 | 0.1603 to 0.2423 | `sub_poisson` |
| [2,8,0,0] | 0.8 | 0.2 | 0 to 2.9296 | `inconclusive` |
| [0,10000,0,0] | 1 | 0 | 0 to 0.0443 | `sub_poisson` |
| [5000,0,5000,0] | 1 | 1 | 0.8550 to 1.1552 | `inconclusive` |
| [20000,0,0,10000] | 1 | 2 | 1.8813 to 2.0241 | `super_poisson` |

For photon number X with positive mean μ, the population factor is
1 + E[X(X−1)]/μ − μ and cannot exceed K − μ. The tool inverts bounded
Chernoff inequalities for X/K and X(X−1)/(K(K−1)), assigning 0.0125 to
each of four tails. When K is one, the second factorial moment is zero.
The resulting simultaneous bounds give conservative limits on the
factor. Only an interval entirely below or above one, with a numerical
margin of 1e-12, supports a direction. A factor of one alone cannot
identify a Poisson distribution.

QuTiP independently evaluates moments of a diagonal mixture with the
observed frequencies. `scaled_moments` contains the mean divided by K,
variance divided by K² and second factorial moment divided by
max(1, K(K−1)), where K indexes the last bin. The calculation assumes
number-resolving readout. It cannot verify calibration, independence
or physical support, and applies no corrections for detector losses.

## Is the Wigner function negative at the origin?

Use `qutip_wigner_origin` on `qutip-serve` for the number parity of one
oscillator. This synthetic example is in `qutip_capabilities` under
`wigner_origin.example`.

```json
{"request":{"schema_version":1,"even":100,"odd":900,"trials":1000}}
```

For the CLI, pass the inner request on standard input to
`python -m quantum_mcp qutip-wigner-origin`. Supply 1 to 1,000,000
independent trials from the same preparation and two nonnegative integer
counts. Each classified trial contributes once according to the parity
of its occupation number. Include unclassified trials in the total.
For instance, 100 even and 800 odd outcomes in 1,000 trials leave
100 unknown outcomes.

| Even | Odd | Trials | W(0,0) | 95% bounds | Status |
|---:|---:|---:|---:|---|---|
| 100 | 900 | 1000 | −0.25465 | −0.26980 to −0.23700 | `negative` |
| 1 | 9 | 10 | −0.25465 | −0.31769 to 0.00033 | `inconclusive` |
| 100 | 800 | 1000 | unavailable | −0.26980 to −0.16821 | `negative` |
| 100 | 500 | 1000 | unavailable | −0.26980 to 0.02729 | `inconclusive` |
| 1000 | 0 | 1000 | 0.31831 | 0.31597 to 0.31831 | `positive` |

In dimensionless quadratures with [x,p] = i, W(0,0) is mean parity
divided by π. Even outcomes contribute +1 and odd outcomes −1. The
vacuum gives +1/π and the one-quantum state gives −1/π. A negative
upper bound indicates nonclassicality under the measurement assumptions.
A positive value at one point leaves negativity elsewhere possible.

For the conservative interval, invert a binomial Chernoff bound at
0.025 per tail for the even probability. With incomplete readout,
assign all unknown outcomes to odd for the lower limit and to even
for the upper limit. The sign can remain conclusive while `parity` and
`wigner_origin` are null. The two values of `parity_range` describe
these extreme assignments before accounting for sampling uncertainty.
QuTiP evaluates each assignment using mixtures of levels 0 and 1 and
again with levels 2 and 3. Both pairs give the same W(0,0) despite
different occupations. This measurement cannot reconstruct a state.

The method assumes correct labels for every classified trial. Lost
quanta can flip parity even in a classified trial. The bounds apply
to the measured mode and do not correct for attenuation, calibration
errors, selection bias or drift.

## How many phonons remain after cooling?

Use `qutip_sideband` on `qutip-serve` with the first red and blue
sidebands of a single thermal oscillator. Here is the synthetic MCP
example from `qutip_capabilities` under `sideband.example`.

```json
{"request":{"schema_version":1,"red":{"excited":1000,"trials":100000,"pulse_ns":100},"blue":{"excited":3000,"trials":100000,"pulse_ns":100}}}
```

Send the inner request object to `python -m quantum_mcp qutip-sideband`
on standard input for the same calculation. Each record needs integer
`trials` and `pulse_ns` between 1 and 1,000,000, and an integer count
`excited` from zero to `trials`. The two durations must match. Trial
counts may differ. Divide each count by its own trial total.

The red pulse removes one phonon, so an oscillator in the ground state
cannot contribute to that signal. For thermal populations, the population
at level k+1 is q times that at k. Each matched transition contributes
the same factor to the red and blue probabilities, giving a ratio
q = P(red) / P(blue). The estimated mean is q / (1 − q) phonons and
the ground-state probability is 1 − q.

| Red | Blue | Status | Inference for the mean (95% bounds) |
|---|---|---|---|
| 1000/100000 | 3000/100000 | `bounded` | 0.50 phonons, 0.404 to 0.627 |
| 1/100 | 3/100 | `lower_bound` | At least 0.000425 phonons, no finite upper limit |
| 0/100000 | 3000/100000 | `upper_bound` | At most 0.001544 phonons |
| 0/100000 | 0/100000 | `unresolved` | Any nonnegative mean |
| 3000/100000 | 1000/100000 | `incompatible` | No thermal ratio fits the intervals |

Only `bounded` returns a point estimate. The first row gives a ground-state
probability of 66.7% (61.4% to 71.3%). Invert the binomial Chernoff
bound at 0.0125 in each of four tails, then transform the joint intervals
using the physical range 0 ≤ q < 1. Coverage is conservative. With
compatible data, `upper_phonons: null` means no finite upper bound.
A missing blue signal leaves `observed_ratio` undefined.

Use independent trials with the same preparation, negligible background,
resolved sidebands, matched coupling and equivalent detuning. Equal pulse
durations alone cannot establish those conditions. The tool cannot verify
thermal equilibrium or detector calibration. For a bounded result the
first twelve pairs illustrate weak-pulse strengths divided by the full
blue strength. QuTiP uses 13 oscillator levels without renormalizing the
truncated populations. The omitted tail can be large for warm states.
Use these relative weights only to illustrate the model.

## Is the measured noise below vacuum?

Use `qutip_homodyne` on `qutip-serve` to compare a fixed optical quadrature
against a vacuum reference. The two synthetic records in
`qutip_capabilities` under `homodyne.example` give this MCP call.

```json
{"request":{"schema_version":1,"signal":{"samples":1000,"variance_mv2":0.5,"gain":10},"vacuum":{"samples":1000,"variance_mv2":1,"gain":10}}}
```

For the CLI, send the inner request object on standard input to
`python -m quantum_mcp qutip-homodyne`.

Use independent Gaussian samples within and between records. Supply
2 to 1,000,000 samples per record, the sample variance in mV² (divisor
`samples - 1`, range 1e-12 to 1e12), and the same linear voltage gain
(1e-6 to 1e6) for each record. Keep phase, local oscillator power,
detector and bandwidth fixed. Correlated samples, drift or selecting
the quietest phase after scanning can invalidate the interval.

| Samples per record | Signal / vacuum variance | Reduction (dB) | 95% interval (dB) | Status |
|---:|---:|---:|---:|---|
| 1000 | 0.5 | 3.01 | 2.47 to 3.55 | `below_vacuum` |
| 3 | 0.5 | 3.01 | −12.90 to 18.92 | `inconclusive` |
| 1000 | 2 | −3.01 | −3.55 to −2.47 | `above_vacuum` |

Divide the signal variance by the vacuum variance to obtain `variance_ratio`.
For a ratio R, the two-sided interval extends from R divided by the 97.5th
percentile of F to R divided by the 2.5th percentile. Each record contributes
its sample count minus one degree of freedom, signal first. The transformation
`reduction_db = -10 log10(R)` reverses the endpoints. Positive values mean
less noise. A range including zero dB or touching it within numerical
tolerance leaves the comparison inconclusive.

QuTiP checks the dimensionless vacuum variances of X and P (both 1/2).
For R from 0.25 to 4, a pure squeezed vacuum with variances R/2 and 1/(2R)
illustrates one possible state in a 64-level basis. Outside this range,
`illustrative_variance` is empty and the statistical comparison still works.
A single quadrature leaves the other variance undetermined. The tool cannot
verify calibration, subtract electronic noise, or reconstruct the source.

## How long does an excited emitter survive?

Start each trial with one excited emitter. Record the time of its first
photon, or keep the trial as unfinished when the observation window closes.
Call `qutip_lifetime` on `qutip-serve` with the following synthetic histogram.
The same input is available as `lifetime.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"bin_ends_ns":[1000,2000,3000,4000],"counts":[8000,4000,2000,1000],"no_emission":1000}}
```

Of 16,000 trials, 8,000 emit in the first 1,000 ns. Half the remaining
emitters decay in each subsequent interval. The last 1,000 trials are
still excited at 4,000 ns. Their contribution matters even though their
emission times are unknown.

| Observation ends (ns) | Counts by interval | Still excited | Estimated mean lifetime (ns) |
|---|---|---:|---:|
| 1000, 2000, 3000, 4000 | 8000, 4000, 2000, 1000 | 1000 | 1442.70 |
| 1000, 3000, 4000 | 8000, 6000, 1000 | 1000 | 1442.70 |
| 1000, 2000 | 8000, 4000 | 4000 | 1442.70 |
| 10, 20 | 0, 0 | 4000 | Lower bound of 921.35 |

For the first histogram the survival probability reaches one half at
1,000 ns. It falls to 1/e at the mean lifetime of 1,442.70 ns. The
conservative 95% confidence interval is 1,398.89 to 1,487.83 ns.

Use 2–64 strictly increasing integer endpoints from 1 to 1,000,000 ns.
Each count covers the interval after the previous endpoint through the
current endpoint, starting at time zero. Include empty intervals. Counts
and `no_emission` must be nonnegative integers totaling 1–1,000,000 trials.
Use independent, identical preparations, one radiative channel, perfect
detection and the same observation window in every trial. Missed photons,
background counts or multiple decay channels can invalidate the estimate.

The model uses survival S(t) = exp(−t/τ). Each interval (a, b] contributes
probability S(a) − S(b), and an unfinished trial contributes S(T) at the
last endpoint T. A simultaneous Dvoretzky–Kiefer–Wolfowitz band of radius
√(ln(40)/(2N)) around observed survival gives bounds for τ by intersection
across endpoints. Read `status` before using the result.

- `estimated` gives the likelihood maximum inside the confidence interval.
  Check `fit_on_boundary` to see if a bound constrains the fit.
- `lower_bound` or `upper_bound` gives a one-sided interval.
- `unresolved` leaves the entire positive lifetime range possible.
- `incompatible` means no single exponential satisfies the band.

Only `estimated` returns a point value in `lifetime_ns`. A lower limit
of zero or a null upper limit leaves that end open. Incompatible data
give two null bounds. QuTiP predicts survival from the no-jump state at
each finite positive bound and estimate. Compare these curves with
`series.observed_survival`. An unavailable curve is an empty list.
For the CLI, pass the inner request object on stdin to
`python -m quantum_mcp qutip-lifetime`.

## Which frequencies does the emitter produce?

A two-level emitter under a continuous resonant drive can emit light at
frequencies on either side of the drive. To look for the Mollow triplet,
call `qutip_fluorescence` on `qutip-serve`. The example is available under
`fluorescence.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"drive_rad_per_us":6,"emission_per_us":1,"span_rad_per_us":9,"points":181}}
```

Keep the spontaneous emission rate at 1 µs⁻¹. Compare these simulated scans.

| Rabi frequency (rad/µs) | Half-span (rad/µs) | Points | Result for the inelastic light |
|---:|---:|---:|---|
| 0.2 | 9 | 181 | One central peak |
| 6 | 9 | 181 | Three peaks at −5.9, 0 and +5.9 rad/µs relative to the drive |
| 6 | 9 | 11 | Step too large to classify peaks |
| 6 | 3 | 181 | Window too narrow to classify peaks |

Pair each `offsets_rad_per_us` entry with `series.density`. Integrating
this density over all angular frequencies gives `inelastic_flux_per_us`.
A finite scan can miss light in the tails. The separate elastic line at
zero offset carries `elastic_flux_per_us` photons/µs. For the second row,
the inelastic and elastic fluxes are about 0.4864 and 0.0068 photons/µs.
The elastic line has no finite width in this model. Plot its weight
separately to preserve the height of the central inelastic peak.

Use a Rabi frequency of 0.05–20 rad/µs and an emission rate of 0.25–4 µs⁻¹
with a drive-to-rate ratio of 0.1–10. Choose a half-span of 0.1–40 rad/µs
and an odd number of points from 5 to 401. The grid includes both ends
and zero. For peak detection, use a step at most one quarter of the rate
and a half-span at least the drive plus the rate. Otherwise `peak_count`
is null and the density remains available. Reported offsets are sampled
maxima. The check for a sideband requires a dip and an interior sample
more than 10⁻¹² above both neighbors in the reference density.
A shallow or unresolved sideband can be missed.

The local QuTiP model uses one radiative channel and a steady state
under the Hamiltonian Ωσₓ/2 in the rotating frame. It solves the connected
dipole correlation in frequency space. An independent optical Bloch
solution checks each sample. The model omits detector response,
additional dephasing and nonradiative decay. For the CLI, pass the inner
request object on stdin to `python -m quantum_mcp qutip-fluorescence`.

## How soon does the source emit at half its usual rate?

A single emitter returns to its ground state when it emits a photon.
It needs to absorb energy before it can emit again. To compare continuous
pumping rates, use `qutip_photon_g2` on `qutip-serve`. This example is
available in `qutip_capabilities` under `photon_g2.example`.

```json
{"request":{"schema_version":1,"pump_per_us":1,"emission_per_us":1,"times_us":[0,0.34657359027997264,1,2,5]}}
```

Here the stationary flux is 0.5 photons/µs. At a delay of 0.3466 µs
after an emission the conditional flux has recovered to 0.25 photons/µs.
Try changing only the rates and keeping the same delays.

| Pump (µs⁻¹) | Emission (µs⁻¹) | Half recovery (µs) | Steady flux (photons/µs) | Flux at 0.3466 µs (photons/µs) |
|---:|---:|---:|---:|---:|
| 1 | 1 | 0.3466 | 0.50 | 0.2500 |
| 0.2 | 1.8 | 0.3466 | 0.18 | 0.0900 |
| 3 | 1 | 0.1733 | 0.75 | 0.5625 |

Read `series.g2` for the ratio of `conditional_flux_per_us` to
`steady_flux_per_us`. The first two sources have the same ratio at every
delay, even though one is much dimmer. At zero delay the ratio is zero
for this ideal emitter, a feature called antibunching. The conditional
rate includes histories with intervening emissions. For example, at half
recovery in the first row, g² is 0.5 while the probability that the next
photon has already been emitted is only 4.78%. The latter follows from
two successive unit-rate exponential waiting times.

QuTiP computes the stationary density matrix for incoherent pumping P
and radiative decay R, then evaluates the second-order correlation by
quantum regression with `coherence_function_g2`. The two-level rate
equation independently gives g²(τ) = 1 − exp[−(P + R)τ] and a steady
flux PR/(P + R). The two excited populations are in `series.steady_excited`
and `series.conditional_excited`. The continuous delay `half_recovery_us`
is ln(2)/(P + R). Check `half_in_window` to see if the grid extends
that far. The model omits other loss channels, background and detector
effects. It predicts ideal source flux without sampling hardware.

Both rates must be between 0.01 and 5 per µs, inclusive. These bounds
keep the normalization away from zero. Supply 2 to 101 delays from zero
through at most 10 µs, starting at zero and separated by at least
0.000001 µs. For the CLI, send the inner request as JSON on standard
input to `python -B -m quantum_mcp qutip-photon-g2`.

## Which window gives the best chance of one photon?

Suppose you want one photon and a second would spoil the trial. Longer
windows can help at first, then make multiple emissions too likely. Use
`qutip_photon_counts` on `qutip-serve` to compare the durations you can
actually use. See `photon_counts.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"pump_per_us":1,"emission_per_us":1,"start":"after_emission","times_us":[0,1,2,2.45,3,5]}}
```

Each window starts at zero. The triggering photon falls outside the
window (0, t]. The three columns count subsequent emissions.

| Duration (µs) | None | Exactly one | Two or more |
|---:|---:|---:|---:|
| 0 | 100% | 0% | 0% |
| 1 | 73.58% | 24.53% | 1.90% |
| 2 | 40.60% | 45.11% | 14.29% |
| 2.45 | 29.77% | 47.05% | 23.18% |
| 3 | 19.91% | 44.81% | 35.28% |
| 5 | 4.04% | 22.46% | 73.50% |

Read `series.zero`, `series.one` and `series.two_or_more` for each
duration. The three probabilities sum to one before rounding.
`best_sample_us` selects the supplied duration that maximizes exactly
one emission. At 2.45 µs, `one_at_best_sample` is 0.4705 and
`multiple_at_best_sample` is 0.2318. If multiple emissions must stay
below 15%, 2 µs is the better choice on this grid.

With `start` set to `stationary`, the clock starts at an arbitrary time
while the pump runs. The emitter may already be excited. Among the same
durations, 2 µs now gives the highest chance of one photon (49.62%).
With `after_emission`, the emitter always starts in its ground state.

The ideal two-level model uses incoherent pumping and a single radiative
decay channel. QuTiP evolves the ground and excited populations for zero
and one emission with `mesolve`. A fifth state collects all paths reaching
a second emission. An independent Poisson expansion of the rate equations
checks each probability to absolute tolerance 10⁻⁹. This calculation
predicts emitted photons. It excludes collection loss, detector noise and
dead time. The selected duration depends on the grid and does not imply
a continuous optimum.

Both rates range from 0.01 to 5 per µs, inclusive. Supply 2 to 101
durations starting at zero and ending at or below 10 µs, separated by
at least 0.000001 µs. For the CLI, send the inner request as JSON on
standard input to `python -B -m quantum_mcp qutip-photon-counts`.

## How often does noise alone trigger the detector?

A positive reading can come from a registered photon, a dark event or
both. Use `qutip_photon_detector` on `qutip-serve` to compare the fraction
of positive windows that contain only dark events. Start from
`photon_detector.example` in `qutip_capabilities`.

```json
{"request":{"schema_version":1,"pump_per_us":1,"emission_per_us":1,"start":"after_emission","efficiency":0.6,"dark_per_us":0.05,"times_us":[0,0.1,1,2,5]}}
```

| Window (µs) | Positive among all windows | Dark only among all windows | Dark only among positive windows |
|---:|---:|---:|---:|
| 0 | 0% | 0% | undefined |
| 0.1 | 0.78% | 0.50% | 63.91% |
| 1 | 20.40% | 4.08% | 20.01% |
| 2 | 45.01% | 5.78% | 12.85% |
| 5 | 84.01% | 4.54% | 5.41% |

At 2 µs, about 450 of 1,000 repeated windows would be positive. About
58 of those 450 would contain only dark events. This estimates frequencies
over repeated trials. A single binary reading cannot identify its cause.

Read `probabilities.no_click`, `signal_only`, `dark_only` and `both` as four
mutually exclusive outcomes. The last three sum to `probabilities.click`.
Divide `dark_only` by `click` to get `dark_only_given_click`. The tool
returns JSON null when the denominator is zero. A dark-only window may
include photons that the detector missed.

Each window covers (0, t]. Use `after_emission` for a known emission
at zero, excluded from the window, or `stationary` for a random starting
time with the pump running. QuTiP evolves the same two-level source as
[photon counts](#which-window-gives-the-best-chance-of-one-photon).
Every emission independently has probability `efficiency` of registration.
A missed photon returns the emitter to its ground state. The first
registered photon sets the signal flag permanently. `series.signal` and
`series.no_signal` give the flag probabilities before adding background.
An independent Poisson process produces at least one dark event with
probability 1 − exp(−dark_per_us × t). A separate expansion of the rate
equations checks the flag probabilities and conditional fraction to
absolute tolerance 10⁻⁹. The simulation assumes no dead time or afterpulsing.

Pump and emission rates range from 0.01 to 5 per µs. Efficiency ranges
from 0 to 1 and dark rate from 0 to 5 per µs. Both accept zero and
positive values starting at 10⁻⁹. Supply 2 to 101 durations from zero
through at most 10 µs, starting at zero and separated by at least
0.000001 µs. For the CLI, send the inner request as JSON on standard
input to `python -B -m quantum_mcp qutip-photon-detector`.

## Fit a synthetic T1 decay

Use a local wheel collection containing the development build and its dependencies.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[experiments-local]==0.2.0.dev41"
python -m quantum_mcp t1-capabilities
python -m quantum_mcp t1-example | python -m quantum_mcp t1-fit
python -m quantum_mcp t1-serve
```

The stdio server offers `t1_capabilities`, `t1_example` and `t1_fit`.
Pass the example as the single `request` argument to the last tool.

```json
{"schema_version":1,"t1_us":40,"shots":4096,"seed":42}
```

Choose a lifetime of 20 through 60 microseconds, an integer from 1024
through 8192 shots per delay and an unsigned 32-bit integer seed.
Qiskit Experiments 0.14.2 builds the T1 circuits for qubit zero. At 26
delays from 0 through 200 µs in steps of 8 µs, NumPy PCG64 draws
binomial counts with P(1) = 0.03 + 0.94 exp(−delay / T1). The fixture
passes those counts directly to the T1 analysis. The initial lifetime
estimate is a quarter of the measurement window (50 µs) for every fit.

Inspect the histograms, signed error, fit quality, reduced chi-square and
local standard error in microseconds. The server checks shot totals,
weighted residuals and the covariance estimate. The five-standard-error
flag describes this particular draw. It gives no guarantee of statistical
coverage. No backend runs the circuits and no device calibration, IBM
measurement or quantum advantage is implied.

## Compare noise mitigation with Mitiq

Install the host wheel as above. [Mitiq 1.1.0](https://pypi.org/project/mitiq/1.1.0/)
requires NumPy below 2.3, while this host uses 2.4.6. Use a second virtual
environment with the same CPython minor and platform. The tested setup used
CPython 3.11.9 on Windows x64. The Mitiq wheel declares GPL v3.0 and is
installed separately. No Mitiq distribution is bundled in the host wheel.

With both sets of dependencies in a local wheel collection, run these
PowerShell commands from the activated host environment.

```powershell
python -m venv .mitiq
& .\.mitiq\Scripts\python.exe -m pip install --no-index --find-links wheels mitiq==1.1.0 cirq-core==1.6.1 numpy==2.2.6 scipy==1.17.1 tabulate==0.9.0
$env:QUANTUM_MCP_MITIQ_ENV = (Resolve-Path .mitiq).Path
python -m quantum_mcp mitiq-capabilities
python -m quantum_mcp mitiq-example | python -m quantum_mcp mitiq-zne
python -m quantum_mcp mitiq-serve
```

The environment path is a trusted operator setting. Set it before starting
the stdio server. Use `mitiq_capabilities`, then pass `mitiq_example` as
the `request` argument to `mitiq_zne`. A shorter input is

```json
{"schema_version":1,"angle_rad":0.6,"depolarizing_p":0.08,"shots":1024,"seeds":[0,1,2,3]}
```

Use an angle in [0, π] radians, a depolarization probability in [0, 0.2],
256 to 8192 shots per batch and 2 to 32 distinct unsigned 32-bit seeds.
Mitiq folds one Ry rotation on the zero state at scales 1 and 3. Cirq
applies a depolarizing channel after every gate. At scale s the expected
Pauli Z is cos(angle) × (1 − 4p/3)ˢ. The zero-noise target is cos(angle).

The three counts of ones per seed correspond to the original circuit, the
folded circuit and an independent repeat of the original circuit. Each
stream uses PCG64 initialized with the seed and stream index (1, 3, 2).
Each count is binomial with N trials and probability (1 − Z)/2.
Richardson extrapolation estimates (3Z₁ − Z₃)/2 from two batches.
The matched direct estimate pools the two original batches. Both use 2N
shots, with 4N and 2N rotation applications respectively. Sharing the
first batch makes the complete comparison cost 3N shots per seed.

Compare the root mean square errors under `summary`. The reported
sample standard deviation measures variation across seeds. The standard
error of the mean divides it by the square root of the seed count.
Model predictions use independent binomial batches. When p is zero,
the extrapolated variance is five times the matched direct variance.
Worse outcomes and extrapolations outside [−1, 1] remain visible.
This CPU simulation measures a trade-off in a single noise model.
It provides no hardware benchmark or evidence of quantum advantage.

## Encode two-site coverage

Install the development package and its optional dependencies from a
local wheel collection. The [Qiskit add-on](https://pypi.org/project/qiskit-addon-opt-mapper/0.1.0/)
uses the distribution name `qiskit-addon-opt-mapper`. The tested path
uses its problem model, penalty converter and Ising translator.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[mapper-local]==0.2.0.dev41"
python -m quantum_mcp mapper-capabilities
python -m quantum_mcp mapper-example | python -m quantum_mcp mapper-encode
python -m quantum_mcp mapper-serve
```

The stdio tools are `mapper_capabilities`, `mapper_example` and
`mapper_encode`. Pass this synthetic example as the `request` argument.

```json
{"schema_version":1,"sites":["A","B","C","D"],"origins":[["A","B"],["A","C"],["B","C"],["D"],[]]}
```

List 2 to 8 distinct site IDs. Start each ID with an ASCII letter, then
use up to 23 letters, digits, hyphens or underscores. Each of the 1 to 64
rows represents one distinct origin. List each reachable site once.
An empty row counts as unreachable. Identical rows represent different
origins. In the example, all six pairs cover three of the five origins.

One binary variable selects each site. Site zero is the rightmost bit
in a displayed bit string and the rightmost qubit of a Pauli label.
Coverage is implicit, so no auxiliary bits are needed. For m origins,
let t be the number of selected sites reachable from a row. Maximize
the sum of t − t(t−1)/2 over rows, subject to selecting exactly two
sites. For any valid pair this counts each reachable row once.

The converter minimizes the negative objective plus
(m+1) × (number selected − 2)². Any invalid assignment has positive
energy since each row contributes at most one to the original score.
Read `energies` in increasing integer mask order, including invalid
assignments. Include `ising.offset` in every energy. Each pair in
`pairs` retains its zero-based covered row indices. All best pairs
appear in input order in `optimal_pairs`.

The worker checks native decoding, feasibility, the objective and every
diagonal entry. The server compares the QUBO with the existing
[coverage model](direct-coverage.md) and checks feasible results by set
union. This is exhaustive classical verification of a small mapping.
There is no sampling, quantum circuit execution or speedup claim.

## Compare direct QAOA with exact coverage

Use the base package with the pinned versions of Qiskit, Aer and NumPy.
The input is the same site and origin table as in the preceding section.
This synthetic example has one unique best pair.

```json
{"schema_version":1,"sites":["H","C","B","G","D","A","F","E"],"origins":[["D"],["D"],["C"],["C","H"],["C","D","B"],["D","A"],["E","G","F"],[]]}
```

Save the example as `unique.json` and use the following commands in a shell
with standard input redirection. The built-in example exercises a tie.

```sh
python -m quantum_mcp qaoa-capabilities
python -m quantum_mcp qaoa-example | python -m quantum_mcp qaoa-compare
python -m quantum_mcp qaoa-compare < unique.json
python -m quantum_mcp qaoa-serve
```

Over MCP stdio, call `qaoa_capabilities`, then supply the object returned
by `qaoa_example` or the JSON above as `request` to `qaoa_compare`.
The same input also works with `mapper_encode` when its add-on is installed.

This operation transfers the frozen [direct-v1 fit](direct-protocol.md)
to new synthetic tables. It does not retrain. There is one qubit per
site, with the first site in the rightmost bit. A single cost layer
applies exp(−i γ score), followed by RX(2β) on each qubit. For m rows,
γ = π / (16(m+1)) and β = π / 8. The Ising energy from the mapper has
the opposite sign to the score. Use −γ with the Ising operator in
Qiskit's `qaoa_ansatz`. Its constant offset affects only a global phase.

The Aer CPU statevector simulator takes 1,024 shots at each seed
8142, 8143 and 8144. The compiler seed is 8142. Counts remain separate
in `simulation.samples` and combined in `pooled`. Both the feasibility
and optimal-hit rates divide by **all** shots, including invalid site
counts. Each rate includes a 95% Wilson interval for shot uncertainty.

Read `exact` for all optimal pairs and `pooled.valid_modes` for the
most frequent valid pairs and their individual coverage gaps. A gap
counts origins missing from the optimum. An empty mode list means no
feasible outcome. The best pair ever observed can be rare. For example,
C and D cover six origins in the eight-site table. They appeared 48
times in 3,072 shots. The most frequent valid pair H and G appeared
69 times and covered two. The greedy reference covered six.

Compare `ideal_valid_rate` and `ideal_optimal_rate` with the two
uniform references. Uniform random pairs are always feasible. Uniform
bit strings include invalid outcomes. On this table a uniform pair has
a 1/28 chance of success, above the simulated policy's ideal probability.
The example provides no evidence of quantum advantage.

`wall_ns` includes input checks, worker startup, simulation and classical
verification inside the server. The simulation and classical components
are reported separately in seconds. Client transport, earlier training
and external verification are separate costs. These are local results
on fixed software versions and seeds. No physical device is used.

## Solve two-site coverage with CP-SAT

Install the optional `cpsat-local` dependencies in a clean environment.
This classical reference uses the [OR-Tools 9.15.6755 Python package](https://pypi.org/project/ortools/9.15.6755/)
(Apache 2.0) and the original [CP-SAT solver](https://developers.google.com/optimization/cp/cp_solver).
The adapter supplies a bounded coverage model, a separate exhaustive check
and an MCP interface. It uses no quantum SDK, provider account or device
to solve this problem.

```sh
python -m pip install ".[cpsat-local]"
python -m quantum_mcp cpsat-capabilities
python -m quantum_mcp cpsat-example | python -m quantum_mcp cpsat-solve
python -m quantum_mcp cpsat-serve
```

For MCP stdio call `cpsat_capabilities` and `cpsat_example`, then pass
the example as `request` to `cpsat_solve`. For a second reproducible
example run this Python code from the same environment. Both synthetic
examples are released under the project's MIT license.

```python
from random import Random
from quantum_mcp.cpsat_api import cpsat_solve

rng = Random(8142)
sites = [f"S{i:02d}" for i in range(32)]
rows = [[s for s in sites if rng.randrange(5) == 0] for _ in range(128)]
for mode in ("first", "prove"):
    result = cpsat_solve({"schema_version": 1, "sites": sites, "origins": rows, "mode": mode})
    print(result["status"], result["selected"], result["coverage"], result["upper_bound"],
          result["gap"], result["reference"])
```

Supply 2 to 64 unique identifiers matching `[A-Za-z][A-Za-z0-9_-]{0,23}`
and 1 to 256 origin rows. Each row lists distinct reachable sites. An
empty row is unreachable. Repeated rows represent different origins.
The solver chooses exactly two sites. Each row contributes at most one
point, using the maximum of the selection bits for its reachable sites.
The mapper and QAOA retain their smaller input limits.

To reproduce the native path, pass the same four fields, including
`mode`, to `quantum_mcp.cpsat_engine.compute` on validated data. It calls
`CpSolver.solve` with one worker, seed 8142 and a five-second solver
limit. The server imposes a separate 30-second worker timeout.
`solver_seconds` measures the native search. Server `wall_ns` also includes
startup, model construction and checking, excluding client transport.

| Mode | Observed status | Sites | Covered | Upper bound | Bound gap | Shortfall to optimum |
|---|---|---|---:|---:|---:|---:|
| `first` | FEASIBLE | S17, S21 | 48 | 127 | 79 | 15 |
| `prove` (default) | OPTIMAL | S00, S21 | 63 | 63 | 0 | 0 |

`first` requests a stop at the first solution. A simple instance can
already be proved optimal at that point. `prove` permits further search
until a proof or limit. Always read the returned status. Only OPTIMAL
sets `proven_optimal`. UNKNOWN leaves the selection, coverage, bound,
gap and shortfall null. A timeout of the whole worker fails the request.

The solver gap is its upper bound minus achieved coverage. The server
separately enumerates every unordered pair, returning all tied optima
and the actual shortfall in `reference`. A different formulation can
produce a different first pair. An independent model minimizing missed
rows first covered 33 origins and later proved the same 63. All 496
pairs were checked. These small local comparisons establish neither
scaling performance nor quantum advantage.

### Which pair keeps more service if one site closes?

Call `cpsat_site_closure` on the local `cpsat-serve` endpoint using these
synthetic MCP arguments.

```json
{"request":{"schema_version":1,"sites":["A","B","C"],"origins":[["A","B"],["A","B"],["A","B"],["A"],["C"],["C"]]}}
```

Each row represents a separate origin and lists all the sites it can use.
The analysis assumes one closure at a time, unchanged access to the open
site and enough capacity to serve every reachable origin. It compares
all pairs by exact classical enumeration. It uses the incidence table
limits of 2–64 sites and 1–256 rows and requires no CP-SAT run or solver
`mode`. For a native proof of the ordinary objective, pass the same table
to `cpsat_solve`.

| Pair | Both open | First closes | Second closes | Worst remaining |
|---|---:|---:|---:|---:|
| A, C | 6 | 2 | 4 | 2 |
| A, B | 4 | 3 | 4 | 3 |
| B, C | 5 | 2 | 3 | 2 |

`normal` maximizes the number of origins reached by at least one site.
`one_closed` maximizes the smaller of the two surviving counts. The
origins served can differ between closures. Each objective lists all
tied pairs in input order. Its `example` maximizes the other objective
among those ties, then takes the first pair in input order.

In the example, switching from A,C to A,B costs two origins in normal
service (`normal_coverage_cost`) and preserves one additional origin
in the worst closure (`worst_case_gain`). Each example lists both closures.
`lost_rows` uses zero-based row indices for origins that lose access
because of that closure. Rows already outside the pair's reach, including
empty rows, never count as new losses.

### Who can actually get a place at two sites?

Call `cpsat_site_capacity` over `cpsat-serve`. In this fictional example each
row is one person who needs one place. A row lists the sites they can reach.

```json
{
  "request": {
    "schema_version": 1,
    "sites": ["A", "B", "C"],
    "origins": [["A", "C"], ["A", "C"], ["A", "C"], ["A"], ["B"], ["B"]],
    "capacities": {"A": 1, "B": 2, "C": 3}
  }
}
```

| Pair | Within reach | Places filled | No access | No place |
|---|---:|---:|---:|---:|
| A and B | 6 | 3 | 0 | 3 |
| A and C | 4 | 4 | 2 | 0 |
| B and C | 5 | 5 | 1 | 0 |

Choosing by reach alone (`unlimited`) favors A and B. Choosing by places
filled (`limited`) favors B and C. Switching serves two more people
(`served_gain`). In `limited.example.assigned_rows`, B takes rows 4 and 5,
and C takes rows 0, 1 and 2. Row 3 can only reach A (`no_access_rows`).
The list of reachable people left without places (`no_capacity_rows`) is empty.
Indices start at zero. Repeated rows are separate demands.

Supply 2 to 64 sites, 1 to 256 rows and one integer from 0 to 256 per site.
A reachable site with zero places still counts for access. Each objective
retains all tied pairs. Its example favors the other objective, then input
order. Both examples show actual service **with** the stated limits.
People with just one option are placed first. People with both options
fill remaining places in site order. Within each group, input order breaks
ties. This is one feasible allocation, with no fairness or priority weights.
The operation enumerates pairs locally on the CPU without running a solver.

### Which two sites improve access in the least covered zone?

In this fictional example, four western origins can reach only A, three
can reach only B, and two eastern origins can reach only C. Choosing A
and B maximizes the count but leaves the east without access. Switching
from B to C reaches both eastern origins at a net cost of one origin.

| Pair | West | East | Total | Lowest zone share |
|---|---:|---:|---:|---:|
| A and B | 7/7 | 0/2 | 7/9 | 0 |
| A and C | 4/7 | 2/2 | 6/9 | 4/7 |
| B and C | 3/7 | 2/2 | 5/9 | 3/7 |

Call `cpsat_site_equity` on the local `cpsat-serve` endpoint. The same
input is available in `site_equity.example` from `cpsat_capabilities`.

```json
{
  "request": {
    "schema_version": 1,
    "sites": ["A", "B", "C"],
    "origins": [["A"], ["A"], ["A"], ["A"], ["B"], ["B"], ["B"], ["C"], ["C"]],
    "zones": ["West", "West", "West", "West", "West", "West", "West", "East", "East"]
  }
}
```

For the CLI, pass just the inner request object on standard input to
`python -m quantum_mcp cpsat-site-equity`. Use 2 to 64 sites, 2 to 256
origins and exactly one zone ID per row, with at least two zones. Both
kinds of ID start with an ASCII letter and can contain up to 23 further
ASCII letters, digits, underscores or hyphens. Case matters. Each origin
lists distinct reachable sites. An empty list still counts toward its
zone size. Identical rows are separate origins. Reaching both sites
counts once.

The `total` objective maximizes the number of covered origins. For
`maximin`, divide the covered count in each zone by its full size, then
maximize the smallest share. Each objective includes all tied pairs in
input order. Its example breaks ties by the other objective, then input
order. The examples retain raw counts and identify every zone tied
for the lowest share. Shares use exact reduced numerators and denominators.

Moving from the total example to the maximin example gains rows 7 and 8
(`gained_rows`) and loses rows 4, 5 and 6 (`lost_rows`). Row numbers
start at zero. The difference in total reach is `coverage_cost`.
If an entire zone is unreachable, every pair ties at a minimum of zero.
These results depend on the input grouping and count origins equally.
They measure neither population served nor available places. This is
classical CPU enumeration with no solver, quantum device or sampling.

## How short can the trip limit be with two sites and limited places?

Four people need one place each. The three candidate sites have two
places apiece. With a three-minute limit everyone can reach at least one
site, but the first three people can only reach A. One would miss out.
Allow four minutes and the first person can go to C. Assign the four
rows to C, A, A and C. Only A and C work at that limit.

Call `cpsat_site_deadline` on `cpsat-serve` with this synthetic example
from `cpsat_capabilities` under `site_deadline.example`. For
`python -m quantum_mcp cpsat-site-deadline`, send the inner request on
standard input.

```json
{
  "request": {
    "schema_version": 1,
    "sites": ["A", "B", "C"],
    "capacities": {"A": 2, "B": 2, "C": 2},
    "minutes": [[1, 9, 4], [1, 9, 5], [1, 9, 6], [9, 1, 1]]
  }
}
```

Supply 2 to 64 distinct site IDs and 1 to 256 rows. Each row lists
trip times in site order. Use whole minutes from 0 to 1,000,000 and
`null` for an impossible trip. Zero is a valid trip. Each capacity is
an integer from 0 to 256. Exactly two sites are selected. Either can
have unused places.

- For `status` equal to `optimal`, read `minimum_minutes` and every
  tied pair in `optimal_pairs`. Here the minimum is 4. At one minute
  less, the maximum served across **all** pairs is 3. See
  `one_minute_less.max_served`. The comparison is null for a zero
  minimum or an infeasible request.
- For `infeasible`, no pair can serve everyone even without a time
  limit. The minimum is null, the pair list is empty and `example`
  shows one assignment serving as many rows as possible.
- Each example gives zero-based `assigned_rows` by site. For that
  pair, `no_access_rows` lists rows outside both sites at the given
  limit. The reachable rows left without places are in
  `no_capacity_rows`. Other assignments may serve different people.

The classical CPU calculation searches the distinct times in the
table. Increasing the limit can only add options. At each step it
checks every pair, placing rows with a single option before shared
rows. It minimizes the longest assigned trip, with no secondary
objective for total time. It uses no routing service or solver.

## Which two sites give the least served zone the most places per person?

In a fictional signup, everyone can reach A or B, but A has only one
place for four people in the west. Opening B and C instead gives three
of them a place and still serves both people in the east.

| Pair | West served | East served | Lowest share served | Total served |
|---|---:|---:|---:|---:|
| A and B | 1/4 | 2/2 | 1/4 | 3/6 |
| A and C | 3/4 | 1/2 | 1/2 | 4/6 |
| B and C | 3/4 | 2/2 | 3/4 | 5/6 |

On `cpsat-serve` call `cpsat_zone_assignment` with the example below.
It is also available in `zone_assignment.example` from `cpsat_capabilities`.
For `python -m quantum_mcp cpsat-zone-assignment` pass the inner request
object on standard input.

```json
{
  "request": {
    "schema_version": 1,
    "sites": ["A", "B", "C"],
    "origins": [["A", "C"], ["A", "C"], ["A", "C"], ["A"], ["B", "C"], ["B"]],
    "zones": ["West", "West", "West", "West", "East", "East"],
    "capacities": {"A": 1, "B": 2, "C": 3}
  }
}
```

Use the [zone table](#which-two-sites-improve-access-in-the-least-covered-zone)
with 2 to 64 sites, 2 to 256 rows and at least two zones. Supply one
integer capacity from 0 to 256 for every site. Each row represents a
distinct request for one place. An empty row still counts in its zone.

- `unlimited.optimum` maximizes the minimum **reachable** share, then
  the total reachable count for the example.
- `limited.optimum` maximizes the minimum **assigned** share, then
  the total assigned count for the example. Both objectives return all
  primary ties in input order. The example uses input order to resolve
  any remaining ties.

Both examples allocate actual places to maximize the smallest served
share for that pair. Compare `minimum_reachable_share` with
`minimum_share`. Read `assigned_rows` by site, `no_access_rows` for
requests outside both sites and `no_capacity_rows` for reachable requests
left without a place. Row numbers start at zero. Each example shows one
valid allocation. Individual choices can differ across tied allocations.
An unreachable zone forces every pair to tie at zero for service.

The classical CPU calculation enumerates pairs. It tests exact fractions
by rounding each zone quota up to a whole number of places. For a quota
of `k`, at least `k` distinct rows must reach the pair. At least
`max(0, k - right_reach)` and at most `min(k, left_reach)` go to the
left site. The sum of these intervals must intersect the range allowed
by both capacities. Shared rows can then switch sites to admit further
requests without displacing anyone already served. The calculation
uses neither a solver nor quantum hardware. It assumes equal row weights
and fixed eligibility, with no travel or demand estimates.

## Check which origins change across tied optima

Two decisions with the same objective can serve different origins.
Use the local mixed-integer solver to check the objective and review
the consequences of choosing among ties. Install the optional
[highspy 1.13.1](https://pypi.org/project/highspy/1.13.1/) dependency
([MIT license](https://github.com/ERGO-Code/HiGHS/blob/v1.13.1/LICENSE.txt))
in a clean Python 3.11 environment.

```sh
python -m pip install ".[highs-local]"
python -m quantum_mcp highs-capabilities
python -m quantum_mcp highs-example | python -m quantum_mcp highs-solve
python -m quantum_mcp highs-serve
```

Over MCP stdio, call `highs_capabilities` and `highs_example` and pass the
example as `request` to `highs_solve`. Exactly three fields are accepted.
Use integer `schema_version` 1, 2 to 64 distinct `sites` and 1 to 256
`origins` in the same incidence format as CP-SAT. The example has an
unreachable fifth row and four different coverage sets across six optima.

This second synthetic example is also available under the project MIT
license. Run it in the same environment to compare the native Python
model, the checked worker and optionally the CP-SAT solution.

```python
from quantum_mcp.highs_api import highs_solve, prepare
from quantum_mcp.highs_engine import compute

data = {"schema_version": 1, "sites": list("ABCDEFGH"),
        "origins": [list(s) for s in ("AB", "CD", "EF", "GH", "ACEG", "BDFH", "")]}
native = compute(prepare(data)["request"])
result = highs_solve(data)
print(native["objective"], result["selected"], result["reference"], result["tie_analysis"])
# With the cpsat-local extra, compare cpsat_solve(data) from quantum_mcp.cpsat_api.
```

All 12 optimal pairs serve four rows. There are six distinct ways to
cover those rows. In the recorded run, the HiGHS model chose A and H,
covering rows 1, 4, 5 and 6. CP-SAT chose E and H, covering 3, 4, 5
and 6. Both satisfy the objective. Every winner reaches 5 and 6.
Rows 1 through 4 depend on the choice and row 7 is unreachable.

`reference.optimal_pairs` lists all winners in input order. The server
checks coverage independently by enumerating unordered pairs, up to
2,016. For each **one-based** row, `tie_analysis.pairs_per_origin`
counts winning pairs that reach it. `always`, `sometimes` and `never`
partition the rows. A never-covered row can be reachable through a
suboptimal choice. Counts describe alternatives. They are not forecasts
of how often a solver will pick a site. No fairness rule is imposed.

The [HiGHS Python model](https://ergo-code.github.io/HiGHS/dev/interfaces/python/)
selects exactly two binary site variables. Each origin earns at most one
point and only if a selected site can reach it. The objective maximizes
the total of these binary indicators. The worker sets one thread, seed
8142, a five-second solver limit, zero absolute and relative gap targets
and a feasibility tolerance of 1e-7. See the [solver options](https://ergo-code.github.io/HiGHS/dev/options/definitions/).
Only a proved optimum passes. Solver interruptions, inconsistent
certificates and worker timeouts return an error. No partial decision
is reported. The outer worker deadline is 30 seconds.

Inspect `site_values`, `origin_values`, `objective`, `upper_bound`,
`max_integrality_error` and `relative_gap` before interpreting the integer
score. Raw values must be finite. Each variable must be within 1e-7 of a
binary value, the objective and dual bound must match the exact score
within 1e-7 and the relative gap must be zero. The server also checks
every covered row. `solver_seconds` measures the HiGHS run. `wall_ns`
includes server validation, startup, model construction and enumeration,
excluding client transport. This is a bounded classical reference.

## Reproduce two QOBLIB independent set benchmarks

Choose as many vertices as possible without selecting both ends of an
edge. For example, vertices could be mutually incompatible tasks.
The two original [QOBLIB class 07 graphs](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/07-independentset)
and their [published solutions](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/07-independentset/solutions/README.md)
come from the QOBLIB contributors at ZIB-AOPT. They are bundled unchanged
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [data notice](../quantum_mcp/qoblib/NOTICE.md) for attribution,
including the Network Repository. The code is MIT licensed.

Install the existing CP-SAT extra in a fresh environment. The optional
HiGHS extra is useful for the independent minimum vertex cover check.

```sh
python -m pip install ".[cpsat-local,highs-local]"
python -m quantum_mcp qoblib-capabilities
python -m quantum_mcp qoblib-example | python -m quantum_mcp qoblib-solve
python -m quantum_mcp qoblib-serve
```

Use MCP stdio to call `qoblib_capabilities`, then `qoblib_example`.
Supply its result as `request` to `qoblib_solve`. The only inputs are
integer `schema_version` 1 and one of the two `instance` identifiers below.
The checker `qoblib_check` also requires a `selected` array of distinct
one-based vertex numbers. It reports every conflicting edge. A feasible
selection gets a shortfall to the published optimum. A conflict leaves
shortfall null. This check runs without the optional solver.

| Instance | Vertices | Edges | Published optimum | Local CP-SAT objective | Local upper bound |
|---|---:|---:|---:|---:|---:|
| johnson8-2-4 | 28 | 210 | 7 | 7 | 7 |
| johnson8-4-4 | 70 | 1,855 | 5 | 5 | 5 |

The published set for the second graph uses vertices 1 through 5.
One local run selected 52, 53, 54, 55 and 70 instead. Both attain five.
The native model takes only the graph's vertex count and edges.

```python
from quantum_mcp.qoblib_api import load_graph, qoblib_check, qoblib_solve
from quantum_mcp.qoblib_engine import compute

data = {"schema_version": 1, "instance": "johnson8-4-4"}
source, edges = load_graph(data["instance"])
print(compute(source["vertices"], edges))
report = qoblib_solve(data)
print(report["published"], report["observed"])
print(qoblib_check({**data, "selected": [1, 2, 6, 16, 36]}))
print(qoblib_check({**data, "selected": [3, 6]}))
```

The pinned DIMACS files use the original edge orientation as undirected
constraints. No graph inversion is applied. The solver maximizes the sum
of binary vertex variables with at most one selected per edge. OR-Tools
9.15.6755 uses one worker, seed 8142 and a five-second search limit inside
a 30-second worker timeout. The host checks file hashes, independence,
the proof bound and each witness separately. Only a proved optimum
matching the published value succeeds. Distinct optimal sets are valid.
`observed.solver_seconds` measures the local solver. Server `wall_ns`
also includes checks and worker startup, excluding transport.

For an independent formulation, minimize the number of vertices needed
to cover all edges with one or both endpoints. Its complement is an
independent set. HiGHS 1.13.1 proved minimum covers of 21 and 65 locally.
Only these two bundled instances are supported. There is no URL, path,
upload, live leaderboard or submission input. These classical runs do
not measure quantum performance.

## Evaluate Urban MCP walking access

Use the [two-city walking snapshots](https://github.com/polisplexity/urban-mcp/tree/31e553ebd8b882e5596084126a58716fb3d219d3/cases/two-city-walking)
from 10 November 2026. Source and derived geographic data ©
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
The package contains the accepted hashes. The network and school data
remain in the separate walking installation.

Prepare the two inputs and the existing offline image as described under
[Inputs and isolation](../cases/qiskit-helsinki/WALKING.md#inputs-and-isolation).
With both checkouts present, run only the collector from
`cases/qiskit-helsinki` in a Python environment with the pilot dependencies.

```sh
python collect.py
```

The collector creates a new run directory. It calls the original
Urban MCP walking engine and the local `walking_site_matrix` extension
both natively and over MCP stdio. It compares each matrix before saving.
No hardware result or sampling step is needed. In the installed
Quantum MCP environment, use the directory printed by the collector.

```python
import json
from pathlib import Path
from quantum_mcp.urban_api import urban_analyze

folder = Path(input("Walking run directory: "))
for city in ("helsinki", "amsterdam"):
    matrix = json.loads((folder / (city + ".json")).read_bytes())
    result = urban_analyze({"schema_version": 1, "matrix": matrix, "threshold_m": 1200})
    print(city, result["optimum"], result["optimal_pairs"])
    print([row["covered"] for row in result["pairs"] if row["gap"] == 0])
```

Start `python -m quantum_mcp urban-serve` and call `urban_capabilities`
over stdio. Pass the same object as `request` to `urban_analyze`.
The CLI `urban-analyze` reads the object on stdin. Pass the entire
original matrix unchanged, including attribution, route flags and site
order. Use the outer `threshold_m` for scenarios from 0 through 2,000
metres, default 1,200. The server rejects reordered columns or edits to
the original matrix. It preserves the order of mapped school IDs.

Rows are school objects in a central 2 km disk. Each column is a
hypothetical walking node nearest a target 900 m from the center at a
45-degree interval from grid north. The site is the node itself.
Each distance adds a school connector of at most 150 m to the directed
school-to-site network path. Rejected connectors and unreachable paths
retain separate statuses and null distances. A row counts once when
either distance is at or below the limit.

| Study area | School objects | Reachable cells | Unreachable cells | Best pair at 1,200 m | Covered |
|---|---:|---:|---:|---|---:|
| Helsinki | 48 | 322 | 62 | NE and S | 27 |
| Amsterdam | 40 | 238 | 82 | SE and NW | 18 |

All pairs are evaluated classically. The host checks each covered ID
against the source rows after the worker solves by set union. Server
`wall_ns` excludes network preparation, routing and client transport.
The results depend on the frozen graph, its 2 km buffer and proxy
entrances. They do not describe entire cities, individual pupils,
site suitability, building access or service capacity. This analysis
has no dependency on the earlier IBM pilot.

## Prepare an OLDT Canvas alternative

Start `python -m quantum_mcp canvas-serve` and inspect `canvas_capabilities`.
Call `canvas_export` with one request as below. The CLI accepts the same
JSON object on stdin via `python -m quantum_mcp canvas-export`.

```python
import json
from pathlib import Path
from quantum_mcp.canvas_api import canvas_export

# Use the full Helsinki matrix from the walking example and local test UUIDs.
matrix = json.loads((Path(input("Walking run directory: ")) / "helsinki.json").read_bytes())
draft = canvas_export({
    "schema_version": 1, "matrix": matrix, "threshold_m": 1200,
    "sites": ["NE", "S"],
    "study_id": "eeeeeeee-0000-4000-8000-000000000001",
    "parent_id": "eeeeeeee-0000-4000-8000-000000000002",
})
print(draft["coverage"], draft["gap"], draft["optimal_pairs"])
print(draft["geojson"], draft["alternative"])
```

Use two different nonzero lowercase UUIDs and two distinct sites in matrix
order. The exporter recomputes all 28 scores and checks the covered IDs
independently. A positive gap is the number of additional mapped school
objects covered by an optimal pair. Inspect all ties before choosing.

`geojson` contains only the two proposed additions in longitude, latitude
order. `alternative` is a Canvas v1 createAlternative body. It binds the
two additions to a parent revision and requests a new world. Entity IDs
remain stable within a study and matrix across thresholds. Replaying the
same draft uses the same event UUID. Keep the OpenStreetMap credit and
ODbL-1.0 notice with the exported data.

The exporter cannot check that a supplied study or revision exists or
belongs to this city. Verify the target and baseline in the Twin before
any authorized import. Canvas owns the final world ID, revision number,
authority fields and checksum. No connection, submission or city edit is
performed by this operation.

## Solve pair conflicts with dimod

Install the `dimod-local` extra in a fresh Python 3.11 environment.
This uses [dimod 0.12.24](https://pypi.org/project/dimod/0.12.24/)
(Apache-2.0) and its CPU `ExactCQMSolver`. The complete example is a
synthetic MIT-licensed incidence table. No account or network is needed.

```sh
python -m quantum_mcp dimod-capabilities
python -m quantum_mcp dimod-example | python -m quantum_mcp dimod-solve
python -m quantum_mcp dimod-serve
```

The last command serves three tools over stdio. Read `dimod_capabilities`,
then pass the output of `dimod_example` as the `request` to `dimod_solve`.
For a second example use this object as the request or as CLI stdin.

```json
{
  "schema_version": 1,
  "sites": ["Z", "A", "B", "C"],
  "origins": [["Z"], ["Z"], ["Z"], ["A"], ["A"], ["B"], ["C"], ["Z","A","B","C"], []],
  "conflicts": [["A", "Z"]]
}
```

Exactly two sites must be selected. Each origin lists the sites it
can reach. Each row counts once, including when the origin can reach
both sites. Empty rows are unreachable. Repeated rows represent distinct
origins. Conflicts are unordered pairs of distinct known sites, with
no duplicates. Set `conflicts` to `[]` for an unrestricted comparison.
The example excludes Z and A together. That reduces the best score
from six to five and leaves two optimal pairs, Z with B and Z with C.
They differ in which origin they cover.

The model uses one binary variable per site. Its objective subtracts
each site's reach and adds back pairwise overlap. With exactly two
sites, minimizing this energy maximizes the size of the union. The
cardinality and each pair exclusion are hard constraints. Infeasible
assignments have no interpreted coverage. The host reconstructs the
energy and each constraint flag for all assignments and checks each
admissible pair directly against the original rows.

The response lists all feasible pairs in site order, with one-based
covered row numbers and the absolute loss from the best score. A
feasible zero score is distinct from `INFEASIBLE`, which has a null
optimum and no pairs. `states_sha256` covers compact sorted JSON rows
`[mask, energy, failed_constraints, feasible]` in ascending mask order.
Site zero occupies the least significant bit. Failure bit zero tracks
cardinality and the remaining bits track conflicts in input order.

Enumeration is capped at 2–10 sites, 1–64 origin rows and 1,024 binary
assignments. Each worker has a 30-second limit with at most two workers
per server. `wall_ns` includes worker startup and host verification.
This is a classical exact reference. It does not run annealing, a
hosted hybrid solver, a physical device or a quantum simulation.

## Emulate Rydberg blockade with Pulser

Install the `pulser-local` extra in Python 3.11. The CPU worker uses
[Pulser](https://github.com/pasqal-io/Pulser/tree/v1.10.2) core and
simulation 1.10.2 (Apache-2.0) with QuTiP 5.3.0. No account is required.

```sh
python -m quantum_mcp pulser-capabilities
python -m quantum_mcp pulser-example | python -m quantum_mcp pulser-emulate
python -m quantum_mcp pulser-serve
```

The last command starts a stdio server. Call `pulser_capabilities`,
then use `pulser_example` as the request for `pulser_emulate`. Compare
its 6.5 µm separation with this input at 14 µm.

```json
{"schema_version":1,"coordinates_um":[[-7,0],[7,0]],"duration_ns":1000}
```

The two atoms start in the ground state. Each receives a local,
resonant Blackman pulse of area π, first atom a and then b. The duration
in nanoseconds applies to each pulse. With short separation, excitation
of the first atom shifts the second atom out of resonance. The observable
is the probability of both atoms being excited, evaluated every 100 ns.
This is an ideal noiseless emulation with no sampling or hardware access.

Reproduce the [archived Pulser tutorial](https://github.com/pasqal-io/Pulser/blob/v1.10.2/tutorials/retired/intro_rydberg_blockade.ipynb)
using seven separations from 6.5 through 14 µm in 1.25 µm steps and two
1,000 ns pulses. Its reference is a plotted curve and Hamiltonian.
The product uses the correlation observable of QutipBackendV2. The
historical QutipEmulator API is only used in the independent replay.
The host also propagates the second pulse with 1 ns unitary steps using
the interaction shift C6/R⁶, with C6 = 5,420,158.53 rad·µm⁶/µs. The
initial resonant π pulse is exact in this reference. The absolute
probability discrepancy must stay within 0.005 at every reported time.

The adapter accepts exactly two planar positions inside a 50 µm radius,
6.5–20 µm apart, and pulse durations of 800, 1,000 or 1,200 ns. These
are experiment limits. Pulser also validates the DigitalAnalogDevice
register and pulse schedule. The worker timeout is 30 seconds.

## Select atom groups under an assumed blockade radius

Use `pulser_blockade_sets` on the same stdio server to find every largest
group with no pair in conflict. For example, place four atoms at the corners
of a square with sides of 8 µm. Send these tool arguments.

```json
{"request":{"schema_version":1,"coordinates_um":[[0,0],[8,0],[8,8],[0,8]],"blockade_radius_um":8}}
```

For the CLI, pipe just the inner object to `python -m quantum_mcp pulser-blockade-sets`.
Indices start at zero in input order. Distances **at or below** the radius
exclude a pair. The four sides are conflicts. Both diagonals work, so
`maximum_size` is 2 and `maximum_sets` is `[[0,2],[1,3]]`. With a radius
of 7.999999999999999 µm all four fit. At 12 µm only singletons fit.

Supply 2–16 distinct planar sites within 50 µm of the origin and a positive
radius up to 100 µm. The search compares squared distances using the decimal
representations of the decoded numbers. It returns all ties in lexicographic
order. This geometric approximation uses an assumed sharp cutoff. It needs
no Pulser SDK, imposes no device minimum spacing and makes no prediction of
excitation probabilities or hardware feasibility. For two-site pulse dynamics
use `pulser_emulate` with its own spacing and duration limits.

## Sample a local Braket AHS register

Install the `ahs-local` extra on CPython 3.11. The adapter uses
[Amazon Braket Default Simulator 1.43.2](https://pypi.org/project/amazon-braket-default-simulator/1.43.2/)
and [Amazon Braket Schemas 1.33.2](https://pypi.org/project/amazon-braket-schemas/1.33.2/)
under Apache-2.0. It builds a Braket AHS v1 program in SI units and calls
the local RydbergAtomSimulator directly. There is no AWS client, device
lookup, remote submission or account requirement.

```sh
python -m quantum_mcp ahs-capabilities
python -m quantum_mcp ahs-example | python -m quantum_mcp ahs-emulate
python -m quantum_mcp ahs-serve
```

The last command starts a stdio server. Read `ahs_capabilities` and pass
the output of `ahs_example` as `request` to `ahs_emulate`. For an
asymmetric three-site example use the following request or CLI stdin.

```json
{"schema_version":1,"coordinates_um":[[0,0],[7,0],[0,12]],"duration_ns":750,"seed":812,"shots":4096}
```

All sites are filled and start in the ground state. One constant global
pulse drives all atoms at 2π rad/µs with zero detuning and phase.
The interaction shift is C6/R⁶, with C6 = 5,420,000 rad·µm⁶/µs. The
simulator uses 1,001 time points and no blockade truncation. The seed
controls NumPy multinomial sampling inside an isolated single-use worker.

Read the state labels in site order. A successful shot must have every
pre-sequence bit set. For the post-sequence, a one means ground (`g`) and
a zero means excited (`r`). The histogram includes states with zero counts.
Divide counts by 4,096 to obtain simulated frequencies. The independent
reference diagonalizes the constant Hamiltonian. Each frequency must
agree within 0.05 absolute probability. This is a regression threshold,
not a confidence interval. Replaying a seed repeats a sample.

The experiment accepts two or three sites in a 40 µm square with both
coordinates between 0 and 40 µm, at least 6.5 µm apart. Durations are
250, 500, 750 or 1,000 ns and the integer seed ranges from 0 to 65,535.
These bounds apply to this local experiment. Physical QuEra constraints,
loading failures, losses, noise and device sampling remain unverified.

## Simulate two-photon interference with Perceval

Use a separate CPython 3.11 environment for [Perceval 1.3.2](https://pypi.org/project/perceval-quandela/1.3.2/).
Its exqalibur dependency requires protobuf 7.34.1, incompatible with
the host's OR-Tools version. Run these commands with local wheels.

```sh
python -m venv photon-env
photon-env/bin/python -m pip install --no-index --find-links wheels perceval-quandela==1.3.2 exqalibur==1.4.2 protobuf==7.34.1 numpy==2.4.6
export QUANTUM_MCP_PERCEVAL_ENV="$PWD/photon-env"
python -m quantum_mcp perceval-capabilities
python -m quantum_mcp perceval-example | python -m quantum_mcp perceval-simulate
python -m quantum_mcp perceval-serve
```

On Windows use `photon-env/Scripts/python.exe` and set
`$env:QUANTUM_MCP_PERCEVAL_ENV = (Resolve-Path photon-env).Path`.
Run the CLI and server from the host. Call `perceval_capabilities`
and use `perceval_example` as the request for `perceval_simulate`.
Try this control with a different reflectivity.

```json
{"schema_version":1,"input":[1,1],"reflectivity":0.25,"postselect":"split","seed":812,"shots":4096}
```

Two indistinguishable photons enter an ideal BS.Rx splitter. With
one photon per input and reflectivity R between 0 and 1, coincidence
probability is (2R−1)² and each same-port outcome has probability
2R(1−R). For input [2,0], probabilities in 20, 11, 02 order are R²,
2R(1−R), (1−R)². Reverse them for [0,2].

NaiveBackend computes probabilities. Perceval samples 4,096 events
with a seed from 1 to 65,535. The split filter keeps 11 and bunched
keeps 20 and 02. Both operate on the complete original histogram.
The analytic conditional distribution is null if acceptance is
impossible. The observed distribution is null whenever no events
pass the filter. This is local simulation without losses, detector
imperfections or physical hardware.

### Predict coincidences for partially overlapping photons

Call `perceval_overlap` over MCP stdio with one photon at each input.
For example, use these arguments for a balanced splitter.

```json
{"request":{"reflectivity":0.5,"overlap_squared":0.5}}
```

Both fields are numbers in [0, 1]. The second is x = |⟨a|b⟩|² for
normalized pure internal states. The detectors resolve the output ports
but ignore those internal states. The model assumes an ideal lossless
splitter and exactly one photon per input. It computes probabilities
analytically without running the Perceval sampler.

With T = 1 − R, the chance of one photon in each port is
P(11) = (R − T)² + 2RT(1 − x). Each of P(20) and P(02) is RT(1 + x).
The response includes both coincidence limits at the same reflectivity.
`relative_coincidence_drop` is the fractional reduction from the
distinguishable baseline, 2RTx / (R² + T²).

| R | Distinguishable (x = 0) | Partial (x = 0.5) | Indistinguishable (x = 1) |
|---:|---:|---:|---:|
| 0.50 | 0.50 | 0.25 | 0 |
| 0.25 | 0.625 | 0.4375 | 0.25 |

Even perfectly matched photons can split at an unbalanced splitter.
At x = 1, compare the prediction with `perceval_simulate` using
`input` [1, 1] at the same R. Use its unfiltered `probabilities`
for this check. The 4,096 sampled counts can fluctuate.

## How deep is the two-photon coincidence dip?

Send one photon into each input of a beam splitter. Count how often one
photon exits each port, first with both arrivals aligned and then with a
delay long enough to remove interference. A lower rate at zero delay is
the Hong–Ou–Mandel dip. Can the counts distinguish a dip from sampling
fluctuations?

Use `perceval_visibility` over `perceval-serve`. The synthetic example in
`perceval_capabilities` under `visibility.example` is the inner request.

```json
{
  "request": {
    "schema_version": 1,
    "zero_delay": {"coincidences": 10, "trials": 100},
    "delayed": {"coincidences": 50, "trials": 100}
  }
}
```

Use the inner request on stdin for `python -m quantum_mcp perceval-visibility`.
Each setting needs an integer number of trials between 1 and 1,000,000
and an integer coincidence count between zero and that total. Count every
trial before filtering. For `perceval_simulate`, use `counts["11"]` and
the sum of **all** counts for the aligned setting. The delayed measurement
needs its own reference. The simulator assumes indistinguishable photons.
A delayed reference can be constructed for a synthetic check using the
distinguishable probability in `perceval_overlap`. Label it as synthetic.

Divide each count by its own number of trials. The raw visibility is
`1 − rate_zero / rate_delayed`. The example gives 0.8, a reduction of
80%, with a conservative 95% confidence interval of [0.4058, 0.9470].

| Aligned | Delayed | Visibility | Result |
| ---: | ---: | ---: | --- |
| 10/100 | 50/100 | 0.8 | `dip_detected` |
| 1/10 | 5/10 | 0.8 | `inconclusive` |
| 50/100 | 50/100 | 0 | `inconclusive` |
| 20/200 | 25/50 | 0.8 | `dip_detected` |
| 50/100 | 10/100 | −4 | `excess_detected` |
| 10/100 | 0/100 | null | `no_reference` |

The tool preserves negative values for increases. Zero delayed coincidences
leave the estimate and its two bounds undefined. Both rate intervals
remain available, including when a count is zero.

For each binomial proportion, the tool inverts the Chernoff tail bound
at 0.05/4 per tail. The endpoints solve `n D(k/n || p) = ln(80)` using
binary relative entropy in natural units, with endpoint 0 for zero
successes and 1 for all successes. The union bound gives at least 95%
simultaneous coverage. Dividing the highest aligned rate by the lowest
delayed rate gives the most conservative lower visibility after subtraction
from one. Reverse the endpoints for the upper limit. Only an interval
strictly above or below zero resolves a dip or excess.

Assume independent pair trials, totals set in advance, constant rates in
each setting and stable optics and detectors. Selection bias, background
coincidences, drift and loss can change the result. The tool estimates raw
visibility. Inferring photon overlap requires additional assumptions. Even
ideal indistinguishable photons at reflectivity 0.25 give visibility 0.6.
This analysis runs locally without sampling, hardware or the native SDK.

## Is a click enough to identify a single photon?

Suppose a source emits zero, one or two photon pairs with probabilities
70%, 20% and 10%. One photon from each pair goes to the herald detector.
Its partner travels down the signal arm. If the detector sees only half
of the incoming photons on average, a pulse that produced two pairs can
look like a single detection.

Call `perceval_herald_detector` on `perceval-serve` with this synthetic
example. It is also in `herald_detector.example` from
`perceval_capabilities`. For the CLI, pipe the inner request object to
`python -m quantum_mcp perceval-herald-detector`.

```json
{
  "request": {
    "schema_version": 1,
    "pair_weights": [7, 2, 1],
    "herald_efficiency": 0.5
  }
}
```

| Acceptance rule | Accepted per pulse | Single per pulse | Double per pulse | Single among accepted |
|---|---:|---:|---:|---:|
| Any click (`threshold`) | 17.50% | 10.00% | 7.50% | 57.14% |
| Exactly one detected (`exactly_one`) | 15.00% | 10.00% | 5.00% | 66.67% |

Per 1,000 pulses the stricter rule rejects an expected 25 two-photon
outputs and keeps the same 100 single-photon outputs. Another 50
two-photon outputs still pass because one herald photon is missed.
A number-resolving detector can distinguish two detected photons from
one. It cannot count a missed photon.

Give three integer weights between 0 and 1,000,000 inclusive in order of
increasing pair number, with positive sum. They need only be proportional
to emission probabilities. For efficiency `e` in [0, 1], independently
applied to each herald photon, two pairs yield one detection with
probability `2 e (1 - e)` and two with probability `e²`. Both rules
accept one detection. Only the threshold rule also accepts two.

`single_per_pulse` and `double_per_pulse` count accepted outputs per
input pulse. Their sum is `accepted_per_pulse`. The two
`*_given_accepted` fields divide by that acceptance probability.
`two_detected_per_pulse` gives the loss of accepted pulses under the
stricter rule. `single_fraction_gain` is its change in the conditional
single-photon fraction, expressed as a difference of probabilities.
If a rule never accepts, its status is `no_herald`, its conditional
fractions are null and the gain is null. With perfect efficiency and
only two-pair emissions this happens for the stricter rule alone.

The local model assumes a lossless signal arm, no dark counts, no
emissions above two pairs and identical detection efficiencies under
both rules. The inputs are assumptions about the source and detector.
Click totals alone cannot supply the pair weights. This calculation
does not sample pulses, require the native SDK or access hardware.

## How many photon sources should feed one output?

In this idealized example, eight sources deliver a photon on 46.07% of
pulses. Sixteen sources produce more heralds but deliver a photon on only
40.55% of pulses. The extra switching stage costs more than it adds.

Call `perceval_multiplex` on `perceval-serve` with this synthetic request.
The same input is available in `multiplex.example` from
`perceval_capabilities`. Pipe the inner request object to
`python -m quantum_mcp perceval-multiplex` for the CLI.

```json
{
  "request": {
    "schema_version": 1,
    "source_probability": 0.25,
    "stage_transmission": 0.8,
    "source_counts": [1, 2, 4, 8, 16]
  }
}
```

| Sources | Switches on one path | At least one herald | Photon delivered |
|---:|---:|---:|---:|
| 1 | 0 | 25.00% | 25.00% |
| 2 | 1 | 43.75% | 35.00% |
| 4 | 2 | 68.36% | 43.75% |
| 8 | 3 | 89.99% | 46.07% |
| 16 | 4 | 99.00% | 40.55% |

Each independent source emits either zero or one photon per pulse, with
success probability `p`. A perfect herald tells the selector which sources
succeeded. If any succeeded, one photon enters a balanced binary tree.
All others are discarded. The selected photon survives each stage with
probability `t` (power transmission). With `n` sources and `d = log2(n)`,
delivery probability is `(1 - (1 - p)^n) * t^d`. One source bypasses
the selector. With lossless switches the largest bank in this example wins.

Supply both probabilities in [0, 1] and a nonempty list of distinct counts
from 1, 2, 4, 8, 16, 32 and 64. Rows follow input order. No herald, routing
loss and delivery are mutually exclusive outcomes per pulse.
`difference_from_single` compares delivery with one unswitched source,
even if that option was omitted. `optimal_sources` lists all best counts
among those supplied, in ascending order. Use `fewest_optimal_sources`
to break a tie. If the source is dark, every option ties at zero.
Ranking uses exact fractions from the decimal representation of the parsed
numbers. Displayed probabilities can round to the same value.

This local calculation assumes identical synchronized sources and ignores
false heralds, multiphoton emission, detector inefficiency and storage.
A measured click rate alone does not establish the source probability.
The model needs no native SDK, sampling or physical device.

## Does a third detector change the coincidence result?

A herald detector H flags some pulses. Two threshold detectors A and B
watch the outputs of a beam splitter. Does the apparent excess of joint
clicks survive if we look only at pulses flagged by H?

Send this synthetic example to `perceval_heralded_hbt` on
`perceval-serve`. It is available as `heralded_hbt.example` from
`perceval_capabilities`. For the CLI, pipe the inner request to
`python -m quantum_mcp perceval-heralded-hbt`.

```json
{
  "request": {
    "schema_version": 1,
    "pulses": 100000,
    "click_counts": {
      "000": 90000, "001": 0, "010": 0, "011": 0,
      "100": 6100, "101": 1900, "110": 1900, "111": 100
    }
  }
}
```

Use H, A, B bit order. Include all eight nonnegative integer counts,
even for pulses with no clicks or just H. The counts must sum to the
fixed total of 1 to 1,000,000 independent pulses. Use stable gates and
click probabilities throughout the run. Select on H alone.

| Pulses | A clicks | B clicks | Both | Expected if independent | Ratio | Simultaneous 95% bounds |
|---|---:|---:|---:|---:|---:|---:|
| All 100,000 | 2,000 | 2,000 | 100 | 40 | 2.50 | 1.524 to 3.968 |
| 10,000 with H | 2,000 | 2,000 | 100 | 400 | 0.25 | 0.155 to 0.391 |

In each group, multiply the two single counts (including coincidences)
and divide by the group size to get the expected coincidences under
independence. The ratio divides observed by expected coincidences.
In this example all output clicks occur on flagged pulses. Selecting
them changes the denominator, so the same 100 coincidences go from
an excess to an anticorrelation. The selected ratio minus the overall
ratio is −2.25, with bounds from −3.813 to −1.133.

The result retains the input, both output tables and the number of
excluded pulses. `change.status` is `lower` or `higher` only when the
difference interval clears zero by more than 1e-12. Divide all counts
and the total by 100 to get the same estimates with an `inconclusive`
change. With no heralds the selected table is null (`no_herald`).
If either output is silent among selected pulses, their ratio and the
change are undefined (`no_reference`). Zero triples with both arms
active give a measured ratio of zero with a positive upper bound.

The calculation allocates 0.05/12 to each binomial Chernoff tail for
A, B and both in each group. Conditional on the number of heralds, the
selected counts have binomial marginals. A union bound covers both
groups even though they overlap. Ratio bounds use the method in
[`perceval_hbt`](#do-two-detectors-click-together-less-often-than-expected)
with this larger tail count. The lower change bound subtracts the
overall upper bound from the selected lower bound, and vice versa for
the upper change bound. These are raw click statistics. Selection can
change the mix of pulses. Inferring photon purity or a causal effect
would require further evidence. The analysis runs locally without the
native SDK, sampling or hardware.

## How often does one detector herald a click in the other?

Use `perceval_heralding` on `perceval-serve` for a pulsed photon-pair
experiment. The example in `perceval_capabilities` under
`heralding.example` uses synthetic data.

```json
{
  "request": {
    "schema_version": 1,
    "prompt": {
      "pulses": 10000,
      "click_counts": {"00": 8200, "01": 800, "10": 200, "11": 800}
    },
    "shifted": {
      "pulses": 10000,
      "click_counts": {"00": 7560, "01": 1440, "10": 840, "11": 160}
    }
  }
}
```

For the CLI, pipe the inner request to
`python -m quantum_mcp perceval-heralding`. Include every trial, even
when neither detector fires. A is the first bit and B is the second.
Each setting needs four nonnegative integer counts summing to its own
fixed total of 1 to 1,000,000 trials. The totals may differ.

Use matched detection gates. The prompt table compares the two arms
within a pulse. The shifted table pairs unrelated pulses to measure
accidental coincidences. Use independent pairs within each setting
with stable click probabilities. Reusing a pulse in overlapping pairs
can invalidate the uncertainty bounds.

| Direction | Prompt | Shifted control | Excess | Simultaneous 95% limits on excess |
|---|---:|---:|---:|---:|
| B given A | 800/1000 = 80% | 160/1000 = 16% | 64 percentage points | 55.86 to 71.28 points |
| A given B | 800/1600 = 50% | 160/1600 = 10% | 40 percentage points | 33.47 to 46.20 points |

For `b_given_a`, divide coincidences (11) by A triggers (10 + 11).
For `a_given_b`, divide the same coincidences by B triggers (01 + 11).
Compute the two fractions separately for each setting. The signed
`excess` is the prompt fraction minus the shifted fraction on a scale
from −1 to 1. Multiply by 100 for percentage points. A setting with
triggers and zero coincidences gives a measured fraction of zero. With
no triggers the corresponding fraction and its limits are null. The
other setting stays available. The contrast is null with `no_trigger`
if prompt triggers are missing, or `no_control` if only shifted triggers
are missing. Each direction is assessed separately.

Conditional on the trigger count, coincidences are binomial. Each of
four fractions uses Chernoff bounds with 0.05/8 per tail. A union bound
gives simultaneous coverage even when the directions share events.
Subtract the upper control bound from the lower prompt bound and vice
versa. An interval wholly above or below zero by more than 1e-12 gives
`excess` or `deficit`. Otherwise the status is `inconclusive`.

These figures describe clicks across the whole optical path. The tool
cannot establish that two clicks came from one pair, verify the shifted
control, correct for loss or calibrate individual detectors. Drift,
background and multiple pairs can alter the comparison. This analysis
runs locally without the native SDK, sampling or hardware.

## Do two detectors click together less often than expected?

Use `perceval_hbt` for a pulsed Hanbury Brown and Twiss experiment. A
splitter sends light to two threshold detectors. Each records at most one
click in the same fixed gate per pulse. On the Perceval stdio server,
send the following arguments. For the CLI, pipe the inner request to
`python -m quantum_mcp perceval-hbt`.

```json
{
  "request": {
    "schema_version": 1,
    "pulses": 10000,
    "click_counts": {"00": 6100, "01": 1900, "10": 1900, "11": 100}
  }
}
```

In this synthetic example each detector clicks on 2,000 pulses. Independent
clicks at those rates would give 400 coincidences. The observed 100 give
a `click_ratio` of 0.25 with a conservative 95% interval of 0.160 to
0.380. The interval lies below one, so the status is `anticorrelated`.
With 61, 19, 19 and 1 outcomes in 100 pulses the ratio is still 0.25.
The interval now includes one and the result is `inconclusive`.

The first bit represents detector A and the second represents B. Count
every pulse, including `00` when neither clicks. Supply all four nonnegative
integer counts. Their sum must match the declared total of 1 to 1,000,000
pulses. For N pulses let A and B count the clicks at each detector, including
the C coincidences. The independent reference is A × B / N and the ratio
is N × C / (A × B). If either detector is silent, the status is
`no_reference`. The ratio and its two limits are null. All three click
rate intervals remain available.

Each rate uses two binomial Chernoff bounds, each with tail probability
at most 0.05/6. The union bound gives at least 95% simultaneous coverage
even though these three counts share the same pulses. Divide the lower
coincidence rate by the product of the upper marginal rates to get the
lower ratio bound. Reverse the endpoints for the upper bound and cap it
at the reciprocal of the larger lower marginal rate. This cap follows
because a coincidence requires a click at each detector. A lower bound
strictly above one indicates an `excess`. An inconclusive result leaves
independence unresolved.

Use a fixed number of independent pulses with stable click probabilities.
Afterpulsing, dark counts, losses, drift and selection can alter the result.
The tool reports raw clicks. Even two photons entering one port of a
balanced splitter with the other port empty can give a ratio below one.
With ideal threshold detectors the coincidence rate is 1/2 and each
detector clicks with probability 3/4, so the ratio is 8/9. Inferring
photon number statistics or source purity requires a detector model.
This local analysis needs no native SDK, sampling or hardware.

## Predict where a single photon exits a Mach-Zehnder interferometer

On the Perceval stdio server, use `perceval_interferometer` with the
following arguments. For the CLI, pipe the inner object to
`python -m quantum_mcp perceval-interferometer`.

```json
{"request":{"schema_version":1,"input":[1,0],"phases_rad":[0,1.5707963267948966,3.141592653589793,6.283185307179586]}}
```

Two balanced Hadamard splitters (`BS.H`) surround a phase shifter on
mode 0. The transfer matrix is H diag(exp(iφ), 1) H. The probability of
the same port is cos²(φ/2) and that of the other port is sin²(φ/2).
The output label `10` means one photon in mode 0 and `01` means one in
mode 1. With input `[1,0]` the ideal predictions are as follows.

| Phase (rad) | P(10) | P(01) |
|---|---:|---:|
| 0 | 1 | 0 |
| π/2 | 0.5 | 0.5 |
| π | 0 | 1 |
| 2π | 1 | 0 |

Input `[0,1]` swaps the columns. Submit 1–129 phases in the closed interval
[−2π, 2π]. The returned `series` follows input order, including repetitions.
Each row describes a separate setting. A 50/50 prediction means that each
port is equally likely to receive the entire photon. This local calculation
assumes lossless optics and perfect coherence. It requires no native SDK
and produces no sampled counts, hardware measurements or post-selection.

## Which way did the phase shift?

A 50/50 split at the outputs fits both +90° and −90°. Repeat the
experiment with an extra +90° shift on mode 0 to distinguish them.
Call `perceval_phase` on the Perceval stdio server. For the CLI, pipe
the inner object to `python -m quantum_mcp perceval-phase`.

```json
{"request":{"schema_version":1,"input":[1,0],"zero_counts":{"10":500,"01":500},"quarter_counts":{"10":0,"01":1000}}}
```

In this synthetic example, every photon exits the other port in the
second run. The estimate is +π/2 radians, with an arc extending about
5.38° either way. Swap just the two counts in the second run to obtain
−π/2. Keep the input fixed across runs. For input `[0,1]`, the same
port is `01`. Each histogram must include both integer counts, even
zeros, with a total of 1 to 1,000,000. The totals may differ.

For balanced splitters, calibrated offsets and constant contrast V
between 0 and 1, the same-port probability at offset δ is
(1 + V cos(φ + δ))/2. Estimate x = V cos φ from twice the same-port
fraction at offset zero minus one. Estimate y = V sin φ from twice
the **other** port fraction at +π/2 minus one. The phase estimate is
atan2(y, x). The raw radius `contrast_estimate` can exceed one due to
counting noise. The decision uses the uncertainty in both components.

* `resolved` gives a signed `phase_rad` modulo 2π. Compare the shortest
  circular distance to `arc_half_width_rad`, including across ±π.
* `insufficient_contrast` means the rectangle of plausible (x, y)
  values contains the origin. All phases remain possible.
* `incompatible_counts` means the rectangle misses the unit disk.
  Check the model and calibration. Both unresolved cases return null
  for the angle and arc width.

Each component uses the binomial Chernoff limits described above,
transformed from probability p to 2p − 1. The four tails together
have a budget of 0.05. Projecting all four corners onto the circle
gives a conservative arc when the rectangle excludes the origin.
The 95% coverage guarantee applies across repeated experiments,
including inconclusive results. It assumes independent single photons,
fixed sample sizes, stable optics, complete detection and no
postselection. It excludes calibration errors, losses and drift.
This local estimator uses supplied counts without sampling, hardware
access or a native SDK.

## How long does the light stay coherent?

At a single delay the phase tells us where the interference fringe
lies. Its contrast tells us how distinct the fringe is. Measure both
output ports at offsets 0 and +π/2 for each delay. The phase may change
between delays. The two readings at each delay must share the same phase
apart from the calibrated offset.

Call `perceval_coherence` on the Perceval stdio server. For the CLI, pipe
the inner object to `python -m quantum_mcp perceval-coherence`.

```json
{"request":{"schema_version":1,"input":[1,0],"delay_unit":"ps","scan":[
  {"delay":0,"zero_counts":{"10":90000,"01":10000},"quarter_counts":{"10":50000,"01":50000}},
  {"delay":1,"zero_counts":{"10":74261,"01":25739},"quarter_counts":{"10":50000,"01":50000}},
  {"delay":2,"zero_counts":{"10":64715,"01":35285},"quarter_counts":{"10":50000,"01":50000}},
  {"delay":3,"zero_counts":{"10":58925,"01":41075},"quarter_counts":{"10":50000,"01":50000}}
]}}
```

In these synthetic data, contrast falls from 0.80 to 0.2943 over
2 picoseconds. The assumed envelope is V(t) = V₀ exp(−t/T), where
0 ≤ V₀ ≤ 1. T is the time to reach 1/e of the starting contrast.
The estimate is 1.99997 ps with a conservative 95% interval of
1.91639 to 2.08983 ps.

Use 3–65 strictly increasing integer delays starting at zero, up to
1,000,000,000 in the chosen unit (`fs`, `ps` or `ns`). Supply the two
complete histograms as in `perceval_phase`. Keep the input port fixed.
Each histogram may have its own total of 1 to 1,000,000 photons.

| Status | Interpretation |
|---|---|
| `resolved` | Both time bounds are finite and positive. |
| `no_resolved_decay` | A constant contrast remains plausible. |
| `insufficient_signal` | The data allow arbitrarily fast decay. |
| `incompatible_scan` | No physical exponential fits all simultaneous bands. |

Only `resolved` returns a point estimate. Available one-sided bounds
are retained. Missing estimates or endpoints are null. All time
estimates and bounds are in picoseconds. The rows of `contrast_bands`
retain the supplied delay unit and raw contrast values, including
values above one from finite counting noise.

For N delays, allocate 0.05/(4N) to each binomial tail. Project each
quadrature rectangle onto the radius to find its range of contrasts.
Intersect those ranges with [0, 1] and require a common starting
contrast for all delays. For each candidate rate r = 1/T, the intervals
[log Lᵢ + r tᵢ, log Uᵢ + r tᵢ] must overlap at or below zero. A zero
lower endpoint gives no lower constraint. Pairwise inequalities bound
r, including information from delays too dark to measure a phase.
Invert the rate limits to obtain the time interval. The point estimate
uses the negative slope of log contrast versus delay for bands excluding
zero, restricted to feasible rates. With only one such band and two
finite positive rate limits, use the midpoint of the rate interval.

Coverage assumes independent single photons, complete detection,
fixed sample sizes, balanced optics and an exponential envelope.
Loss, drift and other line shapes may invalidate the result. A compatible
scan alone cannot establish the source of decay. Analysis runs locally
on supplied counts without hardware, sampling or a native SDK.

## Verify local Braket gate tasks

Use the `braket-local` extra on CPython 3.11 with a local wheel directory.
This uses [Amazon Braket Default Simulator 1.43.2](https://pypi.org/project/amazon-braket-default-simulator/1.43.2/)
and [Amazon Braket Schemas 1.33.2](https://pypi.org/project/amazon-braket-schemas/1.33.2/)
under Apache-2.0. The original examples are MIT licensed.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[braket-local]==0.2.0.dev41"
python -m quantum_mcp braket-capabilities
python -m quantum_mcp braket-example | python -m quantum_mcp braket-simulate
python -m quantum_mcp braket-serve
```

Call `braket_capabilities` and `braket_example` without arguments.
Pass the example to `braket_simulate` in the `request` argument.
The CLI accepts the inner request alone on stdin.

```json
{"schema_version":1,"qubits":2,"gates":[{"type":"h","target":0},{"type":"cnot","control":0,"target":1}],"shots":0}
```

All wires start at zero. Use every index from 0 through n−1, where
1 ≤ n ≤ 3. Supply 1–16 JAQCD v1 instructions. The gates `h`, `x`
and `z` use an integer target. A `cnot` also needs a distinct control.
The result is the complete ideal probability vector in ascending wire
order, with q0 on the left. There are no sampled shots, seeds or
measurement uncertainties. Each worker has a 30 second budget and
the server admits two concurrent workers.

The Bell example gives 00 and 11 with probability 1/2 each. For a bit
order check, replace the gates with X on q0 followed by Z on q1.
Only 10 should occur. On one wire H,H returns 0 while H,Z,H gives 1.
The independent check stores integer path weights. Each H forms sums
and differences and doubles the shared denominator for squared weights.
Every probability and the total must agree within 1e−12.

The `braket_sv` local simulator returns a native `GateModelTaskResult`.
The receipt keeps every non-null field, including the program, UTC
timestamps, task UUID and an empty measurement list. Version 1.33.2
requires a nonempty list when that optional field is supplied to its
parser. For a schema round trip, first verify zero shots and an empty
list, then omit only that field from a copy. Hash the original artifact
using compact, sorted ASCII JSON. IDs and times change across runs.
Hashes detect inconsistencies and cannot authenticate the sender.

### Replay a collection history

The `braket_reconcile` tool accepts a separate `request`. The corresponding
CLI command is `braket-reconcile`. The following Python example uses a
fresh local receipt.

```python
from quantum_mcp.braket_api import braket_example, braket_simulate, braket_reconcile

receipt = braket_simulate(braket_example())
history = {"schema_version": 1, "events": ["queued", "running", "completed", "collect", "collect"],
           "receipt": receipt}
result = braket_reconcile(history)
assert (result["deliveries"], result["duplicates"]) == (1, 1)
expired = {"schema_version": 1, "events": ["queued", "running", "expired", "collect"], "receipt": None}
assert braket_reconcile(expired)["deliveries"] == 0
```

Each synthetic history starts at `queued`, has at most 12 events and
allows up to two trailing collection attempts. Inspect the transition
table in capabilities. An interruption may resume at `running`.
Failure and expiry end execution. Only completion accepts a receipt,
which must pass all numerical and metadata checks again. Collection
counts apply within one trace. Replaying it creates no durable record.

The simulator produces the artifact. The caller supplies the events.
There is no AWS session, actual task polling, S3 retrieval, usage report,
Hybrid Job, managed simulator or hardware verification. This experiment
is independent of the analog Braket AHS example and historical IBM runs.

## Check Azure Quantum jobs offline

Install the `azure-local` extra on CPython 3.11 from a directory of wheels.
It uses the [Azure Quantum SDK 3.14.0](https://pypi.org/project/azure-quantum/3.14.0/)
under the MIT license. The fixtures are original MIT examples.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[azure-local]==0.2.0.dev41"
python -m quantum_mcp azure-capabilities
python -m quantum_mcp azure-example | python -m quantum_mcp azure-simulate
python -m quantum_mcp azure-serve
```

Call `azure_capabilities` and `azure_example` without arguments. Pass
the example or the following object to `azure_simulate` under `request`.
For CLI use, pipe just the object to `azure-simulate`.

```json
{"schema_version":1,"qubits":2,"gates":[{"type":"x","target":0},{"type":"z","target":1}],"readout":[0,1]}
```

The result is 01 with probability one. Change the readout to [1,0] and
the label becomes 10. In both cases the decimal histogram assigns all
mass to index 1. The first selected wire is the least significant bit,
displayed at the right. Selecting just [0] gives 1. For the Bell example,
selecting [0] gives 0 and 1 with probability 1/2 each.

Use one to three qubits, starting in zero. Apply 1–16 H, X, Z or CNOT
gates in the same lowercase format as the Braket circuit example. All
wires must occur in the circuit. Readout selects a nonempty ordered
subset without repeats. The server permits two concurrent workers with
a 30 second timeout per worker.

The adapter maps these gates to the QIS subset of `ionq.circuit.v1`.
A CNOT is X with one control. The pinned SDK supplies the target
defaults and its internal input encoder. The optional Azure Qiskit
provider and its Q# dependency are outside this route. Qiskit 2.6.2
Statevector evaluates the encoded circuit locally. The worker constructs
a synthetic `ionq.quantum-results.v1` histogram from the ideal vector and
passes its bytes to the SDK's `Job.get_results` through an in-memory
reader. The SDK's bit-string helper maps each decimal key to the selected
wires. Independent integer path weights check the complete histogram and
the marginal distribution within 1e−12. There are no shots or sampling
uncertainties. The job ID is derived from the input hash for this fixture.

### Replay Azure job events

```python
from quantum_mcp.azure_api import azure_example, azure_simulate, azure_reconcile

result = azure_simulate(azure_example())
replay = azure_reconcile({"schema_version": 1, "receipt": result,
                          "events": ["queued", "running", "completed", "collect", "collect"]})
assert (replay["deliveries"], replay["duplicates"]) == (1, 1)
expired = azure_reconcile({"schema_version": 1, "receipt": None,
                           "events": ["queued", "running", "expired", "collect"]})
assert expired["sdk_status"] is None and expired["deliveries"] == 0
```

Use `azure_reconcile` over MCP or `azure-reconcile` from the CLI.
The SDK classifies five local job objects with Waiting, Executing,
Succeeded, Failed and Cancelled statuses. Expiry and interruption
are client-side events. An interrupted trace may resume at running.
The supplied history starts at queued and permits up to twelve events
with at most two trailing collections. Only completion admits a receipt,
which is rechecked before delivery. Deduplication applies within that
history. Data hashes alone cannot establish provenance.

The target label `ionq.simulator` identifies a format fixture. No Azure
workspace, credentials, network storage, remote polling, hosted simulator,
IonQ execution or quantum hardware is involved. Live behavior is unverified.

## Simulate native IonQ gates locally

The `ionq-local` extra uses [qiskit-ionq 1.2.0](https://pypi.org/project/qiskit-ionq/1.2.0/)
(Apache-2.0) and Qiskit 2.6.2 on CPython 3.11. Install the package
from a local wheel directory. These examples are MIT licensed.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[ionq-local]==0.2.0.dev41"
python -m quantum_mcp ionq-capabilities
python -m quantum_mcp ionq-example | python -m quantum_mcp ionq-simulate
python -m quantum_mcp ionq-serve
```

Call `ionq_capabilities` and `ionq_example` without arguments. Pass the
example as the `request` argument of `ionq_simulate`. The CLI takes the
inner object on stdin.

```json
{"schema_version":1,"qubits":2,"gates":[{"gate":"ms","targets":[0,1],"phases":[0.0,0.0],"angle":0.25}]}
```

For a single MS gate on 00, the probability of 11 is sin²(π × angle).
The example produces equal probabilities for 00 and 11. An angle of
0.125 gives 11 with probability about 0.146447. The angle and phases
are in turns. Bit labels place q0 on the right.

Use one to three qubits starting in zero, each addressed at least once,
and one to sixteen gates. The following limits belong to this adapter.

| Gate | Wires | Parameters |
| --- | --- | --- |
| `gpi`, `gpi2` | One integer `target` | `phase` in [−1, 1] |
| `ms` | Two distinct `targets` | Two `phases` in target order, each in [−1, 1], and `angle` in [0, 0.25] |
| `zz` | Two distinct `targets` | `angle` in [0, 0.25] |

Choose at most one two-qubit family in each program. Two GPI2 gates
with phase zero give 1 from input 0. Setting the second phase to 0.5
returns the input to 0.

```json
{"schema_version":1,"qubits":1,"gates":[{"gate":"gpi2","target":0,"phase":0.0},{"gate":"gpi2","target":0,"phase":0.5}]}
```

The native gate classes feed Qiskit Statevector. The SDK's
`qiskit_circ_to_ionq_circ` translates the same circuit in native mode.
The receipt includes the program, SHA-256 hashes, ideal probabilities
and [real, imaginary] pairs. An independent scalar calculation tracks
which basis states each gate preserves or flips and the phase added to
each path. Amplitudes follow the pinned matrix convention and must agree
within 1e−12, as must probabilities and their sum. Each worker has a
30 second budget. The server admits two concurrent workers.

### Replay IonQ status mappings

```python
from quantum_mcp.ionq_api import ionq_example, ionq_simulate, ionq_reconcile

receipt = ionq_simulate(ionq_example())
events = ["queued", "running", "completed", "collect", "collect"]
check = ionq_reconcile({"schema_version": 1, "events": events, "receipt": receipt})
assert (check["sdk_status"], check["deliveries"], check["duplicates"]) == ("DONE", 1, 1)
```

Use `ionq_reconcile` over MCP or `ionq-reconcile` in the CLI. Status
names come from the pinned APIJobStatus and JobStatusMap enums.
For example, the client event running corresponds to started and
the Qiskit status RUNNING. Expiry and interruption are client events
with no provider status. Only completion takes a receipt. Other states
require null. A trace starts with queued and has at most twelve events,
including up to two trailing collections. The server rechecks the
receipt and detects duplicates within that trace. The hash identifies
a program and cannot authenticate a job.

This local ideal simulation has no shots, noise, credentials, client
session or external execution. The Azure format example is separate.
Hosted IonQ simulation, device availability and physical accuracy
remain unverified.

## Compile for Quantinuum H2 and emulate locally

The `quantinuum-local` extra uses [pytket-quantinuum 0.59.3](https://pypi.org/project/pytket-quantinuum/0.59.3/)
(Apache-2.0), pytket 2.18.6, pytket-pecos 0.3.3 and quantum-pecos
0.8.0.dev8. The examples are original MIT fixtures. Using CPython
3.11 and local wheels, run the following commands.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[quantinuum-local]==0.2.0.dev41"
python -m quantum_mcp quantinuum-example | python -m quantum_mcp quantinuum-compile
python -m quantum_mcp quantinuum-example | python -m quantum_mcp quantinuum-emulate
python -m quantum_mcp quantinuum-serve
```

Inspect `quantinuum_capabilities` and `quantinuum_example` without arguments.
Supply the example or the input below under `request` to either
`quantinuum_compile` or `quantinuum_emulate`. The CLI reads the inner
object on stdin.

```json
{"schema_version":1,"qubits":2,"level":0,"gates":[{"type":"h","target":0},{"type":"cnot","control":0,"target":1},{"type":"cnot","control":0,"target":1},{"type":"cnot","control":0,"target":1},{"type":"x","target":1},{"type":"x","target":1}]}
```

Try levels 0, 1 and 2. The extra pairs of CNOT and X cancel. All
three versions should give 00 and 11 with probability 1/2 each.
Use one to three qubits and one to sixteen H, X, Z or CNOT gates.
Every declared wire must be used. Labels place q0 on the left.
Each worker has 30 seconds and the server admits two workers.

The compiler uses the bundled H2 profile with an explicit offline API
handler. The SDK accepts 56 wires and rejects 57 in the profile check.
An uncompiled CX fails its native gate predicate. The adapter checks
Rz, PhasedX and ZZPhase in half-turns, wire permutations and every
matrix column within 1e−9 after aligning a single global phase.

The emulator adds final measurements, enables Measure on a local copy
of H2 and checks the local emulator flag before running PECOS. It uses
4,096 shots, seed 126 and a single thread. Each absolute frequency
error must be at most 0.05. Impossible observations fail the check.
This tolerance is a fixture criterion. No hardware accuracy is inferred.

Use `quantinuum_reconcile` for a separate, synthetic history. Provide
schema_version 1, events such as ["queued", "running", "completed",
"collect", "collect"] and the full compilation receipt under `receipt`.
Completion requires a revalidated compiler artifact. All other states
take null. Collection is deduplicated only within the supplied trace
of at most twelve events with up to two trailing collection attempts.
No workspace, remote Nexus emulator or physical device has been tested.

## Simulate teleportation with pyQuil

The `rigetti-local` extra uses [pyQuil 4.23.0](https://pypi.org/project/pyquil/4.23.0/)
(Apache-2.0) and its in-process PyQVM. The examples are original MIT
fixtures. Use CPython 3.11 and a local wheel directory including
rpcq 3.11.0 built from its pinned source archive.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[rigetti-local]==0.2.0.dev41"
python -m quantum_mcp rigetti-example | python -m quantum_mcp rigetti-teleport
python -m quantum_mcp rigetti-serve
```

Inspect `rigetti_capabilities` and `rigetti_example` without arguments.
Pass this object as the `request` argument of `rigetti_teleport`. The
CLI accepts the object alone on stdin.

```json
{"schema_version":1,"state":"plus","corrections":"both","shots":1024,"seed":127}
```

The sender prepares qubit 0. A Bell pair links qubits 1 and 2.
The sender measures qubits 0 and 1 after a CNOT and a Hadamard.
The receiver conditionally applies X when the second bit is one and
Z when the first bit is one. The last measurement checks the receiver
in the preparation basis. The register is printed in memory order
ro[0], ro[1], ro[2] from left to right.

| Input pair | Basis | Expected receiver bit with both corrections |
| --- | --- | --- |
| `zero`, `one` | Z | 0, 1 |
| `plus`, `minus` | X | 0, 1 |
| `plus_i`, `minus_i` | Y | 0, 1 |

Set corrections to `both`, `x_only`, `z_only` or `none`. Try
`plus` with `x_only`. Omitting Z flips the outcome whenever ro[0]
is one. The predicted match rate is then 1/2. For `zero`, omitting
X instead makes the outcome depend on ro[1]. A single basis check
cannot establish arbitrary-state fidelity.

Only the fixed program is accepted. Each run produces 1,024 simulated
shots and requires an integer seed from 1 to 65,535. Four joint
outcomes have probability 1/4 each. The other four must have zero
observations. The absolute frequency tolerance is 0.07 per outcome.
Two independent worker slots each have a 30 second budget.

The receipt includes the exact Quil and its UTF-8 SHA-256, the
readout histogram and the expected and observed match rates.
`rigetti_reconcile` rechecks a completed fixture within a synthetic
history. For example, pass schema_version 1, events
["queued", "running", "completed", "collect", "collect"] and
the entire simulation result under `receipt`. Expect one delivery
and one duplicate. Use null for incomplete or unsuccessful traces.
Histories are bounded to twelve events and two trailing collection
attempts. The server retains no collection state.

PyQuil 4.23.0 deprecates PyQVM and the two wavefunction classes in
favor of a future simulator interface. The pinned v4 package still
recommends the public v4 route while its replacement is experimental.
This route requires no QCS session, external QVM or compiler service.
Device-specific compilation, calibration and hardware tests remain open.

## Check gate placement with IQM

Which pairs can run the same circuit? This original MIT fixture uses
[IQM Client 28.0.0](https://pypi.org/project/iqm-client/28.0.0/)
(Apache-2.0) for offline circuit validation. The synthetic architecture
has three sites in a line, QB1 to QB2 to QB3. All three support PRX
and measurement. CZ is symmetric on the two edges. This model has no
resonator and does not implement MOVE.

Use a separate trusted CPython 3.11 environment for IQM because its
packaging and requests pins differ from the host's. With the host
package installed, run the following PowerShell commands in a fresh
directory containing the local wheels. Only the operator can choose
this environment.

```powershell
python -m venv iqm-env
./iqm-env/Scripts/python.exe -m pip install --no-index --find-links wheels iqm-client==28.0.0 numpy==2.4.6 pydantic==2.14.4 packaging==24.1 requests==2.32.3
$env:QUANTUM_MCP_IQM_ENV = (Resolve-Path iqm-env).Path
python -m quantum_mcp iqm-capabilities
python -m quantum_mcp iqm-example | python -m quantum_mcp iqm-simulate
python -m quantum_mcp iqm-serve
```

Call `iqm_capabilities` and `iqm_example` without arguments. Pass this
object as the `request` of `iqm_simulate` over stdio.

```json
{"schema_version":1,"layout":["QB1","QB2"],"gate":"cz","angle_eighths":2,"shots":2048,"seed":128}
```

Map logical a and b to two distinct sites in that order. Select an
integer from 0 through 4 for the first Y rotation in eighth turns and
a seed from 1 through 65535. The second wire turns by −1/4, the chosen
gate acts on the pair and the second wire turns back by 1/4. The final
measurement key is ab, with a on the left. An accepted CZ gives
P(11) = sin²(π × angle_eighths / 8) and P(00) = 1 − P(11).
The example is balanced. Setting the angle to 4 gives only 11.

The native Circuit and DynamicQuantumArchitecture checks use the pinned
client's internal static mapping and instruction validators. Recheck
their signatures and error messages before changing SDK versions.
Try QB1 and QB3 for `unsupported_layout` or choose `move` for
`unsupported_gate`. Both return zero shots and null distributions.
Malformed inputs fail before validation. Only accepted instructions
enter a two-wire NumPy simulation. The server checks exact probabilities
within 1e-12, all 2048 sampled bit pairs against the allowed outcomes
and a maximum absolute frequency difference of 0.06 per outcome.
This bound is a regression threshold. The input hash includes the mapping
and seed, while the circuit hash covers logical instructions only.

To test collection, pass `iqm_reconcile` a request with schema_version 1,
events ["queued", "running", "completed", "collect", "collect"] and
the full accepted result as receipt. Expect one delivery and one
duplicate within this trace. Use null for unsuccessful or incomplete
histories. Each synthetic trace allows at most twelve events and two
trailing collection attempts. There is no persistent job store.
The SDK requires a calibration UUID for the model, so the fixture uses
the nil UUID and reports null for actual calibration. No client instance,
account, provider service, physical sample or performance claim is involved.

## Compute the hydrogen spectrum

How does the lowest energy of H₂ change as the nuclei separate? This
original MIT fixture computes four energy levels at each permitted
distance. It uses [Qiskit Nature 0.8.0](https://pypi.org/project/qiskit-nature/0.8.0/)
(Apache-2.0) and a local CPU with CPython 3.11.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[nature-local]==0.2.0.dev41"
python -m quantum_mcp nature-example | python -m quantum_mcp nature-spectrum
python -m quantum_mcp nature-serve
```

Inspect `nature_capabilities` and `nature_example` without arguments.
Pass this object as the `request` argument of `nature_spectrum` over
MCP stdio or as the input of the CLI command.

```json
{"schema_version":1,"molecule":"H2","distance_tenths_bohr":14,"exponent_half_units":1,"particles":[1,1],"energy_unit":"hartree","mapper":"jordan_wigner"}
```

Use fixed unit charges at z = 0 and z = R. Divide the distance field
by ten to obtain R in bohr. Choose 6, 8, 10, 12, 14, 16, 18, 20, 24,
30 or 40. Divide the exponent field (1 or 2) by two to get a in
bohr⁻². Each nucleus A carries one normalized Gaussian s orbital
(2a/π)^(3/4) exp(−a |x−A|²). The integrals are computed locally.
With overlap S = exp(−aR²/2), the even and odd combinations use
normalization factors 1/√(2(1+S)) and 1/√(2(1−S)).

`ElectronicEnergy.from_raw_integrals` receives the two-body tensor
in physicists' order after the permutation (i,j,k,l) → (i,k,l,j).
`JordanWignerMapper` maps the fermionic operator onto four qubits.
The least significant bit is mode 0. Orbitals in mode order are
g alpha, u alpha, g beta and u beta. One alpha and one beta give
indices 5, 6, 9 and 10. This fixes spin projection to zero while
retaining both singlet and triplet levels. There is no tapering.

The worker checks Hermiticity and coupling to the other particle
sectors, then diagonalizes the real 4 × 4 electronic block. Each
total energy adds the nuclear repulsion 1/R exactly once. There are
no other offsets. The server independently checks the block and all
four sorted energies using the closed-form eigenvalues of the two
parity blocks with absolute tolerance 1e-9 hartree.

At 1.4 bohr the example gives a lowest electronic energy of
−1.6878701750 hartree and a total of −0.9735844608 hartree.
At 2.0 bohr the total rises to −0.92297991 hartree. The minimum
among the sampled geometries can shift when the orbital exponent
changes. These are exact diagonalizations within an illustrative
finite basis. They establish neither an experimental bond length
nor a quantum speedup. This calculation uses no shots, random
seeds, chemistry service, remote job or hardware device.

### When is H₂ lower in energy than two separated atoms?

In `nature-serve`, call `nature_binding_curve` over MCP with

```json
{"exponent_half_units":1}
```

Choose integer 1 or 2 for a = 0.5 or 1 bohr⁻². One call covers all
eleven distances. This local calculation uses the analytic parity
blocks above. To check one point with the Qiskit Nature worker, call
`nature_spectrum` at the same distance and exponent and compare its
first total energy to `total_hartree`.

For a single isolated atom in the same Gaussian basis, E(H) equals
3a/2 − 2√(2a/π) hartree. Each `delta_hartree` is the lowest electronic
energy plus 1/R minus 2 E(H). A negative value favors H₂ in this model.
The last point at 4 bohr still has a residual interaction, so the
reference uses two isolated atoms evaluated separately. Values within
1e-9 hartree of zero are marked `within_tolerance`.

For input 1, Δ changes sign between 0.8 and 1.0 bohr. The lowest
sampled point at 1.4 bohr lies 0.21682613 hartree below the atomic
threshold. For input 2 the minimum moves to 1.2 bohr. All eleven
points lie below that exponent's threshold. An empty
`sign_change_brackets_bohr` only describes the sampled range.
`grid_well_depth_hartree` is the threshold minus the minimum over
the grid. Both values depend on the basis and grid. They exclude
nuclear motion and cannot establish an experimental dissociation energy.

### Compare vibrational gaps after changing nuclear masses

In `nature-serve`, call `nature_vibrational_shift` with the example from
`nature_capabilities` under `vibration.example`.

```json
{"request":{"schema_version":1,"exponent_half_units":1,"reference_masses_me":[1800,1800],"comparison_masses_me":[3600,3600]}}
```

The masses are illustrative. Supply two numbers per pair, each between
1 and 1,000,000 electron masses, inclusive. Keep the electronic basis
fixed across the two pairs by setting `exponent_half_units` to 1 or 2.
The local calculation needs only the analytic binding curve. The Qiskit
Nature worker can check the three total energies separately.

| Nuclear masses in electron masses | Reduced mass | Level spacing in hartree | Relative to the first pair |
|---|---:|---:|---:|
| 1800, 1800 | 900 | 0.02551199 | 1 |
| 1800, 3600 | 1200 | 0.02209403 | 0.866025 |
| 3600, 3600 | 1800 | 0.01803970 | 0.707107 |

For the middle row, replace only `comparison_masses_me` with
`[1800,3600]`. Doubling one mass reduces the spacing by about 13.4%.
Doubling both reduces it by about 29.3%. Swapping the nuclei preserves it.

The tool finds the unique interior grid minimum and uses its immediate
neighbors. It reports the three distances, total energies and the local
curvature k in hartree per bohr squared. Twice the difference between
right and left slopes divided by the full distance span gives k even with
unequal steps. For masses a and b the reduced mass is μ = ab/(a+b).
In atomic units the harmonic level spacing is √(k/μ) and the zero-point
energy above the harmonic minimum is half the spacing. `gap_ratio`
divides the comparison spacing by the reference spacing.
`shift_hartree` subtracts the reference from the comparison.

The estimate uses a coarse grid and one Gaussian per atom. It neglects
anharmonicity and changes to the electronic curve due to nuclear mass.
The result describes a local model only. It cannot establish a measured
spectrum, a precise equilibrium distance or a count of bound states.

### Predict a third vibrational spacing

Do three assigned transitions in one vibrational mode have the same
spacing within their error bounds? If the spacing changes, can the first
two observations predict the third with a quadratic energy model?

Call `nature_anharmonicity` on `nature-serve`. This synthetic example is
also available in `anharmonicity.example` from `nature_capabilities`.

```json
{
  "request": {
    "schema_version": 1,
    "gaps": [
      {"lower_v": 0, "gap_hartree": 0.018, "abs_error_hartree": 0.0001},
      {"lower_v": 1, "gap_hartree": 0.016, "abs_error_hartree": 0.0001},
      {"lower_v": 2, "gap_hartree": 0.014, "abs_error_hartree": 0.0001}
    ]
  }
}
```

For the CLI, pipe the inner request object to
`python -m quantum_mcp nature-anharmonicity`. Use exactly three gaps
from v to v+1 in increasing order of the lower level v. Levels may be
skipped. Use integers 0 through 100 for v. Each spacing must be between
10⁻¹² and 1 hartree inclusive. Each absolute error must be nonnegative
and strictly smaller than its spacing. The intervals are closed bounds
on the supplied values. They carry no statistical confidence level.

| Test | Prediction from the first two gaps | Check against the third |
|---|---|---|
| Constant spacing | The first two intervals are disjoint | No common spacing is possible |
| Quadratic energy | 0.014 hartree, bounded by 0.0137 and 0.0143 | The observation spans 0.0139 to 0.0141 and fits |
| Same prediction with the third gap changed to 0.015 | Unchanged | The intervals miss by 0.0006 hartree |

For a harmonic oscillator all gaps have the same value. The harmonic
prediction is the intersection of the first two intervals. When this
intersection is empty, the prediction and its miss are both null.

The quadratic model uses E(v) = E(0) + av + bv(v−1), so gap(v) = a + 2bv.
For lower levels i, j and k, the prediction at k is the second gap plus
(k−j)/(j−i) times the difference between the second and first gaps.
The upper bound uses the highest second gap and the lowest first gap.
Reverse the endpoints for the lower bound. The nominal residual subtracts
the central prediction from the third observation. The miss measures
the distance between intervals and is zero when they overlap.

Only after prediction does the third observation constrain
`compatible_coefficient_hartree`, the interval of b consistent with all
three gaps. Each pair of intervals bounds b from the difference in gaps
divided by twice the difference in levels. For the example their
intersection is [−0.00105, −0.00095] hartree.

- `harmonic_compatible` means a constant spacing remains possible.
- `decreasing_spacing` or `increasing_spacing` gives the direction required
  within the quadratic model when constant spacing fails.
- `neither_compatible` means neither model matches all three intervals.
  The compatible coefficient interval is null.

The local calculation compares the decimal representations of parsed
numbers as fractions. Displayed endpoints are rounded. Use `status`
and `miss_hartree` to distinguish a shared endpoint from a tiny mismatch.
Nonpositive extrapolations indicate a limit of the model and cannot
represent physical spacings. This test assumes assigned lines of a single
mode and omits coupling and higher terms. It cannot identify a molecule,
prove a unique potential or determine a dissociation energy. It runs
without an electronic structure calculation or quantum hardware.

### Infer a molecular distance from rotational gaps

Can two assigned level spacings come from a molecule of one fixed length?
In `nature-serve`, call `nature_rotational_distance` with
`rotation.example` from `nature_capabilities`.

```json
{"request":{"schema_version":1,"masses_me":[2000,2000],"gaps":[{"lower_j":0,"upper_j":2,"gap_hartree":0.00075,"abs_error_hartree":0.000015},{"lower_j":2,"upper_j":4,"gap_hartree":0.00175,"abs_error_hartree":0.000014}]}}
```

For the CLI, pipe the inner request object to
`python -m quantum_mcp nature-rotational-distance`. This local calculation
uses the Python standard library and needs no electronic structure worker.

| Synthetic level pair | Nominal distance in bohr | Allowed distance in bohr |
|---|---:|---:|
| J = 0 to 2 | 2 | 1.98030 to 2.02031 |
| J = 2 to 4 | 2 | 1.99205 to 2.00805 |

The second gap constrains the distance more tightly. The intersection
`common.distance_bohr` spans 1.99205 to 2.00805 bohr. Change just the
second gap to 0.0019 hartree. The result becomes `incompatible` and
`common` is null. The two zero-based `conflict_indices` are [1, 0].
The second gap requires a larger rotational constant than the first
allows. Recheck the level assignments, error bounds and rigid-rotor
assumption before inferring a distance.

Use two fixed nuclear masses from 1 to 1,000,000 electron masses each
and 1 to 32 distinct level pairs. Levels are integers with
0 ≤ lower_j < upper_j ≤ 100. Each gap is between 1e-12 and 1 hartree,
inclusive. Its absolute error must be nonnegative and strictly smaller
than the gap. Use zero for an exact model gap. These bounds specify
the input domain. Physical plausibility depends on the molecule.

In atomic units, E(J) = B J(J+1) with B = 1/(2μR²), reduced mass
μ = ab/(a+b) and distance R. Divide each gap and its error by the
difference in J(J+1) to obtain a closed interval for B. The tool
intersects those intervals before converting the endpoints to
distances in reverse order. It uses fractions of the decimal values
of the parsed numbers for comparisons. Output bounds are rounded to
floating point. A shared endpoint counts as compatible.
`constant_shortfall_hartree` reports the positive separation of
conflicting B bounds, or zero when compatible.

The errors are hard limits without a statistical confidence level.
One gap alone constrains R but cannot test agreement between gaps.
All pairs must belong to the same rigid rotor in one vibrational
and electronic state. This model omits centrifugal distortion and
vibration–rotation coupling. It infers an effective distance from
assigned levels. It cannot identify spectral lines, establish
selection rules, predict intensities or measure an equilibrium bond length.

## Compare two encodings with OpenFermion

What happens when two electrons attract or repel each other? This
original MIT experiment uses the spinful two-site Hubbard Hamiltonian
from [OpenFermion 1.8.1](https://pypi.org/project/openfermion/1.8.1/)
(Apache-2.0). Use the local CPython 3.11 wheel directory.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[openfermion-local]==0.2.0.dev41"
python -m quantum_mcp openfermion-example | python -m quantum_mcp openfermion-spectrum
python -m quantum_mcp openfermion-serve
```

Inspect `openfermion_capabilities` and `openfermion_example` without
arguments. Pass this object as `request` to `openfermion_spectrum`
over MCP stdio or as the JSON input to the CLI.

```json
{"schema_version":1,"model":"hubbard_dimer","hopping":1,"interaction":4,"particles":[1,1],"energy_unit":"model"}
```

Choose hopping t from 0, 1 or 2 and interaction U from −4, −2, 0, 2,
4 or 8. Both use the same abstract energy unit. Each spin hops in
either direction with coefficient −t. A doubly occupied site adds U.
There is one open bond, zero field, zero chemical potential, no
particle-hole shift and no energy offset.

The worker calls `fermi_hubbard`, `jordan_wigner`, `bravyi_kitaev` and
`get_sparse_operator`. OpenFermion uses Jordan–Wigner internally for
the direct fermionic sparse matrix. The server independently applies
the returned Pauli words to all 16 occupation states, checking the
fermionic sign when a hop crosses an occupied mode. It also checks
each spectrum against the analytic levels within 1e-9 model units.

Mode 0 is the most significant bit. The order is left up, left down,
right up and right down. The selected sector has one up and one down
electron. Occupation indices 3, 6, 9 and 12 map to the same indices
under Jordan–Wigner. Bravyi–Kitaev stores n0, parity(n0,n1), n2 and
total parity, giving 2, 6, 12 and 8 in that order. The Pauli words
use qubit zero on the left. The operator digest covers both expansions.

The four sector energies are 0, U and (U ± √(U² + 16t²))/2. The full
space also includes the vacuum, two parallel-spin levels at zero,
two copies each of ±t and U ± t, and a filled state at 2U. Energies
are returned in ascending order with multiplicities.

The ground-state probability of sharing a site is the weight of
occupation states 3 and 12. It equals (1 − U/√(U² + 16t²))/2 for
nonzero couplings. At t = 1 this goes from about 85.36% at U = −4
to 14.64% at U = 4. At t = U = 0 every vector is a ground state,
so the probability is null. The result is an exact local calculation
for an ideal model. It uses no sampling, physical material data,
external chemistry services, hardware jobs or quantum advantage claim.

### Does changing spin cost less than changing charge?

In `openfermion-serve`, call `openfermion_gaps` with the same request as
the spectrum. For example, send these MCP arguments for repulsion.

```json
{"request":{"schema_version":1,"model":"hubbard_dimer","hopping":1,"interaction":4,"particles":[1,1],"energy_unit":"model"}}
```

This analytic calculation starts at half filling. Let E(N) be the
lowest energy at fixed particle number N. The one-electron and
one-hole bonding levels give E(1) = −t and E(3) = U − t. The lowest
level in the one-up, one-down sector gives E(2). The two parallel
spin states have zero energy by exclusion, fixing the triplet energy.

* `spin_gap` is the triplet energy minus E(2) at fixed particle number.
* `charge_gap` is E(3) + E(1) − 2 E(2), the energy to transfer one
  electron between two initially half-filled, independent dimers.
* `n2_ground_degeneracy` counts all two-electron ground states,
  including parallel spins. `lower_gap` compares the two costs
  within 1e-9 model units.

At t = 1 and U = 4, spin costs about 0.828427 and charge 3.656854.
With U = −4 the charge cost stays the same but spin costs 4.828427.
The next energy in a sorted list may have a different particle
number or spin. For t = 0 and U = 4, four two-electron states share
the minimum and the spin gap vanishes. These results describe a
two-site model in abstract units. They do not predict a bulk
material's band gap.

### Can cooling make electrons share a site more often?

Use `openfermion_thermal_occupancy` on `openfermion-serve`. The following
MCP arguments are in `openfermion_capabilities` under `thermal.example`.

```json
{"request":{"schema_version":1,"model":"hubbard_dimer","hopping":0,"interaction":4,"electron_count":2,"energy_unit":"model","betas":[0,0.17328679513998632,1]}}
```

Keep two electrons and allow all spin projections. Use `electron_count`
for this ensemble. A fixed spin population such as `particles: [1,1]`
would exclude two parallel-spin states. Use the hopping and interaction
choices above. Supply 1 to 101 values of inverse temperature β = 1/(k_B T)
from 0 through 1000 in inverse model energy units. Order and repeats are
preserved. Larger β means colder. Zero is the infinite-temperature limit.

At β = 0 all six states have equal weight. Two have both electrons on
one site, so the chance of sharing either site is 1/3. With hopping
turned off, the four separated states have energy zero and the two
shared configurations have energy U. At β = ln(2)/4 and U = 4 each
shared configuration carries half the weight of a separated one.
The chance of sharing falls to 1/5. At U = −4 it rises to 1/2.

Now set `hopping` to 1, keep U = 4 and use `betas` equal to `[0,1,10]`.

| β | Same site | Separate sites |
|---:|---:|---:|
| 0 | 33.33% | 66.67% |
| 1 | 6.78% | 93.22% |
| 10 | 14.63% | 85.37% |

At first the higher-energy states with strong double occupancy lose
weight. At lower temperatures the lowest singlet gains weight relative
to the three triplets. Hopping gives that singlet a nonzero chance of
sharing, while each triplet has one electron on each site.

Each row of `series` contains `beta`, `same_site_probability` and
`separate_sites_probability`. The analytic calculation weights all six
states by exp(−β(E − E_min)). The mixed singlets at the lowest and
highest energies have complementary sharing probabilities. The singlet
at U always shares. For t = U = 0 the canonical mixture stays uniform
at every β. Small probabilities can underflow to zero at large β.
This is a local equilibrium model in abstract units, without sampling,
hardware, material measurements or a temperature calibration in kelvin.

### When do two electrons reach the other site?

Use `openfermion_pair_transport` on `openfermion-serve` with the
`transport.example` arguments from `openfermion_capabilities`.

```json
{"request":{"schema_version":1,"model":"hubbard_dimer","hopping":1,"interaction":0,"particles":[1,1],"energy_unit":"model","initial":"left_pair","times":[0,0.7853981633974483,1.5707963267948966]}}
```

Prepare a spin-up electron and a spin-down electron on the left site
(occupation 1100). Let the isolated system evolve for each requested
time from that same initial state. The rows represent separate
preparations. No measurement interrupts the evolution.

With hopping 1 and zero interaction, either electron has probability
sin²(time) of reaching the right site. At time π/4 this gives a 1 in 4
chance of both arriving, a 1 in 2 chance of finding them apart and a
1 in 4 chance of both staying on the left. At π/2 both reach the right
site with certainty in this ideal model. Repeat with interaction 4 and
add π to the list of times to see how the transfer changes.

| Interaction | Time | Both left | Apart | Both right |
|---:|---:|---:|---:|---:|
| 0 | π/4 | 25.00% | 50.00% | 25.00% |
| 0 | π/2 | 0.00% | 0.00% | 100.00% |
| 4 | π/2 | 51.70% | 23.23% | 25.07% |
| 4 | π | 3.80% | 6.59% | 89.62% |

Each row in `series` gives `time`, `left_pair_probability`,
`split_probability` and `right_pair_probability`. The displayed
percentages are rounded independently. Supply 1 to 101 times between 0
and 1000, inclusive, in inverse model energy units with ℏ = 1. The
operation preserves order and duplicates. Use the coupling choices
listed above. At zero hopping both electrons stay on the left.

The analytic evolution splits the paired configurations into an odd
combination of energy U and an even combination that couples to the
separated spin singlet. The three probabilities sum to one up to
floating-point precision. Extremely small probabilities may round
to zero. This calculation describes coherent motion in an isolated
dimer. It uses no thermal bath, samples, material calibration or hardware.

## Measure correlations with QSharp

How do the two readouts change when one measurement axis turns? This
original MIT fixture uses the sparse simulator in
[Microsoft QDK 1.35.0](https://pypi.org/project/qdk/1.35.0/) (MIT).
Use CPython 3.11 with compatible local wheels. The worker disables QDK
telemetry before importing the SDK and starts an isolated Context.

```sh
python -m pip install --no-index --find-links wheels "polisplexity-quantum-mcp[qsharp-local]==0.2.0.dev41"
python -m quantum_mcp qsharp-example | python -m quantum_mcp qsharp-sample
python -m quantum_mcp qsharp-serve
```

Inspect `qsharp_capabilities` and `qsharp_example` without arguments.
Pass this object as `request` to `qsharp_sample` over MCP stdio or
send it directly to the CLI on stdin.

```json
{"schema_version":1,"state":"bell","a_pi_over_4":0,"b_pi_over_4":1,"shots":4096,"seed":131}
```

The product state is |+0⟩. A CNOT prepares the Bell state
(|00⟩ + |11⟩)/√2. Applying X to b and Z to a gives the singlet
(|01⟩ − |10⟩)/√2. Select `product`, `bell` or `singlet`.
Each angle is an integer multiple of π/4. The operation rotates each
qubit by the negative of its chosen angle about Y and measures a then
b with MResetZ. Read the two-bit words with a on the left. The receipt
contains the generated Q# source and its SHA-256, counts, theoretical
probabilities and the correlation E = 2 P(equal) − 1. Input is limited
to the three states and seven settings. The service accepts no user code.

To compute a CHSH score, run the same state four times with these
settings. QDK uses the starting seed plus the shot index. Adjacent
starting seeds would share 4095 of 4096 shot seeds. Choose an integer
in 1..131071 for each start and keep the intervals disjoint.

| Setting (a, b) | Seed | Sign |
|---|---:|---:|
| (0, 1) | 131 | + |
| (0, −1) | 4227 | + |
| (2, 1) | 8323 | + |
| (2, −1) | 12419 | − |

Invoke `qsharp_chsh` with `schema_version` 1 and the four full sample
results in a `receipts` array. The CLI equivalent is `qsharp-chsh`.
Order is immaterial. The tool verifies the four settings, programs,
counts, derived fields and seed intervals before combining signed
correlations. The expected scores are 2√2 for Bell, −2√2 for the
singlet and zero for the product state at these settings. The optional
settings (0, 0), (2, 2) and (2, 0) expose perfect correlations,
anticorrelations and asymmetric readout. They do not enter the score.

The sampler rejects impossible words and any absolute frequency error
above 0.05. This is a regression check. Receipt consistency checks do
not authenticate the producer. The comparison of |S| with 2 illustrates
the local hidden-variable bound on ideal simulated data. It provides no
experimental Bell test, hardware measurement or quantum advantage claim.
This operation uses no Azure workspace, remote compiler, QIR export or
resource estimate.

## Check QIR profiles

Two circuits can have the same output distribution and different
compilation requirements. These original MIT fixtures use Microsoft
QDK 1.35.0 and [PyQIR 0.12.9](https://pypi.org/project/pyqir/0.12.9/)
(both MIT). The `qsharp-local` extra includes both tools. With the
local package installed, start `python -m quantum_mcp qir-serve`
or pipe `python -m quantum_mcp qir-example` to
`python -m quantum_mcp qir-compile`.

Inspect `qir_capabilities` and `qir_example` without arguments.
Pass this object as the `request` argument of `qir_compile`.

```json
{"schema_version":1,"fixture":"bell","profile":"base"}
```

| Fixture | Preparation and readout | Ideal bits ab | Base | Adaptive RI |
|---|---|---|---|---|
| bell | H on a and CNOT to b | 00 or 11 | Yes | Yes |
| opposite | Bell followed by X on b | 01 or 10 | Yes | Yes |
| fixed | X on a only | 10 | Yes | Yes |
| feedback | H on a, measure a, apply X on b if a is one | 00 or 11 | No | Yes |

For feedback, the Base compiler returns the diagnostic
`Qdk.Qsc.CapabilitiesCk.UseOfDynamicBool`. The tool reports
`unsupported_profile` with no artifact. Use `adaptive_ri` to
retain that conditional branch. This choice emits the broader
`adaptive_profile` tag. Other inputs are limited to the table.

For each compiled case, PyQIR parses the generated LLVM text, verifies
the module, serializes it to bitcode and reads it back. The worker
checks the entry point, QIR version 1.0, profile, static allocation
of two qubits and two results, instruction order, operand indices
and output ordering. The receipt retains the Q# program and textual
QIR with SHA-256 digests for both texts and the bitcode.

Pass `qir_verify` a request containing `schema_version` 1 and
`receipt` equal to the complete compilation result. The CLI equivalent
is `qir-verify`. Only the two fixture choices and schema version go to
the worker. It regenerates the program locally and simulates its own
bitcode with QDK `run_qir` on CPU. It never parses or executes QIR
supplied by the caller. Verification compares all compile fields
except elapsed time. Digests check consistency. They cannot confirm authorship.

Read a before b. For each accepted combination, 4096 simulated
shots must stay within 0.05 of the expected probabilities, with
zero impossible outcomes. The seed is 132 + 4096 × (2 × fixture index +
profile index), using the table order and zero-based indices.
These checks cover the fixed examples and pinned SDK versions.
They establish no general LLVM compatibility, device acceptance,
hardware timing, cost estimate or quantum advantage.

## Estimate adder resources

This local experiment follows the [Microsoft Learn resource estimation
example](https://learn.microsoft.com/en-us/azure/quantum/qre-estimation-results).
It prepares two eight-qubit registers, rotates each qubit of the first
register and uses a ripple-carry addition. The documented case repeats
this workload eight times. A second case performs one addition.

Install the `estimator-local` extra in a fresh environment. The pinned
dependencies are Microsoft QDK 1.35.0, PyQIR 0.12.9 and pandas 2.3.3.
The worker disables QDK telemetry before import. The MIT-licensed
adapter generates its own fixed Q# source. It accepts no user programs,
provider identifiers or calibration files.

```sh
python -m pip install '.[estimator-local]'
python -m quantum_mcp estimator-capabilities
python -m quantum_mcp estimator-example | python -m quantum_mcp estimator-run
python -m quantum_mcp estimator-serve
```

Call `estimator_capabilities` and `estimator_example` without arguments.
Pass this object to `estimator_run` over MCP. For the CLI, supply the
inner object as JSON on standard input.

```json
{"request":{"schema_version":1,"repetitions":8,"measurement_ns":500}}
```

Only integer repetition counts 8 and 1 and measurement times 500 and
1000 ns are supported. The QDK application uses GateBased hardware
with a physical error rate of 0.0001 and 100 ns gate time. The search
combines SurfaceCode and RoundBasedFactory, PSSPC and LatticeSurgery
with slow-down factors 1, 1.5, 2, 3 and 4. The estimated overall
failure probability must stay at or below 0.01.

Read each point as a trade-off within this search. For eight additions
and 500 ns measurements, the six points range from 8,967 physical
qubits at 9.20 ms to 26,607 at 2.30 ms. With 1000 ns measurements,
these endpoints become 13.80 ms and 3.45 ms. For one addition, seven
points span 4,447 to 51,051 qubits. The program hash stays constant
when only measurement time changes. The model hash must change.
All 13 matched pairs show a 50% increase in estimated runtime at fixed
qubit count. This ratio applies only to the two fixtures and models.

Each receipt includes source, assumptions, hashes, version and all
points ordered by increasing `qubits`. Each `runtime_ns` is a modeled
duration in nanoseconds and `error` is an estimated probability.
Only `wall_ns` measures the local computation. There are no sampled
shots, device measurements, billing estimates or performance claims.

To check a receipt, pass `schema_version` 1 and the full result as
`receipt` in the `request` object to `estimator_verify`. The CLI
equivalent is `estimator-verify`. It rebuilds the program from the
two choices and repeats the search. Every field except positive
elapsed time must match. These checks establish reproducibility
under the pinned model. They cannot establish authorship or predict
the behavior of any particular device.

## Compare three-wire circuits

The local server uses [Qiskit Gym 0.4.2](https://pypi.org/project/qiskit-gym/0.4.2/)
and Gymnasium 1.4.0 to solve four small linear synthesis tasks on a
three-wire line. The original [Qiskit Gym MCP server](https://github.com/Qiskit/mcp-servers/tree/main/qiskit-gym-mcp-server)
can create and inspect environments. This adapter adds exact search,
fixed-wire accounting and independent replay without a trained model.
The local fixture definitions are MIT licensed. Qiskit Gym is Apache 2.0.

```sh
python -m pip install '.[gym-local]'
python -m quantum_mcp gym-capabilities
python -m quantum_mcp gym-example | python -m quantum_mcp gym-synthesize
python -m quantum_mcp gym-serve
```

Call `gym_capabilities` and `gym_example` without arguments. Send the
following arguments to `gym_synthesize` over MCP. Use only the inner
object on standard input for the CLI.

```json
{"request":{"schema_version":1,"fixture":"bridge"}}
```

Each pair below gives control and target. Both outputs must implement
the same operator on the original wires. In the truth table the index
is the input integer, the value is the output integer and wire 0 is
the least significant bit. All four allowed CX actions touch wire 1,
so depth equals CX count.

| Fixture | Logical operations | Exact CX | Basic routing | Restore order | Basic total |
|---|---|---:|---:|---:|---:|
| bridge | 0→2 | 4 | 4 | 3 | 7 |
| chain | 0→1, 1→2 | 2 | 2 | 0 | 2 |
| reverse | 2→0 | 4 | 4 | 3 | 7 |
| swap | 0→2, 2→0, 0→2 | 8 | 6 | 3 | 9 |

`LinearFunctionGym` uses the explicit uppercase basis `CX`. In action
order, the edges are 0→1, 1→0, 1→2 and 2→1. Permutation and inversion
shortcuts are disabled. Start from the inverse linear map. A classical
breadth-first search tries actions in index order until the identity
is reached. The worker replays that path and checks the operators.
A separate Boolean enumeration reaches all 168 invertible three-bit
linear maps and supplies minimum CX counts. The server also checks
the eight basis inputs and intermediate Gym states.

The conventional compiler is Qiskit 2.6.2 with the identity initial
layout, basic routing, optimization level 1 and seed 34. The receipt
preserves its pre-restoration output layout. Each adjacent exchange
to restore physical output order adds three CX gates. If an application
can relabel wires, that cost can disappear. The table applies to this
specific routing configuration and output requirement.

To replay, call `gym_verify` with a `request` containing `schema_version`
1 and the full result as `receipt`. The CLI equivalent is `gym-verify`.
Only the fixture name and version reach the fresh worker. Every field
except positive elapsed time in nanoseconds must match. This is local
classical circuit synthesis. There is no policy training or loading,
inference, hardware execution, sampling or quantum advantage claim.

## Look up a versioned Qiskit method

The offline reference covers four methods in the Qiskit 2.6.2 wheel.
Follow the source links to inspect the tagged release.

| Symbol | What to check |
|---|---|
| [QuantumCircuit.cx](https://github.com/Qiskit/qiskit/blob/2.6.2/qiskit/circuit/quantumcircuit.py#L6333) | The control argument precedes the target. |
| [QuantumCircuit.measure](https://github.com/Qiskit/qiskit/blob/2.6.2/qiskit/circuit/quantumcircuit.py#L4530) | Identify the quantum source and the classical destination. |
| [Statevector.from_instruction](https://github.com/Qiskit/qiskit/blob/2.6.2/qiskit/quantum_info/states/statevector.py#L826) | Construct the state from a circuit or instruction. |
| [Statevector.probabilities](https://github.com/Qiskit/qiskit/blob/2.6.2/qiskit/quantum_info/states/statevector.py#L597) | Select the subsystem and optional rounding. |

```sh
python -m pip install '.[docs-local]'
python -m quantum_mcp docs-capabilities
python -m quantum_mcp docs-example | python -m quantum_mcp docs-lookup
python -m quantum_mcp docs-serve
```

Call `docs_capabilities` and `docs_example` without arguments. Send
the following object to `docs_lookup` via MCP. For the CLI, send just
the inner object on standard input.

```json
{"request":{"schema_version":1,"symbol":"QuantumCircuit.cx","sdk_version":"2.6.2"}}
```

The adapter uses the search and page readers of [Qiskit Docs MCP
0.3.0](https://pypi.org/project/qiskit-docs-mcp-server/0.3.0/) with
an in-memory HTTPX transport. Each worker builds the local reference
from the SDK, checks the search response and reads the corresponding
page. The index, pages and HTTP statuses are local fixtures. The
method signature, defining module and line come from Python inspection.
The source URL identifies the pinned tag. The SHA-256 covers the
entire defining module with LF line endings. External URLs, arbitrary
imports and caller-provided files are outside this interface.

Change `sdk_version` to `1.0.0` to test a missing release. The worker
reports `version_unavailable`, local page status 404 and null reference
fields. This describes the collection only. The method may exist in
that historical release. No automatic fallback occurs. Other versions
and unknown symbols are rejected as unsupported requests.

Call `docs_verify` with a `request` containing `schema_version` 1 and
the complete result as `receipt`. The CLI uses `docs-verify`. A new
worker repeats the query and compares all fields except positive
local elapsed time in nanoseconds. Reference retrieval gives no
evidence of circuit execution or live documentation availability.

## Compare synthetic routing targets

How much does a missing link change a circuit? This local experiment
compiles each of four fixed, MIT-licensed programs on two bidirectional
graphs. Both have edges 0–1 and 1–2. Only the triangle also connects
0 and 2. The local Qiskit 2.6.2 compiler uses the H, X and CX basis,
basic routing, identity input placement, optimization level 0 and
transpiler seed 36. No account or backend name is required.

```sh
python -m quantum_mcp transpiler-capabilities
python -m quantum_mcp transpiler-example | python -m quantum_mcp transpiler-compile
python -m quantum_mcp transpiler-serve
```

Call `transpiler_capabilities` and `transpiler_example` without arguments.
Pass this object to `transpiler_compile` via MCP. The CLI uses the
inner object on standard input.

```json
{"request":{"schema_version":1,"fixture":"bell","target":"line"}}
```

| Fixture | Logical program | Line CX / depth | Triangle CX / depth |
|---|---|---|---|
| bell | H(0), CX(0,2) | 4 / 5 | 1 / 2 |
| chain | H(0), CX(0,1), CX(1,2) | 2 / 3 | 2 / 3 |
| fanout | H(0), CX(0,1), CX(0,2) | 5 / 6 | 2 / 3 |
| basis | X(2), CX(2,0) | 4 / 5 | 1 / 2 |

Select `line` or `triangle` as the target. On the line, Bell routing
adds three CX gates for a swap. The output layout is [1, 0, 2], meaning
that logical qubit 0 ends on physical wire 1. The equivalent triangle
circuit has identity placement. Both give 000 and 101 with probability
one half in logical q2 q1 q0 order. An application must retain the layout
with the OpenQASM 2 program. The file alone has no output permutation
metadata. These gate counts allow output relabeling and exclude any
extra gates to restore physical order. They are specific to this routing
configuration and carry no timing or fidelity estimate.

Receipts preserve both programs, SHA-256 of their exact UTF-8 text,
gate sequences, target edges, CX counts, depth and output placement.
The worker checks the operators with Qiskit. The server validates
connectivity and recomputes all 64 matrix entries using the listed
gates with an absolute tolerance of 1e-12. Probabilities for input
000 are rounded to 12 decimal places. These are exact-state calculations
without shots, noise or physical readout.

For `transpiler_verify`, place `schema_version` 1 and the complete
compilation result as `receipt` inside `request`. The CLI equivalent
is `transpiler-verify`. A fresh worker compiles only the named fixture.
Verification compares all fields except positive local elapsed time
in nanoseconds. Arbitrary QASM, service options and provider targets
are rejected. The local tool does not import the IBM Transpiler MCP
server. A separate offline check of that interface cannot establish
performance or equivalence of the hosted service.
