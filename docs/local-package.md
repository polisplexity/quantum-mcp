# Polisplexity Quantum MCP

The local Python package selects two sites that jointly reach the most
distinct origin IDs. It evaluates up to 28 feasible pairs and keeps every
tie. Use the exact result to choose sites. The optional QAOA experiment
measures how a fixed circuit compares with classical methods.

## Run locally

The `0.1.0rc2` two-site experiment is one local Quantum MCP case.
Its offline kit targets
64-bit Windows on x86-64 with CPython 3.11. It includes all dependency
wheels and a pinned requirements file. Extract the archive into a new
folder, open PowerShell there and run these commands.

```powershell
py -3.11 -B -I -m venv env
.\env\Scripts\python.exe -B -I -m pip --isolated --disable-pip-version-check --no-cache-dir install --no-index --only-binary=:all: --find-links wheels --require-hashes -r requirements.txt
.\env\Scripts\python.exe -B -I -m pip --isolated --disable-pip-version-check check
.\env\Scripts\quantum-mcp.exe --version
```

Use the full path to `quantum-mcp.exe` in the examples below if you
have not activated the environment. The wheel by itself requires the
dependencies listed in its metadata.

### Building from source

Use a Python 3.11 environment with the package and its dependencies installed.
From a source checkout with local build dependencies, build with
`python -m pip wheel --no-index --no-deps --no-build-isolation .`.
To install offline, put the product wheel and compatible dependency wheels
in a directory called `wheels` and run
`python -m pip install --no-index --find-links wheels polisplexity-quantum-mcp==0.1.0rc2`.

### Run the example

```sh
quantum-mcp capabilities
quantum-mcp example | quantum-mcp validate
quantum-mcp example | quantum-mcp solve
quantum-mcp example | quantum-mcp compare
```

The same operations are available through `python -m quantum_mcp`. Each
command reads one UTF-8 JSON object from standard input when required and
returns JSON on standard output. An invalid request produces an error on
standard error and exit code 2. The example is a synthetic training case.
Its exact winner B+C covers six origins. The greedy pair A+B covers five.

## Export an offline report

From a writable directory, run either command with a fresh folder name.
The first command makes a decision using classical enumeration alone.
The second adds an experimental local simulation and renders the report
in Spanish. English is the default.

```sh
quantum-mcp example | quantum-mcp export solve decision
quantum-mcp example | quantum-mcp export compare comparison --language es
```

Open `report.html` in the new folder. It works offline with no scripts.
Keep its two sibling files together with the page. The links on the page
point to those local files.

| File | Contents |
| --- | --- |
| `report.html` | All optimal pairs, coverage and gaps for every pair, reachable sites per origin, greedy decision and optional simulation |
| `report.json` | Machine-readable tables in input order, the data credit, the receipt digest and optional pooled counts |
| `receipt.json` | The full request including distances, configuration, versions, original results and digests for replay |

For your own request, supply its data credit and applicable license with
`--source`. The report identifies the bundled synthetic matrices by their
contents. They carry the Polisplexity MIT credit. The exporter never
assigns that license to an unrelated matrix. The credit describes the
input and is separate from the computational receipt.

The exact solution checks every pair, so it suffices for this two-site
decision with equally weighted origins. A zero gap means optimal coverage.
Ties may cover different origins. The Optimal column counts how many
winning pairs cover each origin. The Greedy column shows whether the
greedy selection covers it. Expand the origin table for large matrices.
For the training example, the optimal pair reaches `greedy-trap-6` and
the greedy pair misses it. A simulation mode is only a sample statistic.

Each fresh export calculates the result once. Save the CLI's
`receipt_sha256` separately for future verification. The `file_sha256`
values describe the actual bytes of the three files, including formatting.
To export a previous receipt, pipe it to
`quantum-mcp export receipt review --sha256 DIGEST` with the original
digest. This path checks the digest and replays the calculation before
writing. The parent folder must exist. Existing destinations are refused.
The HTML and both JSON files can contain sensitive identifiers.

