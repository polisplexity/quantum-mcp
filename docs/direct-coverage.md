# Direct two-site coverage

This local experiment represents each site by a binary variable. Its input is
a distance matrix with 2–8 ordered sites and 1–10,000 unique origin records.
Each record has a distance and route status for every site. A routed distance
is included at or below the threshold in metres. An unreachable or rejected
route has a null distance. Every origin counts at most once.

## Model and scope

Let C_i be the set of origin IDs reachable from the perspective of the
origin to destination i, m the number of origins, and x_i a binary selection.
Maximize

```
sum_i |C_i| x_i - sum_{i<j} |C_i intersection C_j| x_i x_j
    - (m + 1) (sum_i x_i - 2)^2
```

For exactly two sites the first line is their union size. An origin covered
by t selected sites contributes t - t(t-1)/2, which never exceeds one.
Every invalid selection therefore has a score of at most -1. The objective
is specific to selecting two sites. For larger selections its first line
can undercount overlapping coverage.

Site i is bit i, with bit zero on the right. The cost circuit builds single
and controlled phases directly from the linear and quadratic coefficients.
Its global phase includes the constant term. An exhaustive reference checks
the model separately. The greedy baseline selects the largest marginal gain
twice and resolves ties in input order.

## Reproduction

From the repository root, use Python 3.11 and the pilot dependencies.
The synthetic suite is independent of city data and the IBM archive.

```sh
python -B -m unittest discover -s tests -v
```

The optional local case needs the two pinned walking-v1 city matrices and
the sibling laboratory file `../ops/mcp-lab/etapa-2/umbrales.json`.
It reads those files and prints JSON without contacting any provider.

```sh
python -B cases/qiskit-helsinki/audit_direct.py
```

The audit checks all 256 assignments at 800, 1,000 and 1,200 metres per
city. It compares the covered IDs of each feasible pair and all tied winners
against the existing classical report. An ideal Qiskit statevector checks
every basis phase at two fixed angles. This checks the cost layer only.
There is no training, sampling, device run or performance claim in this audit.

The [v1 comparison protocol](direct-protocol.md) specifies a separate
fixed-budget simulation study using this cost layer.

The original five-qubit experiment is documented in
[WALKING.md](../cases/qiskit-helsinki/WALKING.md).
The source and derived city data are © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
