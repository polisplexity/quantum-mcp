# Direct coverage comparison v1

Protocol fixed on 16 December 2026, before training the direct circuit.
The [recipe and synthetic data](../quantum_mcp/direct-v1.json) are part of
the MIT-licensed project. The loader checks the SHA-256 of the exact file.
Changes to inputs, rules or budgets require another version and a separate
report. This is a local record, without an external registration timestamp.

From the repository root with Python 3.11, inspect the plan and exercise its
classical controls using only the standard library.

```sh
python -B -m quantum_mcp.protocol
python -B -m unittest discover -s tests -p test_protocol.py
```

## What is fixed

The experiment asks how well a single parameter choice transfers across
two-site coverage problems. Each site is a bit, with site zero on the right.
The [direct objective](direct-coverage.md) counts each origin at most once
for feasible selections and penalizes cardinalities other than two.

| Group | Cases | Permitted use |
|---|---|---|
| Development | greedy-trap, tied-pairs, overlap-eight | Choose one pair of grid indices. Report these results separately as in-sample. |
| Reserved synthetic | reserved-six | Validate structure only before the indices are saved. Score after freezing them. |
| Retrospective | Helsinki and Amsterdam, each at 800, 1,000 and 1,200 m | Apply frozen indices. Exact solutions are already known. |

All synthetic distances are fictional. The reserved case is available for
inspection and excluded from tuning. It is not blinded. The six city cases
share two previously studied matrices. They do not form six independent
replications. Their SHA-256 values are pinned in the recipe. Only the
optional retrospective evaluation needs local city data.

## Training and transfer

1. Prepare the uniform plus state. Apply the direct cost phase once,
   then RX(2 beta) on every site. Use a 16 by 16 grid in lexicographic
   order, with i and j starting at zero. Set alpha = i pi / 32,
   beta = j pi / 16 and gamma = alpha / (m + 1), where m includes all
   origin IDs, including unserved origins. This is a bounded search.
2. Compute 256 ideal expectations of the penalized score for each of
   the three development problems, including infeasible states. Derive
   the objective from the binary coefficients. Never supply the ranking
   of pairs, exact answer or greedy output to the circuit or optimizer.
3. Pass the raw expectations to `select_indices` in `Protocol.angles()`
   order. It divides each case's expectation by its own m + 1 and takes
   the mean over cases. Select the first grid point within 1e-12 of the
   maximum. Save the recipe hash, development input hashes, scores and
   selected indices before evaluating other problems. Record whether a
   grid boundary was selected. Keep v1 fixed even if performance is poor.
4. Transfer that same (i, j) to every problem. Recompute only the
   prescribed gamma scaling. Check statevector agreement up to global
   phase and probability normalization to absolute tolerance 1e-10.

## Sampling and interpretation

Use ideal CPU Aer statevector simulation with one thread. Compile at
optimization level 1 with seed 8142 to the basis in the recipe. For each
of the ten problems, take 1,024 measurements at each of seeds 8142, 8143
and 8144. This gives 30 runs and 30,720 shots for one full comparison.
The 768 ideal training expectations are a separate expense. A repeat
for reproducibility is a separate validation run. Never pool replays.

Check seeded counts for exact repeatability on the same stack. Flag a
sampling discrepancy if any state frequency differs from its theoretical
probability by more than sqrt(log(2 * 2^n / 0.01) / (2 * shots)) in a run.
This per-run diagnostic uses a union bound over the n-bit state space.
Keep flagged observations and investigate them without replacing seeds.

Report each seed and the pooled frequencies. Show all tied positive-count
valid modes, the best observed valid score, conditional mean coverage and
the gap of each decision to the exact optimum. When nothing is feasible,
report no decision and undefined coverage and gap. Count invalid outcomes
in every validity and optimal-hit denominator. Include 95% Wilson intervals
for these two rates. They describe shot variation within a case.

Compare with exact enumeration retaining all winners, greedy marginal gain
in input order, uniform valid pairs and uniform bit strings. Separate
preparation, shared training, compilation, sampling and total wall times.
Record circuit depth, size, engine versions and repeatability. Distinguish
the full cost of training from reusing frozen indices. Correctly reporting
a loss to a classical method counts as a completed comparison.

This protocol does not use hardware. The earlier five-qubit IBM receipt
belongs to the [historical study](../cases/qiskit-helsinki/WALKING.md).

## Local implementation

The [training and sampling module](../quantum_mcp/qaoa.py) computes the
expected score from single-site and joint occupancy probabilities. An
[independent NumPy calculation](../quantum_mcp/ideal_check.py) verifies the
state of every grid circuit. The same state is checked after compilation.
The [decoder](../quantum_mcp/sampling.py) keeps invalid strings in the sample.

The following commands use the pilot Python environment from the repository
root. They send JSON to standard output. Save each output separately, without
overwriting a previous receipt. Hash the exact saved bytes of the training
record, including its newline, and keep the SHA-256 separately. Supply the
path and that digest as the two arguments to the validation command.

```sh
python -B -m quantum_mcp.qaoa train
python -B -m quantum_mcp.qaoa validate FIT_FILE FIT_SHA256
```

The validation command checks the training file digest, input identities
and grid selection. It samples only the three development cases. For a
repeat, compare all nine seeded histograms and measured circuit hashes in
two independent processes using the same fit. Timings can differ. These
development checks are separate from the full ten-case comparison.

## Comparison of a measured case

The [comparison module](../quantum_mcp/comparison.py) accepts a case, a
local Aer record, the digest of the separately verified fit and its grid
indices. It checks the site order, input and recipe hashes, angles, seeds,
shot budget, state errors and count summaries before comparison. Bind the
fit to its recorded digest with `checked_fit` before calling this function.

```python
from quantum_mcp.comparison import compare_case

report = compare_case(case, record, fit.sha256, fit.indices)
```

`exact` contains every winning pair. `greedy` adds the largest marginal
coverage twice with ties broken in input order. The uniform references
describe a single draw analytically. The [metrics](../quantum_mcp/metrics.py)
use all shots for hit and validity rates and their Wilson intervals. Each
entry in `simulation.samples` and the combined `pooled` record retains
every valid mode with its own gap. A best observed pair is an observation
selected using the objective, not the decision made by the mode rule.
An optimal sample alone cannot establish that the method selects the optimum.