## Compare distance limits or two pairs

The two scenario operations extend the same v1 request. Keep the original
`threshold_m` for the base matrix identity. For `thresholds` add
`"thresholds_m": [5, 10, 15]` and no pair fields. Only the listed limits
are evaluated. Use 1 to 8 different values in the desired order. Each
row includes all best pairs and the change since the preceding row.
For `alternatives` add `"pair_a": ["A", "B"]` and `"pair_b": ["B", "C"]`
instead. At the base distance, moving from A to B partitions the origins
into gained, lost, retained and excluded. Pair members follow matrix order.

```python
from quantum_mcp import api

base = api.example()
print(api.thresholds({**base, "thresholds_m": [5, 10, 15]})["rows"])
print(api.alternatives({**base, "pair_a": ["A", "B"], "pair_b": ["B", "C"]}))
```

Call the matching MCP tool with the extended object under `request`.
Use the same JSON on stdin for `quantum-mcp thresholds` or
`quantum-mcp alternatives`. Both also support `receipt` and `export`.
For example, pipe the object with two pairs to
`quantum-mcp export alternatives changes --language es`. Each scenario
has its own full request hash. These operations use exact enumeration.
For experimental results, the `compare` report includes per-seed metrics.

## Import a distance table

Version `0.1.0rc2.dev1` adds a local CSV converter. The resulting JSON
works with both this build and the original release candidate. Only the
local client reads the CSV. The MCP server receives an ordinary v1 request.
Use a spreadsheet to export UTF-8 CSV, optionally with a byte order mark.

```csv
origin_id,North,Library,South
001,500,500.0001,unreachable
002,snap_rejected,240.5,80
```

The first cell must be `origin_id`. Each remaining header is one site ID.
Each row starts with a unique origin ID and has one cell per site in
header order. A distance in metres represents a routed path. Use
`unreachable` for a missing route and `snap_rejected` for a rejected
connection. Empty cells are ambiguous and rejected. Format identifiers
as text in the spreadsheet to preserve leading zeros.

```sh
quantum-mcp import-csv distances.csv --name classroom --threshold-m 500 | quantum-mcp solve
quantum-mcp import-csv distances.csv --name classroom --threshold-m 500 --output request.json
```

Omitting the filename reads the CSV from standard input. The default
output is the request JSON. With `--output`, the command writes a new
UTF-8 file and prints validation metadata. Existing files are preserved.
For semicolon-separated tables with decimal commas, add
`--dialect decimal-comma`. The CLI threshold always uses a decimal point.
Use plain digits without signs, thousands separators, exponents or padding.
The importer refuses decimals that would silently change on conversion.
The CSV and its expanded JSON are each limited to 4 MiB. The v1 limits
below apply to the expanded matrix as well.

```python
from pathlib import Path
from quantum_mcp.csv_input import from_csv

request = from_csv(Path("distances.csv").read_bytes(), name="classroom", threshold_m=500)
```

## Supply your own distance matrix

```json
{
  "schema_version": 1,
  "name": "neighborhood",
  "threshold_m": 500,
  "matrix": {
    "sites": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
    "schools": [
      {"id": "one", "distances_m": [500, 490, null], "status": ["routed", "routed", "unreachable"]},
      {"id": "two", "distances_m": [501, null, 200], "status": ["routed", "snap_rejected", "routed"]}
    ]
  }
}
```

The example above has two optimal pairs, A+C and B+C. Put the values for
each origin in site order. Distances are finite nonnegative metres. A
routed distance counts at or below the threshold without rounding. Supply
null for unreachable or rejected routes. Each origin counts once per
pair. Use 2–8 unique sites and 1–10,000 unique origin IDs. Names and IDs
are printable strings of up to 128 characters with no surrounding spaces.
The CLI accepts up to 4 MiB of JSON. Extra fields are rejected.

