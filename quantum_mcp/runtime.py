"""Per-process capacity, data estimates and cancellable local workers."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
from pathlib import Path
import sys
import sysconfig
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from time import perf_counter_ns


MAX_WORKERS = 2
WORKER_SECONDS = 30
SHOTS = 3072
SCENARIOS = ("thresholds", "alternatives")
QASM_OPERATIONS = ("qasm_import", "qasm_export")
CIRCUIT_OPERATIONS = ("circuit_simulate", "runtime_sample", "cirq_simulate", "qsim_profile")
MAX_DATA_BYTES = 40 * 1024 * 1024
_slots = BoundedSemaphore(MAX_WORKERS)


def estimate(size, origins, sites):
    """Budget for encoded data, row objects, reach sets and numerical buffers."""
    data = 8 * size + origins * (512 + 128 * sites) + (1 << sites) * (256 + 8 * sites)
    if data > MAX_DATA_BYTES:
        raise ValueError("Estimated memory for request data exceeds 40 MiB")
    return data


def check_shots(shots):
    if type(shots) is not int or shots != SHOTS:
        raise ValueError("Expected exactly 3072 simulated measurements")


def _command(operation):
    # On Windows terminate the interpreter itself, never just the venv launcher.
    # Only the current package and this installation's dependencies are needed.
    interpreter = getattr(sys, "_base_executable", sys.executable) if os.name == "nt" else sys.executable
    roots = (str(Path(__file__).resolve().parents[1]), sysconfig.get_path("purelib"),
             sysconfig.get_path("platlib"))
    if operation in ("mitiq_zne", "perceval_simulate", "iqm_simulate"):
        # Load the stdlib-only worker first, then remove the host's site-packages.
        # Mitiq needs another NumPy and Perceval needs another protobuf.
        if operation == "iqm_simulate":
            from .iqm_api import require_native_site
        elif operation == "perceval_simulate":
            from .perceval_api import require_native_site
        else:
            from .mitiq_api import require_native_site
        return [interpreter, "-B", "-I", "-S", "-c",
                "import sys; sys.path.insert(0, sys.argv[2]); "
                "from quantum_mcp.worker import main; sys.path[0] = sys.argv[3]; "
                "main(sys.argv[1])", operation, roots[0], require_native_site()]
    return [interpreter, "-B", "-I", "-S", "-c",
            "import sys; sys.path[:0] = sys.argv[2:]; "
            "from quantum_mcp.worker import main; main(sys.argv[1])",
            operation, *dict.fromkeys(roots)]


def worker_offline(event, args):
    """Reject Python network calls and provider profile reads in single-use workers."""
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
                 "socket.gethostbyaddr", "socket.getnameinfo", "socket.sendto",
                 "socket.sendmsg", "http.client.connect"}:
        raise PermissionError("The local sampler cannot use network services")
    if event == "open" and isinstance(args[0], (str, bytes)):
        name = os.fsdecode(args[0]).lower().replace("\\", "/").rsplit("/", 1)[-1]
        if name in {"qiskit-ibm.json", "qiskitrc"}:
            raise PermissionError("The local sampler cannot read provider accounts")


def _environment(scratch):
    keep = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    for key in ("TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE", "LOCALAPPDATA",
                "APPDATA", "XDG_CACHE_HOME", "XDG_CONFIG_HOME"):
        env[key] = scratch
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               RAYON_NUM_THREADS="1", QISKIT_NUM_PROCS="1", NUMEXPR_NUM_THREADS="1",
               QUTIP_NUM_PROCESSES="1",
               MPLCONFIGDIR=scratch, MPLBACKEND="Agg")
    return env


async def _invoke(operation, payload, scratch):
    from anyio import CancelScope

    # Keep ownership of the process even if an MCP cancellation arrives at spawn.
    with CancelScope(shield=True):
        process = await asyncio.create_subprocess_exec(
            *_command(operation), cwd=scratch, env=_environment(scratch),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        output, errors = await process.communicate(payload)
    finally:
        if process.returncode is None:
            with CancelScope(shield=True):
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                # Drain pipes and reap before releasing the capacity slot.
                await process.communicate()
    if process.returncode:
        # Operator diagnosis only: the tail of stderr goes to the server log and
        # never into the client-facing message (it may contain local paths).
        tail = (errors or b"")[-500:].decode("utf-8", "replace").strip()
        if tail:
            logging.getLogger(__name__).warning(
                "worker %s exited with %s: %s", operation, process.returncode, tail)
        raise RuntimeError("Local calculation interrupted or failed. Retry the request.")
    try:
        return json.loads(output)
    except (ValueError, RecursionError) as exc:
        raise RuntimeError("Incomplete worker output") from exc


async def execute(operation, request):
    """Run a bounded calculation. Cancellation discards all in-flight output."""
    started = perf_counter_ns()
    from .api import _prepare

    kinds = {"solve": "classical-exact", "compare": "local-comparison",
             "tket_compile": "local-compilation",
             "mqt_generate": "local-benchmark",
             "pennylane_gradient": "ideal-gradient",
             "qutip_simulate": "local-dynamics", "qutip_relaxation": "local-dynamics",
             "qutip_hahn_echo": "local-dynamics", "qutip_rabi": "local-dynamics", "qutip_zeno": "local-dynamics",
             "qutip_leggett_garg": "local-dynamics",
             "qutip_path_interference": "local-dynamics",
             "qutip_passage_plan": "local-dynamics",
             "qutip_lossy_passage": "local-dynamics",
             "qutip_adiabatic_passage": "local-dynamics",
             "qutip_qubit_transfer": "local-dynamics",
             "qutip_excitation_transfer": "local-dynamics",
             "qutip_frequency_sweep": "local-dynamics",
             "qutip_cavity_exchange": "local-dynamics",
             "qutip_cavity_emission": "local-dynamics",
             "qutip_photon_g2": "local-dynamics",
             "qutip_photon_counts": "local-dynamics",
             "qutip_photon_detector": "local-dynamics",
             "qutip_ramsey_field": "local-dynamics",
             "qutip_thermometry": "local-dynamics",
             "qutip_tomography": "local-dynamics",
             "qutip_helstrom": "local-dynamics",
             "qutip_bell_witness": "local-dynamics",
             "qutip_fluorescence": "local-dynamics",
             "qutip_lifetime": "local-dynamics",
             "qutip_homodyne": "local-dynamics",
             "qutip_sideband": "local-dynamics",
             "qutip_wigner_origin": "local-dynamics",
             "qutip_fano": "local-dynamics",
             "qutip_double_passage": "local-dynamics",
             "qutip_telegraph_echo": "local-dynamics",
             "qutip_coherence_budget": "local-dynamics",
             "qutip_entanglement_swap": "local-dynamics",
             "qutip_link_window": "local-dynamics",
             "qutip_parallel_links": "local-dynamics",
             "qutip_restart_policy": "local-dynamics", "qutip_otto_cycle": "local-dynamics",
             "qutip_ergotropy": "local-dynamics",
             "qutip_entanglement_memory": "local-dynamics",
             "qutip_noisy_teleportation": "local-dynamics",
             "qutip_bell_purification": "local-dynamics",
             "t1_fit": "synthetic-characterization",
             "mitiq_zne": "local-error-mitigation",
             "mapper_encode": "local-optimization-mapping",
             "qaoa_compare": "local-direct-qaoa",
             "cpsat_solve": "local-cp-sat",
             "highs_solve": "local-highs-mip",
             "dimod_solve": "local-dimod-cqm",
             "pulser_emulate": "local-pulser-emulation",
             "ahs_emulate": "local-braket-ahs",
             "braket_simulate": "local-braket-sv",
             "azure_simulate": "local-azure-fixture",
             "ionq_simulate": "local-ionq-native",
             "quantinuum_compile": "local-quantinuum-h2",
             "quantinuum_emulate": "local-quantinuum-pecos",
             "rigetti_teleport": "local-pyquil-teleportation",
             "iqm_simulate": "local-iqm-validation",
             "nature_spectrum": "local-nature-spectrum",
             "openfermion_spectrum": "local-openfermion-spectrum",
             "qsharp_sample": "local-qsharp-sparse",
             "qir_compile": "local-qir-compile",
             "qir_check": "local-qir-check",
             "estimator_run": "local-resource-estimate",
             "gym_synthesize": "local-gym-synthesis",
             "docs_lookup": "local-api-reference",
             "transpiler_compile": "local-transpilation",
             "lightning_compare": "local-lightning-comparison",
             "accelerator_compare": "local-aer-device",
             "ghz_compare": "local-ghz-history",
             "leap_compare": "local-leap-history",
             "perceval_simulate": "local-perceval",
             "qoblib_solve": "local-qoblib-mis",
             "urban_analyze": "local-urban-coverage",
             **dict.fromkeys(QASM_OPERATIONS, "local-interchange"),
             **dict.fromkeys(SCENARIOS, "classical-exact")}
    if operation in CIRCUIT_OPERATIONS:
        from . import circuits, circuit_api
        kinds[operation] = None
    if operation not in kinds:
        raise ValueError("Unknown local calculation")
    if not _slots.acquire(blocking=False):
        raise RuntimeError("Both local workers are busy. Retry after one finishes.")
    try:
        if operation in QASM_OPERATIONS:
            from . import qasm_engine
            metadata = qasm_engine.prepare(operation, request)
            qasm_engine.require_sdk()
            payload = json.dumps(request, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "urban_analyze":
            from . import urban_api
            metadata, payload, urban_table = urban_api.prepare(request)
        elif operation == "qoblib_solve":
            from . import qoblib_api
            metadata = qoblib_api.prepare(request)
            payload = json.dumps(metadata["request"], allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation in ("cpsat_solve", "highs_solve", "dimod_solve", "pulser_emulate",
                           "ahs_emulate", "perceval_simulate", "braket_simulate", "azure_simulate",
                           "ionq_simulate", "quantinuum_compile", "quantinuum_emulate", "rigetti_teleport",
                           "iqm_simulate", "nature_spectrum", "openfermion_spectrum", "qsharp_sample",
                           "qir_compile", "qir_check", "estimator_run", "gym_synthesize", "docs_lookup",
                           "transpiler_compile", "lightning_compare", "accelerator_compare", "ghz_compare",
                           "leap_compare"):
            if operation == "leap_compare":
                from . import leap_api as solver
            elif operation == "ghz_compare":
                from . import ghz_api as solver
            elif operation == "accelerator_compare":
                from . import accelerator_api as solver
            elif operation == "lightning_compare":
                from . import lightning_api as solver
            elif operation == "transpiler_compile":
                from . import transpiler_api as solver
            elif operation == "docs_lookup":
                from . import docs_api as solver
            elif operation == "gym_synthesize":
                from . import gym_api as solver
            elif operation == "estimator_run":
                from . import estimator_api as solver
            elif operation in ("qir_compile", "qir_check"):
                from . import qir_api as solver
            elif operation == "qsharp_sample":
                from . import qsharp_api as solver
            elif operation == "openfermion_spectrum":
                from . import openfermion_api as solver
            elif operation == "nature_spectrum":
                from . import nature_api as solver
            elif operation == "iqm_simulate":
                from . import iqm_api as solver
            elif operation == "rigetti_teleport":
                from . import rigetti_api as solver
            elif operation in ("quantinuum_compile", "quantinuum_emulate"):
                from . import quantinuum_api as solver
            elif operation == "ionq_simulate":
                from . import ionq_api as solver
            elif operation == "azure_simulate":
                from . import azure_api as solver
            elif operation == "braket_simulate":
                from . import braket_api as solver
            elif operation == "perceval_simulate":
                from . import perceval_api as solver
            elif operation == "ahs_emulate":
                from . import ahs_api as solver
            elif operation == "pulser_emulate":
                from . import pulser_api as solver
            elif operation == "dimod_solve":
                from . import dimod_api as solver
            elif operation == "highs_solve":
                from . import highs_api as solver
            else:
                from . import cpsat_api as solver
            metadata = solver.prepare(request)
            payload = json.dumps(metadata["request"], allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "qaoa_compare":
            from . import qaoa_api
            metadata = qaoa_api.prepare(request)
            payload = json.dumps(metadata["request"], allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "mapper_encode":
            from . import mapper_api
            metadata = mapper_api.prepare(request)
            if mapper_api._installed() != mapper_api.SDK:
                raise RuntimeError("Coverage mapping requires the pinned mapper-local extra")
            payload = json.dumps(metadata, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "mitiq_zne":
            from . import mitiq_api
            metadata = mitiq_api.prepare(request)
            payload = json.dumps(metadata, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "t1_fit":
            from . import t1_engine
            metadata = t1_engine.prepare(request)
            t1_engine.require_sdk()
            payload = json.dumps(request, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation in ("qutip_simulate", "qutip_relaxation", "qutip_hahn_echo", "qutip_rabi", "qutip_zeno", "qutip_leggett_garg",
                           "qutip_path_interference", "qutip_excitation_transfer", "qutip_qubit_transfer", "qutip_adiabatic_passage", "qutip_lossy_passage", "qutip_passage_plan", "qutip_frequency_sweep", "qutip_cavity_exchange", "qutip_cavity_emission",
                           "qutip_photon_g2", "qutip_photon_counts", "qutip_photon_detector",
                           "qutip_ramsey_field", "qutip_thermometry", "qutip_tomography", "qutip_helstrom",
                           "qutip_bell_witness", "qutip_fluorescence", "qutip_lifetime",
                           "qutip_homodyne", "qutip_sideband", "qutip_wigner_origin",
                           "qutip_fano", "qutip_double_passage", "qutip_telegraph_echo",
                           "qutip_coherence_budget", "qutip_entanglement_swap", "qutip_bell_purification",
                           "qutip_noisy_teleportation", "qutip_entanglement_memory", "qutip_link_window",
                           "qutip_parallel_links", "qutip_restart_policy", "qutip_otto_cycle", "qutip_ergotropy"):
            from . import qutip_engine
            prepare_qutip = {"qutip_simulate": qutip_engine.prepare,
                             "qutip_relaxation": qutip_engine.prepare_relaxation,
                             "qutip_hahn_echo": qutip_engine.prepare_echo,
                             "qutip_telegraph_echo": qutip_engine.prepare_telegraph_echo,
                             "qutip_coherence_budget": qutip_engine.prepare_coherence_budget,
                             "qutip_entanglement_swap": qutip_engine.prepare_entanglement_swap,
                             "qutip_link_window": qutip_engine.prepare_link_window,
                             "qutip_parallel_links": qutip_engine.prepare_parallel_links,
                             "qutip_otto_cycle": qutip_engine.prepare_otto_cycle,
                             "qutip_ergotropy": qutip_engine.prepare_ergotropy,
                             "qutip_restart_policy": qutip_engine.prepare_restart_policy,
                             "qutip_entanglement_memory": qutip_engine.prepare_entanglement_memory,
                             "qutip_noisy_teleportation": qutip_engine.prepare_noisy_teleportation,
                             "qutip_bell_purification": qutip_engine.prepare_bell_purification,
                             "qutip_path_interference": qutip_engine.prepare_path_interference,
                             "qutip_passage_plan": qutip_engine.prepare_passage_plan,
                             "qutip_lossy_passage": qutip_engine.prepare_lossy_passage,
                             "qutip_adiabatic_passage": qutip_engine.prepare_adiabatic_passage,
                             "qutip_qubit_transfer": qutip_engine.prepare_qubit_transfer,
                             "qutip_excitation_transfer": qutip_engine.prepare_excitation_transfer,
                             "qutip_leggett_garg": qutip_engine.prepare_leggett_garg,
                             "qutip_zeno": qutip_engine.prepare_zeno,
                             "qutip_rabi": qutip_engine.prepare_rabi,
                             "qutip_frequency_sweep": qutip_engine.prepare_sweep,
                             "qutip_cavity_exchange": qutip_engine.prepare_cavity,
                             "qutip_cavity_emission": qutip_engine.prepare_emission,
                             "qutip_photon_g2": qutip_engine.prepare_g2,
                             "qutip_photon_counts": qutip_engine.prepare_counts,
                             "qutip_photon_detector": qutip_engine.prepare_detector,
                             "qutip_ramsey_field": qutip_engine.prepare_ramsey_field,
                             "qutip_thermometry": qutip_engine.prepare_thermometry,
                             "qutip_tomography": qutip_engine.prepare_tomography,
                             "qutip_bell_witness": qutip_engine.prepare_bell_witness,
                             "qutip_fluorescence": qutip_engine.prepare_fluorescence,
                             "qutip_lifetime": qutip_engine.prepare_lifetime,
                             "qutip_homodyne": qutip_engine.prepare_homodyne,
                             "qutip_sideband": qutip_engine.prepare_sideband,
                             "qutip_wigner_origin": qutip_engine.prepare_wigner_origin,
                             "qutip_fano": qutip_engine.prepare_fano,
                             "qutip_double_passage": qutip_engine.prepare_double_passage,
                             "qutip_helstrom": qutip_engine.prepare_helstrom}[operation]
            metadata = prepare_qutip(request)
            qutip_engine.require_sdk()
            payload = json.dumps(request, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "pennylane_gradient":
            from . import pennylane_engine
            metadata = pennylane_engine.prepare(request)
            pennylane_engine.require_sdk()
            payload = json.dumps(request, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "mqt_generate":
            from . import mqt_engine
            metadata = mqt_engine.prepare(request)
            mqt_engine.require_sdk()
            payload = json.dumps(request, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation == "tket_compile":
            from . import tket_engine
            metadata = tket_engine.prepare(request)
            tket_engine.require_sdk()
            payload = json.dumps(request, allow_nan=False, separators=(",", ":")).encode("ascii")
        elif operation in CIRCUIT_OPERATIONS:
            if operation == "qsim_profile":
                from . import qsim_engine
                metadata = qsim_engine.prepare(request)
                qsim_engine.require_sdk()
            elif operation == "cirq_simulate":
                from . import cirq_engine
                metadata = cirq_engine.prepare(request)
                cirq_engine.require_sdk()
            else:
                metadata = circuits.prepare(request)
            if operation == "runtime_sample":
                from . import runtime_sampler
                runtime_sampler.require_sdk()
                metadata.update(runtime_sampler.LOCAL)
            payload = json.dumps(request, allow_nan=False, separators=(",", ":")).encode("ascii")
            kinds[operation] = "noisy-simulation" if (metadata["readout_error"] or metadata.get("readout_error_one") or any(metadata.get("readout_error_by_qubit", {}).values()) or any(metadata.get("readout_error_one_by_qubit", {}).values())) else "ideal-simulation"
        elif operation in SCENARIOS:
            from .scenarios import prepare
            metadata, payload = prepare(operation, request)
        else:
            _, metadata, payload = _prepare(request)
        try:
            with TemporaryDirectory(prefix="quantum-mcp-") as scratch:
                async with asyncio.timeout(WORKER_SECONDS):
                    result = await _invoke(operation, payload, scratch)
        except TimeoutError as exc:
            raise TimeoutError("Local worker timed out. Retry with a smaller request.") from exc
        if (not isinstance(result, dict) or result.get("execution_kind") != kinds[operation]
                or any(result.get(key) != value for key, value in metadata.items())):
            raise RuntimeError("Incomplete or mismatched worker result")
        if operation in QASM_OPERATIONS:
            return qasm_engine.check_result(metadata, result)
        if operation == "urban_analyze":
            checked = urban_api.check_result(metadata, urban_table, result)
            return {**checked, "wall_ns": perf_counter_ns() - started}
        if operation == "qoblib_solve":
            checked = qoblib_api.check_result(metadata, result)
            return {**checked, "wall_ns": perf_counter_ns() - started}
        if operation in ("cpsat_solve", "highs_solve", "dimod_solve", "pulser_emulate",
                         "ahs_emulate", "perceval_simulate", "braket_simulate", "azure_simulate",
                         "ionq_simulate", "quantinuum_compile", "quantinuum_emulate", "rigetti_teleport",
                         "iqm_simulate", "nature_spectrum", "openfermion_spectrum", "qsharp_sample",
                         "qir_compile", "qir_check", "estimator_run", "gym_synthesize", "docs_lookup",
                         "transpiler_compile", "lightning_compare", "accelerator_compare", "ghz_compare",
                         "leap_compare"):
            if operation == "quantinuum_emulate":
                return {**solver.check_emulation(metadata, result), "wall_ns": perf_counter_ns() - started}
            if operation == "qir_check":
                return {**solver.check_replay(metadata, result), "wall_ns": perf_counter_ns() - started}
            checked = solver.check_result(metadata, result)
            return {**checked, "wall_ns": perf_counter_ns() - started}
        if operation == "qaoa_compare":
            checked = qaoa_api.check_result(metadata, result)
            return {**checked, "wall_ns": perf_counter_ns() - started}
        if operation == "mapper_encode":
            return mapper_api.check_result(metadata, result)
        if operation == "mitiq_zne":
            return mitiq_api.check_result(metadata, result)
        if operation == "t1_fit":
            from .t1_api import check_result
            return check_result(metadata, result)
        if operation in ("qutip_simulate", "qutip_relaxation", "qutip_hahn_echo", "qutip_rabi", "qutip_zeno", "qutip_leggett_garg",
                         "qutip_path_interference", "qutip_excitation_transfer", "qutip_qubit_transfer", "qutip_adiabatic_passage", "qutip_lossy_passage", "qutip_passage_plan", "qutip_frequency_sweep", "qutip_cavity_exchange", "qutip_cavity_emission",
                         "qutip_photon_g2", "qutip_photon_counts", "qutip_photon_detector",
                         "qutip_ramsey_field", "qutip_thermometry", "qutip_tomography", "qutip_helstrom",
                         "qutip_bell_witness", "qutip_fluorescence", "qutip_lifetime",
                         "qutip_homodyne", "qutip_sideband", "qutip_wigner_origin",
                         "qutip_fano", "qutip_double_passage", "qutip_telegraph_echo",
                         "qutip_coherence_budget", "qutip_entanglement_swap", "qutip_bell_purification",
                         "qutip_noisy_teleportation", "qutip_entanglement_memory", "qutip_link_window",
                         "qutip_parallel_links", "qutip_restart_policy", "qutip_otto_cycle", "qutip_ergotropy"):
            from .qutip_api import check_result
            return check_result(metadata, result)
        if operation == "pennylane_gradient":
            from .pennylane_api import check_result
            return check_result(metadata, result)
        if operation == "mqt_generate":
            from .mqt_api import check_result
            return check_result(metadata, result)
        if operation == "tket_compile":
            from .tket_api import check_result
            return check_result(metadata, result)
        if operation in CIRCUIT_OPERATIONS:
            if operation in ("cirq_simulate", "qsim_profile"):
                from . import cirq_engine
                versions = {"cirq_core": cirq_engine.SDK}
                if operation == "qsim_profile":
                    from .qsim_metrics import check_profile
                    check_profile(result.get("profile"), metadata["qubits"])
                    versions["qsimcirq"] = qsim_engine.SDK
                    if result.get("use_gpu") is not False:
                        raise RuntimeError("Expected CPU-only qsim profile")
                circuit_api.check_result(metadata, result, engines=versions)
                if (result["versions"] != versions
                        or result["ideal_probabilities"] != result["expected_probabilities"]
                        or any(result["ideal_probabilities"][k] == 0 for k in result["counts"])):
                    raise RuntimeError("Unexpected ideal simulation result")
                return result
            if operation == "runtime_sample":
                versions = result.get("versions")
                if (result.get("physical_device") is not False or not isinstance(versions, dict)
                        or versions.get("qiskit_ibm_runtime") != runtime_sampler.SDK):
                    raise RuntimeError("Unexpected local sampler result")
            return circuit_api.check_result(metadata, result)
        if operation in SCENARIOS:
            if result.get("operation") != operation:
                raise RuntimeError("Mismatched scenario result")
            if operation == "thresholds":
                rows = result.get("rows")
                if (not isinstance(rows, list) or not rows
                        or [row.get("threshold_m") for row in rows if isinstance(row, dict)]
                        != request["thresholds_m"] or len(rows) != len(request["thresholds_m"])
                        or not all(row.get("optimal_pairs") for row in rows)):
                    raise RuntimeError("Incomplete distance comparison")
            elif not all(isinstance(result.get(k), list)
                         for k in ("gained", "lost", "retained", "excluded")):
                raise RuntimeError("Incomplete origin comparison")
            return result
        if (not result.get("exact") or type(result.get("optimum")) is not int
                or not isinstance(result.get("greedy"), dict)):
            raise RuntimeError("Incomplete or mismatched worker result")
        if operation == "compare":
            pooled = result.get("pooled")
            if not isinstance(pooled, dict) or not isinstance(result.get("simulation"), dict):
                raise RuntimeError("Incomplete comparison")
            check_shots(pooled.get("shots"))
        return result
    finally:
        _slots.release()


def execute_sync(operation, request):
    """Support synchronous callers, including notebooks with a running loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(execute(operation, request))
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, execute(operation, request)).result()
