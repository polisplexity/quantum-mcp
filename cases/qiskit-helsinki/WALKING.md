# Urban MCP to Quantum MCP · walking pilot

Internal research, 15 December 2026 (Mexico City). One job on ibm_kingston,
Open Plan in us-east. The IBM receipt uses UTC on 16 December. No production service.

## Inputs and isolation

Use sibling checkouts of quantum-mcp and urban-mcp. Urban MCP revision
31e553ebd8b882e5596084126a58716fb3d219d3, walking image ID
sha256:e74d5df005c13b510d78883ea718acc848d0f5e83cc6c9767fd02c871fa6fafc.
Follow the [walking recipe](https://github.com/polisplexity/urban-mcp/tree/31e553ebd8b882e5596084126a58716fb3d219d3/cases/two-city-walking)
to build urban-mcp-walking:dev and restore the 10 November 2026 snapshots
in urban-mcp/.urban-mcp/walking/inputs. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) for the source and derived data.

collect.py mounts walking_matrix.py and inputs read-only in the offline walking
image. The extension uses Urban MCP's own verification, graph, catalog and snap
functions. It compares every matrix value from native execution and MCP stdio
after walking_status and walking_graph_info. It never receives the IBM credential.
The local files in runs/walking-v1 are ignored by Git. The two original matrix
hashes are locked in pair_model.py. No global host configuration is required.

## Reproduction

From this case directory with Python 3.11 and the project's virtual environment:

```sh
python -m pip install -r requirements-pilot.txt
python -m unittest test_walking_pilot test_walking_offline
python pilot.py reproduce
python pilot.py result
python report.py
```

Reproduce uses the preinstalled offline Docker image with read-only snapshots.
It collects both matrices, then compares native and MCP Aer counts using
those new matrices in both processes. Use `python pilot.py local` to reuse
the archived matrices. Each collection, simulation or report command prints
its own new directory or file under `runs/walking-local-*`. Keep
`runs/walking-v1` read-only, including the original submission lock.

The default result tool and viewer require the pinned archival IBM receipt.
Both fail offline if it is missing or its bytes differ. The viewer also
checks the two original matrices, counts and graphs. It labels the best
observed result separately from every most frequent valid pair, keeping
invalid codes in the denominator. A local simulation cannot replace a
recorded hardware measurement.
For a stdio client use the environment's Python executable and the absolute
path to quantum_walking.py. Default tools are simulate_walking(city) and
walking_hardware_result(). Only the explicit pilot.py submit action enables
a one-job server. A lock, job or result in either the archive or the separate
`runs/walking-hardware` directory prevents resubmission. Only the explicitly
enabled server can poll a separate live job.
Investigate provider history before recovering any interrupted attempt.

IBM credentials are resolved by keyring under Quantum-MCP / open-instance
in the Windows user vault. The personal key inherits user permissions.
The runtime requires exactly one matching Open instance and checks region,
backend binding, remaining quota and circuit limits before submission.
The job contains two circuits and uses a 30-second execution limit.
Never store a key, account CRN or login token in project files.

## Study design

Each central disk has radius 2 km with an extra 2 km graph buffer. The eight
hypothetical sites are walking nodes nearest targets at 900 m, clockwise
from grid north in 45-degree increments (EPSG:3067 Helsinki, EPSG:28992
Amsterdam). Locations are mapped in WGS84. Site offsets describe placement,
not travel. School representative-point connectors up to 150 m are added
to directed network shortest paths. Unreachable and rejected routes stay
null with separate flags. Each distinct school object counts once per pair
when either route is at most 1,200 m. Set union was checked against row-wise
enumeration. Multiple objects may represent one school. No inference about
pupils, entrances, service capacity, permission to build or citywide access.

Classical processing scored all 28 pairs before circuit creation. Indices
0–27 in lexicographic combination order select two distinct sites. Read
five measured bits as a binary integer with qubit 0 at right. Indices
28–31 score −1, below any feasible score. The depth-one QAOA circuit
uses a uniform initial state, diagonal cost phase and X mixer. A classical
16 × 16 grid maximizes expected penalized coverage. A separate Qiskit
statevector checks the selected expectation. Compilation seed 8142.
One 1,024-shot sample per Aer seed (8142, 8143, 8144), then 1,024 shots
per city on IBM. The pre-hardware check required at least one optimal
sample and total variation distance at most 0.20 from the ideal distribution
over all 32 states. This is an engineering tolerance, not a significance test.

| Study area | Exact best | Score | Aer optimal hits | IBM optimal hits | IBM valid | IBM mode and score | TV distance |
|---|---|---:|---:|---:|---:|---|---:|
| Helsinki | NE + S | 27/48 | 170/3072 | 44/1024 | 944 | SE + S, 19 | 0.1026 |
| Amsterdam | SE + NW | 18/40 | 423/3072 | 133/1024 | 938 | SE + NW, 18 | 0.1219 |

Each city has one optimum. Invalid outcomes remain in the denominator.
Sampling variability and calibration matter. A single run cannot show
speedup or superiority. The exact reference suffices for this small task.
Hardware depths were 166 and 158. IBM reported 0.044138 RU for both.
The local hardware.json includes job ID, timestamps, calibration date,
logical and ISA hashes, depth, layout, scores, raw counts and distributions.
Each city JSON holds its matrix, input provenance and geometry. The
corresponding -aer.json holds the matched simulation and timings.
