# Polisplexity Quantum MCP integration inventory

Edition 2026-12-16 · 44 entries.

Generated from [the source registry](../registry/tools.json).
The catalog includes deployment targets, connectors, dependencies,
reference tools and workloads. Each entry describes a proposed test.
See the [master record](../MASTER_TEST_RECORD.md) for observed results.
Verification applies to the recorded cases and execution modes only.
The [public roadmap](https://github.com/polisplexity/quantum-mcp/issues/1)
tracks open integrations, independent review and remaining checks.

Decisions: pilot (first case), evaluate (near-term candidate), alternate
(substitute), dependency (used inside another tool), reference (human
or benchmark reference), research (later experiment).

## Contents

- [Qiskit MCP Server](#qiskit-mcp) — Qiskit ecosystem
- [Qiskit SDK](#qiskit-sdk) — Qiskit ecosystem
- [Qiskit Aer](#qiskit-aer) — Qiskit ecosystem
- [Qiskit IBM Runtime MCP](#qiskit-runtime-mcp) — Qiskit ecosystem
- [Qiskit IBM Transpiler MCP](#qiskit-transpiler-mcp) — Qiskit ecosystem
- [Qiskit Docs MCP](#qiskit-docs-mcp) — Qiskit ecosystem
- [Qiskit Gym MCP](#qiskit-gym-mcp) — Qiskit ecosystem
- [Qiskit Optimization Mapper](#qiskit-opt-mapper) — Optimization and validation
- [QAOA with Qiskit](#qaoa) — Optimization and validation
- [Classical exact enumeration](#exact-baseline) — Optimization and validation
- [OR-Tools CP-SAT](#or-tools) — Optimization and validation
- [HiGHS](#highs) — Optimization and validation
- [QOBLIB](#qoblib) — Optimization and validation
- [Urban MCP walking accessibility](#urban-walking) — Applications
- [OLDT Canvas](#oldt-canvas) — Applications
- [Google Cirq](#cirq) — Circuit SDKs and simulation
- [Google qsim](#qsim) — Circuit SDKs and simulation
- [PennyLane](#pennylane) — Circuit SDKs and simulation
- [PennyLane Lightning](#lightning) — Circuit SDKs and simulation
- [NVIDIA CUDA-Q](#cuda-q) — Circuit SDKs and simulation
- [NVIDIA cuQuantum](#cuquantum) — Circuit SDKs and simulation
- [QuTiP](#qutip) — Circuit SDKs and simulation
- [pytket](#pytket) — Circuit SDKs and simulation
- [Amazon Braket](#braket) — Physical and hosted execution
- [Azure Quantum](#azure-quantum) — Physical and hosted execution
- [IonQ](#ionq) — Physical and hosted execution
- [Quantinuum Nexus](#quantinuum) — Physical and hosted execution
- [Rigetti pyQuil and QCS](#rigetti) — Physical and hosted execution
- [IQM Client](#iqm) — Physical and hosted execution
- [D-Wave dimod](#dwave-dimod) — Annealing and hybrid optimization
- [D-Wave Leap](#dwave-leap) — Annealing and hybrid optimization
- [Pasqal Pulser](#pasqal-pulser) — Analog and photonic computing
- [QuEra via Braket AHS](#quera-ahs) — Analog and photonic computing
- [Quandela Perceval](#perceval) — Analog and photonic computing
- [OpenQASM 3](#openqasm) — Interchange and assurance
- [Quantum Intermediate Representation](#qir) — Interchange and assurance
- [Mitiq](#mitiq) — Interchange and assurance
- [Microsoft Quantum Resource Estimator](#resource-estimator) — Interchange and assurance
- [Polisplexity HPC simulation dispatch](#hpc-simulator-bridge) — Applications
- [Qiskit Experiments](#qiskit-experiments) — Interchange and assurance
- [Qiskit Nature](#qiskit-nature) — Scientific applications
- [OpenFermion](#openfermion) — Scientific applications
- [Microsoft QDK and Q#](#qsharp) — Circuit SDKs and simulation
- [MQT Bench](#mqt-bench) — Interchange and assurance

<a id="qiskit-mcp"></a>
## Qiskit MCP Server

**Family** — Qiskit ecosystem. **Decision** — pilot. **Status** — mcp-verified.

- **Upstream interface** — Upstream MCP for circuit construction, transpilation and QASM/QPY export
- **Reuse** — Preserve upstream schemas, circuit references and serialization.
- **Build** — Add a supported tool profile and bind circuit IDs and inputs to experiment manifests.
- **Acceptance test** — Discover the tools in a fresh workspace, create and transpile a Bell circuit, export it, and compare with direct SDK usage. Check bad input and unsupported instructions.
- **Sources** — [Upstream source 1](https://raw.githubusercontent.com/Qiskit/mcp-servers/main/qiskit-mcp-server/README.md)

<a id="qiskit-sdk"></a>
## Qiskit SDK

**Family** — Qiskit ecosystem. **Decision** — pilot. **Status** — mcp-verified.

- **Upstream interface** — QuantumCircuit, transpiler, Statevector and result schemas
- **Reuse** — Use the SDK for the direct reference calculation and compiled-circuit validation.
- **Build** — Pin SDK, target, seeds and classical-register decoding.
- **Acceptance test** — Check analytic Bell probabilities, circuit equivalence up to global phase where applicable and preservation of register order.
- **Sources** — [Upstream source 1](https://docs.quantum.ibm.com/api/qiskit)

<a id="qiskit-aer"></a>
## Qiskit Aer

**Family** — Qiskit ecosystem. **Decision** — pilot. **Status** — mcp-verified.

- **Upstream interface** — AerSimulator for ideal, noisy and selected GPU simulation modes
- **Reuse** — Reuse native simulation methods, noise models and backend metadata.
- **Build** — Expose a narrow executor with recorded method, seed, shots and limits, and route its results back to the circuit record.
- **Acceptance test** — Compare exact ideal probabilities and seeded counts across direct and MCP runs. Run a separate noise-model fixture and verify its expected effect.
- **Sources** — [Upstream source 1](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.AerSimulator.html)

<a id="qiskit-runtime-mcp"></a>
## Qiskit IBM Runtime MCP

**Family** — Qiskit ecosystem. **Decision** — evaluate. **Status** — mcp-verified.

- **Upstream interface** — Upstream MCP with hardware discovery, primitives and jobs
- **Reuse** — Use original fake coupling maps and circuit resources offline. Keep hosted primitives and live job operations separate.
- **Build** — Bind local SamplerV2 to Aer. Check its archived Bell counts and synthetic boundaries against a fixed 1,024-shot budget and report uncertainty. Physical Bell execution remains unverified.
- **Acceptance test** — Prove the local-testing path first. Later verify an authorized Bell run, native metadata and statistical checks with capped shots.
- **Sources** — [Upstream source 1](https://github.com/Qiskit/mcp-servers/blob/main/qiskit-ibm-runtime-mcp-server/README.md), [Upstream source 2](https://quantum.cloud.ibm.com/docs/en/guides/local-testing-mode)

<a id="qiskit-transpiler-mcp"></a>
## Qiskit IBM Transpiler MCP

**Family** — Qiskit ecosystem. **Decision** — alternate. **Status** — candidate.

- **Upstream interface** — Upstream transpiler service MCP
- **Reuse** — Test IBM Transpiler MCP 0.4.1 validation and QPY handling with local substitutes. Use Qiskit 2.6.2 directly on synthetic targets.
- **Build** — Record source and compiled hashes, topology, wire layout, depth, CX count and operator equivalence. Hosted comparison remains pending.
- **Acceptance test** — Compile the same fixture locally and through the service. Check target compatibility, numerical equivalence and unsupported-target errors.
- **Sources** — [Upstream source 1](https://github.com/Qiskit/mcp-servers/tree/main/qiskit-ibm-transpiler-mcp-server), [Upstream source 2](https://pypi.org/project/qiskit-ibm-transpiler-mcp-server/0.4.1/)

<a id="qiskit-docs-mcp"></a>
## Qiskit Docs MCP

**Family** — Qiskit ecosystem. **Decision** — reference. **Status** — mcp-verified.

- **Upstream interface** — Read-only documentation MCP
- **Reuse** — Use Qiskit Docs MCP 0.3.0 search and page readers with an in-memory index of four Qiskit 2.6.2 methods.
- **Build** — Check the installed module against the pinned wheel and tagged source. Preserve signatures, lines and SHA-256 separately from execution.
- **Acceptance test** — Retrieve four methods and require an explicit miss for each 1.0.0 request without substituting current documentation. Exercise the original server with and without a sitemap.
- **Sources** — [Upstream source 1](https://github.com/Qiskit/mcp-servers/tree/main/qiskit-docs-mcp-server), [Upstream source 2](https://pypi.org/project/qiskit-docs-mcp-server/0.3.0/), [Upstream source 3](https://github.com/Qiskit/qiskit/tree/2.6.2)

<a id="qiskit-gym-mcp"></a>
## Qiskit Gym MCP

**Family** — Qiskit ecosystem. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Community MCP for learning-based synthesis and routing
- **Reuse** — Use Qiskit Gym MCP 0.4.2 for local environment management and LinearFunctionGym 0.4.2 for exact search on a three-wire line.
- **Build** — Replay four CX targets, verify the operators and account for restoring wire order after basic Qiskit routing. No policy training or loading.
- **Acceptance test** — Compare all eight inputs per target and confirm minimum CX counts by independent enumeration of 168 linear maps. Reject altered paths, costs and layouts.
- **Sources** — [Upstream source 1](https://github.com/Qiskit/mcp-servers/tree/main/qiskit-gym-mcp-server), [Upstream source 2](https://pypi.org/project/qiskit-gym/0.4.2/), [Upstream source 3](https://pypi.org/project/qiskit-gym-mcp-server/0.4.2/)

<a id="qiskit-opt-mapper"></a>
## Qiskit Optimization Mapper

**Family** — Optimization and validation. **Decision** — pilot. **Status** — mcp-verified.

- **Upstream interface** — QUBO/Ising converters for supported formulations
- **Reuse** — Use Qiskit add-on Optimization Mapper 0.1.0 for binary equality conversion, decoding and Ising translation.
- **Build** — Map one bit per site, preserve the penalty and offset and compare all energies with unique coverage for feasible pairs.
- **Acceptance test** — Compare every feasible small assignment against a direct original-objective evaluator; include failed cardinality and overlap fixtures.
- **Sources** — [Upstream source 1](https://github.com/Qiskit/qiskit-opt-mapper), [Upstream source 2](https://pypi.org/project/qiskit-addon-opt-mapper/0.1.0/)

<a id="qaoa"></a>
## QAOA with Qiskit

**Family** — Optimization and validation. **Decision** — pilot. **Status** — mcp-verified.

- **Upstream interface** — QAOA ansatz, classical optimizer and sampler
- **Reuse** — Reuse the frozen direct-site QAOA circuit and seeded Aer CPU simulator. Compare with Qiskit's one-layer qaoa_ansatz.
- **Build** — Accept mapper incidence tables, verify all probabilities and counts, and report all-shot rates, tied modal gaps and timings.
- **Acceptance test** — Compare fixed-seed runs to the exact optimum. Report objective gap, feasible and optimal sampling rates, shots and full time.
- **Sources** — [Upstream source 1](https://quantum.cloud.ibm.com/docs/en/tutorials/quantum-approximate-optimization-algorithm)

<a id="exact-baseline"></a>
## Classical exact enumeration

**Family** — Optimization and validation. **Decision** — pilot. **Status** — mcp-verified.

- **Upstream interface** — Python combinations and exact scoring of the original objective
- **Reuse** — Use Python combinations and the existing set-union solver with versioned distance matrices.
- **Build** — Compare every pair and optimal tie with independent row scoring. Contrast normal coverage with the minimum retained if either selected site closes. Allocate unit demands at two sites with capacity limits.
- **Acceptance test** — Verify all 28 choices for two sites out of eight. Check inclusive thresholds, unreachable origins, both closure losses, repeated rows and all tied optima against independent scoring. Compare feasible assignments with exhaustive allocations and maximum flow.
- **Sources** — [Upstream source 1](https://docs.python.org/3/library/itertools.html#itertools.combinations)

<a id="or-tools"></a>
## OR-Tools CP-SAT

**Family** — Optimization and validation. **Decision** — evaluate. **Status** — mcp-verified.

- **Upstream interface** — OR-Tools 9.15.6755 CpModel, CpSolver, Boolean variables and objective bounds.
- **Reuse** — Maximize distinct origins reached by two sites with one local CP-SAT worker.
- **Build** — Expose first-solution and proof modes, solver status, time and bounds. Independently enumerate every tied optimum. Compare closures, capacity and minimum zone coverage. Assign limited places to maximize the share served in the least served zone. Find the shortest trip limit at which two sites can serve everyone.
- **Acceptance test** — Check eight small tables against exhaustive coverage. Reject false proofs and invalid bounds. On 32 sites distinguish the first feasible pair from the proven optimum across 496 pairs. For zones of seven and two origins verify the switch from seven covered with one zone at zero to six with a minimum share of 4/7. On six rows with capacities of 1, 2 and 3, verify the switch from 1/4 to 3/4 served in the worst zone. With two places per site verify that four origins fit in four minutes but only three fit in three minutes. Check ties, zero times and impossible trips.
- **Sources** — [Upstream source 1](https://developers.google.com/optimization/cp/cp_solver/), [Upstream source 2](https://pypi.org/project/ortools/9.15.6755/)

<a id="highs"></a>
## HiGHS

**Family** — Optimization and validation. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — HiGHS 1.13.1 via highspy, binary variables, MIP status, tolerances and dual bound.
- **Reuse** — Prove maximum coverage for exactly two sites with the native HiGHS model on one CPU thread.
- **Build** — Verify raw decisions, bounds and objective. Report which origins change across all tied optima.
- **Acceptance test** — Match nine exact objectives and admissible ties with enumeration and CP-SAT. Reject fractional assignments, false bounds and changed reach even at equal score.
- **Sources** — [Upstream source 1](https://highs.dev/), [Upstream source 2](https://pypi.org/project/highspy/1.13.1/), [Upstream source 3](https://ergo-code.github.io/HiGHS/dev/interfaces/python/)

<a id="qoblib"></a>
## QOBLIB

**Family** — Optimization and validation. **Decision** — evaluate. **Status** — mcp-verified.

- **Upstream interface** — QOBLIB class 07, DIMACS graphs and one-based reference solutions, revision 55384509a610f040bea517a6c16079ce5c4edf0d.
- **Reuse** — Use the two original Johnson instances and their published reference sets with CC BY 4.0 attribution.
- **Build** — Check graph and solution hashes, solve with CP-SAT and report the observed proof separately from the reference. Check arbitrary vertex selections on these graphs.
- **Acceptance test** — Reproduce optimum sizes 7 and 5. Check witnesses against all edges, accept optimal ties and cross-check with minimum vertex cover in HiGHS.
- **Sources** — [Upstream source 1](https://github.com/ZIB-AOPT/QOBLIB), [Upstream source 2](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/07-independentset)

<a id="urban-walking"></a>
## Urban MCP walking accessibility

**Family** — Applications. **Decision** — pilot. **Status** — mcp-verified.

- **Upstream interface** — Urban MCP two-city walking engine, OSMnx 2.1.1 and 10 November 2026 ODbL snapshots.
- **Reuse** — Use Helsinki and Amsterdam networks, school IDs, nearest-node rules and the existing walking_site_matrix extension.
- **Build** — Authenticate each matrix, compare 28 hypothetical pairs at a configurable walking threshold and retain school IDs and attribution.
- **Acceptance test** — Compare all school-to-site distances and nulls with forward routing, check OSMnx paths, direction controls, exact thresholds, IDs and attribution.
- **Sources** — [Upstream source 1](https://github.com/polisplexity/urban-mcp/tree/31e553ebd8b882e5596084126a58716fb3d219d3/cases/two-city-walking), [Upstream source 2](https://www.openstreetmap.org/copyright)

<a id="oldt-canvas"></a>
## OLDT Canvas

**Family** — Applications. **Decision** — evaluate. **Status** — mcp-verified.

- **Upstream interface** — Versioned studies and scenario results
- **Reuse** — Use OLDT Canvas 1.0.0 createAlternative, revision, exchange and native scene model in an in-memory test Twin.
- **Build** — Export a pinned walking pair as two proposed GeoJSON points and an additive Canvas request, bound to a study and parent UUID. Offline only.
- **Acceptance test** — Open eight alternatives in the native scene model. Check site IDs, coordinates, parent checksum, revision, event replay and unchanged baselines. SQL storage is simulated. Browser UI and PostGIS remain untested.
- **Sources** — [Upstream source 1](https://polisplexity.tech/products/open-local-digital-twin)

<a id="cirq"></a>
## Google Cirq

**Family** — Circuit SDKs and simulation. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — Cirq circuits, simulator and devices
- **Reuse** — Use cirq-core 1.6.1 on CPU with LineQubit, Simulator and terminal measurement.
- **Build** — Expose the 12 ideal v1 gates over MCP with key meas and qubit zero on the right. Device routing and noise remain outside this check.
- **Acceptance test** — Compare ideal probabilities for equivalent circuits and reject unsupported gates explicitly.
- **Sources** — [Upstream source 1](https://quantumai.google/cirq), [Upstream source 2](https://github.com/quantumlib/Cirq/tree/v1.6.1/cirq-core)

<a id="qsim"></a>
## Google qsim

**Family** — Circuit SDKs and simulation. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Cirq-compatible state-vector simulator
- **Reuse** — Use qsimcirq 0.22.1 with the Cirq 1.6.1 gate mapping, one qsim CPU thread and a separate seeded sampling run.
- **Build** — Report first and repeated statevector calls, output bytes and worker peak memory for ideal circuits on 1–8 qubits. GPU execution is untested.
- **Acceptance test** — Compare probabilities with Cirq and record time and memory as qubits or circuit counts grow.
- **Sources** — [Upstream source 1](https://quantumai.google/qsim), [Upstream source 2](https://github.com/quantumlib/qsim/tree/v0.22.1/qsimcirq)

<a id="pennylane"></a>
## PennyLane

**Family** — Circuit SDKs and simulation. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — QNodes, devices and hybrid differentiation
- **Reuse** — Use PennyLane 0.45.1 QNodes and Autograd 1.8.0 with parameter shift on default.qubit and lightning.qubit.
- **Build** — Check one or two RY angles, a Z expectation and ordered first derivatives against analytic formulas. CPU complex128 without sampling.
- **Acceptance test** — Check one expectation and gradient against analytic or finite-difference results, then compare direct and MCP paths.
- **Sources** — [Upstream source 1](https://docs.pennylane.ai/en/stable/), [Upstream source 2](https://pypi.org/project/pennylane/0.45.1/)

<a id="lightning"></a>
## PennyLane Lightning

**Family** — Circuit SDKs and simulation. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — CPU, GPU and tensor simulator devices; supported MPI modes
- **Reuse** — Use Lightning 0.45.0 lightning.qubit with one complete complex128 CPU state per rank and mpi4py 4.1.2 to exchange independent parameter shifts.
- **Build** — Check six collected shifts and three gradients against serial Lightning and analytic values over MCP. Two local Intel MPI ranks split tasks. GPU and native statevector partitioning remain untested.
- **Acceptance test** — Compare CPU results with a permitted GPU or MPI path and record precision and any approximation.
- **Sources** — [Upstream source 1](https://docs.pennylane.ai/projects/lightning/en/stable/index.html), [Upstream source 2](https://pypi.org/project/mpi4py/4.1.2/), [Upstream source 3](https://pypi.org/project/impi-rt/2021.19.3/)

<a id="cuda-q"></a>
## NVIDIA CUDA-Q

**Family** — Circuit SDKs and simulation. **Decision** — evaluate. **Status** — candidate.

- **Upstream interface** — Circuit kernels and simulation and physical targets
- **Reuse** — Compare published qpp-cpu and NVIDIA target frequencies from Zenodo 21189705 with exact Bell and GHZ controls in Aer.
- **Build** — Replay the historical counts and original timings through MCP. Live CPU/GPU comparisons, a common rotation fixture and independent execution-device evidence remain pending.
- **Acceptance test** — Compare Bell and parameterized fixtures across supported CPU/GPU paths before testing authorized distributed execution.
- **Sources** — [Upstream source 1](https://nvidia.github.io/cuda-quantum/latest/using/backends/simulators.html), [Upstream source 2](https://doi.org/10.5281/zenodo.21189705)

<a id="cuquantum"></a>
## NVIDIA cuQuantum

**Family** — Circuit SDKs and simulation. **Decision** — dependency. **Status** — candidate.

- **Upstream interface** — cuStateVec and cuTensorNet
- **Reuse** — Collect available devices and actual execution metadata from Aer 0.18.4 with cuStateVec_enable disabled and enabled.
- **Build** — Compare CPU records against exact probabilities and distinguish missing devices from CPU fallback. Actual cuQuantum execution and its library version remain unverified.
- **Acceptance test** — Verify that the parent simulator identifies its mode and agrees with a known CPU reference within tolerance.
- **Sources** — [Upstream source 1](https://docs.nvidia.com/cuda/cuquantum/latest/), [Upstream source 2](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.AerSimulator.html)

<a id="qutip"></a>
## QuTiP

**Family** — Circuit SDKs and simulation. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Quantum dynamics and open-system solvers
- **Reuse** — Use QuTiP 5.3.0 mesolve for Ramsey dephasing, midpoint Hahn echo, one-way energy relaxation, driven Rabi oscillations and finite linear frequency sweeps. Use Qobj.expm and Z projectors for a repeatedly measured pulse. Propagate energy and coherence at compatible T1 and T2 bounds with a Liouvillian matrix exponential. Model a random sign in a joint density matrix with a bit-flip jump on the classical sign register. Use sesolve for the outward and return propagators with a drive-free hold at fixed detuning. Use sesolve for a two-level emitter coupled to a lossless cavity. Use mesolve with one collapse operator to model photon output. Use steadystate and coherence_function_g2 for a continuously pumped emitter. Use mesolve to track emission counts until the second photon. Use a separate absorbing state for the first detected photon, with a reset for each missed emission. Use Qobj.expm and expect to reconstruct both normalized Ramsey quadratures. Use mesolve and steadystate for two-level equilibration under upward and downward jumps. Use Pauli operators, expect and Qobj.eigenenergies to check a one-qubit linear inversion. Use Qobj.eigenstates and projectors for minimum-error discrimination of two qubit preparations. Evaluate all four corrected swap outcomes at each possible arrival of a second link. Use the same propagator at every possible waiting time between two independent first arrivals. Reuse the corrected end states after independent source restarts. Propagate a stored Bell mixture with one local dephasing operator and measure the partial transpose spectrum. Project the signal and sender qubits onto each Bell state and apply conditional Pauli corrections to the receiver. Apply two local CNOTs to identical independent Bell mixtures and project both targets in Z. Project the middle qubits onto Bell states, trace them out and use partial transpose to measure end-pair negativity. Evaluate Bell projectors on the Pauli product expansion from two-qubit counts. Use the QuTiP steady state and Liouvillian for the connected dipole spectrum. Propagate the unnormalized no-jump state with Qobj.expm at the inferred lifetime and its bounds. Evaluate position and momentum variances in vacuum and illustrative squeezed states. Use thermal populations and ladder operators for paired first-sideband strengths. Evaluate the Wigner function of Fock mixtures at the phase-space origin. Check photon histogram moments using the QuTiP number operator. Use QuTiP Gibbs operators and mean energies at each corner of a two-level Otto cycle. Rotate a qubit with Qobj.expm and check both density spectra with eigenenergies. Propagate separate two-time and three-time Z measurement schedules using QuTiP projectors. Propagate a one-excitation ket on three resonant sites with Qobj.expm. Evolve a four-site diamond and an open arm with the same link strength. Evolve six Pauli inputs under three-qubit exchange and trace out the first two sites with QuTiP. Evolve a three-site chain with sine and cosine exchange pulses in both orders. Model irreversible middle-site loss during pulsed excitation transfer. Find the shortest listed pulse meeting arrival and loss targets.
- **Build** — Check X, Y, Z, purity and trace for Ramsey. Classify T1 and T2 intervals and bound pure dephasing under exponential relaxation. Compare signed Ramsey and echo signals and contrast across static offsets. Find the sampled duration with the largest gain in contrast from a midpoint pulse under symmetric telegraph detuning. Predict level populations and distinguish T1, half-life and the first grid point at or below half. Find the first excitation maximum and its height under a detuned constant pulse. Track both populations and signed X and Y during a sweep across resonance. Select a wait between opposite sweeps and compare coherent excitation with a fully dephased control. Predict photon transfer, return, coherence and entanglement with one initial excitation. Estimate the probability of emission through one port by a deadline and in each observation interval. Compare conditional and steady photon flux and find the delay at half recovery. Select the supplied duration with the highest probability of one photon and report the risk of additional emissions. Estimate the fraction of positive detector windows due only to background. Infer all signed fields in a closed range from one Ramsey phase and optionally filter them with a second observation. Infer the temperature compatible with a known energy gap and two transition rates. Distinguish zero and infinite temperature limits from inversion. Reconstruct a density matrix from three Pauli count pairs and check whether simultaneous finite-shot intervals admit a physical state. Choose a single-copy measurement or a constant guess and quantify the improvement over prior information alone. Estimate the probability that a second link arrives in time to entangle the endpoints. For simultaneous starts, distinguish ties, which side waits, missed deadlines and entangled endpoints. Compare every fixed discard limit at one deadline, including the gain in entanglement probability, restarts and source attempts. Determine when a stored pair loses entanglement and whether a sampled time reaches that boundary. Predict which of six Pauli eigenstates survive teleportation with a mixed Bell resource and report the mean and worst fidelity. Report the probability of keeping one pair per attempt, yield per input pair and conditional Phi+ fidelity after one bilateral parity check. Predict corrected and discarded outcomes for an ideal entanglement swap between independent Bell mixtures. Bound Phi+ fidelity and test whether the observed parities support an entanglement claim. Resolve fluorescence sidebands on a frequency grid and separate elastic and inelastic flux. Estimate radiative lifetime from binned photon arrivals, counting trials that outlast the observation window. Estimate homodyne noise reduction in decibels from two Gaussian sample variances with a two-sided F interval. Infer mean phonon occupation and ground-state probability with simultaneous binomial bounds from matched red and blue sidebands. Bound the Wigner function at the origin from single-mode parity counts, retaining unclassified trials. Estimate the Fano factor for number-resolved pulses with simultaneous bounds for known finite support. Determine whether a qubit delivers work or cools a bath and return heat and work by stroke in joules. Find the maximum work available from a specified qubit under unitary control and return a rotation to its passive state. Distinguish a final zero from an all-zero measurement history and compare with an uninterrupted pulse. Compute Leggett-Garg correlations for each pair and compare with the marginals of one three-readout control. Find the ideal arrival ceiling and compare it with sampled site probabilities and signed amplitudes on a three-site chain. Compare coherent arrival at the opposite site with a single path and distinguish cancellation at all times from a missed peak. Measure receiver fidelity with and without a final Z gate against the signed arrival amplitude. Compare final arrival and peak middle-site population across pulse orders using a rotating-frame solution. Distinguish cumulative loss from population left on the chain and compare with ideal arrival. Test both orders at each supplied duration and explain rejected options.
- **Acceptance test** — Compare with analytic solutions and independent Bloch propagation for echo. Check refocusing with and without irreversible dephasing. Check closed T1 and T2 intervals against the physical limit, adjacent floats and independent exponential decays. Compare switching noise against conditional spin propagation, including equal jump rate and detuning, no switches and zero detuning. Verify population conservation, zero decay, off-grid and out-of-window crossings in microseconds. Cross-check driven populations and peak times for resonant, detuned and zero drives. Compare fast and slow sweeps against direct state evolution. Recover resonant inversion at zero span. For two passages, compare both return populations against independent density propagation and require a flat dephased control, half-period sign reversal and no excitation without drive. Check excitation conservation, detuning sign, reduced purity and entanglement against the exact Jaynes-Cummings solution. Compare output against the no-emission amplitudes and independent integration of the flux. Verify the closed port limit. Compare normalized photon correlations with the rate equations and distinguish equal recovery curves at different fluxes. Check counts against waiting-time integrals and closed forms at equal rates for both initial conditions. Compare binary photodetection with a joint six-state rate model. Test a blind detector, a perfect detector and rare clicks. Check field aliases against independent roots of a Bloch rotation. Preserve harmonic ambiguity and recover a field from the dephasing simulation. Check against the two-state rate equation, the thermal population and the one-way relaxation limit. Test nearly equal rates and short observation windows. Check both Y signs, unequal sample sizes and positivity against exact rational counts. Test whether ten and ten thousand identical outcomes per axis have different uncertainty implications. Verify the Helstrom bound for identical, orthogonal and overlapping states, asymmetric priors, complex coherences and ties. Separate first-success probability from end-to-end entanglement at finite waiting times. Compare every pair of arrival rounds with an exact gap distribution, including asymmetric sources, zero success and a one-round deadline. Enumerate four-round restart histories, check both extreme limits and intermediate winners, exact ties, impossible connections and recovery. Compare negativity with Bell populations under exponential dephasing. Separate finite loss from an asymptotic tail, a noiseless memory and a separable input. Verify raw and corrected teleportation in all four branches against Pauli composition. Swap pure bit and phase errors at fixed mean and reject invalid weights. Check all joint readouts against Bell error propagation. Contrast bit and phase errors at equal input fidelity and test zero-probability outcomes. Check all four relay outcomes against exact Pauli composition, including different pure states, mixed links and the separability threshold. Contrast Phi+ and classical mixtures with identical ZZ counts, small samples and incompatible parities. Compare the resonance fluorescence spectrum with optical Bloch equations, including critical damping and limited resolution. Check grouped likelihood and simultaneous survival bounds on unequal bins, short windows, incompatible counts and extreme censoring. Check squeezed and excess noise, weak data, swapped records, mismatched gains and zero variance. Check unequal trials, sparse and inverted counts, zero excitations, mismatched pulse durations and recovery. Check the vacuum, one quantum, balanced mixtures, sparse counts, missing outcomes, invalid totals and recovery. Check sub-Poisson and excess noise, zero mean, unknown support, saturation, missing pulses and recovery. Verify engine, refrigerator and equal gap-to-temperature ratios, adjacent gaps, energy balance, rejected unordered baths and recovery. Compare equal-energy pure and mixed states, check population inversion and tiny coherences, reject unphysical Bloch vectors and recover. Check repeated measurements against a two-state chain, a full Rabi cycle, rejection of a boolean count and recovery. Check all record weights and K3 for separate pairs and the joint control, including a detuned reversal of the midpoint effect, invalid spacing and recovery. Check complete transfer and return, unequal and disconnected links, conserved probability, missed peaks, invalid couplings and recovery. Check constructive transfer, cancellation at both signs of pi, phase reversal, the one-arm control, invalid phases and recovery. Reject unit raw fidelity for X+ at complete transfer. Check the six-state mean from 1/3 to 1 after Z, uneven or missing links, invalid input and recovery. Check missed transient peaks, fast and slow pulses, zero coupling, invalid durations and recovery. Verify the integrated loss rate, conservation, zero decay, negative rates and recovery. Check joint limits, nonmonotonic arrival, ties and infeasible lists against individual transfers.
- **Sources** — [Upstream source 1](https://qutip.readthedocs.io/en/stable/), [Upstream source 2](https://pypi.org/project/qutip/5.3.0/)

<a id="pytket"></a>
## pytket

**Family** — Circuit SDKs and simulation. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — Compiler and target extensions
- **Reuse** — Use pytket 2.18.6 RemoveRedundancies, AutoRebase and GateSetPredicate for two local gate sets.
- **Build** — Return target settings, layout, both serialized programs and digests. Check the full unitary on 1–6 qubits. Provider extensions and physical routing remain unverified.
- **Acceptance test** — Check ideal equivalence for a fixture and target-specific errors for unsupported gates.
- **Sources** — [Upstream source 1](https://docs.quantinuum.com/tket/), [Upstream source 2](https://github.com/Quantinuum/tket/tree/v2.18.6/pytket)

<a id="braket"></a>
## Amazon Braket

**Family** — Physical and hosted execution. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — SDK, managed simulators, devices and Hybrid Jobs
- **Reuse** — Run JAQCD v1 through StateVectorSimulator 1.43.2 and retain the native GateModelTaskResult from schemas 1.33.2.
- **Build** — Verify local gate-model probabilities, backend, task ID, timestamps and circuit. Replay offline collection histories separately.
- **Acceptance test** — Check every probability against integer path weights and reject mismatched artifacts, invalid transitions and duplicate delivery. Managed tasks, S3, consumption, Hybrid Jobs and capped physical validation remain open.
- **Sources** — [Upstream source 1](https://docs.aws.amazon.com/braket/latest/developerguide/braket-devices.html), [Upstream source 2](https://docs.aws.amazon.com/braket/latest/developerguide/braket-jobs.html), [Upstream source 3](https://pypi.org/project/amazon-braket-default-simulator/1.43.2/), [Upstream source 4](https://pypi.org/project/amazon-braket-schemas/1.33.2/)

<a id="azure-quantum"></a>
## Azure Quantum

**Family** — Physical and hosted execution. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — Workspace targets and native job APIs
- **Reuse** — Use Azure Quantum 3.14.0 IonQ serialization, JobDetails, job status and in-memory result parsing with local Qiskit Statevector.
- **Build** — Bind the offline target label, input program, decimal histogram, output format and selected wire order. Keep client events separate from SDK statuses.
- **Acceptance test** — Compare local fixture probabilities with dense matrices and exact paths. Check expiry, failure, recovery and duplicate collection. Hosted simulator validation, workspace access and remote job behavior remain open.
- **Sources** — [Upstream source 1](https://learn.microsoft.com/en-us/azure/quantum/qc-target-list), [Upstream source 2](https://pypi.org/project/azure-quantum/3.14.0/)

<a id="ionq"></a>
## IonQ

**Family** — Physical and hosted execution. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — IonQ API and selected provider route
- **Reuse** — Use qiskit-ionq 1.2.0 native GPI, GPI2, MS and ZZ gates, its native translator and job status enums with Qiskit Statevector.
- **Build** — Retain turn units, wire order, native instructions, complex amplitudes and ideal probabilities. Replay client-side histories offline.
- **Acceptance test** — Compare native and decomposed operators, scalar path amplitudes and analytical fixtures. Reject mixed entangler families and altered relative phases. Hosted simulation and a bounded physical comparison with predefined statistical criteria remain open.
- **Sources** — [Upstream source 1](https://docs.ionq.com/), [Upstream source 2](https://pypi.org/project/qiskit-ionq/1.2.0/)

<a id="quantinuum"></a>
## Quantinuum Nexus

**Family** — Physical and hosted execution. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Nexus and supported compiler and emulator interfaces
- **Reuse** — Use pytket-quantinuum 0.59.3 with explicit H2 data and QuantinuumAPIOffline, plus the local PECOS emulator.
- **Build** — Keep compilation levels, native gates, implicit wire mapping, full unitary checks and seeded local samples separate from Nexus services.
- **Acceptance test** — Compare nine offline fixtures, H2 width and gate predicates, optimization levels and repeated seeded samples. Nexus workspace, hosted emulator and physical runs remain open.
- **Sources** — [Upstream source 1](https://docs.quantinuum.com/nexus/), [Upstream source 2](https://pypi.org/project/pytket-quantinuum/0.59.3/)

<a id="rigetti"></a>
## Rigetti pyQuil and QCS

**Family** — Physical and hosted execution. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Quil, pyQuil and provider routes
- **Reuse** — Build a conditional Quil program with pyQuil 4.23.0. Run local PyQVM with both NumPy and reference wavefunction simulators.
- **Build** — Record the exact Quil, seed, branch histogram, receiver basis and outcome for each correction choice.
- **Acceptance test** — Compare both local engines to predicted teleportation branches and reject impossible outcomes. QCS compilation, calibration, hosted jobs and physical targets remain open.
- **Sources** — [Upstream source 1](https://pyquil-docs.rigetti.com/), [Upstream source 2](https://pypi.org/project/pyquil/4.23.0/)

<a id="iqm"></a>
## IQM Client

**Family** — Physical and hosted execution. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Native circuit client and supported device routes
- **Reuse** — Validate native circuits and mappings with IQM Client 28.0.0 against a synthetic three-site line.
- **Build** — Preserve the logical circuit, site mapping and rejection reason. Simulate accepted placements locally with NumPy.
- **Acceptance test** — Compare 60 placements, gates and angles with direct IQM validation and permitted cases with Qiskit Statevector. Reject any sampling on unsupported layouts. Live targets and calibrations remain open.
- **Sources** — [Upstream source 1](https://docs.meetiqm.com/iqm-client/), [Upstream source 2](https://pypi.org/project/iqm-client/28.0.0/)

<a id="dwave-dimod"></a>
## D-Wave dimod

**Family** — Annealing and hybrid optimization. **Decision** — evaluate. **Status** — mcp-verified.

- **Upstream interface** — BQM/CQM representations and exact local samplers
- **Reuse** — Use dimod 0.12.24 ConstrainedQuadraticModel and ExactCQMSolver on a local CPU. Cross-check with BinaryQuadraticModel and ExactSolver.
- **Build** — Map 2 to 10 site labels to binary variables, enforce two selections and pair exclusions, and return the exact coverage and gap of every feasible pair.
- **Acceptance test** — Verify each energy, cardinality and conflict flag across all assignments. Compare every compatible pair and all ties to direct enumeration. Distinguish zero coverage from infeasibility. No hosted solver or device.
- **Sources** — [Upstream source 1](https://docs.dwavequantum.com/en/latest/ocean/stack.html), [Upstream source 2](https://pypi.org/project/dimod/0.12.24/)

<a id="dwave-leap"></a>
## D-Wave Leap

**Family** — Annealing and hybrid optimization. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — Direct QPU and hybrid samplers
- **Reuse** — Decode three archived D-Wave Inspector QPU histograms and check all 300 reads against dimod 0.12.24 ExactSolver. Keep hybrid CQM preflight separate.
- **Build** — Verify tied states, energy gaps, original timings and archived read-count limits offline. Live execution, total duration approval and hosted hybrid results remain unverified.
- **Acceptance test** — Compare valid results and optimality gaps to an exact reference, check over-limit handling and preserve reported timings.
- **Sources** — [Upstream source 1](https://docs.dwavequantum.com/en/latest/ocean/api_ref_system/samplers.html), [Upstream source 2](https://github.com/dwavesystems/dwave-inspector/tree/7bbb79f48f4b336f3060df3ec97c4c5bd5a75bde/tests/fixtures/cassettes/v3)

<a id="pasqal-pulser"></a>
## Pasqal Pulser

**Family** — Analog and photonic computing. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Pulse sequences, emulator and remote backends
- **Reuse** — Use Pulser 1.10.2 DigitalAnalogDevice, Sequence and QutipBackendV2 with QuTiP 5.3.0 on CPU.
- **Build** — Report joint Rydberg excitation every 100 ns for two successive Blackman pi pulses. Reject invalid positions and unsupported durations before emulation. For 2 to 16 sites list all largest compatible groups under an assumed blockade cutoff.
- **Acceptance test** — Replay seven tutorial spacings and two duration variants. Check joint probabilities against the native tutorial API and independent propagation within 0.005. Check geometric conflicts, inclusive thresholds and tied optima separately from ideal emulation.
- **Sources** — [Upstream source 1](https://docs.pasqal.com/pulser/v1.0.0/tutorials/backends/), [Upstream source 2](https://github.com/pasqal-io/Pulser/blob/v1.10.2/tutorials/retired/intro_rydberg_blockade.ipynb)

<a id="quera-ahs"></a>
## QuEra via Braket AHS

**Family** — Analog and photonic computing. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Braket Analog Hamiltonian Simulation
- **Reuse** — Use Braket AHS v1 schemas 1.33.2 and RydbergAtomSimulator from the local default simulator 1.43.2.
- **Build** — Record two or three filled sites, a global drive, 4096 simulated shots, seed, target, counts and an independent probability distribution.
- **Acceptance test** — Check each histogram against native sampling, diagonalization and independent integration. Test site ordering and invalid registers. Physical QuEra sampling and device constraints remain open.
- **Sources** — [Upstream source 1](https://docs.aws.amazon.com/braket/latest/developerguide/braket-devices.html), [Upstream source 2](https://pypi.org/project/amazon-braket-default-simulator/1.43.2/), [Upstream source 3](https://pypi.org/project/amazon-braket-schemas/1.33.2/)

<a id="perceval"></a>
## Quandela Perceval

**Family** — Analog and photonic computing. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Optical circuits and photonic simulators
- **Reuse** — Use Perceval 1.3.2 BS.Rx, NaiveBackend and BSDistribution.sample in a separate local environment. Use BS.H and PS to verify single-photon interference. Use the unfiltered split count and trial total for coincidence rates. Use both ports at offsets 0 and +pi/2 for phase estimation. Reuse the two quadratures at every optical delay. Use the full two-detector click histogram before selection. Use matched prompt and time-shifted histograms for heralding. Keep the complete joint histogram of the herald and both outputs.
- **Build** — Return the full two-mode distribution and 4096 seeded events with separate accepted, rejected and conditional results. Predict interference analytically for partial photon overlap. Predict both output ports across a single-photon phase scan. Estimate two-photon visibility from zero-delay and delayed counts with simultaneous confidence bounds. Recover signed phase with a circular confidence arc or flag insufficient contrast and incompatible counts. Infer the 1/e coherence time from an exponential contrast envelope with simultaneous uncertainty bounds. Estimate the pulsed Hanbury Brown and Twiss click ratio and its simultaneous confidence bounds. Estimate both heralding probabilities and their signed excess over a shifted control with simultaneous bounds. Compare the raw coincidence ratio with the ratio conditional on a third detector and bound the signed change. Choose the number of independent heralded sources that maximizes single-photon delivery through a balanced, lossy selector. Compare threshold and number-resolving heralds for a pair source with missed detections.
- **Acceptance test** — Check ideal probabilities against SLOS and Naive. Verify partial overlap with four-mode propagation and unresolved internal states. Distinguish impossible coincidences from unobserved ones. Compare both Mach-Zehnder inputs against native propagation. Check unequal trial totals, rare events, zero reference, an excess and a resolved dip against independent binomial bounds. Verify opposite phases, both inputs, wrapping at pi, weak contrast and impossible quadratures. Recover 2 ps at varying phase, verify unit conversions and flag flat, weak or inconsistent scans. Compare single-photon, two-photon and vacuum mixtures against both backends. Check silent detectors, missed pulses and sparse samples. Check asymmetric pair losses with four-mode propagation, shifted backgrounds, rare triggers and missing references in each direction. Verify three-detector mixtures with variable trigger losses, opposite changes for identical output marginals and an absent trigger. Enumerate herald patterns and verify propagation through loss ports. At source probability 0.25 and stage transmission 0.8, eight sources must outperform both four and sixteen. Check single and double outputs given a herald against loss-port probabilities, including a rule with no accepted pulses.
- **Sources** — [Upstream source 1](https://perceval.quandela.net/Perceval-Whitepaper.pdf), [Upstream source 2](https://pypi.org/project/perceval-quandela/1.3.2/)

<a id="openqasm"></a>
## OpenQASM 3

**Family** — Interchange and assurance. **Decision** — dependency. **Status** — mcp-verified.

- **Upstream interface** — Circuit language and versioned feature set
- **Reuse** — Use Qiskit 2.6.2 qasm3.dumps and qasm3.loads with qiskit-qasm3-import 0.6.0.
- **Build** — Exchange 12 unmeasured gates on one register of 1–6 qubits. Check OpenQASM 3.0 syntax, operands, digests, round-trip text and full unitaries.
- **Acceptance test** — Round-trip a known circuit and compare semantics; explicitly reject unsupported constructs and register ordering conflicts.
- **Sources** — [Upstream source 1](https://openqasm.com/), [Upstream source 2](https://github.com/Qiskit/qiskit-qasm3-import/tree/v0.6.0)

<a id="qir"></a>
## Quantum Intermediate Representation

**Family** — Interchange and assurance. **Decision** — dependency. **Status** — mcp-verified.

- **Upstream interface** — LLVM IR representation and profile definitions
- **Reuse** — Use QDK 1.35.0 Base and Adaptive RI compilation, PyQIR 0.12.9 module verification and run_qir on CPU.
- **Build** — Retain the Q# source, QIR 1.0 text, profile, resource counts, control flow and bitcode digest. Recompile trusted fixtures before simulation.
- **Acceptance test** — Verify seven compatible outputs from four circuits and two profiles. Require a dynamic Boolean diagnostic for Base feedback and reject changed receipts.
- **Sources** — [Upstream source 1](https://www.qir-alliance.org/qir-book/concepts/what-is-qir.html), [Upstream source 2](https://pypi.org/project/pyqir/0.12.9/), [Upstream source 3](https://pypi.org/project/qdk/1.35.0/)

<a id="mitiq"></a>
## Mitiq

**Family** — Interchange and assurance. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Error-mitigation toolkit and frontends
- **Reuse** — Use Mitiq 1.1.0 global folding and Richardson extrapolation with a local Cirq density matrix.
- **Build** — Keep three seeded count batches, matched shot budgets, uncertainty, gate costs and adverse outcomes.
- **Acceptance test** — Check noisy expected values against an ideal reference, comparing raw and mitigated estimates across seeds with uncertainty and overhead.
- **Sources** — [Upstream source 1](https://mitiq.readthedocs.io/en/stable/), [Upstream source 2](https://pypi.org/project/mitiq/1.1.0/)

<a id="resource-estimator"></a>
## Microsoft Quantum Resource Estimator

**Family** — Interchange and assurance. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Resource estimation with explicit architecture assumptions
- **Reuse** — Use QDK 1.35.0 qre.estimate and QSharpApplication with GateBased, SurfaceCode and RoundBasedFactory.
- **Build** — Record the fixed adder program, model, physical qubit counts, estimated runtime and error separately from local elapsed time.
- **Acceptance test** — Repeat the documented adder study and a one-addition control. Check 26 points, change measurement time alone and reject altered receipts.
- **Sources** — [Upstream source 1](https://learn.microsoft.com/en-us/azure/quantum/intro-to-resource-estimation), [Upstream source 2](https://learn.microsoft.com/en-us/azure/quantum/qre-estimation-results), [Upstream source 3](https://pypi.org/project/qdk/1.35.0/)

<a id="hpc-simulator-bridge"></a>
## Polisplexity HPC simulation dispatch

**Family** — Applications. **Decision** — research. **Status** — candidate.

- **Upstream interface** — Versioned experiment plus HPC job and artifact manifests
- **Reuse** — Reuse the simulator and the HPC adapter's lifecycle.
- **Build** — A local CPU dispatch test double binds experiment IDs, circuit hashes and simulator settings to records. Actual HPC dispatch and re-import remain pending.
- **Acceptance test** — Run the same small circuit locally and after HPC dispatch, compare probabilities and retain both run records.
- **Sources** — [Upstream source 1](https://nvidia.github.io/cuda-quantum/latest/using/backends/simulators.html)

<a id="qiskit-experiments"></a>
## Qiskit Experiments

**Family** — Interchange and assurance. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Existing experiment definitions and analysis for characterization
- **Reuse** — Construct the Qiskit Experiments 0.14.2 T1 circuits and analyze synthetic counts locally.
- **Build** — Record delays, seeded histograms, fit uncertainty and residual checks for a known lifetime.
- **Acceptance test** — Run a synthetic calibration fixture with a known signal. Verify fitted values, uncertainty and native/MCP parity.
- **Sources** — [Upstream source 1](https://github.com/qiskit-community/qiskit-experiments), [Upstream source 2](https://pypi.org/project/qiskit-experiments/0.14.2/)

<a id="qiskit-nature"></a>
## Qiskit Nature

**Family** — Scientific applications. **Decision** — research. **Status** — mcp-verified.

- **Upstream interface** — Quantum chemistry and other scientific problem mapping
- **Reuse** — Build H2 with Qiskit Nature 0.8.0 ElectronicEnergy and JordanWignerMapper using original two-orbital Gaussian integrals.
- **Build** — Report the one-alpha one-beta sector and four electronic and total energies in hartree. Check both parity blocks and the nuclear offset. Compare the analytic H2 curve with two isolated atoms in the same basis. Use the local curvature to compare harmonic level spacings for two nuclear mass pairs. Infer a diatomic distance interval from assigned rotational gaps with absolute error bounds in a separate rigid-rotor model. Predict a held-out third vibrational spacing under constant and linearly changing gaps.
- **Acceptance test** — Compare 88 levels over 11 geometries and two exponents with a nonorthogonal classical generalized eigenproblem. Check atomic thresholds, sign changes and grid minima. Verify harmonic gaps against an independent quadratic fit and inverse square root scaling with reduced mass. Check rotor distances against angular momentum matrices and independent center-of-mass coordinates. Distinguish a shared endpoint from disjoint gap constraints. Check the third gap against bosonic energy differences and verify that shifting it leaves the initial prediction unchanged. Reject invalid units, particle counts and mappings.
- **Sources** — [Upstream source 1](https://github.com/qiskit-community/qiskit-nature), [Upstream source 2](https://pypi.org/project/qiskit-nature/0.8.0/)

<a id="openfermion"></a>
## OpenFermion

**Family** — Scientific applications. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — Fermionic operators and mappings to qubit operators
- **Reuse** — Use OpenFermion 1.8.1 fermi_hubbard and its Jordan-Wigner and Bravyi-Kitaev mappings on an open two-site chain.
- **Build** — Preserve mode order, signed Pauli coefficients, particle sector, full spectrum and ground-state double occupancy. Compare spin and charge gaps at half filling. Predict how often two electrons share a site across inverse temperatures. Follow an initially localized pair across two sites over time.
- **Acceptance test** — Check every occupation-basis column and all energies at 18 couplings against the analytic dimer and an independent Qiskit Nature calculation. Verify gaps by particle and spin sectors, including degeneracies and the zero operator. Compare thermal probabilities with a six-state density matrix, including parallel spins. Check left, split and right probabilities against full unitary evolution with and without interaction.
- **Sources** — [Upstream source 1](https://quantumai.google/openfermion/), [Upstream source 2](https://pypi.org/project/openfermion/1.8.1/)

<a id="qsharp"></a>
## Microsoft QDK and Q#

**Family** — Circuit SDKs and simulation. **Decision** — alternate. **Status** — mcp-verified.

- **Upstream interface** — Q# programs and documented local simulators and tooling
- **Reuse** — Compile bounded Q# operations in Microsoft QDK 1.35.0 Context and sample them with its local sparse simulator.
- **Build** — Return source, shot-seed intervals, histograms and analytic probabilities. Combine four settings only after checking the receipts and seed separation.
- **Acceptance test** — Reproduce 21 native histograms, compare with theoretical distributions and Qiskit Aer, reject impossible outcomes and overlapping intervals. QIR export is assessed separately.
- **Sources** — [Upstream source 1](https://learn.microsoft.com/en-us/azure/quantum/qsharp-overview), [Upstream source 2](https://pypi.org/project/qdk/1.35.0/)

<a id="mqt-bench"></a>
## MQT Bench

**Family** — Interchange and assurance. **Decision** — evaluate. **Status** — mcp-verified.

- **Upstream interface** — Versioned quantum circuit benchmark generation
- **Reuse** — Call MQT Bench 2.4.0 get_benchmark_alg and get_benchmark_indep with Qiskit 2.6.2 for GHZ and QFT.
- **Build** — Generate 2–6 qubits twice. Record both levels, settings, programs, digests, readout maps and metrics. Compare complete unitaries before measurement.
- **Acceptance test** — Generate a small circuit twice at a pinned version and verify source/compiled equivalence and reported circuit metrics.
- **Sources** — [Upstream source 1](https://mqt.readthedocs.io/projects/bench/en/stable/), [Upstream source 2](https://pypi.org/project/mqt-bench/2.4.0/)
