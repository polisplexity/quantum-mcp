# Qiskit IBM Runtime · Offline acceptance

The [Runtime task](https://github.com/polisplexity/quantum-mcp/issues/3)
covers two different interfaces. The original IBM Runtime MCP serves
example circuits and can read local device models. Quantum MCP adds a
bounded adapter that samples user-defined gates with the Runtime SDK and
Aer on a CPU. The adapter does not connect to the provider.

## Scope of the original server

The reviewed [upstream package](https://github.com/Qiskit/mcp-servers/blob/b763581b5a2958a172092c02cc6ac32bcbd46be9/qiskit-ibm-runtime-mcp-server/pyproject.toml)
is version 0.6.2 under Apache-2.0. The [original implementation](https://github.com/Qiskit/mcp-servers/blob/b763581b5a2958a172092c02cc6ac32bcbd46be9/qiskit-ibm-runtime-mcp-server/src/qiskit_ibm_runtime_mcp_server/ibm_runtime.py)
handles fake coupling maps before service initialization. Its sampler
initializes a provider service. The local acceptance check calls only
`get_coupling_map_tool` for fake models and reads two circuit resources.

| Original operation | Independent reference | Observed scope |
| --- | --- | --- |
| `fake_brisbane` | SDK FakeProviderForBackendV2 | 127 qubits, 144 directed edges, adjacency matched |
| Missing fake backend | Rejection followed by a valid call | Same session recovered |
| `fake_manila` | SDK FakeProviderForBackendV2 | 5 qubits, 8 directed edges, adjacency matched |
| `circuits://bell-state` and `circuits://ghz-state` | OpenQASM 3 parse, wiring and ideal statevector | Positive superposition of all-zero and all-one states on two and three qubits |

The discovery response contained 20 tools and five resources. Discovery
does not establish that all operations work. The fake models describe
packaged connectivity. They supply no current device status or calibration.

## Local execution contract

Follow the [installation and client instructions](local-circuits.md#optional-local-samplerv2).
The local adapter fixes the backend to AerSimulator on a single CPU thread.
The pinned SDK is qiskit-ibm-runtime 0.52.1 under Apache-2.0. Its public
client-side SamplerV2 receives the backend object and seed. The adapter
checks the SDK's local service type, mode and backend identity before
running one primitive input. It refuses an unexpected job type before
reading the measurement register. Revisit these checks on SDK upgrades.

The worker inherits a short list of OS settings and uses an empty temporary
profile. Python audit checks reject outbound connection attempts and reads
of common Qiskit account files. These are application checks, not a general
network sandbox. A dedicated regression instruments service construction,
account lookup and network events and reads the same local job twice after
one submission. Cancellation terminates the worker. Retry is a new simulation.

Run the following from a source checkout with the optional dependency.

```sh
python -B -m unittest discover -s tests -p test_local_sampler.py -v
python -B -m quantum_mcp runtime-example | python -B -m quantum_mcp runtime-sample
python -B -m quantum_mcp runtime-example | python -B -m quantum_mcp circuit-simulate
```

With seed 8142, the ideal Bell example returned 507 occurrences of 00
and 517 of 11 from 1,024 shots. Compare every shared field between the
two commands under identical versions, including counts and probabilities.
Keep Runtime-specific provenance separate. The direct and Runtime routes
share Aer. Agreement checks the integration. Analytic probabilities and
an asymmetric X gate on qubit zero test the physics and output order.

## Boundary for a future physical experiment

The December hardware archive used two five-qubit circuits encoding
classically scored alternatives. It does not establish physical Bell
performance or quantum advantage. The local commands above cannot submit
a physical experiment.

A future physical Bell test requires separate approval of the named
backend, account allocation, run count and cost ceiling. Record the
logical circuit, compiled circuit digest, bit mapping, calibration time
and actual resource use. A proposed single-run diagnostic uses 1,024
shots on a separately confirmed target, with total variation distance
at most 0.20 from the ideal distribution over all four strings. Retain
all observations and report statistical uncertainty. This is a proposed
engineering check. One measurement basis cannot certify entanglement. Do not submit a
second job to recover an uncertain first submission.

The [offline histogram diagnostic](local-circuits.md#check-a-bell-histogram)
checks all four outcomes and reports a conservative interval separately
from the empirical cutoff. Its archived 507/517 result came from local
Aer. An independent Aer CPU run with seed 8142 reproduced those counts.

### Resource boundary

The current authorization permits zero physical jobs, zero provider
runtime and zero spend. There is no active target. A future test design
would use one approved two-qubit layout on one named backend, one circuit,
one submission and at most 1,024 shots. The previous five-qubit pilot
does not reserve that backend for reuse. Before any physical run, record
the selected backend and layout, explicit allocation, maximum billable
runtime, cost ceiling and a stop rule for an ambiguous submission.
Any missing authorization or resource cap keeps the physical path closed.
Preserve the four raw counts even if the empirical criterion fails.
