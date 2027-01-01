"""Compile and simulate local circuits or run the two-site coverage experiment."""

import argparse
import json
from pathlib import Path
import sys

from . import (__version__, api, circuit_api, cirq_api, mapper_api, mitiq_api, mqt_api, pennylane_api,
               cpsat_api, highs_api, qaoa_api, qoblib_api, qasm_api, qsim_api, qutip_api,
               runtime_sampler, t1_api, tket_api, urban_api, canvas_api, dimod_api, pulser_api, ahs_api,
               perceval_api, braket_api, azure_api, ionq_api, quantinuum_api, rigetti_api, iqm_api,
               nature_api, openfermion_api, qsharp_api, qir_api, estimator_api, gym_api, docs_api,
               transpiler_api, lightning_api, accelerator_api, ghz_api, leap_api, bell_api)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _read(limit=api.MAX_BYTES):
    raw = sys.stdin.buffer.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Input exceeds {limit // (1024 * 1024)} MiB")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)


_HISTOGRAM_TOOLS = {
    fn.__name__.replace("_", "-"): fn
    for fn in (circuit_api.circuit_compare_histograms, circuit_api.circuit_fidelity,
               circuit_api.circuit_marginal,
               circuit_api.circuit_conditional, circuit_api.circuit_compare_noise,
               circuit_api.circuit_correlation, circuit_api.circuit_qubit_summary,
               circuit_api.circuit_compare_qubit_summary,
               circuit_api.circuit_compare_correlation,
               circuit_api.circuit_compare_mutual_information,
               circuit_api.circuit_compare_parity, circuit_api.circuit_compare_marginal,
               circuit_api.circuit_compare_entropy, circuit_api.circuit_compare_ising_energy,
               circuit_api.circuit_compare_conditional, circuit_api.circuit_confidence,
               circuit_api.circuit_significance, circuit_api.circuit_entropy,
               circuit_api.circuit_mutual_information, circuit_api.circuit_parity,
               circuit_api.circuit_hamming_weight, circuit_api.circuit_compare_hamming_weight,
               circuit_api.circuit_ising_energy, circuit_api.circuit_readout_correct,
               circuit_api.circuit_top_states, circuit_api.circuit_shots_needed,
               circuit_api.circuit_merge_counts, circuit_api.circuit_homogeneity,
               circuit_api.circuit_independence, circuit_api.circuit_chsh,
               circuit_api.circuit_compare_independence,
               circuit_api.circuit_compare_top_states, circuit_api.circuit_compare_chsh,
               circuit_api.circuit_chsh_circuits, circuit_api.circuit_chsh_noise,
               circuit_api.circuit_readout_estimate,
               circuit_api.circuit_readout_estimate_mixed,
               circuit_api.circuit_readout_calibrate_correct,
               circuit_api.circuit_compare_noise_calibrated, circuit_api.circuit_rank_histograms,
               circuit_api.circuit_success_rate, circuit_api.circuit_compare_success_rate,
               circuit_api.circuit_coupling_check,
               circuit_api.circuit_heavy_output, circuit_api.circuit_linear_xeb)
}


def _histogram_tool(action, request):
    """Run a measured-histogram tool from a JSON object whose keys are its argument names.

    Unknown or missing keys are rejected; value types are validated by the tool itself
    (counts and indices must be real integers, as over MCP). Only circuit-compare-noise simulates (locally, same seed
    twice); the others execute no circuit.
    """
    import inspect
    fn = _HISTOGRAM_TOOLS[action]
    params = inspect.signature(fn).parameters
    if not isinstance(request, dict):
        raise ValueError("Input must be a JSON object")
    unknown = sorted(set(request) - set(params))
    missing = sorted(name for name, p in params.items()
                     if p.default is inspect.Parameter.empty and name not in request)
    if unknown or missing:
        raise ValueError(f"{action} takes keys {list(params)}; unknown {unknown}, missing {missing}")
    return fn(**request)


def _import_csv(args):
    from .csv_input import from_csv, metres
    threshold = metres(args.threshold_m)
    if args.file is None:
        raw = sys.stdin.buffer.read(api.MAX_BYTES + 1)
    else:
        with args.file.open("rb") as stream:
            raw = stream.read(api.MAX_BYTES + 1)
    request = from_csv(raw, name=args.name, threshold_m=threshold, dialect=args.dialect)
    if args.output is None:
        # Keep console pipes lossless on legacy Windows code pages when possible.
        payload = json.dumps(request, separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(payload) > api.MAX_BYTES:
            payload = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        sys.stdout.buffer.write(payload)
        if len(payload) < api.MAX_BYTES:
            sys.stdout.buffer.write(b"\n")
        return
    metadata = api.validate(request)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(request, out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    print(json.dumps(metadata, allow_nan=False))


def _command_help(fn, *, summary=False):
    """Escape literal percentages in docstrings for argparse help expansion."""
    text = fn.__doc__ or ""
    if summary:
        text = text.partition("\n")[0]
    return text.replace("%", "%%")


def main():
    parser = argparse.ArgumentParser(description=__doc__, prog="quantum-mcp")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="action", required=True)
    operations = {f.__name__: f for f in
                  (api.capabilities, api.example, api.validate, api.solve, api.compare,
                   api.thresholds, api.alternatives)}
    calculations = ("solve", "compare", "thresholds", "alternatives")
    for name, fn in operations.items():
        commands.add_parser(name, help=_command_help(fn))
    for fn in (cirq_api.cirq_capabilities, cirq_api.cirq_example, cirq_api.cirq_simulate,
               qsim_api.qsim_capabilities, qsim_api.qsim_example, qsim_api.qsim_profile,
               tket_api.tket_capabilities, tket_api.tket_example, tket_api.tket_compile,
               mqt_api.mqt_capabilities, mqt_api.mqt_example, mqt_api.mqt_generate,
               pennylane_api.pennylane_capabilities, pennylane_api.pennylane_example,
               pennylane_api.pennylane_gradient,
               qutip_api.qutip_capabilities, qutip_api.qutip_example, qutip_api.qutip_simulate,
               qutip_api.qutip_relaxation, qutip_api.qutip_hahn_echo, qutip_api.qutip_rabi, qutip_api.qutip_zeno,
               qutip_api.qutip_leggett_garg, qutip_api.qutip_path_interference,
               qutip_api.qutip_excitation_transfer, qutip_api.qutip_qubit_transfer,
               qutip_api.qutip_adiabatic_passage,
               qutip_api.qutip_lossy_passage,
               qutip_api.qutip_passage_plan,
               qutip_api.qutip_frequency_sweep, qutip_api.qutip_cavity_exchange, qutip_api.qutip_cavity_emission,
               qutip_api.qutip_photon_g2, qutip_api.qutip_photon_counts, qutip_api.qutip_photon_detector,
               qutip_api.qutip_ramsey_field, qutip_api.qutip_thermometry, qutip_api.qutip_tomography,
               qutip_api.qutip_helstrom, qutip_api.qutip_bell_witness, qutip_api.qutip_fluorescence,
               qutip_api.qutip_lifetime, qutip_api.qutip_homodyne,
               qutip_api.qutip_sideband,
               qutip_api.qutip_wigner_origin,
               qutip_api.qutip_fano, qutip_api.qutip_double_passage, qutip_api.qutip_telegraph_echo,
               qutip_api.qutip_coherence_budget, qutip_api.qutip_entanglement_swap,
               qutip_api.qutip_link_window, qutip_api.qutip_parallel_links, qutip_api.qutip_restart_policy,
               qutip_api.qutip_entanglement_memory, qutip_api.qutip_otto_cycle, qutip_api.qutip_ergotropy,
               qutip_api.qutip_bell_purification, qutip_api.qutip_noisy_teleportation,
               t1_api.t1_capabilities, t1_api.t1_example, t1_api.t1_fit,
               mitiq_api.mitiq_capabilities, mitiq_api.mitiq_example, mitiq_api.mitiq_zne,
               mapper_api.mapper_capabilities, mapper_api.mapper_example, mapper_api.mapper_encode,
               qaoa_api.qaoa_capabilities, qaoa_api.qaoa_example, qaoa_api.qaoa_compare,
               cpsat_api.cpsat_capabilities, cpsat_api.cpsat_example, cpsat_api.cpsat_solve,
               cpsat_api.cpsat_site_equity, cpsat_api.cpsat_zone_assignment, cpsat_api.cpsat_site_deadline,
               highs_api.highs_capabilities, highs_api.highs_example, highs_api.highs_solve,
               dimod_api.dimod_capabilities, dimod_api.dimod_example, dimod_api.dimod_solve,
               pulser_api.pulser_capabilities, pulser_api.pulser_example, pulser_api.pulser_emulate,
               pulser_api.pulser_blockade_sets,
               ahs_api.ahs_capabilities, ahs_api.ahs_example, ahs_api.ahs_emulate,
               braket_api.braket_capabilities, braket_api.braket_example,
               braket_api.braket_simulate, braket_api.braket_reconcile,
               azure_api.azure_capabilities, azure_api.azure_example,
               azure_api.azure_simulate, azure_api.azure_reconcile,
               ionq_api.ionq_capabilities, ionq_api.ionq_example,
               ionq_api.ionq_simulate, ionq_api.ionq_reconcile,
               quantinuum_api.quantinuum_capabilities, quantinuum_api.quantinuum_example,
               quantinuum_api.quantinuum_compile, quantinuum_api.quantinuum_reconcile,
               quantinuum_api.quantinuum_emulate,
               rigetti_api.rigetti_capabilities, rigetti_api.rigetti_example,
               rigetti_api.rigetti_teleport, rigetti_api.rigetti_reconcile,
              iqm_api.iqm_capabilities, iqm_api.iqm_example, iqm_api.iqm_simulate, iqm_api.iqm_reconcile,
              nature_api.nature_capabilities, nature_api.nature_example, nature_api.nature_spectrum,
              nature_api.nature_rotational_distance, nature_api.nature_anharmonicity,
              openfermion_api.openfermion_capabilities, openfermion_api.openfermion_example,
              openfermion_api.openfermion_spectrum,
              qsharp_api.qsharp_capabilities, qsharp_api.qsharp_example,
              qsharp_api.qsharp_sample, qsharp_api.qsharp_chsh,
              qir_api.qir_capabilities, qir_api.qir_example, qir_api.qir_compile, qir_api.qir_verify,
              estimator_api.estimator_capabilities, estimator_api.estimator_example,
              estimator_api.estimator_run, estimator_api.estimator_verify,
              gym_api.gym_capabilities, gym_api.gym_example, gym_api.gym_synthesize, gym_api.gym_verify,
              docs_api.docs_capabilities, docs_api.docs_example, docs_api.docs_lookup, docs_api.docs_verify,
              transpiler_api.transpiler_capabilities, transpiler_api.transpiler_example,
              transpiler_api.transpiler_compile, transpiler_api.transpiler_verify,
              lightning_api.lightning_capabilities, lightning_api.lightning_example,
              lightning_api.lightning_compare,
              accelerator_api.accelerator_capabilities, accelerator_api.accelerator_example,
              accelerator_api.accelerator_compare, accelerator_api.accelerator_classify,
              ghz_api.ghz_capabilities, ghz_api.ghz_example, ghz_api.ghz_compare, ghz_api.ghz_verify,
              leap_api.leap_capabilities, leap_api.leap_example, leap_api.leap_limits,
              leap_api.leap_compare, leap_api.leap_verify,
              bell_api.bell_capabilities, bell_api.bell_example, bell_api.bell_check, bell_api.bell_verify,
               perceval_api.perceval_capabilities, perceval_api.perceval_example, perceval_api.perceval_simulate,
               perceval_api.perceval_interferometer, perceval_api.perceval_visibility,
               perceval_api.perceval_phase, perceval_api.perceval_coherence, perceval_api.perceval_hbt,
               perceval_api.perceval_heralding, perceval_api.perceval_heralded_hbt,
               perceval_api.perceval_multiplex, perceval_api.perceval_herald_detector,
               qoblib_api.qoblib_capabilities, qoblib_api.qoblib_example,
               qoblib_api.qoblib_solve, qoblib_api.qoblib_check,
               urban_api.urban_capabilities, urban_api.urban_analyze,
               canvas_api.canvas_capabilities, canvas_api.canvas_export,
               qasm_api.qasm_capabilities, qasm_api.qasm_example, qasm_api.qasm_export,
               qasm_api.qasm_import,
               runtime_sampler.runtime_capabilities, runtime_sampler.runtime_example,
               runtime_sampler.runtime_sample, circuit_api.circuit_capabilities, circuit_api.circuit_example,
               circuit_api.circuit_validate, circuit_api.circuit_simulate, circuit_api.receipt):
        action = "circuit-receipt" if fn is circuit_api.receipt else fn.__name__.replace("_", "-")
        operations[action] = fn
        commands.add_parser(action, help=_command_help(fn))
    for fn in _HISTOGRAM_TOOLS.values():
        commands.add_parser(fn.__name__.replace("_", "-"), help=_command_help(fn, summary=True))
    commands.add_parser("circuit-serve", help="Serve the local circuit tools over MCP stdio.")
    commands.add_parser("runtime-serve", help="Serve local SamplerV2 tools over MCP stdio.")
    commands.add_parser("cirq-serve", help="Serve ideal Cirq simulation tools over MCP stdio.")
    commands.add_parser("qsim-serve", help="Serve ideal qsim profiling tools over MCP stdio.")
    commands.add_parser("tket-serve", help="Serve local pytket compilation tools over MCP stdio.")
    commands.add_parser("mqt-serve", help="Serve local MQT Bench generation over MCP stdio.")
    commands.add_parser("pennylane-serve", help="Serve local PennyLane gradients over MCP stdio.")
    commands.add_parser("qutip-serve", help="Serve local QuTiP dynamics over MCP stdio.")
    commands.add_parser("t1-serve", help="Serve synthetic T1 characterization over MCP stdio.")
    commands.add_parser("mitiq-serve", help="Serve two-scale Mitiq noise mitigation over MCP stdio.")
    commands.add_parser("mapper-serve", help="Serve local two-site coverage mapping over MCP stdio.")
    commands.add_parser("qaoa-serve", help="Serve local QAOA comparisons over MCP stdio.")
    commands.add_parser("cpsat-serve", help="Serve local OR-Tools CP-SAT coverage over MCP stdio.")
    commands.add_parser("highs-serve", help="Serve local HiGHS coverage and tie analysis over MCP stdio.")
    commands.add_parser("dimod-serve", help="Serve local dimod coverage with pair exclusions.")
    commands.add_parser("pulser-serve", help="Explore local blockade geometry and two-atom pulses.")
    commands.add_parser("ahs-serve", help="Sample a local Braket AHS register over MCP stdio.")
    commands.add_parser("braket-serve", help="Verify local JAQCD circuits and replay offline task histories.")
    commands.add_parser("azure-serve", help="Verify Azure Quantum job fixtures without a workspace.")
    commands.add_parser("ionq-serve", help="Simulate native IonQ gates locally with Qiskit.")
    commands.add_parser("quantinuum-serve", help="Compile locally for the offline Quantinuum H2 profile.")
    commands.add_parser("rigetti-serve", help="Explore conditional corrections with local pyQuil.")
    commands.add_parser("iqm-serve", help="Check IQM gate placement on a synthetic three-qubit line.")
    commands.add_parser("nature-serve", help="Explore local H2 spectra and diatomic rotor distances.")
    commands.add_parser("openfermion-serve", help="Compare two qubit encodings of a Hubbard dimer.")
    commands.add_parser("qsharp-serve", help="Explore two-qubit correlations using the local QDK.")
    commands.add_parser("qir-serve", help="Compile and verify QIR fixtures locally.")
    commands.add_parser("estimator-serve", help="Estimate adder resources using the local QDK.")
    commands.add_parser("gym-serve", help="Compare exact actions in Qiskit Gym with basic routing.")
    commands.add_parser("docs-serve", help="Look up versioned SDK references offline.")
    commands.add_parser("transpiler-serve", help="Compile and verify circuits on synthetic targets.")
    commands.add_parser("lightning-serve", help="Compare two-rank Lightning shifts with serial CPU results.")
    commands.add_parser("accelerator-serve", help="Check reported Aer devices against CPU controls.")
    commands.add_parser("ghz-serve", help="Compare published GHZ frequencies to exact CPU results.")
    commands.add_parser("leap-serve", help="Check archived annealing results without a provider connection.")
    commands.add_parser("bell-serve", help="Evaluate a bounded two-qubit Bell histogram offline.")
    commands.add_parser("perceval-serve", help="Explore single- and two-photon interference over MCP stdio.")
    commands.add_parser("qoblib-serve", help="Serve two local QOBLIB independent set benchmarks.")
    commands.add_parser("urban-serve", help="Serve the two verified Urban MCP walking matrices.")
    commands.add_parser("canvas-serve", help="Prepare local OLDT Canvas alternatives over stdio.")
    commands.add_parser("qasm-serve", help="Serve bounded OpenQASM 3 exchange over MCP stdio.")
    check = commands.add_parser("circuit-verify", help="Check a circuit receipt by local replay.")
    check.add_argument("--sha256", required=True, help="Original circuit receipt SHA-256.")
    importer = commands.add_parser("import-csv", help="Convert a UTF-8 distance matrix to v1 JSON.")
    importer.add_argument("file", nargs="?", type=Path, help="CSV file, defaults to standard input.")
    importer.add_argument("--name", required=True, help="Analysis name.")
    importer.add_argument("--threshold-m", required=True, help="Inclusive metres with a decimal point.")
    importer.add_argument("--dialect", choices=("standard", "decimal-comma"), default="standard")
    importer.add_argument("--output", type=Path, help="New JSON file. Otherwise print the request.")
    receipt = commands.add_parser("receipt", help="Run a calculation and return a JSON receipt.")
    receipt.add_argument("operation", choices=calculations)
    verify = commands.add_parser("verify", help="Check the original digest and replay a receipt.")
    verify.add_argument("--sha256", required=True, help="Receipt SHA-256 saved separately.")
    export = commands.add_parser("export", help="Create an offline report in a new directory.")
    export.add_argument("operation", choices=(*calculations, "receipt"))
    export.add_argument("directory", help="New directory under an existing parent.")
    export.add_argument("--sha256", help="Original receipt SHA-256, required for receipt input.")
    export.add_argument("--language", choices=("en", "es"), default="en")
    export.add_argument("--source", help="Data credit and license for your matrix.")
    commands.add_parser("serve", help="Serve the local tools over MCP stdio.")
    args = parser.parse_args()
    if args.action == "canvas-serve":
        canvas_api.serve()
        return 0
    if args.action == "urban-serve":
        urban_api.serve()
        return 0
    if args.action == "qoblib-serve":
        qoblib_api.serve()
        return 0
    if args.action == "perceval-serve":
        perceval_api.serve()
        return 0
    if args.action == "bell-serve":
        bell_api.serve()
        return 0
    if args.action == "leap-serve":
        leap_api.serve()
        return 0
    if args.action == "ghz-serve":
        ghz_api.serve()
        return 0
    if args.action == "accelerator-serve":
        accelerator_api.serve()
        return 0
    if args.action == "lightning-serve":
        lightning_api.serve()
        return 0
    if args.action == "transpiler-serve":
        transpiler_api.serve()
        return 0
    if args.action == "docs-serve":
        docs_api.serve()
        return 0
    if args.action == "gym-serve":
        gym_api.serve()
        return 0
    if args.action == "estimator-serve":
        estimator_api.serve()
        return 0
    if args.action == "qir-serve":
        qir_api.serve()
        return 0
    if args.action == "qsharp-serve":
        qsharp_api.serve()
        return 0
    if args.action == "openfermion-serve":
        openfermion_api.serve()
        return 0
    if args.action == "nature-serve":
        nature_api.serve()
        return 0
    if args.action == "iqm-serve":
        iqm_api.serve()
        return 0
    if args.action == "rigetti-serve":
        rigetti_api.serve()
        return 0
    if args.action == "quantinuum-serve":
        quantinuum_api.serve()
        return 0
    if args.action == "ionq-serve":
        ionq_api.serve()
        return 0
    if args.action == "azure-serve":
        azure_api.serve()
        return 0
    if args.action == "braket-serve":
        braket_api.serve()
        return 0
    if args.action == "ahs-serve":
        ahs_api.serve()
        return 0
    if args.action == "pulser-serve":
        pulser_api.serve()
        return 0
    if args.action == "dimod-serve":
        dimod_api.serve()
        return 0
    if args.action == "highs-serve":
        highs_api.serve()
        return 0
    if args.action == "cpsat-serve":
        cpsat_api.serve()
        return 0
    if args.action == "qaoa-serve":
        qaoa_api.serve()
        return 0
    if args.action == "mapper-serve":
        mapper_api.serve()
        return 0
    if args.action == "mitiq-serve":
        mitiq_api.serve()
        return 0
    if args.action == "t1-serve":
        t1_api.serve()
        return 0
    if args.action == "qutip-serve":
        qutip_api.serve()
        return 0
    if args.action == "pennylane-serve":
        pennylane_api.serve()
        return 0
    if args.action == "mqt-serve":
        mqt_api.serve()
        return 0
    if args.action == "qasm-serve":
        qasm_api.serve()
        return 0
    if args.action == "tket-serve":
        tket_api.serve()
        return 0
    if args.action == "qsim-serve":
        qsim_api.serve()
        return 0
    if args.action == "cirq-serve":
        cirq_api.serve()
        return 0
    if args.action == "runtime-serve":
        runtime_sampler.serve()
        return 0
    if args.action == "circuit-serve":
        circuit_api.serve()
        return 0
    if args.action == "serve":
        from .server import serve
        serve()
        return 0
    try:
        if args.action == "import-csv":
            _import_csv(args)
            return 0
        if args.action == "circuit-verify":
            result = circuit_api.verify(_read(), args.sha256)
        elif args.action in _HISTOGRAM_TOOLS:
            result = _histogram_tool(args.action, _read())
        elif args.action == "export":
            from . import report
            options = {"source": args.source, "language": args.language}
            if args.operation == "receipt":
                if not args.sha256:
                    raise ValueError("Receipt export requires --sha256")
                result = report.export(_read(16 * 1024 * 1024), args.sha256,
                                       args.directory, **options)
            else:
                if args.sha256 is not None:
                    raise ValueError("--sha256 applies only to receipt input")
                result = report.run_and_export(_read(), args.operation, args.directory, **options)
        elif args.action == "verify":
            from .receipts import verify as replay
            result = replay(_read(16 * 1024 * 1024), args.sha256)
        elif args.action == "receipt":
            from .receipts import create
            request = _read()
            result = create(request, operations[args.operation](request))
        else:
            inputs = () if args.action in ("example", "capabilities", "runtime-example",
                                            "runtime-capabilities", "circuit-example",
                                            "circuit-capabilities", "cirq-example",
                                            "cirq-capabilities", "qsim-example",
                                            "qsim-capabilities", "tket-example",
                                            "tket-capabilities", "qasm-example",
                                            "qasm-capabilities", "mqt-example",
                                            "mqt-capabilities", "pennylane-example",
                                            "pennylane-capabilities", "qutip-example",
                                            "qutip-capabilities", "t1-example",
                                            "t1-capabilities", "mitiq-example",
                                            "mitiq-capabilities", "mapper-example",
                                            "mapper-capabilities", "qaoa-example",
                                            "qaoa-capabilities", "cpsat-example",
                                            "cpsat-capabilities", "highs-example",
                                            "highs-capabilities", "qoblib-example",
                                            "qoblib-capabilities", "urban-capabilities",
                                            "canvas-capabilities", "dimod-capabilities",
                                            "dimod-example", "pulser-example",
                                            "pulser-capabilities", "ahs-capabilities",
                                            "ahs-example", "perceval-example",
                                            "braket-capabilities", "braket-example",
                                            "azure-capabilities", "azure-example",
                                            "ionq-capabilities", "ionq-example",
                                            "quantinuum-capabilities", "quantinuum-example",
                                            "rigetti-capabilities", "rigetti-example",
                                            "iqm-capabilities", "iqm-example",
                                            "nature-capabilities", "nature-example",
                                            "openfermion-capabilities", "openfermion-example",
                                            "qsharp-capabilities", "qsharp-example",
                                            "qir-capabilities", "qir-example",
                                            "estimator-capabilities", "estimator-example",
                                            "gym-capabilities", "gym-example",
                                            "docs-capabilities", "docs-example",
                                            "transpiler-capabilities", "transpiler-example",
                                            "lightning-capabilities", "lightning-example",
                                            "accelerator-capabilities", "accelerator-example",
                                            "ghz-capabilities", "ghz-example",
                                            "leap-capabilities", "leap-example",
                                            "bell-capabilities", "bell-example",
                                            "perceval-capabilities") else (_read(),)
            result = operations[args.action](*inputs)
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    except (ValueError, RecursionError, OverflowError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    except (RuntimeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print(json.dumps({"error": "Calculation interrupted"}), file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