## MCP stdio and Python

Configure an MCP client to launch your environment's Python executable
with arguments `["-m", "quantum_mcp", "serve"]`. Call `capabilities` and
`example` with an empty argument object. For `validate`, `solve` and
`compare`, pass the complete object above under the key `request`.
The server uses local computation. It has no provider submission tool.

```python
from quantum_mcp import api

request = api.example()
solution = api.solve(request)
print(solution["exact"], solution["optimum"])
```

An MCP client can export results locally without granting the server file
access. In the client, use the original request and the structured result
from `solve` or `compare` in place of the variables above.

```python
from quantum_mcp import receipts, report

record = receipts.create(request, solution)
pin = record["receipt_sha256"]
report.export(record, pin, "client-report", language="en")
```

The package includes synthetic inputs and a frozen training record. It
requires no credentials, city snapshots, Docker or companion checkout.
The simulation uses a single QAOA layer and three seeds of 1,024 shots each.
Read `exact` and `optimum` for the reference and `pooled.valid_modes` for
the most frequent feasible samples. Invalid strings remain in rate
denominators. The most frequent feasible sample can miss the optimum.
Simulation results do not establish an advantage over enumeration.

## Execution limits and recovery

The solver runs in a separate local Python process. Each calculation gets
its own temporary working directory and library cache. A server or Python
process accepts two simultaneous calculations. A third gets a busy error.
Each worker has a 30-second deadline including interpreter startup and
transfer of the request. Input validation in the parent runs before that
deadline. Send the MCP `notifications/cancelled` notification with the
request ID to cancel an in-flight calculation. On cancellation, timeout or
worker loss the caller discards partial output. Submit the same input again
to retry. There are no automatic retries or provider jobs. CLI calculation
failures use exit status 3. An interrupted CLI exits with status 130.

`validate` returns the compact UTF-8 request size and a per-request data
memory estimate. The 4 MiB input check and the 40 MiB estimate both apply.
For B encoded bytes, M origins and N sites, the estimate in bytes is
`8*B + M*(512 + 128*N) + 2**N*(256 + 8*N)`. This budgets for encoding
and copies, row objects, reachability sets and numerical buffers. Python,
loaded libraries and OS overhead are outside this estimate. The limit is
a planning guard. It does not cap resident memory. A successful comparison
must contain all 3,072 simulated shots. An exact solve uses zero shots.

## Keep and verify a receipt

Receipts include the entire input matrix. Keep them private when the data
is sensitive. Use the Python helper with the request and the result returned
by Python, the CLI or an MCP client. Completed solves, comparisons and
scenarios have receipts.

```python
from quantum_mcp import api, receipts

request = api.example()
receipt = receipts.create(request, api.solve(request))
pin = receipt["receipt_sha256"]
print(receipts.verify(receipt, pin))
```

To generate a complete receipt on the command line, pipe the request to
`quantum-mcp receipt solve` or `quantum-mcp receipt compare`. Save the JSON
as UTF-8 and record the original `receipt_sha256` separately in a trusted
place. Later pipe the receipt to `quantum-mcp verify --sha256 DIGEST`,
replacing DIGEST with that saved value. Verification accepts up to 16 MiB.
It checks the digest, versions, configuration, input and result, then repeats
the same local operation. A comparison replay runs the simulator again.
New timing values can differ. The digest covers the original timings.
Use the same package and environment for replay.

The digest covers the JSON object without its own `receipt_sha256` field.
It uses sorted keys, compact separators and ASCII escapes, as in Python
`json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)`.
It detects changes relative to the saved digest. It provides no digital
signature or proof of authorship.

Creating a receipt snapshots the supplied result. Use verification to
check its contents against a fresh calculation. Replay checks the exact
product and Python versions, and for comparisons also checks simulator
versions and numerical results. Keep the original environment for older
receipts. A different interpreter patch, operating system or numerical
stack can prevent a match.
