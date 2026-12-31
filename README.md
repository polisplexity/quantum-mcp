# Polisplexity Quantum MCP

Open project for letting MCP-capable clients prepare, execute and verify
reproducible quantum computing experiments alongside classical references.

Start with the [integration inventory](docs/INVENTORY.md), the first
[Qiskit/Helsinki case](cases/qiskit-helsinki/README.md) and
[the architecture proposal](docs/rfc/0001-quantum-experiment-contract.md).
See [the master record](MASTER_TEST_RECORD.md) for evidence and outstanding runs.

## Run a local circuit

The [public roadmap](https://github.com/polisplexity/quantum-mcp/issues/1)
organizes work by reproducible capability. The first integration is
[Qiskit and Aer](https://github.com/polisplexity/quantum-mcp/issues/2).
The development build accepts a list of gates on 1–8 qubits and reports
ideal probabilities, expected readout probabilities and sampled counts.

```sh
python -m quantum_mcp circuit-example | python -m quantum_mcp circuit-simulate
```

See the [installation, MCP launch and GHZ example](docs/local-circuits.md).
The circuit server runs on a local CPU. The optional
[local Runtime adapter](docs/runtime-local.md) checks the same gate lists
through SamplerV2 with Aer. The separate
[IBM Runtime task](https://github.com/polisplexity/quantum-mcp/issues/3)
tracks the original server and the scope of the earlier device experiment.

Use the [Cirq adapter](docs/local-circuits.md#compare-cirq-with-qiskit)
to run the same ideal circuit in a second simulator. Compare the full
probability tables and use a single X on wire 0 to check bit order.
The [qsim CPU profiler](docs/local-circuits.md#profile-a-qsim-circuit)
reports the first simulation, five repeated timings, vector size and
peak worker memory for the same ideal gate lists.

The [pytket compiler](docs/local-circuits.md#compile-a-circuit-with-pytket)
translates an unmeasured circuit into one of two local gate sets. Inspect
the original and translated programs and check their full unitary matrices.
The [OpenQASM 3 adapter](docs/local-circuits.md#exchange-openqasm-3-circuits)
exchanges unmeasured gate lists with Qiskit. Its examples show how to pass
one imported circuit to the compiler and two CPU simulators.
The [MQT Bench generator](docs/local-circuits.md#generate-mqt-bench-circuits)
reproduces GHZ and quantum Fourier transform circuits at two levels. Compare
their instruction counts, measurement maps and full unitary matrices.
Use the [PennyLane gradient tools](docs/local-circuits.md#differentiate-a-pennylane-circuit)
to check how changing a rotation angle affects a Pauli Z expectation.
Compare two local CPU simulators with the analytic derivative.
The [Lightning comparison](docs/local-circuits.md#check-two-rank-lightning-shifts)
recomputes six expectations in series and checks three derivatives from
two local MPI processes, each with its own complete CPU statevector.
The [Aer device checks](docs/local-circuits.md#check-which-device-aer-reports)
show how to distinguish a requested option from the device that executed
the simulation. Try the same Bell circuit with cuStateVec enabled and disabled.
The [Bell count diagnostic](docs/local-circuits.md#check-a-bell-histogram)
compares an archived local SamplerV2 result and synthetic histograms with
a fixed four-outcome reference. It separates the observed decision from
uncertainty about the underlying probabilities.
The [Bell and GHZ comparison](docs/local-circuits.md#check-archived-bell-and-ghz-trials)
checks 320 published CUDA-Q and Aer trials against an exact local CPU
reference. It preserves each original timing and its source CSV line.
The [D-Wave archive check](docs/local-circuits.md#check-archived-annealing-results)
compares 300 historical QPU reads with every possible assignment of three
small models. It reports each energy gap and preserves ties and timing data.
The [QuTiP dynamics tools](docs/local-circuits.md#simulate-dephasing-with-qutip)
show how pure dephasing affects a single qubit over time. Inspect each
Pauli expectation and compare the state purity with the analytic solution.

The [synthetic T1 example](docs/local-circuits.md#fit-a-synthetic-t1-decay)
uses Qiskit Experiments to estimate a known relaxation time and its
uncertainty from simulated counts. It requires no device or account.

The [Mitiq comparison](docs/local-circuits.md#compare-noise-mitigation-with-mitiq)
tests whether extrapolating to zero noise helps at the same shot budget.
It preserves every seed, including those with larger errors after mitigation.

The [two-site mapper](docs/local-circuits.md#encode-two-site-coverage)
converts a reachability table to a binary quadratic objective and an Ising
operator. Inspect every assignment and see how ties, overlap and penalties
affect the solution.

The [QAOA comparison](docs/local-circuits.md#compare-direct-qaoa-with-exact-coverage)
samples a one-layer circuit over the same sites. Check how often it finds
an optimum and how the most frequent feasible pair compares with the
exact answer, greedy selection and uniform sampling.

The [OR-Tools CP-SAT solver](docs/local-circuits.md#solve-two-site-coverage-with-cp-sat)
accepts the same incidence lists and scales the classical check to 64 sites.
Compare the first feasible pair with a proof of optimality. The result
also lists every optimal tie from independent enumeration.

The [HiGHS comparison](docs/local-circuits.md#check-which-origins-change-across-tied-optima)
shows which origins a decision reaches. In one synthetic table, 12
optimal pairs yield the same score but reach six different groups.
See which rows are always, sometimes or never covered across those pairs.

The [QOBLIB benchmark](docs/local-circuits.md#reproduce-two-qoblib-independent-set-benchmarks)
solves two published graphs locally. Check your own selection for conflicting
vertices or compare the solver's maximum with the published reference.
These bundled QOBLIB data have [separate attribution and terms](quantum_mcp/qoblib/NOTICE.md).

The [Urban MCP walking bridge](docs/local-circuits.md#evaluate-urban-mcp-walking-access)
compares 28 pairs of hypothetical sites in central Helsinki or Amsterdam.
Change the walking limit to see which mapped school objects are reached
by each pair. The two frozen city matrices remain outside the package.

The [OLDT Canvas export](docs/local-circuits.md#prepare-an-oldt-canvas-alternative)
turns any of those pairs into two inspectable GeoJSON points and a draft
alternative for a specified study and parent revision. It runs offline.

The [dimod coverage solver](docs/local-circuits.md#solve-pair-conflicts-with-dimod)
checks which pairs remain possible when sites conflict. It returns every
compatible pair, all tied optima and the rows each covers. The local CPU
solver needs no D-Wave account.

The [Pulser emulator](docs/local-circuits.md#emulate-rydberg-blockade-with-pulser)
shows how the distance between two neutral atoms changes their joint
excitation during two local pulses. Each probability curve is checked
against a separate calculation of the interaction.

The [local Braket AHS experiment](docs/local-circuits.md#sample-a-local-braket-ahs-register)
simulates 4,096 measurements on two or three atoms and checks every
state frequency against an independent probability calculation.
Physical QuEra execution remains unverified.

The [Perceval experiment](docs/local-circuits.md#simulate-two-photon-interference-with-perceval)
compares two-photon interference with analytic predictions and keeps
the total number of simulated events separate from those selected by
the output filter.

The [Braket circuit experiment](docs/local-circuits.md#verify-local-braket-gate-tasks)
returns ideal probabilities and the native local task artifact.
A separate offline replay checks what a client can collect after
completion, interruption, expiry or failure.

The [Azure Quantum fixture](docs/local-circuits.md#check-azure-quantum-jobs-offline)
uses the SDK to encode an IonQ program and interpret a simulated
result in memory. Change the readout order or select a subset of
wires and check the resulting distribution. Qiskit runs locally.

The [native IonQ gate experiment](docs/local-circuits.md#simulate-native-ionq-gates-locally)
shows how changing an MS angle or the phase of a second GPI2 gate
changes the final state. It checks complex amplitudes as well as
probabilities using the local Qiskit simulator.

The [offline Quantinuum H2 experiment](docs/local-circuits.md#compile-for-quantinuum-h2-and-emulate-locally)
compares three compiler levels, verifies the full circuit transformation
and samples the result on a local PECOS emulator.

The [Rigetti pyQuil experiment](docs/local-circuits.md#simulate-teleportation-with-pyquil)
uses two intermediate measurements to decide how to correct a receiver
qubit. Compare the measured branches with and without each correction.

The [IQM placement experiment](docs/local-circuits.md#check-gate-placement-with-iqm)
checks which pairs on a synthetic three-qubit line can support a circuit.
Only accepted placements reach the local ideal simulator.

The [Qiskit Nature experiment](docs/local-circuits.md#compute-the-hydrogen-spectrum)
maps H₂ to four qubits and computes four energy levels. Vary the bond
length and orbital width to see how the finite basis affects the result.

The [OpenFermion dimer](docs/local-circuits.md#compare-two-encodings-with-openfermion)
shows how attraction and repulsion affect the probability of finding two
electrons on one site. Inspect two distinct Pauli expansions of the same
operator and compare all their energy levels.

The [Q# correlation experiment](docs/local-circuits.md#measure-correlations-with-qsharp)
simulates pairs of qubits with Microsoft QDK. Change both measurement
axes, compare the same and opposite bits and combine four settings
into a CHSH score.

The [QIR profile experiment](docs/local-circuits.md#check-qir-profiles)
shows why a final measurement and a measurement that controls a later
gate require different compiler capabilities. Rebuild a receipt and
simulate the regenerated bitcode on a local CPU.

The [resource estimator](docs/local-circuits.md#estimate-adder-resources)
uses Microsoft QDK to explore a trade-off between physical qubits
and execution time. Compare two assumed measurement times on the same
eight-bit adder and reproduce a complete set of estimates offline.

The [Qiskit Gym benchmark](docs/local-circuits.md#compare-three-wire-circuits)
finds the fewest adjacent CX gates for four three-wire circuits. It
compares them with basic Qiskit routing and separates the cost of
restoring the original order of the output wires.

The [offline API reference](docs/local-circuits.md#look-up-a-versioned-qiskit-method)
checks four Qiskit method signatures against the installed release and
links directly to the matching source. An unavailable historical
version produces a separate result with no substituted documentation.

The [local routing comparison](docs/local-circuits.md#compare-synthetic-routing-targets)
compiles four three-qubit programs on a line and a triangle, preserves
the output mapping and checks every column of the resulting operator.
It uses the local Qiskit compiler. Hosted transpiler equivalence remains
unverified.

## What an agent can reproduce

| Scope | Interface and evidence |
| --- | --- |
| [Prepare and measure a two-qubit circuit](cases/qiskit-helsinki/README.md#part-1-reuse-qiskit-and-prove-the-circuit-path) | The pilot uses the original Qiskit MCP for circuit preparation and a local Aer fixture for ideal and noisy sampling. The [saved run](cases/qiskit-helsinki/evidence/bell-20261122.json) compares both routes with direct execution under matching seeds. |
| [Run a constrained optimization experiment](docs/local-package.md) | The standalone server below exposes seven operations for a single two-site benchmark, including a fixed local QAOA comparison. |
| [Inspect a historical device run](cases/qiskit-helsinki/WALKING.md) | A separate five-qubit experiment sampled pre-scored pairs. The standalone server has no provider submission tool. |

The 44 inventory entries include applications, dependencies and research
options. Each additional integration needs its own inputs, native reference,
reproduction instructions and checked MCP results.

## Two-site benchmark

The [local Python package, CLI and stdio server](docs/local-package.md)
accept a user-supplied distance matrix. The default decision method is exact
enumeration. The optional [direct QAOA comparison](docs/direct-protocol.md)
uses the local Aer simulator and a fixed synthetic training record.

Create an [offline coverage report](docs/local-package.md#export-an-offline-report)
with `quantum-mcp example | quantum-mcp export solve decision`. Open
`decision/report.html` to inspect every pair and the origins it can reach.
The same folder contains the JSON summary and a replayable receipt.

The **0.1.0rc2** two-site case adds [distance and pair comparisons](docs/local-package.md#compare-distance-limits-or-two-pairs)
and imports
[UTF-8 distance tables](docs/local-package.md#import-a-distance-table).
Try the [synthetic CSV](examples/coverage-demo.csv). At 500 metres, two
optimal pairs cover six origins each and differ on which schools they reach.

The first path composes the native Qiskit MCP, Qiskit SDK and Aer. The
urban benchmark joins a Helsinki walking network and a small site-selection
instance to a classical exact reference. Circuit, annealing, analog and
photonic experiments have distinct inputs and execution semantics.

## Current stage

The first local release candidate for this case is `0.1.0rc1`. Its server also accepts
version 1 JSON requests produced by the newer CSV converter.
The [offline installation guide](docs/local-package.md#run-locally)
describes the Windows x86-64 kit and its CPython 3.11 environment.
The technology inventory remains a research catalog.

The original Qiskit MCP prepared a Bell
circuit over stdio and the Aer fixture MCP produced the same ideal and noisy
samples as the direct reference with matched seeds. The
[two-city walking experiment](cases/qiskit-helsinki/WALKING.md) connects Urban MCP
to a five-qubit pair-index circuit on Aer and IBM Quantum. It samples classically
scored alternatives. It does not establish quantum advantage.
The catalog verifier needs Python 3.10 or later and the standard library.

```sh
python tools/validate_inventory.py
```

Original project material is offered under [MIT](LICENSE). See
[how to contribute](CONTRIBUTING.md).
