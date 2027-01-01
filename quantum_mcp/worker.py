"""Single local calculation, exchanging one input and one complete result."""

from importlib.resources import files
import json
import sys

from . import api, runtime
from .coverage import exact, greedy
from .protocol import load_protocol


def _solve(problem):
    winners = exact(problem)
    optimum = len(problem.covered(winners[0]))
    choice = greedy(problem)
    score = len(problem.covered(choice))
    return {
        "execution_kind": "classical-exact",
        "exact": [[problem.sites[i] for i in pair] for pair in winners],
        "optimum": optimum, "greedy": {"sites": [problem.sites[i] for i in choice],
                                       "coverage": score, "gap": optimum - score},
    }


def _compare(case):
    recipe = load_protocol()
    runtime.check_shots(len(recipe.seeds) * recipe.shots)
    from .comparison import compare_case
    from .qaoa import checked_fit, simulate_case

    fit = checked_fit(files("quantum_mcp").joinpath("fit-v1.json").read_bytes(), api.FIT_SHA256)
    measured = simulate_case(case, fit)
    report = compare_case(case, measured, fit.sha256, fit.indices)
    runtime.check_shots(report["pooled"]["shots"])
    return {**report, "execution_kind": "local-comparison", "decision_method": "exact-enumeration"}


def main(operation):
    raw = sys.stdin.buffer.read(api.MAX_BYTES + 1)
    if len(raw) > api.MAX_BYTES or operation not in (
            "solve", "compare", "tket_compile", "mqt_generate", "pennylane_gradient",
            "qutip_simulate", "qutip_relaxation", "qutip_hahn_echo", "qutip_rabi", "qutip_zeno", "qutip_leggett_garg", "qutip_frequency_sweep",
            "qutip_path_interference", "qutip_excitation_transfer", "qutip_qubit_transfer", "qutip_adiabatic_passage", "qutip_lossy_passage", "qutip_passage_plan", "qutip_cavity_exchange", "qutip_cavity_emission", "qutip_photon_g2", "qutip_photon_counts",
            "qutip_photon_detector", "qutip_ramsey_field", "qutip_thermometry",
            "qutip_tomography", "qutip_helstrom",
            "qutip_bell_witness",
            "qutip_fluorescence",
            "qutip_lifetime",
            "qutip_homodyne",
            "qutip_sideband",
            "qutip_wigner_origin",
            "qutip_fano", "qutip_double_passage", "qutip_telegraph_echo",
            "qutip_noisy_teleportation", "qutip_entanglement_memory", "qutip_link_window",
            "qutip_parallel_links", "qutip_restart_policy", "qutip_otto_cycle", "qutip_ergotropy",
            "qutip_coherence_budget", "qutip_entanglement_swap", "qutip_bell_purification",
            "t1_fit", "mitiq_zne", "mapper_encode", "qaoa_compare", *runtime.QASM_OPERATIONS,
            "cpsat_solve", "highs_solve", "qoblib_solve", "urban_analyze", "dimod_solve", "pulser_emulate",
            "ahs_emulate", "perceval_simulate", "braket_simulate", "azure_simulate", "ionq_simulate",
            "quantinuum_compile", "quantinuum_emulate", "rigetti_teleport", "iqm_simulate", "nature_spectrum",
            "openfermion_spectrum", "qsharp_sample", "qir_compile", "qir_check", "estimator_run", "gym_synthesize",
            "docs_lookup", "transpiler_compile", "lightning_compare", "accelerator_compare", "ghz_compare",
            "leap_compare",
            *runtime.CIRCUIT_OPERATIONS, *runtime.SCENARIOS):
        raise ValueError("Invalid worker request")
    if operation in runtime.QASM_OPERATIONS:
        sys.addaudithook(runtime.worker_offline)
        from .qasm_engine import exchange
        result = exchange(operation, json.loads(raw))
    elif operation == "urban_analyze":
        sys.addaudithook(runtime.worker_offline)
        from .urban_api import compute
        result = compute(json.loads(raw))
    elif operation == "qoblib_solve":
        sys.addaudithook(runtime.worker_offline)
        from .qoblib_api import load_graph
        from .qoblib_engine import compute
        from .circuit_checks import digest
        request = json.loads(raw)
        source, edges = load_graph(request["instance"])
        result = {"request": request, "input_sha256": digest(request),
                  "execution_kind": "local-qoblib-mis", "source": source,
                  "observed": compute(source["vertices"], edges),
                  "physical_device": False, "sampling": False}
    elif operation in ("cpsat_solve", "highs_solve", "dimod_solve", "pulser_emulate",
                       "ahs_emulate", "perceval_simulate", "braket_simulate", "azure_simulate",
                       "ionq_simulate", "quantinuum_compile", "quantinuum_emulate", "rigetti_teleport",
                       "iqm_simulate", "nature_spectrum", "openfermion_spectrum", "qsharp_sample",
                       "qir_compile", "qir_check", "estimator_run", "gym_synthesize", "docs_lookup",
                       "transpiler_compile", "lightning_compare", "accelerator_compare", "ghz_compare",
                       "leap_compare"):
        if operation == "docs_lookup":
            # Create the Windows event loop's private wake-up pair before denying connections.
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        sys.addaudithook(runtime.worker_offline)
        from contextlib import redirect_stdout
        from .circuit_checks import digest
        if operation == "perceval_simulate":
            import os
            os.environ["PCVL_PERSISTENT_PATH"] = os.environ["TEMP"]
            from .perceval_engine import compute
            kind = "local-perceval"
        elif operation == "ahs_emulate":
            from .ahs_engine import compute
            kind = "local-braket-ahs"
        elif operation == "braket_simulate":
            from .braket_engine import compute
            kind = "local-braket-sv"
        elif operation == "azure_simulate":
            from .azure_engine import compute
            kind = "local-azure-fixture"
        elif operation == "ionq_simulate":
            from .ionq_engine import compute
            kind = "local-ionq-native"
        elif operation == "quantinuum_compile":
            from .quantinuum_engine import compute
            kind = "local-quantinuum-h2"
        elif operation == "quantinuum_emulate":
            from .quantinuum_engine import emulate as compute
            kind = "local-quantinuum-pecos"
        elif operation == "leap_compare":
            from .leap_api import compute
            kind = "local-leap-history"
        elif operation in ("accelerator_compare", "ghz_compare"):
            import os
            os.environ.update(CUDA_VISIBLE_DEVICES="-1", QISKIT_IGNORE_USER_SETTINGS="TRUE",
                              QISKIT_PARALLEL="FALSE")
            if operation == "ghz_compare":
                from .ghz_api import compute
                kind = "local-ghz-history"
            else:
                from .accelerator_api import compute
                kind = "local-aer-device"
        elif operation == "lightning_compare":
            from .lightning_api import compute
            kind = "local-lightning-comparison"
        elif operation == "transpiler_compile":
            from .transpiler_engine import compute
            kind = "local-transpilation"
        elif operation == "docs_lookup":
            from .docs_engine import lookup
            kind = "local-api-reference"

            def compute(data):
                try:
                    return loop.run_until_complete(lookup(data))
                finally:
                    loop.close()
        elif operation == "gym_synthesize":
            from .gym_engine import compute
            kind = "local-gym-synthesis"
        elif operation == "estimator_run":
            from .estimator_engine import compute
            kind = "local-resource-estimate"
        elif operation == "qir_compile":
            from .qir_engine import compile_fixture as compute
            kind = "local-qir-compile"
        elif operation == "qir_check":
            from .qir_engine import simulate as compute
            kind = "local-qir-check"
        elif operation == "qsharp_sample":
            from .qsharp_engine import compute
            kind = "local-qsharp-sparse"
        elif operation == "openfermion_spectrum":
            from .openfermion_engine import compute
            kind = "local-openfermion-spectrum"
        elif operation == "nature_spectrum":
            from .nature_engine import compute
            kind = "local-nature-spectrum"
        elif operation == "iqm_simulate":
            from .iqm_engine import compute
            kind = "local-iqm-validation"
        elif operation == "rigetti_teleport":
            from .rigetti_engine import compute
            kind = "local-pyquil-teleportation"
        elif operation == "pulser_emulate":
            from .pulser_engine import compute
            kind = "local-pulser-emulation"
        elif operation == "dimod_solve":
            from .dimod_engine import compute
            kind = "local-dimod-cqm"
        elif operation == "highs_solve":
            from .highs_engine import compute
            kind = "local-highs-mip"
        else:
            from .cpsat_engine import compute
            kind = "local-cp-sat"
        request = json.loads(raw)
        # Dependency diagnostics must never be mixed into the JSON transport.
        with redirect_stdout(sys.stderr):
            result = {**compute(request), "execution_kind": kind,
                      "request": request, "input_sha256": digest(request),
                      "physical_device": False,
                      "sampling": operation in ("ahs_emulate", "perceval_simulate", "quantinuum_emulate",
                                                "rigetti_teleport", "qsharp_sample", "qir_check")}
            if operation == "iqm_simulate":
                result["sampling"] = result["status"] == "accepted"
    elif operation == "qaoa_compare":
        sys.addaudithook(runtime.worker_offline)
        from .qaoa_api import as_case
        request = json.loads(raw)
        case = as_case(request)
        result = {**_compare(case), "execution_kind": "local-direct-qaoa",
                  "request": request, "input_sha256": case.input_sha256,
                  "sampling": True, "physical_device": False}
    elif operation == "mapper_encode":
        sys.addaudithook(runtime.worker_offline)
        from .mapper_engine import compute
        request = json.loads(raw)
        result = {**request, **compute(request), "execution_kind": "local-optimization-mapping"}
    elif operation == "mitiq_zne":
        sys.addaudithook(runtime.worker_offline)
        from .mitiq_engine import compute
        request = json.loads(raw)
        result = {**request, **compute(request), "execution_kind": "local-error-mitigation"}
    elif operation == "t1_fit":
        sys.addaudithook(runtime.worker_offline)
        from .t1_engine import fit
        result = fit(json.loads(raw))
    elif operation == "qutip_fano":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import fano
        result = fano(json.loads(raw))
    elif operation == "qutip_wigner_origin":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import wigner_origin
        result = wigner_origin(json.loads(raw))
    elif operation == "qutip_sideband":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import sideband
        result = sideband(json.loads(raw))
    elif operation == "qutip_homodyne":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import homodyne
        result = homodyne(json.loads(raw))
    elif operation == "qutip_lifetime":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import lifetime
        result = lifetime(json.loads(raw))
    elif operation == "qutip_fluorescence":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import fluorescence
        result = fluorescence(json.loads(raw))
    elif operation == "qutip_bell_witness":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import bell_witness
        result = bell_witness(json.loads(raw))
    elif operation == "qutip_helstrom":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import helstrom
        result = helstrom(json.loads(raw))
    elif operation == "qutip_tomography":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import tomography
        result = tomography(json.loads(raw))
    elif operation == "qutip_thermometry":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import thermometry
        result = thermometry(json.loads(raw))
    elif operation == "qutip_ramsey_field":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import ramsey_field
        result = ramsey_field(json.loads(raw))
    elif operation == "qutip_photon_detector":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import photon_detector
        result = photon_detector(json.loads(raw))
    elif operation == "qutip_photon_counts":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import photon_counts
        result = photon_counts(json.loads(raw))
    elif operation == "qutip_photon_g2":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import photon_g2
        result = photon_g2(json.loads(raw))
    elif operation == "qutip_cavity_emission":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import cavity_emission
        result = cavity_emission(json.loads(raw))
    elif operation == "qutip_cavity_exchange":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import cavity_exchange
        result = cavity_exchange(json.loads(raw))
    elif operation == "qutip_double_passage":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import double_passage
        result = double_passage(json.loads(raw))
    elif operation == "qutip_frequency_sweep":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import frequency_sweep
        result = frequency_sweep(json.loads(raw))
    elif operation == "qutip_path_interference":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import path_interference
        result = path_interference(json.loads(raw))
    elif operation == "qutip_passage_plan":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import passage_plan
        result = passage_plan(json.loads(raw))
    elif operation == "qutip_lossy_passage":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import lossy_passage
        result = lossy_passage(json.loads(raw))
    elif operation == "qutip_adiabatic_passage":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import adiabatic_passage
        result = adiabatic_passage(json.loads(raw))
    elif operation == "qutip_qubit_transfer":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import qubit_transfer
        result = qubit_transfer(json.loads(raw))
    elif operation == "qutip_excitation_transfer":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import excitation_transfer
        result = excitation_transfer(json.loads(raw))
    elif operation == "qutip_leggett_garg":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import leggett_garg
        result = leggett_garg(json.loads(raw))
    elif operation == "qutip_zeno":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import zeno
        result = zeno(json.loads(raw))
    elif operation == "qutip_rabi":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import rabi
        result = rabi(json.loads(raw))
    elif operation == "qutip_ergotropy":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import ergotropy
        result = ergotropy(json.loads(raw))
    elif operation == "qutip_otto_cycle":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import otto_cycle
        result = otto_cycle(json.loads(raw))
    elif operation == "qutip_restart_policy":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import restart_policy
        result = restart_policy(json.loads(raw))
    elif operation == "qutip_parallel_links":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import parallel_links
        result = parallel_links(json.loads(raw))
    elif operation == "qutip_link_window":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import link_window
        result = link_window(json.loads(raw))
    elif operation == "qutip_entanglement_memory":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import entanglement_memory
        result = entanglement_memory(json.loads(raw))
    elif operation == "qutip_noisy_teleportation":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import noisy_teleportation
        result = noisy_teleportation(json.loads(raw))
    elif operation == "qutip_bell_purification":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import bell_purification
        result = bell_purification(json.loads(raw))
    elif operation == "qutip_entanglement_swap":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import entanglement_swap
        result = entanglement_swap(json.loads(raw))
    elif operation == "qutip_coherence_budget":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import coherence_budget
        result = coherence_budget(json.loads(raw))
    elif operation == "qutip_telegraph_echo":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import telegraph_echo
        result = telegraph_echo(json.loads(raw))
    elif operation == "qutip_hahn_echo":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import hahn_echo
        result = hahn_echo(json.loads(raw))
    elif operation == "qutip_relaxation":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import relax
        result = relax(json.loads(raw))
    elif operation == "qutip_simulate":
        sys.addaudithook(runtime.worker_offline)
        from .qutip_engine import simulate
        result = simulate(json.loads(raw))
    elif operation == "pennylane_gradient":
        sys.addaudithook(runtime.worker_offline)
        from .pennylane_engine import evaluate
        result = evaluate(json.loads(raw))
    elif operation == "mqt_generate":
        sys.addaudithook(runtime.worker_offline)
        from .mqt_engine import generate
        result = generate(json.loads(raw))
    elif operation == "tket_compile":
        sys.addaudithook(runtime.worker_offline)
        from .tket_engine import compile_circuit
        result = compile_circuit(json.loads(raw))
    elif operation == "runtime_sample":
        from .runtime_sampler import sample_in_worker
        result = sample_in_worker(json.loads(raw))
    elif operation == "qsim_profile":
        sys.addaudithook(runtime.worker_offline)
        from .qsim_engine import profile
        result = profile(json.loads(raw))
    elif operation == "cirq_simulate":
        sys.addaudithook(runtime.worker_offline)
        from .cirq_engine import simulate
        result = simulate(json.loads(raw))
    elif operation == "circuit_simulate":
        from .circuits import simulate
        result = simulate(json.loads(raw))
    elif operation in runtime.SCENARIOS:
        from . import scenarios
        result = getattr(scenarios, operation)(json.loads(raw))
    else:
        case, metadata, _ = api._prepare(json.loads(raw))
        calculation = _solve(case.problem) if operation == "solve" else _compare(case)
        result = {**metadata, **calculation}
    sys.stdout.buffer.write(json.dumps(result, allow_nan=False,
                                       separators=(",", ":")).encode("ascii"))
