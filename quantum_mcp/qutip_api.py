"""Local two-level dynamics with independent checks for every sampled observable."""

from decimal import Decimal, localcontext
from fractions import Fraction
from math import ceil, cos, cosh, exp, expm1, gcd, hypot, lgamma, log, log2, log10, log1p, pi, sin, sinh, sqrt
from typing import Any

from . import __version__, qutip_engine, runtime
from .circuit_checks import digest


TOLERANCE = 1e-9
BELL_BASES = ("XX", "YY", "ZZ")
BELL_STATES = ("Phi+", "Phi-", "Psi+", "Psi-")
SERIES = ("x", "y", "z", "purity", "trace")


def qutip_capabilities() -> dict[str, Any]:
    """Describe local QuTiP models, units, observables and numerical limits."""
    installed = qutip_engine._installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only", "device": "CPU",
        "operations": ["qutip_capabilities", "qutip_example", "qutip_simulate", "qutip_relaxation",
                       "qutip_hahn_echo", "qutip_rabi", "qutip_zeno", "qutip_leggett_garg",
                       "qutip_path_interference", "qutip_excitation_transfer", "qutip_qubit_transfer",
                       "qutip_adiabatic_passage", "qutip_lossy_passage", "qutip_passage_plan",
                       "qutip_frequency_sweep", "qutip_cavity_exchange",
                       "qutip_cavity_emission", "qutip_photon_g2", "qutip_photon_counts",
                       "qutip_photon_detector", "qutip_ramsey_field", "qutip_thermometry",
                       "qutip_tomography", "qutip_helstrom", "qutip_bell_witness", "qutip_fluorescence",
                       "qutip_lifetime", "qutip_homodyne", "qutip_sideband", "qutip_wigner_origin",
                       "qutip_fano", "qutip_double_passage", "qutip_telegraph_echo",
                       "qutip_coherence_budget", "qutip_entanglement_swap",
                       "qutip_bell_purification", "qutip_noisy_teleportation", "qutip_entanglement_memory",
                       "qutip_link_window", "qutip_parallel_links", "qutip_restart_policy",
                       "qutip_otto_cycle", "qutip_ergotropy"],
        "coherence_budget": {
            "solver": "QuTiP Liouvillian matrix exponential for compatible bounds only",
            "inputs": "closed T1 and T2 intervals in us, each [lower, upper] in [0.01, 1000]",
            "model": "1/T2 = 1/(2 T1) + pure dephasing rate, Markovian, no heating",
            "status": "all, some or none of the supplied pairs satisfy T2 <= 2 T1",
            "bounds": "physical rate endpoints in order, empty when no pair is compatible",
            "series": "excited population and +X contrast at min(T1, T2) for each endpoint",
            "example": {"schema_version": 1, "t1_interval_us": [2, 3], "t2_interval_us": [3, 5]}},
        "telegraph_echo": {
            "model": "equally likely +/- detuning, random switches throughout each experiment",
            "detuning_rad_per_us": [0, 10], "switch_rate_per_us": [0, 10],
            "rate_convention": "jump rate out of either sign, not the correlation decay rate",
            "pulse": "instantaneous X at t/2 for each t, no reset of the sign",
            "times_us": "2 to 101 points from zero to at most 10 us, minimum step 1e-6 us",
            "series": ["ramsey_x", "echo_x"], "contrast": ["ramsey", "echo"],
            "example": {"schema_version": 1, "detuning_rad_per_us": 2,
                        "switch_rate_per_us": 1, "times_us": [0, .5, 1, 1.5, 2, 3]}},
        "double_passage": {
            "initial_state": "|0>", "solver": "sesolve", "duration_us": [1e-6, 10],
            "pulse": "two ramps of duration_us each, drive off at +A during each independent wait",
            "control": "erase Z-basis coherences after the first ramp, retain both populations",
            "half_span_rad_per_us": [1e-9, 10], "zero_drive_allowed": True,
            "positive_drive_rad_per_us": [qutip_engine.MIN_DRIVE, 10],
            "waits_us": "2 to 101 waits starting at zero, maximum 10 us, minimum step 1e-6 us",
            "example": {"schema_version": 1, "drive_rad_per_us": 2, "half_span_rad_per_us": 8,
                        "duration_us": 1, "waits_us": [0, .2, .4, .6, .8]}},
        "fano": {
            "model": "independent identical pulses, number-resolving detection",
            "pulses": [1, 1_000_000], "histogram": "2 to 65 integer counts starting at zero photons",
            "readout": {"bounded": "known physical maximum at the final bin",
                        "unbounded": "exact observations, no known maximum",
                        "overflow": "last bin pools its label and higher counts"},
            "status": ["sub_poisson", "super_poisson", "inconclusive", "zero_mean",
                       "unknown_support", "overflow"],
            "example": {"schema_version": 1, "pulses": 10000, "histogram": [2000, 8000, 0, 0],
                        "readout": "bounded"}},
        "wigner_origin": {
            "model": "single oscillator, independent trials, correct classified parity",
            "trials": [1, 1_000_000], "counts": "0 <= even + odd <= trials, remainder unclassified",
            "confidence": .95, "convention": "W(0,0)=parity/pi for [x,p]=i",
            "status": ["negative", "positive", "inconclusive"],
            "example": {"schema_version": 1, "even": 100, "odd": 900, "trials": 1000}},
        "sideband": {
            "model": "thermal oscillator, isolated first sidebands with matched pulses, no background",
            "trials": [1, 1_000_000], "excited": "0 to trials", "pulse_ns": [1, 1_000_000],
            "confidence": .95, "status": ["bounded", "lower_bound", "upper_bound", "unresolved", "incompatible"],
            "example": {"schema_version": 1, "red": {"excited": 1000, "trials": 100000, "pulse_ns": 100},
                        "blue": {"excited": 3000, "trials": 100000, "pulse_ns": 100}}},

        "homodyne": {
            "model": "two independent Gaussian records, fixed phase, matched voltage gain and bandwidth",
            "samples": [2, 1_000_000], "variance_mv2": [1e-12, 1e12], "gain": [1e-6, 1e6],
            "confidence": .95, "reduction_db": "-10 log10(signal variance / vacuum variance)",
            "status": ["below_vacuum", "above_vacuum", "inconclusive"],
            "illustrative_variance_ratio": [.25, 4],
            "example": {"schema_version": 1, "signal": {"samples": 1000, "variance_mv2": .5, "gain": 10},
                        "vacuum": {"samples": 1000, "variance_mv2": 1, "gain": 10}},
        },
        "lifetime": {
            "model": "one initially excited emitter, one radiative channel, perfect detection",
            "bin_ends_ns": "2 to 64 strictly increasing integers in [1, 1000000], starting after zero",
            "counts": "first emissions per interval (previous, end], including empty bins",
            "no_emission": "trials still excited at the last endpoint", "total_trials": [1, 1000000],
            "method": "grouped likelihood within a simultaneous 95% DKW survival band",
            "status": ["estimated", "lower_bound", "upper_bound", "unresolved", "incompatible"],
            "example": {"schema_version": 1, "bin_ends_ns": [1000, 2000, 3000, 4000],
                        "counts": [8000, 4000, 2000, 1000], "no_emission": 1000},
        },
        "fluorescence": {
            "model": "resonant continuous drive, one radiative channel, steady state",
            "drive_rad_per_us": [.05, 20], "emission_per_us": [.25, 4], "drive_over_rate": [.1, 10],
            "span_rad_per_us": [.1, 40], "odd_points": [5, 401],
            "density": "inelastic photon flux per angular frequency offset from the drive",
            "peaks": "strict interior maxima on the grid, step <= rate/4 and half-span >= drive + rate",
            "status": ["central_only", "triplet", "insufficient_resolution", "insufficient_span"],
            "example": {"schema_version": 1, "drive_rad_per_us": 6, "emission_per_us": 1,
                        "span_rad_per_us": 9, "points": 181},
        },
        "restart_policy": {
            "model": "fixed memory cutoff, fresh independent attempts from the next round, first swap ends trial",
            "inputs": "same as parallel_links, limits 0 through rounds-1 are evaluated automatically",
            "objective": "maximize probability of entangled endpoints by the deadline, keep all exact ties",
            "effort": "per trial, count one attempt per active source and one restart per discard before deadline",
            "example": {"schema_version": 1, "left_weights": [7, 1, 1, 1],
                        "right_weights": [1, 0, 0, 0], "interval_us": 1.25, "rounds": 4,
                        "left_success_probability": .5, "right_success_probability": .5, "dephasing_per_us": 1},
        },
        "parallel_links": {
            "model": "independent synchronized AB and CD attempts until each first success, ideal corrected swap",
            "bell_order": list(BELL_STATES),
            "sources": "left_weights and right_weights each have four integers 0 to 1000000, positive sum",
            "rounds": "1 to 32, left_success_probability and right_success_probability each in [0, 1]",
            "dephasing_per_us": "same for either waiting memory, zero or [1e-9, 5]",
            "interval_us": "at least 1e-6, at most 10 us across all rounds",
            "outputs": "both links, tie, waiting side, timeout and entangled AD probabilities, by-gap dynamics",
            "example": {"schema_version": 1, "left_weights": [7, 1, 1, 1],
                        "right_weights": [1, 0, 0, 0], "interval_us": 0.5, "rounds": 4,
                        "left_success_probability": 0.5, "right_success_probability": 0.5,
                        "dephasing_per_us": 1},
        },
        "link_window": {
            "model": "AB stored until first CD success, then corrected Bell swap on BC",
            "bell_order": list(BELL_STATES),
            "sources": "left_weights and right_weights each have four integers 0 to 1000000, positive sum",
            "dephasing_per_us": "on B only, zero or [1e-9, 5]",
            "attempts": "1 to 32, independent with fixed success_probability in [0, 1]",
            "interval_us": "at least 1e-6, at most 10 us in total, first try ends after one interval",
            "outputs": "AD populations, negativity and first success per attempt, entangled, separable and timeout probabilities",
            "example": {"schema_version": 1, "left_weights": [7, 1, 1, 1],
                        "right_weights": [1, 0, 0, 0], "interval_us": 0.5,
                        "attempts": 4, "success_probability": 0.5, "dephasing_per_us": 1},
        },
        "entanglement_memory": {
            "model": "Bell mixture AB, pure dephasing of B at coherence rate gamma",
            "bell_order": list(BELL_STATES),
            "inputs": "four integer weights, 0 to 1000000 each, positive total",
            "dephasing_per_us": "zero or [1e-9, 5]",
            "times_us": "2 to 101 times from zero through at most 10 us, minimum step 1e-6 us",
            "outputs": "negativity, Bell populations, loss status, continuous and sampled loss times",
            "example": {"schema_version": 1, "memory_weights": [7, 1, 1, 1], "dephasing_per_us": 1,
                        "times_us": [0, 0.6931471805599453, 1.0986122886681098, 2]}},
        "noisy_teleportation": {
            "model": "shared Bell mixture, ideal Bell measurement and full Pauli correction",
            "bell_order": list(BELL_STATES), "input_order": list(qutip_engine.TELEPORT_INPUTS),
            "inputs": "four integer resource weights, 0 to 1000000 each, positive sum",
            "outputs": "six input fidelities, mean, minimum, tied best and worst inputs, raw and corrected branches",
            "example": {"schema_version": 1, "resource_weights": [8, 0, 2, 0]}},
        "bell_purification": {
            "model": "two identical independent Bell mixtures, one ideal bilateral CNOT, keep equal Z bits",
            "bell_order": list(BELL_STATES),
            "inputs": "four common integer weights, 0 to 1000000 each, positive sum",
            "outputs": "success probability, yield per input pair, Phi+ fidelity before and if kept",
            "example": {"schema_version": 1, "bell_weights": [8, 0, 2, 0]}},
        "entanglement_swap": {
            "model": "independent Bell-diagonal pairs AB and CD, ideal Bell measurement on BC",
            "bell_order": list(BELL_STATES),
            "inputs": "four integer weights per source, 0 to 1000000 each, positive total",
            "outputs": "AD after correction on D, squared overlap with Phi+, negativity and all branches",
            "example": {"schema_version": 1, "left_weights": [9, 1, 0, 0],
                        "right_weights": [8, 0, 2, 0]}},
        "bell_witness": {
            "model": "Phi+ fidelity witness from two-qubit parity counts",
            "basis_order": list(BELL_BASES), "bell_order": list(BELL_STATES),
            "shots_per_basis": [1, 1_000_000], "confidence": .95, "separable_limit": .5,
            "status": ["entanglement_detected", "inconclusive", "incompatible_counts"],
            "example": {"schema_version": 1, "xx_counts": {"00": 50, "11": 50},
                        "yy_counts": {"01": 50, "10": 50}, "zz_counts": {"00": 50, "11": 50}},
        },
        "helstrom": {
            "model": "two known qubit density matrices, one copy, equal error costs",
            "prior_a": [0, 1], "axis_order": ["x", "y", "z"], "guess_a_order": ["a", "b"],
            "decision": ["measure", "always_a", "always_b"],
            "eigenvalue_tie_tolerance": qutip_engine.HELSTROM_TIE,
            "example": {"schema_version": 1, "prior_a": .5,
                        "state_a": {"real": [[1, 0], [0, 0]], "imag": [[0, 0], [0, 0]]},
                        "state_b": {"real": [[.5, .5], [.5, .5]], "imag": [[0, 0], [0, 0]]}}},
        "tomography": {
            "model": "one qubit, independent Pauli measurements on identically prepared copies",
            "method": "linear inversion without projection", "count_order": ["+1", "-1"],
            "shots_per_axis": [1, 1000000], "status": ["pure", "mixed", "outside_bloch_ball"],
            "raw_series": "Pauli X,Y,Z and row-major real and imaginary entries before positivity check",
            "uncertainty": "simultaneous 95% Hoeffding intervals with a union bound over X,Y,Z",
            "example": {"schema_version": 1, "x_counts": [80, 20], "y_counts": [90, 10],
                        "z_counts": [50, 50]}},
        "ergotropy": {
            "model": "maximum energy decrease of one qubit under a cyclic unitary drive",
            "gap_ghz": [.1, 20], "bloch": "x, y, z in the unit ball, ground at +Z",
            "min_nonzero_magnitude": 1e-100,
            "outputs": "initial, passive and extractable energies in J and a right-handed Bloch rotation",
            "example": {"schema_version": 1, "gap_ghz": 4, "bloch": {"x": 1, "y": 0, "z": 0}}},
        "otto_cycle": {
            "model": "ideal two-level Otto cycle, fixed energy basis, full equilibrium on both contacts",
            "gap_ghz": [.1, 20], "temperature_k": [.02, 5],
            "ordering": "cold < hot for both ordinary transition frequencies and absolute temperatures",
            "outputs": "heat entering and work delivered in J per cycle, engine efficiency or refrigerator COP",
            "regimes": ["engine", "refrigerator", "balanced"],
            "example": {"schema_version": 1, "cold_gap_ghz": 4, "hot_gap_ghz": 6,
                        "cold_temperature_k": .1, "hot_temperature_k": .2}},
        "thermometry": {
            "model": "two-level detailed balance, diagonal initial state, constant jump rates",
            "solvers": ["mesolve", "steadystate"], "gap_ghz": [.001, 100],
            "initial_excited": [0, 1], "positive_rates_per_us": [qutip_engine.MIN_DECAY, 5],
            "rates": "up_per_us and down_per_us, at most one zero",
            "regimes": ["finite_temperature", "zero_temperature", "infinite_temperature", "inverted"],
            "temperature_k": "null for equal rates or inversion, conditional on thermal balance",
            "example": {"schema_version": 1, "gap_ghz": 5, "up_per_us": .1, "down_per_us": .9,
                        "initial_excited": 0, "times_us": [0, .5, 1, 2, 5, 10]}},
        "ramsey_field": {
            "model": "static field along Z, known zero initial phase, positive contrast",
            "solver": "Qobj.expm", "abs_gyro_rad_per_us_per_uT": [.001, 10],
            "field_range_uT": "closed increasing pair, |gyro * field| <= 10 rad/us",
            "readings": "one or two distinct time_us in [0.01, 10], with signed Pauli x and y",
            "contrast": [1e-6, 1], "direction_tolerance": 1e-7,
            "series_order": "first_candidates_uT, then input reading order, unit contrast",
            "status": ["unique", "ambiguous", "incompatible"],
            "example": {"schema_version": 1, "gyro_rad_per_us_per_uT": pi/2, "field_range_uT": [-4, 4],
                        "readings": [{"time_us": 1, "x": 0, "y": .8}, {"time_us": .5, "x": .6, "y": .6}]}},
        "photon_detector": {
            "model": "incoherently pumped two-level emitter", "solver": "mesolve",
            "start": ["after_emission", "stationary"], "count_window": "(0, t]",
            "pump_per_us": list(qutip_engine.SOURCE_RATE_RANGE),
            "emission_per_us": list(qutip_engine.SOURCE_RATE_RANGE),
            "efficiency": [0, 1], "dark_per_us": [0, 5],
            "minimum_positive_efficiency_or_dark_per_us": qutip_engine.MIN_DETECTOR,
            "background": "independent Poisson", "dead_time_us": 0,
            "series": ["no_signal", "signal"],
            "probabilities": ["no_click", "signal_only", "dark_only", "both", "click"],
            "dark_only_given_click": "fraction of positive windows due solely to dark events, null if undefined",
            "example": {"schema_version": 1, "pump_per_us": 1, "emission_per_us": 1,
                        "start": "after_emission", "efficiency": .6, "dark_per_us": .05,
                        "times_us": [0, .1, 1, 2, 5]}},
        "photon_counts": {
            "model": "incoherently pumped two-level emitter", "solver": "mesolve",
            "start": ["after_emission", "stationary"], "count_window": "(0, t]",
            "pump_per_us": list(qutip_engine.SOURCE_RATE_RANGE),
            "emission_per_us": list(qutip_engine.SOURCE_RATE_RANGE),
            "series": ["zero", "one", "two_or_more"],
            "best_sample_us": "supplied duration with the highest probability of exactly one emission",
            "example": {"schema_version": 1, "pump_per_us": 1, "emission_per_us": 1,
                        "start": "after_emission", "times_us": [0, 1, 2, 2.45, 3, 5]}},
        "photon_g2": {
            "initial_state": "stationary", "model": "incoherently pumped two-level emitter",
            "solver": "coherence_function_g2", "method": "diag",
            "pump_per_us": list(qutip_engine.SOURCE_RATE_RANGE),
            "emission_per_us": list(qutip_engine.SOURCE_RATE_RANGE),
            "series": ["g2", "steady_excited", "conditional_excited"],
            "g2": "conditional photon flux divided by stationary flux at each delay",
            "flux_unit": "photons/us", "half_recovery_us": "delay at half the stationary flux",
            "example": {"schema_version": 1, "pump_per_us": 1, "emission_per_us": 1,
                        "times_us": [0, log(2)/2, 1, 2, 5]}},
        "cavity_emission": {
            "initial_state": "|e,0>", "solver": "mesolve", "model": "single-port Jaynes-Cummings",
            "detuning_convention": "emitter minus cavity", "detuning_rad_per_us": [-10, 10],
            "zero_coupling_allowed": True, "positive_coupling_rad_per_us": [qutip_engine.MIN_COUPLING, 10],
            "zero_leakage_allowed": True, "positive_leakage_per_us": [qutip_engine.MIN_DECAY, 5],
            "series": ["emitter_excited", "one_photon", "emitted"],
            "deadline_us": "last observation", "flux_per_us": "leakage_per_us times one_photon",
            "interval_probability": "unconditional output probability between successive observations",
            "example": {"schema_version": 1, "coupling_rad_per_us": 1, "detuning_rad_per_us": 0,
                        "leakage_per_us": 4, "times_us": [0, .5, 1, 2, 3]}},
        "cavity_exchange": {
            "initial_state": "|e,0>", "solver": "sesolve", "model": "lossless Jaynes-Cummings",
            "detuning_convention": "emitter minus cavity", "detuning_rad_per_us": [-10, 10],
            "zero_coupling_allowed": True, "positive_coupling_rad_per_us": [qutip_engine.MIN_COUPLING, 10],
            "series": list(qutip_engine.CAVITY_SERIES), "coherence": "<e,0|rho|g,1>",
            "first_peak_us": "analytic first photon maximum, null for zero coupling",
            "example": {"schema_version": 1, "coupling_rad_per_us": pi/2,
                        "detuning_rad_per_us": 0, "times_us": [0, .5, 1, 1.5, 2]}},
        "frequency_sweep": {
            "initial_state": "|0>", "detuning": "linear from -half_span_rad_per_us to +half_span_rad_per_us",
            "duration_us": [1e-6, 10], "last_time_us": "must equal duration_us",
            "half_span_rad_per_us": [0, 10], "zero_drive_allowed": True,
            "positive_drive_rad_per_us": [qutip_engine.MIN_DRIVE, 10],
            "series": ["excited", "ground", "x", "y", "purity", "trace"],
            "example": {"schema_version": 1, "drive_rad_per_us": 2, "half_span_rad_per_us": 8,
                        "duration_us": 1, "times_us": [0, .5, 1]}},
        "path_interference": {
            "paths": ["A-B-D", "A-C-D"], "control_path": "A-B-D",
            "series": list(qutip_engine.PATH_SERIES),
            "link_rad_per_us": [qutip_engine.MIN_COUPLING, 10], "phase_rad": [-pi, pi],
            "phase_direction": "C to D", "time_range_us": [0, 10],
            "times_us": "2 to 101 points from zero, at least 1e-6 us apart",
            "example": {"schema_version": 1, "link_rad_per_us": 1, "phase_rad": pi,
                        "times_us": [0, pi/4, pi/2, pi/sqrt(2)]}},
        "passage_plan": {
            "series": list(qutip_engine.LOSSY_PASSAGE_SERIES),
            "orders": list(qutip_engine.PASSAGE_ORDERS),
            "positive_peak_rad_per_us": [qutip_engine.MIN_COUPLING, 10], "zero_peak_allowed": True,
            "positive_middle_decay_per_us": [qutip_engine.MIN_DECAY, 5], "zero_decay_allowed": True,
            "durations_us": [1e-6, 10], "distinct_durations": [1, qutip_engine.MAX_PASSAGE_DURATIONS],
            "min_arrival": [0, 1], "max_loss": [0, 1],
            "selection": "shortest listed duration meeting both inclusive limits, receiver first on ties",
            "example": {"schema_version": 1, "peak_rad_per_us": 2, "middle_decay_per_us": 0.5,
                        "durations_us": [8, 1, 6, 7], "min_arrival": 0.9, "max_loss": 0.05}},
        "lossy_passage": {
            "series": list(qutip_engine.LOSSY_PASSAGE_SERIES),
            "orders": list(qutip_engine.PASSAGE_ORDERS),
            "summary_per_order": ["final_arrival", "final_loss", "final_on_sites_1_and_2",
                                  "ideal_final_arrival"],
            "positive_peak_rad_per_us": [qutip_engine.MIN_COUPLING, 10], "zero_peak_allowed": True,
            "positive_middle_decay_per_us": [qutip_engine.MIN_DECAY, 5], "zero_decay_allowed": True,
            "duration_us": [1e-6, 10],
            "times_us": "2 to 101 points from zero to duration_us inclusive, at least 1e-6 us apart",
            "example": {"schema_version": 1, "peak_rad_per_us": 2, "duration_us": 8,
                        "middle_decay_per_us": 0.5, "times_us": [0, 2, 4, 6, 8]}},
        "adiabatic_passage": {
            "series": list(qutip_engine.PASSAGE_SERIES),
            "orders": list(qutip_engine.PASSAGE_ORDERS),
            "summary_per_order": ["final_arrival", "max_sampled_middle", "max_continuous_middle"],
            "positive_peak_rad_per_us": [qutip_engine.MIN_COUPLING, 10], "zero_allowed": True,
            "duration_us": [1e-6, 10],
            "times_us": "2 to 101 points from zero to duration_us inclusive, at least 1e-6 us apart",
            "example": {"schema_version": 1, "peak_rad_per_us": 2, "duration_us": 8,
                        "times_us": [0, 2, 4, 6, 8]}},
        "qubit_transfer": {
            "input_order": list(qutip_engine.PAULI_INPUTS), "receiver_correction": "Z",
            "series": list(qutip_engine.QUBIT_TRANSFER_SERIES),
            "positive_coupling_rad_per_us": [qutip_engine.MIN_COUPLING, 10],
            "zero_coupling_allowed": True, "time_range_us": [0, 10],
            "times_us": "2 to 101 points from zero, at least 1e-6 us apart",
            "example": {"schema_version": 1, "left_rad_per_us": 1, "right_rad_per_us": 1,
                        "times_us": [0, pi/sqrt(2)/2, pi/sqrt(2), 2*pi/sqrt(2)]}},
        "excitation_transfer": {
            "basis": ["|100>", "|010>", "|001>"], "initial_state": "|100>",
            "series": list(qutip_engine.TRANSFER_SERIES),
            "positive_coupling_rad_per_us": [qutip_engine.MIN_COUPLING, 10],
            "zero_coupling_allowed": True, "time_range_us": [0, 10],
            "times_us": "2 to 101 points from zero, at least 1e-6 us apart",
            "example": {"schema_version": 1, "left_rad_per_us": 1, "right_rad_per_us": 1,
                        "times_us": [0, pi/sqrt(2)/2, pi/sqrt(2), 2*pi/sqrt(2)]}},
        "leggett_garg": {
            "initial_state": "|0>", "pulse": "constant", "zero_drive_allowed": True,
            "positive_drive_rad_per_us": [qutip_engine.MIN_DRIVE, 10],
            "detuning_rad_per_us": [-10, 10], "tau_us": [1e-6, 5],
            "protocol": "measure Z separately at each pair of times 0, tau, 2*tau and in a three-readout control",
            "series": ["pair_01", "pair_12", "pair_02", "triple_012"],
            "example": {"schema_version": 1, "drive_rad_per_us": pi/3, "detuning_rad_per_us": 0,
                        "tau_us": 1}},
        "zeno": {
            "initial_state": "|0>", "pulse": "constant", "zero_drive_allowed": True,
            "positive_drive_rad_per_us": [qutip_engine.MIN_DRIVE, 10],
            "detuning_rad_per_us": [-10, 10], "duration_us": [1e-6, 10], "measurements": [1, 100],
            "protocol": "equally spaced instantaneous Z measurements including the endpoint, no reset or feedback",
            "series": ["ground", "excited", "all_ground", "returned_ground", "uninterrupted_ground"],
            "example": {"schema_version": 1, "drive_rad_per_us": pi, "detuning_rad_per_us": 0,
                        "duration_us": 1, "measurements": 2}},
        "rabi": {"initial_state": "|0>", "pulse": "constant", "zero_drive_allowed": True,
                 "positive_drive_rad_per_us": [qutip_engine.MIN_DRIVE, 10],
                 "detuning_rad_per_us": [-10, 10], "series": ["excited", "ground", "purity", "trace"],
                 "first_peak_us": "analytic first maximum, null for zero drive",
                 "example": {"schema_version": 1, "drive_rad_per_us": pi,
                             "detuning_rad_per_us": 0, "times_us": [0, 1, 2]}},
        "hahn_echo": {"offsets": "equally weighted +/- detuning_rad_per_us",
                      "detuning_rad_per_us": [0, 10], "pulse": "instantaneous X at t/2 for each t",
                      "series": ["ramsey_x", "echo_x"], "contrast": ["ramsey", "echo"],
                      "example": {"schema_version": 1, "detuning_rad_per_us": pi/2,
                                  "gamma_per_us": 0, "times_us": [0, 1, 2]}},
        "relaxation": {"initial_state": "|1>", "collapse": "sqrt(decay_per_us) * |0><1|",
                       "zero_decay_allowed": True, "positive_decay_per_us": [qutip_engine.MIN_DECAY, 5],
                       "series": ["excited", "ground", "purity", "trace"],
                       "example": {"schema_version": 1, "decay_per_us": log(2), "times_us": [0, 1, 2]}},
        "required_sdk": qutip_engine.SDK, "installed_sdk": installed,
        "sdk_ready": installed == qutip_engine.SDK,
        "initial_state": "+x", "hamiltonian_over_hbar": "omega_rad_per_us * Z / 2",
        "collapse": "sqrt(gamma_per_us / 2) * Z", "time_unit": "us",
        "observable_unit": "dimensionless", "series": list(SERIES),
        "solver": "mesolve", "method": "vern9", "atol": 1e-12, "rtol": 1e-12,
        "abs_tolerance": TOLERANCE, "shots": None,
        "limits": {"omega_rad_per_us": [-10, 10], "gamma_per_us": [0, 5],
                   "times_us": [0, 10], "first_time_us": 0, "minimum_step_us": 1e-6,
                   "points": [2, 101], "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def qutip_example() -> dict[str, Any]:
    """Return a two-microsecond precession with a two-microsecond coherence time."""
    return {"schema_version": 1, "omega_rad_per_us": pi, "gamma_per_us": 0.5,
            "times_us": [0, 0.5, 1, 1.5, 2]}


def qutip_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Simulate precession and pure dephasing and check every time point."""
    return runtime.execute_sync("qutip_simulate", request)


def qutip_restart_policy(request: dict[str, Any]) -> dict[str, Any]:
    """Compare fixed wait limits for discarding a stored pair and restarting both sources."""
    return runtime.execute_sync("qutip_restart_policy", request)


def qutip_parallel_links(request: dict[str, Any]) -> dict[str, Any]:
    """Find how often two independent links entangle the endpoints by a shared deadline."""
    return runtime.execute_sync("qutip_parallel_links", request)


def qutip_link_window(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate the chance a second link arrives in time to entangle the endpoints."""
    return runtime.execute_sync("qutip_link_window", request)


def qutip_entanglement_memory(request: dict[str, Any]) -> dict[str, Any]:
    """Find how long a stored Bell mixture stays entangled under pure dephasing."""
    return runtime.execute_sync("qutip_entanglement_memory", request)


def qutip_noisy_teleportation(request: dict[str, Any]) -> dict[str, Any]:
    """Compare the transfer of six qubit states with a noisy shared Bell pair."""
    return runtime.execute_sync("qutip_noisy_teleportation", request)


def qutip_bell_purification(request: dict[str, Any]) -> dict[str, Any]:
    """Compare the conditional Phi+ fidelity gain with the cost of consuming two pairs."""
    return runtime.execute_sync("qutip_bell_purification", request)


def qutip_entanglement_swap(request: dict[str, Any]) -> dict[str, Any]:
    """Predict the corrected end pair for independent Bell-diagonal links."""
    return runtime.execute_sync("qutip_entanglement_swap", request)


def qutip_bell_witness(request: dict[str, Any]) -> dict[str, Any]:
    """Bound the Phi+ overlap from three sets of measured two-qubit counts."""
    return runtime.execute_sync("qutip_bell_witness", request)


def qutip_helstrom(request: dict[str, Any]) -> dict[str, Any]:
    """Predict the best single-copy decision between two qubit preparations."""
    return runtime.execute_sync("qutip_helstrom", request)


def _dephased_bell_series(masses, rate, times):
    """Resolve the same parity-sector decay for memory and corrected links."""
    total = sum(masses)
    series = {key: [] for key in (*BELL_STATES, "negativity")}
    flags = []
    with localcontext() as ctx:
        ctx.prec = 70
        gamma = Decimal(str(rate))
        for t in times:
            contrast = (-gamma * Decimal(str(t))).exp()
            excess = Decimal(0)
            for i, label in enumerate(BELL_STATES):
                a, b = masses[i], masses[i ^ 1]
                difference = (a - b) * contrast
                series[label].append(float((a + b + difference) / (2*total)))
                excess = max(excess, difference - (total - a - b))
            # Decide before rounding populations or times for display.
            # Equality is separable, but even a tiny positive excess counts.
            flags.append(excess > 0)
            series["negativity"].append(float(excess / (2*total)))
    return series, flags


def _swap_decay(meta, times):
    # Compose the two Pauli error distributions exactly. A phase flip on
    # the waiting qubit commutes with this convolution on Bell labels.
    weights = _swap_probabilities(meta)
    total = sum(meta["left_weights"]) * sum(meta["right_weights"])
    masses = [int(w * total) for w in weights]
    return _dephased_bell_series(masses, meta["dephasing_per_us"], times)


def _restart_policy_model(meta):
    """Renewal calculation over fresh starts, independent of the two waiting queues."""
    n = meta["rounds"]
    interval = Decimal(str(meta["interval_us"]))
    series, flags = _swap_decay(meta, (k * interval for k in range(n)))
    series.update(gap_probability=[], mean_restarts=[], mean_source_attempts=[])
    p, q = (Fraction(str(meta[side+"_success_probability"])) for side in ("left", "right"))
    a, b = 1-p, 1-q
    # A fresh start either produces two failures, an immediate swap, or
    # one pair. A lone success followed by d-1 misses costs another try.
    waiting = [p*b**d + q*a**d for d in range(1, n+1)]
    both = [p*q] + [p*q*(a**d + b**d) for d in range(1, n)]
    policies, scores = [], []
    for limit in meta["wait_limits_rounds"]:
        # After exactly limit+1 ticks a lone success with no match renews
        # the process. No restart is charged at the end of the last tick.
        reset = waiting[limit]
        fresh = [Fraction(1)]
        prefix = [Fraction(0), Fraction(1)]
        for i in range(1, n):
            fresh.append(a*b*fresh[-1] + (reset*fresh[i-limit-1] if i > limit else 0))
            prefix.append(prefix[-1]+fresh[-1])
        gaps = [mass*prefix[n-d] if d <= limit else 0 for d, mass in enumerate(both)]
        restarts = reset*prefix[n-limit-1]
        attempts = 2*prefix[n] + sum(waiting[d-1]*prefix[n-d] for d in range(1, limit+1))
        complete = sum(gaps)
        useful = sum((v for v, ok in zip(gaps, flags, strict=True) if ok), Fraction(0))
        if not (0 <= useful <= complete <= 1 and 0 <= restarts <= n-1 and 2 <= attempts <= 2*n):
            raise RuntimeError("Inconsistent restart policy")
        series["gap_probability"].extend(map(float, gaps))
        series["mean_restarts"].append(float(restarts))
        series["mean_source_attempts"].append(float(attempts))
        scores.append(useful)
        policies.append({"wait_rounds": limit, "link_probability": float(complete),
                         "entangled_probability": float(useful), "separable_probability": float(complete-useful),
                         "timeout_probability": float(1-complete), "mean_restarts": float(restarts),
                         "mean_source_attempts": float(attempts)})
    best = max(scores)
    return series, {"policies": policies, "entangled_by_gap": flags,
                    "best_wait_rounds": [i for i, v in enumerate(scores) if v == best],
                    "best_entangled_probability": float(best), "wait_entangled_probability": float(scores[-1]),
                    "gain_over_wait": float(best-scores[-1]), "physical_device": False, "sampling": False}


def _check_restart_policy(series, summary):
    for point in zip(*(series[key] for key in BELL_STATES), strict=True):
        if abs(sum(point)-1) > TOLERANCE:
            raise RuntimeError("Inconsistent end-pair probabilities")
    flags = summary["entangled_by_gap"]
    n = len(flags)
    for i, row in enumerate(summary["policies"]):
        mass = series["gap_probability"][i*n:(i+1)*n]
        useful = sum(v for v, ok in zip(mass, flags, strict=True) if ok)
        if (any(not 0 <= v <= 1 for v in mass) or any(mass[i+1:])
                or not 0 <= series["mean_restarts"][i] <= n-1
                or not 2 <= series["mean_source_attempts"][i] <= 2*n
                or abs(sum(mass)-row["link_probability"]) > TOLERANCE
                or abs(useful-row["entangled_probability"]) > TOLERANCE):
            raise RuntimeError("Inconsistent restart probabilities or effort")


def _parallel_links_model(meta):
    """Sum arrival diagonals exactly, independently of the worker's pair enumeration."""
    n = meta["rounds"]
    interval = Decimal(str(meta["interval_us"]))
    series, flags = _swap_decay(meta, (k * interval for k in range(n)))
    left = Fraction(str(meta["left_success_probability"]))
    right = Fraction(str(meta["right_success_probability"]))
    a, b = 1 - left, 1 - right
    # With gap d, there are n-d possible earlier rounds. Each additional
    # round before that first arrival requires both sources to fail.
    diagonal = [Fraction(0)]
    for _ in range(n):
        diagonal.append(left * right + a * b * diagonal[-1])
    same = diagonal[n]
    left_waits = [b**d * diagonal[n-d] for d in range(1, n)]
    right_waits = [a**d * diagonal[n-d] for d in range(1, n)]
    gaps = [same] + [x+y for x, y in zip(left_waits, right_waits, strict=True)]
    link = (1 - a**n) * (1 - b**n)
    if sum(gaps) != link:
        raise RuntimeError("Inconsistent joint arrival probabilities")
    useful = sum((p for p, ok in zip(gaps, flags, strict=True) if ok), Fraction(0))
    series["gap_probability"] = [float(p) for p in gaps]
    summary = {"entangled_by_gap": flags, "simultaneous_probability": float(same),
               "left_waits_probability": float(sum(left_waits)),
               "right_waits_probability": float(sum(right_waits)),
               "link_probability": float(link), "timeout_probability": float(1-link),
               "entangled_probability": float(useful), "separable_probability": float(link-useful),
               "entangled_given_link": float(useful/link) if link else None,
               "physical_device": False, "sampling": False}
    return series, summary


def _link_window_model(meta):
    p = Fraction(str(meta["success_probability"]))
    interval = Decimal(str(meta["interval_us"]))
    times = (k * interval for k in range(1, meta["attempts"] + 1))
    series, flags = _swap_decay(meta, times)
    series["first_success"] = [float((1-p)**k * p) for k in range(meta["attempts"])]
    # Viable attempts form a prefix because dephasing cannot increase
    # the largest Bell population. First success ends the entire trial.
    count = sum(flags)
    timeout = (1-p)**meta["attempts"]
    link = 1 - timeout
    useful = 1 - (1-p)**count
    summary = {"entangled_by_attempt": flags,
               "last_entangled_attempt": count or None,
               "link_probability": float(link), "entangled_probability": float(useful),
               "separable_probability": float(link - useful), "timeout_probability": float(timeout),
               "entangled_given_link": float(useful / link) if link else None,
               "physical_device": False, "sampling": False}
    return series, summary


def _check_link_window(series, summary, *, parallel):
    for point in zip(*(series[key] for key in BELL_STATES), strict=True):
        if abs(sum(point) - 1) > TOLERANCE:
            raise RuntimeError("Inconsistent end-pair probabilities")
    probs = series["gap_probability" if parallel else "first_success"]
    flags = summary["entangled_by_gap" if parallel else "entangled_by_attempt"]
    useful = sum(p for p, ok in zip(probs, flags, strict=True) if ok)
    if (any(not 0 <= p <= 1 for p in probs)
            or abs(sum(probs) - summary["link_probability"]) > TOLERANCE
            or abs(useful - summary["entangled_probability"]) > TOLERANCE):
        raise RuntimeError("Inconsistent first-success probabilities")


def _memory_model(meta):
    # Keep proportional input mixtures identical down to the last digit.
    scale = gcd(*meta["memory_weights"])
    weights = [w // scale for w in meta["memory_weights"]]
    return _dephased_bell_series(weights, meta["dephasing_per_us"], meta["times_us"])


def _memory_summary(meta, series, entangled):
    for point in zip(*(series[key] for key in BELL_STATES), strict=True):
        if abs(sum(point) - 1) > TOLERANCE:
            raise RuntimeError("Inconsistent stored Bell probabilities")
    weights = meta["memory_weights"]
    total = sum(weights)
    i = weights.index(max(weights))
    excess = 2*weights[i] - total
    opposite = total - weights[i] - weights[i ^ 1]
    rate = meta["dephasing_per_us"]
    # Classify the continuous model from integer masses, even if all
    # observations precede the crossing or a tiny signal rounds to zero.
    loss = None
    if excess <= 0:
        status, loss = "initially_separable", 0.
    elif rate == 0:
        status = "constant_entangled"
    elif opposite == 0:
        status = "asymptotic"
    else:
        status, loss = "finite_loss", log1p(excess / opposite) / rate
    first = next((t for t, active in zip(meta["times_us"], entangled, strict=True) if not active), None)
    return {"status": status, "initial_negativity": max(0, excess) / (2*total),
            "loss_time_us": loss, "first_separable_sample_us": first,
            "physical_device": False, "sampling": False}


def _teleportation_reference(meta):
    # The four resource labels induce I, Z, X and Y up to a global phase.
    # For a Pauli eigenstate, only I and its own Pauli preserve the state.
    weights = meta["resource_weights"]
    total = sum(weights)
    series = {}
    for name in meta["input_order"]:
        same = {"X": 2, "Y": 3, "Z": 1}[name[0]]
        # Without feed-forward, compose the error with Bell outcome j by XOR.
        raw = [(weights[j] + weights[j ^ same]) / total for j in range(4)]
        series["probability_" + name] = [.25]*4
        series["raw_" + name] = raw
        series["corrected_" + name] = [raw[0]]*4
    return series


def _teleportation_summary(meta, series, reference):
    fidelities = {}
    for name in meta["input_order"]:
        probabilities = series["probability_" + name]
        raw = series["raw_" + name]
        ignored = sum(p * f for p, f in zip(probabilities, raw, strict=True))
        if abs(sum(probabilities) - 1) > TOLERANCE or abs(ignored - .5) > TOLERANCE:
            raise RuntimeError("Inconsistent teleportation branches")
        # All four corrected outcomes agree. Use the analytic value to preserve ties.
        fidelities[name] = reference["corrected_" + name][0]
    weights = meta["resource_weights"]
    total = sum(weights)
    low, high = min(fidelities.values()), max(fidelities.values())
    return {"fidelity_by_input": fidelities,
            "mean_fidelity": (total + 2*weights[0]) / (3*total),
            "minimum_fidelity": low,
            "worst_inputs": [key for key, f in fidelities.items() if f == low],
            "best_inputs": [key for key, f in fidelities.items() if f == high],
            "ignored_outcome_fidelity": .5, "physical_device": False, "sampling": False}


def _purification_masses(meta):
    # A bilateral CNOT adds the control bit error to the target and the
    # target phase error to the control, modulo two. Sum over target phases.
    a, b, c, d = meta["bell_weights"]
    equal = (a*a + b*b, 2*a*b, c*c + d*d, 2*c*d)
    unequal = (a*c + b*d, a*d + b*c) * 2
    return equal, unequal


def _purification_reference(meta):
    equal, unequal = _purification_masses(meta)
    total = 2 * sum(meta["bell_weights"])**2
    # Each parity is split equally between two Z readouts.
    def split(e, u):
        return [e / total, u / total, u / total, e / total]
    return {"probability": split(sum(equal), sum(unequal)),
            **{"joint_" + label: split(e, u)
               for label, e, u in zip(BELL_STATES, equal, unequal, strict=True)}}


def _purification_summary(meta, series):
    probability = series["probability"]
    rows = [series["joint_" + label] for label in BELL_STATES]
    if (abs(sum(probability) - 1) > TOLERANCE
            or any(abs(sum(column) - p) > TOLERANCE
                   for column, p in zip(zip(*rows, strict=True), probability, strict=True))):
        raise RuntimeError("Unnormalized bilateral measurement")
    # Classify even tiny changes using exact weights before rounding.
    equal, _ = _purification_masses(meta)
    weights = meta["bell_weights"]
    success = Fraction(sum(equal), sum(weights)**2)
    before = Fraction(weights[0], sum(weights))
    retained = [Fraction(n, sum(equal)) for n in equal]
    gain = retained[0] - before
    return {"success_probability": float(success), "yield_per_input_pair": float(success / 2),
            "phi_plus_before": float(before), "phi_plus_if_kept": float(retained[0]),
            "fidelity_change": float(gain),
            "effect": "improved" if gain > 0 else "worse" if gain < 0 else "unchanged",
            "kept_bell_probabilities": dict(zip(BELL_STATES, map(float, retained), strict=True)),
            "physical_device": False, "sampling": False}


def _swap_probabilities(metadata):
    # Bell labels encode the bit and phase flips. Independent Pauli errors
    # compose by XOR up to global phase. Keep the separability test exact.
    left, right = metadata["left_weights"], metadata["right_weights"]
    total = sum(left) * sum(right)
    return [Fraction(sum(weight * right[i ^ j] for i, weight in enumerate(left)), total)
            for j in range(4)]


def _swap_reference(metadata):
    probabilities = _swap_probabilities(metadata)
    negativity = max(0, max(probabilities) - Fraction(1, 2))
    # Prior to correction, outcome j exchanges Phi+ with Bell label j.
    return {"probability": [.25]*4, "raw_phi_plus": list(map(float, probabilities)),
            "negativity": [float(negativity)]*4,
            **{"corrected_" + label: [float(p)]*4
               for label, p in zip(BELL_STATES, probabilities, strict=True)}}


def _swap_summary(metadata, series):
    if (abs(sum(series["probability"]) - 1) > TOLERANCE
            or any(abs(sum(row) - 1) > TOLERANCE for row in
                   zip(*(series["corrected_" + key] for key in BELL_STATES), strict=True))):
        raise RuntimeError("Unnormalized Bell measurement or end pair")
    probabilities = _swap_probabilities(metadata)
    # The partial transpose of a Bell mixture has eigenvalues 1/2 - p_i.
    excess = max(probabilities) - Fraction(1, 2)
    return {"corrected_bell_probabilities": dict(zip(BELL_STATES, map(float, probabilities), strict=True)),
            "phi_plus_fidelity": float(probabilities[0]), "negativity": float(max(0, excess)),
            "entangled": excess > 0, "discarded_outcome": {"phi_plus_fidelity": .25, "negativity": 0.,
                                                          "entangled": False},
            "physical_device": False, "sampling": False}


def _bell_reference(metadata):
    """Compute the four Bell overlaps by exact parity arithmetic."""
    def parity(counts):
        odd = counts.get("01", 0) + counts.get("10", 0)
        return 1 - Fraction(2*odd, sum(counts.values()))

    x, y, z = (parity(metadata[key]) for key in ("xx_counts", "yy_counts", "zz_counts"))
    numerators = (1+x-y+z, 1-x+y+z, 1+x+y-z, 1-x-y-z)
    return {"correlations": list(map(float, (x, y, z))),
            "bell_overlaps": [float(value/4) for value in numerators]}


def _bell_summary(metadata, reference):
    shots = [sum(metadata[key].values()) for key in ("xx_counts", "yy_counts", "zz_counts")]
    overlaps = reference["bell_overlaps"]
    # A shot changes each overlap by at most 1/(2*n). Bound both tails for
    # all four projectors simultaneously, without assuming independent overlaps.
    radius = sqrt(log(8/.05) * sum(1/n for n in shots) / 8)
    low = [max(0., value-radius) for value in overlaps]
    high = [min(1., value+radius) for value in overlaps]
    # A Bell-diagonal mixture realizes any nonnegative weights summing to one.
    compatible = (all(a <= b for a, b in zip(low, high, strict=True))
                  and sum(low) <= 1 <= sum(high))
    if not compatible:
        status = "incompatible_counts"
    elif low[0] > .5:
        status = "entanglement_detected"
    else:
        status = "inconclusive"
    return {"status": status, "fidelity_estimate": overlaps[0], "separable_limit": .5,
            "lower_bound": low[0] if compatible else None,
            "upper_bound": high[0] if compatible else None,
            "confidence": .95, "radius": radius, "method": "simultaneous two-sided Hoeffding",
            "basis_order": list(BELL_BASES), "bell_order": list(BELL_STATES), "shots": shots,
            "assumptions": "Independent identical pairs, trusted Pauli axes, fixed sample sizes, no postselection",
            "physical_device": False, "sampling": False}


def _helstrom_reference(metadata):
    """Use the Bloch sphere and trace norm independently of the eigensolver."""
    def bloch(key):
        state = metadata[key]
        r, i = state["real"], state["imag"]
        return (2*Fraction(str(r[0][1])), -2*Fraction(str(i[0][1])),
                Fraction(str(r[0][0])) - Fraction(str(r[1][1])))

    def trace(key):
        r = metadata[key]["real"]
        return Fraction(str(r[0][0])) + Fraction(str(r[1][1]))

    p = Fraction(str(metadata["prior_a"]))
    a, b = bloch("state_a"), bloch("state_b")
    v = [p*x - (1-p)*y for x, y in zip(a, b, strict=True)]
    bias = p*trace("state_a") - (1-p)*trace("state_b")
    radius_sq = sum(x*x for x in v)
    radius = sqrt(radius_sq)
    eig = [(float(bias) - radius)/2, (float(bias) + radius)/2]
    if radius_sq > (abs(bias) + 2*Fraction(str(qutip_engine.HELSTROM_TIE)))**2:
        axis = [float(x)/radius for x in v]
        probs = []
        for state in (a, b):
            dot = sum(n*float(x) for n, x in zip(axis, state, strict=True))
            probs.append(min(1., max(0., (1 + dot)/2)))
        success = min(1., (1 + radius)/2)
    else:
        axis = []
        probs = [float(p >= .5)] * 2
        success = float(max(p, 1-p))
    return {"eigenvalues": eig, "axis": axis, "guess_a": probs, "success": [success]}


def _helstrom_summary(metadata, reference):
    p = metadata["prior_a"]
    axis = reference["axis"]
    prior = max(p, 1-p)
    success = reference["success"][0] if axis else prior
    return {"decision": "measure" if axis else "always_a" if p >= .5 else "always_b",
            "axis": dict(zip("xyz", axis, strict=True)) if axis else None,
            "outcomes": {"+1": "a", "-1": "b"} if axis else None,
            "guess_a_given_a": reference["guess_a"][0], "guess_a_given_b": reference["guess_a"][1],
            "success_probability": success, "error_probability": 1-success,
            "prior_only_success": prior, "measurement_gain": success-prior,
            "physical_device": False, "sampling": False}


def qutip_tomography(request: dict[str, Any]) -> dict[str, Any]:
    """Reconstruct a qubit from three Pauli count pairs and quantify finite-shot uncertainty."""
    return runtime.execute_sync("qutip_tomography", request)


def _linear_bloch(metadata):
    # Decide positivity exactly, even for a negative eigenvalue smaller than solver tolerance.
    coords = []
    for axis in "xyz":
        a, b = metadata[axis + "_counts"]
        coords.append(Fraction(a - b, a + b))
    radius_sq = sum(v*v for v in coords)
    return [float(v) for v in coords], radius_sq


def _tomography_reference(metadata):
    (x, y, z), radius_sq = _linear_bloch(metadata)
    # Rationalized (1 - |r|) / 2 avoids subtracting nearly equal floats.
    low = float(1 - radius_sq) / (2 * (1 + sqrt(float(radius_sq))))
    return {"pauli": [x, y, z], "real": [(1 + z)/2, x/2, x/2, (1 - z)/2],
            "imag": [0, -y/2, y/2, 0], "min_eigenvalue": [low], "trace": [1.0]}


def _tomography_summary(metadata, reference):
    coords, radius_sq = _linear_bloch(metadata)
    status = "outside_bloch_ball" if radius_sq > 1 else "pure" if radius_sq == 1 else "mixed"
    shots = {axis: sum(metadata[axis + "_counts"]) for axis in "xyz"}
    # For +/-1 outcomes each two-sided Hoeffding tail is <= 2 exp(-N*d^2/2).
    # Allocate 0.05 across the three axes, with a separate sample size for each.
    intervals = {}
    nearest_sq = 0.0
    for axis, value in zip("xyz", coords, strict=True):
        width = sqrt(2 * log(6 / .05) / shots[axis])
        intervals[axis] = [max(-1., value - width), min(1., value + width)]
        nearest_sq += max(0., abs(value) - width)**2
    matrix = None
    if radius_sq <= 1:
        matrix = {k: [reference[k][:2], reference[k][2:]] for k in ("real", "imag")}
    return {"status": status, "shots": shots, "linear_bloch": dict(zip("xyz", coords, strict=True)),
            "linear_min_eigenvalue": reference["min_eigenvalue"][0],
            "density_matrix": matrix, "purity": float((1 + radius_sq)/2) if matrix else None,
            "simultaneous_95_intervals": intervals, "intervals_allow_state": nearest_sq <= 1,
            "physical_device": False, "sampling": False}


def qutip_ergotropy(request: dict[str, Any]) -> dict[str, Any]:
    """Find the maximum work available from a known qubit under a cyclic unitary drive."""
    return runtime.execute_sync("qutip_ergotropy", request)


def _ergotropy_model(meta):
    """At fixed spectrum the lowest energy puts the longer Bloch component along +Z."""
    with localcontext() as ctx:
        ctx.prec = 260
        x, y, z = (Decimal(str(meta["bloch"][k])) for k in "xyz")
        transverse_sq = x*x + y*y
        squared = transverse_sq + z*z
        radius = squared.sqrt()
        excited = (1-z)/2
        # Avoid both cancellation near purity and loss of small work near passivity.
        passive = (1-squared)/(2*(1+radius))
        available = transverse_sq/(2*(radius+z)) if z > 0 else (radius-z)/2
        gap = Decimal("6.62607015e-25") * Decimal(str(meta["gap_ghz"]))
        reference = {"x": [float(x), 0.], "y": [float(y), 0.], "z": [float(z), float(radius)],
                     "excited": [float(excited), float(passive)], "trace": [1., 1.],
                     "min_eigenvalue": [float(passive)] * 2}
        summary = {"initial_energy_j": float(excited*gap), "passive_energy_j": float(passive*gap),
                   "ergotropy_j": float(available*gap), "is_passive": available == 0,
                   "passive_excited_probability": float(passive),
                   "physical_device": False, "sampling": False}
    return reference, summary


def qutip_otto_cycle(request: dict[str, Any]) -> dict[str, Any]:
    """Evaluate the heat and work of an ideal two-bath qubit Otto cycle."""
    return runtime.execute_sync("qutip_otto_cycle", request)


def _otto_model(meta):
    """Use the analytic two-level partition function, independent of the matrix exponential."""
    with localcontext() as ctx:
        ctx.prec = 80
        fc, fh = (Decimal(str(meta[s+"_gap_ghz"])) for s in ("cold", "hot"))
        tc, th = (Decimal(str(meta[s+"_temperature_k"])) for s in ("cold", "hot"))
        h_ghz, kb = Decimal("6.62607015e-25"), Decimal("1.380649e-23")

        def excited(frequency, temperature):
            return 1 / (1 + (h_ghz * frequency / (kb * temperature)).exp())

        # Compare decimal input products before rounding any population or energy.
        # A balanced cycle can still have nonzero, mutually cancelling stroke work.
        balance = fc*th - fh*tc
        pc = excited(fc, tc)
        ph = pc if not balance else excited(fh, th)
        delta = ph - pc
        if (delta > 0) != (balance > 0) or (delta < 0) != (balance < 0):
            raise RuntimeError("Inconsistent thermal populations")
        pops = [pc, pc, ph, ph, pc]
        energies = [fc*pc, fh*pc, fh*ph, fc*ph, fc*pc]
        reference = {"excited": list(map(float, pops)), "ground": [float(1-p) for p in pops],
                     "energy_ghz": list(map(float, energies)), "trace": [1.] * 5}
        gap_j = h_ghz * (fh-fc)
        work = float(gap_j * delta)
        qh = float(h_ghz * fh * delta)
        qc = float(-h_ghz * fc * delta) if delta else 0.
        summary = {
            "regime": "engine" if balance > 0 else "refrigerator" if balance < 0 else "balanced",
            "efficiency": float((fh-fc)/fh) if balance > 0 else None,
            "refrigerator_cop": float(fc/(fh-fc)) if balance < 0 else None,
            "hot_heat_in_j": qh, "cold_heat_in_j": qc, "work_out_j": work,
            "stroke_heat_in_j": [0., qh, 0., qc],
            "stroke_work_out_j": [float(-gap_j * pc), 0., float(gap_j * ph), 0.],
            "physical_device": False, "sampling": False,
        }
    return reference, summary


def _check_otto(series, reference):
    # A generic absolute tolerance can hide complete loss of a cold population.
    for name, values in series.items():
        for value, target in zip(values, reference[name], strict=True):
            if value <= 0 or abs(value-target) > 1e-11 * target:
                raise RuntimeError("Inconsistent Otto state")
        if values[0] != values[-1]:
            raise RuntimeError("Otto cycle did not close")
    for name in ("excited", "ground"):
        a, b, c, d, _ = series[name]
        if a != b or c != d:
            raise RuntimeError("Gap change altered the population")


def qutip_thermometry(request: dict[str, Any]) -> dict[str, Any]:
    """Infer the detailed-balance temperature and simulate two-level equilibration."""
    return runtime.execute_sync("qutip_thermometry", request)


def _thermometry_reference(metadata):
    up, down = metadata["up_per_us"], metadata["down_per_us"]
    total = up + down
    p = metadata["initial_excited"]
    times = metadata["times_us"]

    def population(start, target):
        return [start * exp(-total*t) - target * expm1(-total*t) for t in times]

    excited = population(p, up / total)
    ground = population(1 - p, down / total)
    return {"excited": excited, "ground": ground, "steady_excited": [up / total] * len(times),
            "purity": [x*x + y*y for x, y in zip(excited, ground, strict=True)],
            "trace": [1.0] * len(times)}


def _thermometry_summary(metadata, series):
    stationary = series["steady_excited"]
    if not (0 <= stationary[0] <= 1 and all(v == stationary[0] for v in stationary)):
        raise RuntimeError("Invalid stationary population")
    for x, y in zip(series["excited"], series["ground"], strict=True):
        if not (0 <= x <= 1 and 0 <= y <= 1 and abs(x + y - 1) <= TOLERANCE):
            raise RuntimeError("Invalid two-level populations")

    # Exact SI definitions of Planck's and Boltzmann's constants. The gap is h*f.
    gap_k = (6.62607015e-34 * 1e9 / 1.380649e-23) * metadata["gap_ghz"]
    up, down = metadata["up_per_us"], metadata["down_per_us"]
    if up == 0:
        regime, temperature = "zero_temperature", 0.0
    elif up == down:
        regime, temperature = "infinite_temperature", None
    elif up > down:
        regime, temperature = "inverted", None
    else:
        # Use the rates directly. Rounded populations can lose the entire imbalance.
        regime = "finite_temperature"
        temperature = gap_k / log1p((down - up) / up)
    return {"regime": regime, "temperature_k": temperature, "gap_over_kb_k": gap_k,
            "steady_excited_probability": up / (up + down), "equilibration_time_us": 1 / (up + down),
            "physical_device": False, "sampling": False}


def qutip_ramsey_field(request: dict[str, Any]) -> dict[str, Any]:
    """Infer compatible static fields from signed Ramsey quadratures."""
    return runtime.execute_sync("qutip_ramsey_field", request)


def _field_reference(metadata):
    angles = [metadata["gyro_rad_per_us_per_uT"]*field*point["time_us"]
              for field in metadata["first_candidates_uT"] for point in metadata["readings"]]
    return {"x": [cos(a) for a in angles], "y": [sin(a) for a in angles]}


def _field_summary(metadata, series, reference):
    readings = metadata["readings"]
    directions = [(point["x"]/c, point["y"]/c)
                  for point, c in zip(readings, metadata["contrasts"], strict=True)]
    residuals, fields = [], []
    for i, field in enumerate(metadata["first_candidates_uT"]):
        errors = []
        for j, (x, y) in enumerate(directions):
            pos = i*len(readings)+j
            if abs(hypot(series["x"][pos], series["y"][pos])-1) > TOLERANCE:
                raise RuntimeError("Invalid normalized Ramsey direction")
            # Use the validated analytic directions to keep threshold decisions reproducible.
            errors.append(hypot(reference["x"][pos]-x, reference["y"][pos]-y))
        if errors[0] > TOLERANCE:
            raise RuntimeError("Field does not reproduce the anchor phase")
        residuals.append(max(errors))
        if residuals[-1] <= metadata["direction_tolerance"]:
            fields.append(field)
    status = "incompatible" if not fields else "unique" if len(fields) == 1 else "ambiguous"
    return {"status": status, "candidate_fields_uT": fields, "max_direction_errors": residuals,
            "field_uT": fields[0] if len(fields) == 1 else None, "physical_device": False, "sampling": False}


def qutip_relaxation(request: dict[str, Any]) -> dict[str, Any]:
    """Predict level populations, T1 and half-life under one-way energy loss."""
    return runtime.execute_sync("qutip_relaxation", request)


def qutip_coherence_budget(request: dict[str, Any]) -> dict[str, Any]:
    """Classify T1 and T2 intervals and bound the pure dephasing rate."""
    return runtime.execute_sync("qutip_coherence_budget", request)


def qutip_telegraph_echo(request: dict[str, Any]) -> dict[str, Any]:
    """Compare Ramsey and echo under random sign switching and find the largest sampled gain."""
    return runtime.execute_sync("qutip_telegraph_echo", request)


def qutip_hahn_echo(request: dict[str, Any]) -> dict[str, Any]:
    """Compare signed Ramsey and echo signals and their contrast for two static offsets."""
    return runtime.execute_sync("qutip_hahn_echo", request)


def qutip_path_interference(request: dict[str, Any]) -> dict[str, Any]:
    """Compare two coherent paths to site D with the A-B-D arm alone."""
    return runtime.execute_sync("qutip_path_interference", request)


def _path_reference(meta):
    # H squared on (A,D) has eigenvalues 4g² cos²(phi/4) and 4g² sin²(phi/4).
    # Factor the difference of cosines to retain contrast near a dark phase.
    phi = meta["phase_rad"]
    delta = (pi-abs(phi))/4
    rows = []
    for t in meta["times_us"]:
        x = meta["link_rad_per_us"]*t
        fast, slow = 2*x*cos(phi/4), 2*x*sin(phi/4)
        a = (cos(fast)+cos(slow))/2
        middle = (sin(fast)**2+sin(slow)**2)/4
        d = -sin(sqrt(2)*x*cos(delta))*sin(sqrt(2)*x*sin(delta))
        one = sin(x/sqrt(2))**4
        rows.append((a*a, middle, middle, d*d, d*cos(phi/2), d*sin(phi/2), one, d*d-one))
    return dict(zip(qutip_engine.PATH_SERIES, map(list, zip(*rows)), strict=True))


def _path_summary(meta, series, maximum):
    tol = 1e-12
    if maximum > tol:
        raise RuntimeError("Interference differs from the two-mode solution")
    dark = abs(meta["phase_rad"]) == pi
    for a, b, c, d, re, im, one, diff in zip(*(series[k] for k in qutip_engine.PATH_SERIES), strict=True):
        if not all(0 <= p <= 1 for p in (a, b, c, d, one)) or abs(a+b+c+d-1) > tol:
            raise RuntimeError("Invalid site probabilities")
        if abs(re*re+im*im-d) > tol or abs(d-one-diff) > tol or (dark and (d or re or im)):
            raise RuntimeError("Inconsistent arrival at D")
    return {"dark_for_all_times": dark, "max_sampled_probability": max(series["site_d"]),
            "one_arm_first_peak_us": pi/(sqrt(2)*meta["link_rad_per_us"]),
            "reference_method": "analytic modes of the squared diamond Hamiltonian and open chain",
            "abs_tolerance": tol, "physical_device": False, "sampling": False}


def qutip_excitation_transfer(request: dict[str, Any]) -> dict[str, Any]:
    """Find the probability and signed amplitude of reaching the far end of a three-site chain."""
    return runtime.execute_sync("qutip_excitation_transfer", request)


def _transfer_reference(meta):
    """Diagonalizing the chain gives eigenfrequencies 0 and ±hypot(left, right)."""
    u, v = meta["left_rad_per_us"], meta["right_rad_per_us"]
    freq = hypot(u, v)
    lfrac, rfrac = (u/freq, v/freq) if freq else (0., 0.)
    rows = []
    for t in meta["times_us"]:
        half = 2*sin(freq*t/2)**2
        a = 1-lfrac*lfrac*half
        b = -lfrac*sin(freq*t)
        c = -lfrac*rfrac*half
        rows.append((a*a, b*b, c*c, a, b, c))
    return dict(zip(qutip_engine.TRANSFER_SERIES, map(list, zip(*rows)), strict=True))


def _transfer_summary(meta, series, maximum):
    tol = 1e-12
    if maximum > tol:
        raise RuntimeError("Transfer differs from the three-mode solution")
    for key in ("site_1", "site_2", "site_3"):
        if any(not 0 <= p <= 1 for p in series[key]):
            raise RuntimeError("Invalid site probability")
    for a, b, c in zip(series["site_1"], series["site_2"], series["site_3"], strict=True):
        if abs(a+b+c-1) > tol:
            raise RuntimeError("Excitation probability is not conserved")
    u, v = meta["left_rad_per_us"], meta["right_rad_per_us"]
    # The continuous peak may lie outside the requested grid. A disconnected
    # endpoint has zero transfer at all times and no distinct first maximum.
    peak = (2*u*v/(u*u+v*v))**2 if u and v else 0.
    return {"max_transfer_probability": min(peak, 1.),
            "first_peak_us": pi/hypot(u, v) if u and v else None,
            "perfect_transfer_possible": u == v and u > 0,
            "max_sampled_probability": max(series["site_3"]),
            "reference_method": "analytic eigenmodes of the resonant three-site chain",
            "abs_tolerance": tol, "physical_device": False, "sampling": False}


def qutip_passage_plan(request: dict[str, Any]) -> dict[str, Any]:
    """Find the shortest listed transfer that meets both probability limits."""
    return runtime.execute_sync("qutip_passage_plan", request)


def _passage_plan_reference(meta):
    series = {name: [] for name in qutip_engine.LOSSY_PASSAGE_SERIES}
    for duration in meta["durations_us"]:
        reference = _lossy_passage_reference(qutip_engine.passage_trial(meta, duration))
        for name, values in series.items():
            values.append(reference[name][-1])
    return series


def _passage_plan_summary(meta, series):
    # Decide only after all worker populations have passed the independent check.
    rows = []
    floor, cap = meta["min_arrival"], meta["max_loss"]
    for i, duration in enumerate(meta["durations_us"]):
        for order in qutip_engine.PASSAGE_ORDERS:
            pops = [series[f"{order}_{site}"][i] for site in (1, 2, 3, "lost")]
            if min(pops) < 0 or max(pops) > 1 or abs(sum(pops)-1) > TOLERANCE:
                raise RuntimeError("Invalid candidate populations")
            first, middle, arrival, loss = pops
            rows.append({"duration_us": duration, "order": order,
                         "final_arrival": arrival, "final_loss": loss,
                         "final_on_sites_1_and_2": first+middle,
                         "meets_arrival": arrival >= floor, "meets_loss": loss <= cap,
                         "feasible": arrival >= floor and loss <= cap,
                         "near_boundary": min(abs(arrival-floor), abs(loss-cap)) <= TOLERANCE})
    feasible = [r for r in rows if r["feasible"]]
    shortest = min((r["duration_us"] for r in feasible), default=None)
    winners = [r for r in feasible if r["duration_us"] == shortest]
    return {"physical_device": False, "sampling": False, "scope": "listed durations only",
            "alternatives": rows, "status": "feasible" if winners else "no_feasible_candidate",
            "shortest_us": shortest, "shortest_orders": [r["order"] for r in winners],
            "selected": winners[0] if winners else None}


def qutip_lossy_passage(request: dict[str, Any]) -> dict[str, Any]:
    """Calculate arrival and cumulative loss for two exchange pulse orders."""
    return runtime.execute_sync("qutip_lossy_passage", request)


def _passage_propagator(x, k, damping):
    """Exponential of the constant generator on dark, bright and middle modes."""
    # Bound the scaled infinity norm by 1/2 before a 16th-order Taylor expansion.
    a = pi/2
    steps = max(0, ceil(log2(2*max(a+k, k+damping))))
    dt = x/2**steps
    matrix = ((0., -a*dt, 0.), (a*dt, 0., -k*dt), (0., k*dt, -damping*dt))
    identity = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))

    def multiply(left, right):
        return [[sum(u*v for u, v in zip(row, col)) for col in zip(*right)] for row in left]

    prop = identity
    for n in range(16, 0, -1):
        product = multiply(matrix, prop)
        prop = [[i+p/n for i, p in zip(unit, row)] for unit, row in zip(identity, product)]
    for _ in range(steps):
        prop = multiply(prop, prop)
    return prop


def _lossy_passage_reference(meta):
    """Unnormalized amplitudes in the single-excitation sector, with no return from vacuum."""
    duration = meta["duration_us"]
    k = meta["peak_rad_per_us"]*duration
    damping = meta["middle_decay_per_us"]*duration/2
    if not damping or not k:
        return {**_passage_reference(meta),
                **{order+"_lost": [0.]*len(meta["times_us"]) for order in qutip_engine.PASSAGE_ORDERS}}
    series = {name: [] for name in qutip_engine.LOSSY_PASSAGE_SERIES}
    for t in meta["times_us"]:
        x = t/duration
        c, s = cos(pi*x/2), sin(pi*x/2)
        dark, bright, middle = _passage_propagator(x, k, damping)
        # The reverse sweep starts bright. Negating its dark coordinate
        # conjugates the reversed generator back to the forward one.
        for j, order in enumerate(qutip_engine.PASSAGE_ORDERS):
            u, v = (c, s) if j == 0 else (s, c)
            d, b = (dark[j] if j == 0 else -dark[j]), bright[j]
            weights = [(d*u+b*v)**2, middle[j]**2, (b*u-d*v)**2]
            for site, p in enumerate(weights, 1):
                series[f"{order}_{site}"].append(min(1., p))
            series[order+"_lost"].append(max(0., 1-sum(weights)))
    return series


def _lossy_passage_summary(meta, series):
    ideal = _passage_reference(meta)
    summary = {"physical_device": False, "sampling": False,
               "reference_method": "single-excitation propagator in the rotating basis"}
    for order in qutip_engine.PASSAGE_ORDERS:
        first, middle, last, lost = (series[f"{order}_{k}"] for k in (1, 2, 3, "lost"))
        for row in zip(first, middle, last, lost, strict=True):
            if min(row) < 0 or max(row) > 1 or abs(sum(row)-1) > TOLERANCE:
                raise RuntimeError("Invalid lossy pulse populations")
        if lost[0] != 0 or any(q < p for p, q in zip(lost, lost[1:])):
            raise RuntimeError("Vacuum population must start at zero and never decrease")
        summary[order] = {"final_arrival": last[-1], "final_loss": lost[-1],
                          "final_on_sites_1_and_2": first[-1]+middle[-1],
                          "ideal_final_arrival": ideal[order+"_3"][-1]}
    return summary


def qutip_adiabatic_passage(request: dict[str, Any]) -> dict[str, Any]:
    """Compare arrival and transient middle-site occupation for two pulse orders."""
    return runtime.execute_sync("qutip_adiabatic_passage", request)


def _passage_reference(meta):
    """Rotate to dark and bright modes with constant angular velocity in t/T."""
    a = pi/2
    k = meta["peak_rad_per_us"]*meta["duration_us"]
    w = hypot(a, k)
    series = {name: [] for name in qutip_engine.PASSAGE_SERIES}
    if k == 0:
        return {name: [float(name.endswith("_1"))]*len(meta["times_us"]) for name in series}
    for t in meta["times_us"]:
        x = t/meta["duration_us"]
        c, s = cos(a*x), sin(a*x)
        z = 2*sin(w*x/2)**2
        # Receiver first starts in the dark mode. Reversal starts in the
        # bright mode, moves the angle backwards and swaps the projections.
        d, b = 1-(a/w)**2*z, a/w*sin(w*x)
        forward = (d*c+b*s, -a*k*z/w**2, -d*s+b*c)
        d, b = a/w*sin(w*x), cos(w*x)
        reverse = (d*s+b*c, -k/w*sin(w*x), -d*c+b*s)
        for name, amplitude in zip(series, (*forward, *reverse), strict=True):
            series[name].append(amplitude**2)
    return series


def _passage_summary(meta, series):
    """The middle peaks when 1-cos(wx) or |sin(wx)| first reaches its maximum."""
    k = meta["peak_rad_per_us"]*meta["duration_us"]
    a = pi/2
    w = hypot(a, k)
    # w >= pi/2, so the first sine peak always fits. The cosine trough may not.
    peaks = {"receiver_first": (a*k*(1-cos(min(w, pi)))/w**2)**2,
             "sender_first": (k/w)**2}
    summary = {"physical_device": False, "sampling": False,
               "reference_method": "closed form in the rotating dark and bright basis"}
    for order, peak in peaks.items():
        first, middle, last = (series[f"{order}_{i}"] for i in (1, 2, 3))
        for row in zip(first, middle, last, strict=True):
            if min(row) < 0 or max(row) > 1 or abs(sum(row)-1) > TOLERANCE:
                raise RuntimeError("Invalid pulse populations")
        if max(middle) > peak + TOLERANCE:
            raise RuntimeError("Sample exceeds the continuous peak")
        summary[order] = {"final_arrival": last[-1], "max_sampled_middle": max(middle),
                          "max_continuous_middle": peak}
    return summary


def qutip_qubit_transfer(request: dict[str, Any]) -> dict[str, Any]:
    """Compare six input fidelities before and after a Z correction at site 3."""
    return runtime.execute_sync("qutip_qubit_transfer", request)


def _qubit_transfer_reference(meta):
    # For signed amplitude c, the receiver has population c² rho11
    # and coherence c rho01. A local Z reverses only the second factor.
    amplitude = _transfer_reference(meta)["amplitude_3_real"]
    series = {"coherence_factor": amplitude}
    for label, sign in (("raw", 1), ("corrected", -1)):
        for name in meta["input_order"]:
            if name == "Z+":
                values = [1.]*len(amplitude)
            elif name == "Z-":
                values = [c*c for c in amplitude]
            else:
                values = [(1+sign*c)/2 for c in amplitude]
            series[label+"_"+name] = values
        series["mean_"+label] = [(3+c*c+2*sign*c)/6 for c in amplitude]
    return series


def _qubit_transfer_summary(series, maximum):
    tol = 1e-12
    if maximum > tol:
        raise RuntimeError("Receiver differs from the analytic transfer channel")
    if any(not 0 <= x <= 1 for k, values in series.items() if k != "coherence_factor" for x in values):
        raise RuntimeError("Fidelity outside the unit interval")
    for i, c in enumerate(series["coherence_factor"]):
        if abs(c*c-series["raw_Z-"][i]) > tol or abs(c-series["raw_X+"][i]*2+1) > tol:
            raise RuntimeError("Inconsistent receiver coherence")
        if series["mean_corrected"][i]+tol < series["mean_raw"][i]:
            raise RuntimeError("Unexpected phase for nonnegative resonant links")
    return {"max_sampled_corrected_fidelity": max(series["mean_corrected"]),
            "reference_method": "analytic transfer channel from the signed three-site amplitude",
            "abs_tolerance": tol, "physical_device": False, "sampling": False}


def qutip_leggett_garg(request: dict[str, Any]) -> dict[str, Any]:
    """Compare Leggett-Garg correlations from separate measurement pairs with one three-readout control."""
    return runtime.execute_sync("qutip_leggett_garg", request)


def _leggett_garg_reference(meta):
    """Independent transition model for records in chronological binary order."""
    frequency, peak, _ = _rabi_parameters(meta)
    angle = frequency*meta["tau_us"]
    q = peak*sin(angle/2)**2
    q2 = peak*sin(angle)**2
    stay = 1-q
    last_pair = [stay*stay, stay*q, q*q, q*stay]
    return {"pair_01": [stay, q, 0., 0.], "pair_12": last_pair,
            "pair_02": [1-q2, q2, 0., 0.], "triple_012": last_pair + [0.]*4}


def _leggett_garg_summary(series, maximum):
    tol = 1e-12
    if maximum > tol or any(not 0 <= p <= 1 for row in series.values() for p in row):
        raise RuntimeError("Invalid readout probabilities")
    if any(abs(sum(row)-1) > tol for row in series.values()):
        raise RuntimeError("Readout probabilities do not sum to one")

    def correlation(row):
        return (row[0]+row[3]) - (row[1]+row[2])

    def marginal(i, j):
        # Bit positions 2, 1, 0 encode the first, middle and final readouts.
        pair = [0.]*4
        for record, p in enumerate(series["triple_012"]):
            pair[2*((record >> (2-i)) & 1) + ((record >> (2-j)) & 1)] += p
        return pair

    c01, c12, c02 = (correlation(series[k]) for k in ("pair_01", "pair_12", "pair_02"))
    t01, t12, t02 = (correlation(marginal(i, j)) for i, j in ((0, 1), (1, 2), (0, 2)))
    k3, control = c01+c12-c02, t01+t12-t02
    if abs(c01-t01) > tol or abs(c12-t12) > tol or control > 1+tol or k3 > 1.5+tol:
        raise RuntimeError("Inconsistent temporal correlations")
    measured = sum(series["triple_012"][::2])
    free = sum(series["pair_02"][::2])
    return {"pair_correlations": {"C01": c01, "C12": c12, "C02": c02}, "k3": k3,
            "control_correlations": {"C01": t01, "C12": t12, "C02": t02}, "control_k3": control,
            "joint_record_upper_bound": 1, "exceeds_bound_beyond_tolerance": k3 > 1+tol,
            "final_zero_with_midpoint": measured, "final_zero_without_midpoint": free,
            "final_zero_shift": measured-free, "abs_tolerance": tol,
            "reference_method": "two-state transitions with a coherent two-interval gap",
            "physical_device": False, "sampling": False}


def qutip_zeno(request: dict[str, Any]) -> dict[str, Any]:
    """Compare the final Z outcome, the entire measurement history and an uninterrupted pulse."""
    return runtime.execute_sync("qutip_zeno", request)


def _zeno_reference(meta):
    """For a symmetric two-state chain, the population imbalance decays by 1-2q per step."""
    frequency, peak, _ = _rabi_parameters(meta)
    flip = peak*sin(frequency*meta["interval_us"]/2)**2
    steps = range(1, meta["measurements"]+1)
    ground = [(1+(1-2*flip)**i)/2 for i in steps]
    unbroken = [(1-flip)**i for i in steps]
    return {"ground": ground, "excited": [1-p for p in ground], "all_ground": unbroken,
            "returned_ground": [max(0., p-s) for p, s in zip(ground, unbroken, strict=True)],
            "uninterrupted_ground": [1-peak*sin(frequency*t/2)**2 for t in meta["times_us"]]}


def _zeno_summary(series, maximum):
    if maximum > 1e-12 or any(not 0 <= x <= 1 for seq in series.values() for x in seq):
        raise RuntimeError("Invalid measurement probabilities")
    previous = 1.
    for p, e, s, r in zip(series["ground"], series["excited"], series["all_ground"],
                          series["returned_ground"], strict=True):
        if abs(p+e-1) > 1e-12 or abs(s+r-p) > 1e-12 or s > previous or s > p:
            raise RuntimeError("Inconsistent measurement histories")
        previous = s
    return {"final_ground_probability": series["ground"][-1],
            "all_ground_probability": series["all_ground"][-1],
            "returned_ground_probability": series["returned_ground"][-1],
            "uninterrupted_ground_probability": series["uninterrupted_ground"][-1],
            "abs_tolerance": 1e-12, "reference_method": "symmetric two-state transition probabilities",
            "physical_device": False, "sampling": False}


def qutip_rabi(request: dict[str, Any]) -> dict[str, Any]:
    """Predict excitation during a constant pulse and the first ideal peak."""
    return runtime.execute_sync("qutip_rabi", request)


def qutip_double_passage(request: dict[str, Any]) -> dict[str, Any]:
    """Compare two coherent passages with complete dephasing between ramps."""
    return runtime.execute_sync("qutip_double_passage", request)


def qutip_frequency_sweep(request: dict[str, Any]) -> dict[str, Any]:
    """Simulate one frequency sweep and report the final excitation."""
    return runtime.execute_sync("qutip_frequency_sweep", request)


def qutip_cavity_exchange(request: dict[str, Any]) -> dict[str, Any]:
    """Find the first photon maximum and follow the emitter and the field."""
    return runtime.execute_sync("qutip_cavity_exchange", request)


def qutip_cavity_emission(request: dict[str, Any]) -> dict[str, Any]:
    """Predict the chance of a photon leaving the output port by a deadline."""
    return runtime.execute_sync("qutip_cavity_emission", request)


def qutip_fano(request: dict[str, Any]) -> dict[str, Any]:
    """Compare photon number fluctuations per pulse with the Poisson level."""
    return runtime.execute_sync("qutip_fano", request)


def qutip_wigner_origin(request: dict[str, Any]) -> dict[str, Any]:
    """Bound Wigner negativity at the origin from oscillator parity counts."""
    return runtime.execute_sync("qutip_wigner_origin", request)


def qutip_sideband(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate mean phonon occupation from first-sideband excitations."""
    return runtime.execute_sync("qutip_sideband", request)


def qutip_homodyne(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate optical noise reduction against a matched vacuum reference."""
    return runtime.execute_sync("qutip_homodyne", request)


def qutip_lifetime(request: dict[str, Any]) -> dict[str, Any]:
    """Infer radiative lifetime from binned photon times and right-censored trials."""
    return runtime.execute_sync("qutip_lifetime", request)


def qutip_fluorescence(request: dict[str, Any]) -> dict[str, Any]:
    """Predict stationary resonance fluorescence and locate resolved sidebands."""
    return runtime.execute_sync("qutip_fluorescence", request)


def qutip_photon_g2(request: dict[str, Any]) -> dict[str, Any]:
    """Compare the conditional and stationary emission rates of a two-level source."""
    return runtime.execute_sync("qutip_photon_g2", request)


def qutip_photon_counts(request: dict[str, Any]) -> dict[str, Any]:
    """Compare emission count probabilities over the requested durations."""
    return runtime.execute_sync("qutip_photon_counts", request)


def qutip_photon_detector(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate the share of positive windows caused only by detector noise."""
    return runtime.execute_sync("qutip_photon_detector", request)


def _poisson_mixture(rate, times, steps, keys):
    series = {key: [] for key in keys}
    for t in times:
        mean = rate*t
        weight = exp(-mean)
        bins = [0.]*len(keys)
        for n, step in enumerate(steps):
            for i in range(len(keys)):
                bins[i] += weight*step[i]
            weight *= mean/(n+1)
        for key, value in zip(series, bins, strict=True):
            series[key].append(value)
    return series


def _count_reference(metadata):
    """Uniformize the rate equations as a Poisson mixture of discrete transitions."""
    pump, emission = metadata["pump_per_us"], metadata["emission_per_us"]
    rate = max(pump, emission)
    up, down = pump/rate, emission/rate
    excited = pump/(pump+emission) if metadata["start"] == "stationary" else 0.
    # rate*t <= 50. The Poisson upper tail beyond 160 is below 1e-30.
    steps = []
    g, e, g1, e1, many = 1-excited, excited, 0., 0., 0.
    for _ in range(161):
        steps.append((g+e, g1+e1, many))
        g, e, g1, e1, many = (g*(1-up), e*(1-down)+g*up, g1*(1-up)+e*down,
                              e1*(1-down)+g1*up, many+e1*down)
    return _poisson_mixture(rate, metadata["times_us"], steps, ("zero", "one", "two_or_more"))


def _detector_reference(metadata):
    """Uniformize the two source populations and the absorbing first detection."""
    pump, emission, eta = metadata["pump_per_us"], metadata["emission_per_us"], metadata["efficiency"]
    rate = max(pump, emission)
    up, down = pump/rate, emission/rate
    e = pump/(pump+emission) if metadata["start"] == "stationary" else 0.
    g, seen = 1-e, 0.
    steps = []
    for _ in range(161):
        steps.append((g+e, seen))
        g, e, seen = g*(1-up)+e*down*(1-eta), e*(1-down)+g*up, seen+e*down*eta
    return _poisson_mixture(rate, metadata["times_us"], steps, ("no_signal", "signal"))


def _detector_summary(metadata, series, reference):
    probs = {"no_click": [], "signal_only": [], "dark_only": [], "both": [], "click": []}
    fractions = []
    previous = 0.
    for i, t in enumerate(metadata["times_us"]):
        empty, signal = series["no_signal"][i], series["signal"][i]
        if (not 0 <= empty <= 1 or not 0 <= signal <= 1 or abs(empty+signal-1) > TOLERANCE
                or (i == 0 and (empty, signal) != (1, 0))
                or (signal == 0) != (t == 0 or metadata["efficiency"] == 0)
                or signal < previous-TOLERANCE):
            raise RuntimeError("Inconsistent detector probabilities")
        previous = signal
        mass = empty+signal
        quiet, dark = exp(-metadata["dark_per_us"]*t), -expm1(-metadata["dark_per_us"]*t)
        # Disjoint outcomes of the two flags. Avoid subtracting nearly equal numbers.
        dark_only = empty*dark
        click = signal+dark_only
        bins = (empty*quiet, signal*quiet, dark_only, signal*dark, click)
        for key, value in zip(probs, bins, strict=True):
            probs[key].append(min(1., value/mass))
        fraction = dark_only/click if click else None
        if fraction is not None:
            # An absolute population tolerance alone is weak for rare clicks.
            noise_ref = reference["no_signal"][i]*dark
            expected = noise_ref/(reference["signal"][i]+noise_ref)
            if abs(fraction-expected) > TOLERANCE:
                raise RuntimeError("Unreliable conditional dark fraction")
        fractions.append(fraction)
    return {"probabilities": probs, "dark_only_given_click": fractions,
            "physical_device": False, "sampling": False}


def _count_summary(metadata, series, reference):
    previous_zero, previous_many = 1., 0.
    for i, (zero, one, many) in enumerate(zip(series["zero"], series["one"], series["two_or_more"],
                                              strict=True)):
        if (not all(0 <= p <= 1 for p in (zero, one, many)) or abs(zero+one+many-1) > TOLERANCE
                or (i == 0 and (zero, one, many) != (1, 0, 0))
                or zero > previous_zero+TOLERANCE or many < previous_many-TOLERANCE):
            raise RuntimeError("Inconsistent photon count probabilities")
        previous_zero, previous_many = zero, many
    # Pick among the supplied windows only, using the reference to avoid solver noise.
    best = max(range(len(reference["one"])), key=reference["one"].__getitem__)
    return {"best_sample_us": metadata["times_us"][best],
            "one_at_best_sample": series["one"][best],
            "multiple_at_best_sample": series["two_or_more"][best],
            "physical_device": False, "sampling": False}


def _g2_summary(metadata, series):
    rate = metadata["emission_per_us"]
    half = log(2)/(metadata["pump_per_us"]+rate)
    excited = series["steady_excited"][0]
    previous = 0.
    for i, value in enumerate(series["g2"]):
        conditional = series["conditional_excited"][i]
        if (not 0 < excited < 1 or series["steady_excited"][i] != excited
                or not 0 <= conditional <= excited or not 0 <= value <= 1
                or (i == 0 and (value != 0 or conditional != 0))
                or value < previous-TOLERANCE or abs(value-conditional/excited) > TOLERANCE):
            raise RuntimeError("Inconsistent two-level photon correlation")
        previous = value
    return {"steady_flux_per_us": rate*excited,
            "conditional_flux_per_us": [rate*p for p in series["conditional_excited"]],
            "half_recovery_us": half, "half_in_window": half <= metadata["times_us"][-1],
            "physical_device": False, "sampling": False}


def _emission_reference(metadata):
    """Propagate the two amplitudes conditional on no emission, without normalizing."""
    import cmath

    g = metadata["coupling_rad_per_us"]
    k = metadata["leakage_per_us"]
    half_delta = metadata["detuning_rad_per_us"]/2
    # Split the no-jump generator into its mean diagonal and a traceless
    # block whose square is root**2 times identity. The root can vanish.
    mean, offset = complex(-k/4, -half_delta), complex(k/4, -half_delta)
    root = cmath.sqrt(offset**2 - g*g)
    series = {"emitter_excited": [], "one_photon": [], "emitted": []}
    for t in metadata["times_us"]:
        z = root*t
        scale = cmath.exp(mean*t)
        quotient = cmath.sinh(z)/z if z else 1.
        excited = abs(scale*(cmath.cosh(z) + offset*t*quotient))**2
        photon = abs(scale*g*t*quotient)**2
        emitted = 1-excited-photon if g and k else 0.
        for name, p in (("emitter_excited", excited), ("one_photon", photon), ("emitted", emitted)):
            series[name].append(min(1., max(0., p)))
    return series


def _emission_summary(metadata, series):
    emitted = series["emitted"]
    previous = 0.
    for p, q, total in zip(series["emitter_excited"], series["one_photon"], emitted, strict=True):
        if not (0 <= p <= 1 and 0 <= q <= 1 and previous <= total <= 1
                and abs(p+q+total-1) <= TOLERANCE):
            raise RuntimeError("Invalid photon emission probabilities")
        previous = total
    rate = metadata["leakage_per_us"]
    return {"deadline_us": metadata["times_us"][-1], "emission_probability_by_deadline": emitted[-1],
            "flux_per_us": [rate*p for p in series["one_photon"]],
            "interval_probability": [b-a for a, b in zip(emitted[:-1], emitted[1:], strict=True)],
            "physical_device": False, "sampling": False}


def _cavity_parameters(metadata):
    g, offset = metadata["coupling_rad_per_us"], metadata["detuning_rad_per_us"]/2
    if not g:
        return 0., 0., 0., None
    omega = hypot(g, offset)
    return omega, g/omega, offset/omega, pi/(2*omega)


def _cavity_reference(metadata):
    """Solve the two-dimensional invariant block in the order |e,0>, |g,1>."""
    omega, amplitude, offset, _ = _cavity_parameters(metadata)
    series = {key: [] for key in qutip_engine.CAVITY_SERIES}
    for t in metadata["times_us"]:
        sine = sin(omega*t)
        p = (amplitude*sine)**2
        series["one_photon"].append(p)
        series["emitter_excited"].append(1-p)
        series["total_excitation"].append(1.)
        series["emitter_purity"].append(p*p + (1-p)**2)
        series["entanglement_bits"].append(-sum(x*log2(x) for x in (p, 1-p) if x > 0))
        series["coherence_real"].append(offset * amplitude * sine**2)
        series["coherence_imag"].append(amplitude * sine * cos(omega*t))
    return series


def _sweep_reference(metadata):
    """Integrate the Bloch equations on short intervals using a local power series."""
    drive = metadata["drive_rad_per_us"]
    span = metadata["half_span_rad_per_us"]
    duration = metadata["duration_us"]
    x, y, z = 0., 0., 1.
    series = {"x": [], "y": [], "excited": [], "ground": [], "purity": [], "trace": []}
    start = 0.
    for stop in metadata["times_us"]:
        # Bound the rotation per substep even when only the endpoints are requested.
        steps = max(1, ceil(4 * (drive + span) * (stop - start)))
        h = (stop - start) / steps
        a, slope = h*drive, 2*span*h*h/duration
        for i in range(steps):
            # In local time u = (t - t0)/h the scaled detuning is b + slope*u.
            # Match coefficients of r'(u) = (a, 0, b + slope*u) cross r(u).
            b = h*span*(2*(start + i*h)/duration - 1)
            px, py = 0., 0.
            cx, cy, cz = x, y, z
            for n in range(1, 25):
                nx = (-b*cy - slope*py)/n
                ny = (b*cx + slope*px - a*cz)/n
                nz = a*cy/n
                px, py = cx, cy
                cx, cy, cz = nx, ny, nz
                x, y, z = x + nx, y + ny, z + nz
        start = stop
        series["x"].append(x)
        series["y"].append(y)
        series["excited"].append((1-z)/2)
        series["ground"].append((1+z)/2)
        series["purity"].append(1.)
        series["trace"].append(1.)
    return series


def _double_passage_reference(metadata):
    """Use one Bloch trajectory and the transpose symmetry of the reversed ramp."""
    single = _sweep_reference({**metadata, "times_us": [0, metadata["duration_us"]]})
    p = single["excited"][-1]
    x, y = single["x"][-1], single["y"][-1]
    # Each short propagator is symmetric (H is real symmetric). Reversing
    # the order gives U.T, not U.dag(). For first column (a,b), x+i*y
    # equals 2*conj(a)*b. The final amplitude is twice i times
    # Im(conj(a)*b*exp(i*A*wait/2)). Erasing coherence removes the cross term.
    phases = [metadata["half_span_rad_per_us"]*t/2 for t in metadata["waits_us"]]
    excited = [(x*sin(angle)+y*cos(angle))**2 for angle in phases]
    control = 2*p*(1-p)
    return {"first_excited": [p], "excited": excited, "ground": [1-v for v in excited],
            "dephased_excited": [control]*len(phases), "dephased_ground": [1-control]*len(phases)}


def _double_passage_summary(meta, series, reference):
    if not 0 <= series["first_excited"][0] <= 1:
        raise RuntimeError("Invalid first passage probability")
    for prefix in ("", "dephased_"):
        for p, q in zip(series[prefix+"excited"], series[prefix+"ground"], strict=True):
            if not (0 <= p <= 1 and 0 <= q <= 1 and abs(p+q-1) <= TOLERANCE):
                raise RuntimeError("Invalid double passage populations")
    waits = meta["waits_us"]
    values = reference["excited"]

    def earliest(target):
        return next(t for t, v in zip(waits, values, strict=True) if abs(v-target) <= TOLERANCE)

    return {"first_excited_probability": series["first_excited"][0],
            "interference": [p-q for p, q in zip(series["excited"], series["dephased_excited"], strict=True)],
            "best_sample_wait_us": earliest(max(values)), "worst_sample_wait_us": earliest(min(values)),
            "sampled_range": max(series["excited"])-min(series["excited"]),
            "total_duration_us": [2*meta["duration_us"]+t for t in waits],
            "reference_method": "single Bloch ramp and transpose symmetry",
            "physical_device": False, "sampling": False}


def _rabi_parameters(metadata):
    drive = metadata["drive_rad_per_us"]
    frequency = hypot(drive, metadata["detuning_rad_per_us"])
    # No drive means a stationary population even with nonzero detuning.
    if not drive:
        return frequency, 0.0, None
    return frequency, (drive/frequency)**2, pi/frequency


def _fluorescence_reference(meta):
    """Laplace transform of the centered resonant optical Bloch equations."""
    d, g = meta["drive_rad_per_us"], meta["emission_per_us"]
    p = d*d/(g*g+2*d*d)
    a = d*g/(g*g+2*d*d)
    density = []
    for w in meta["offsets_rad_per_us"]:
        s = 1j*w
        # X decays freely. Coupled Y and Z remain regular even at d = g/4.
        x = p/(s+g/2)
        yz = ((s+g)*(p-2*a*a)+2*d*a*p)/((s+g/2)*(s+g)+d*d)
        density.append(g/(2*pi)*(x+yz).real)
    return {"density": density, "excited": [p], "elastic": [a*a]}


def _fluorescence_summary(meta, series, reference):
    p, elastic = series["excited"][0], series["elastic"][0]
    if not 0 < elastic < p < .5 or min(series["density"]) < 0:
        raise RuntimeError("Unphysical fluorescence result")
    g, d = meta["emission_per_us"], meta["drive_rad_per_us"]
    offsets = meta["offsets_rad_per_us"]
    peaks = []
    count = None
    # Compare the supplied decimal boundaries before dividing the grid.
    span = Decimal(str(meta["span_rad_per_us"]))
    rate = Decimal(str(g))
    if 4*span > rate*(meta["points"]//2):
        status = "insufficient_resolution"
    elif span < Decimal(str(d))+rate:
        status = "insufficient_span"
    else:
        # Classify the checked theoretical grid. Do not promote numerical
        # noise or an endpoint to a resolved sideband.
        values = reference["density"]
        mid = len(values)//2
        side = next((i for i in range(mid+2, len(values)-1)
                     if values[i] > max(values[i-1], values[i+1])+1e-12), None)
        peaks = [0.] if side is None else [-offsets[side], 0., offsets[side]]
        count = len(peaks)
        status = "central_only" if side is None else "triplet"
    return {"status": status, "peak_count": count, "peak_offsets_rad_per_us": peaks,
            "total_flux_per_us": g*p, "elastic_flux_per_us": g*elastic,
            "inelastic_flux_per_us": g*(p-elastic), "physical_device": False, "sampling": False}


def _sideband_reference(meta):
    q = meta["observed_ratio"]
    blue = [(k+1)*(1-q)**2*q**k for k in meta["pair_indices"]]
    return {"red_strength": [q*x for x in blue], "blue_strength": blue}


def _homodyne_reference(meta):
    ratio = meta["variance_ratio"]
    return {"vacuum_variance": [.5, .5],
            "illustrative_variance": [ratio/2, .5/ratio] if .25 <= ratio <= 4 else []}


def _check_lower_f(value, a, b):
    """Verify a lower-tail F quantile independently by its beta integral."""
    if type(value) is not float or not 0 < value < 1:
        raise RuntimeError("Invalid F quantile")
    # Both lower tails lie below the beta continued fraction's switch
    # point (p+1)/(p+q+2). Evaluate the fraction with a bounded recurrence.
    p, q = a/2, b/2
    x = a*value/(a*value+b)
    if x <= 0 or x >= (p+1)/(p+q+2):
        raise RuntimeError("Wrong F tail")
    log_scale = lgamma(p+q)-lgamma(p)-lgamma(q)+p*log(x)+q*log1p(-x)-log(p)
    c = 1.
    d = 1/(1-(p+q)*x/(p+1))
    fraction = d
    for i in range(1, 513):
        k = p+2*i
        for term in (i*(q-i)*x/((k-1)*k), -(p+i)*(p+q+i)*x/(k*(k+1))):
            c = 1+term/c
            d = 1/(1+term*d)
            fraction *= c*d
        if abs(c*d-1) < 1e-13:
            if abs(exp(log_scale)*fraction-.025) < 1e-8:
                return
            break
    raise RuntimeError("F quantile failed its probability check")


def _homodyne_summary(meta, tails):
    if type(tails) is not list or len(tails) != 2:
        raise RuntimeError("Missing F quantiles")
    a, b = meta["signal"]["samples"]-1, meta["vacuum"]["samples"]-1
    _check_lower_f(tails[0], a, b)
    _check_lower_f(tails[1], b, a)
    ratio = meta["variance_ratio"]
    low, high = ratio*tails[1], ratio/tails[0]
    if not 0 < low < ratio < high < float("inf"):
        raise RuntimeError("Invalid homodyne variance interval")
    # Treat a numerical tie with the vacuum boundary as inconclusive.
    status = "below_vacuum" if high < 1-TOLERANCE else "above_vacuum" if low > 1+TOLERANCE else "inconclusive"

    def reduction(r):
        return -10*log10(r) if r != 1 else 0.

    return {"status": status, "lower_ratio": low, "upper_ratio": high,
            "reduction_db": reduction(ratio), "lower_db": reduction(high), "upper_db": reduction(low),
            "physical_device": False, "sampling": False, "electronic_noise_corrected": False,
            "calibration_verified": False, "state_reconstructed": False}


def _lifetime_reference(meta):
    times, counts = meta["bin_ends_ns"], meta["counts"]
    observed = [(meta["no_emission"]+sum(counts[i+1:]))/meta["trials"] for i in range(len(times))]
    expected = {"observed_survival": observed}
    for key in ("lifetime", "lower", "upper"):
        tau_ns = meta[key+"_ns"]
        expected[key+"_survival"] = [exp(-t/tau_ns) for t in times] if tau_ns else []
    return expected


def _check_lifetime(meta, series, reference):
    if series["observed_survival"] != reference["observed_survival"]:
        raise RuntimeError("Incorrect remaining trial fraction")
    for values in series.values():
        if any(not 0 <= v <= 1 for v in values) or any(a < b for a, b in zip(values, values[1:])):
            raise RuntimeError("Invalid lifetime survival probability")
        if values and any(abs(x-y) > meta["survival_radius"]+TOLERANCE
                          for x, y in zip(values, reference["observed_survival"], strict=True)):
            raise RuntimeError("Decay curve outside the simultaneous survival band")


def _telegraph_reference(meta):
    # For equal initial sign probabilities the two conditional transverse
    # spins at t/2 are (a +/- i b)/2. Reversing the phase at that point
    # changes the sign of the b² term in the final ensemble mean.
    delta, rate = meta["detuning_rad_per_us"], meta["switch_rate_per_us"]
    gap = (rate - delta) * (rate + delta)
    root = sqrt(abs(gap))
    ramsey, echo = [], []
    for t in meta["times_us"]:
        half = t / 2
        u = half * root
        if u == 0:
            c, s = 1., 1.
        elif gap > 0:
            c, s = cosh(u), sinh(u) / u
        else:
            c, s = cos(u), sin(u) / u
        scale = exp(-rate * half)
        a = scale * (c + rate * half * s)
        b = scale * delta * half * s
        ramsey.append(a*a - b*b)
        echo.append(a*a + b*b)
    return {"ramsey_x": ramsey, "echo_x": echo}


def _reference(metadata):
    if "durations_us" in metadata:
        return _passage_plan_reference(metadata)
    if "middle_decay_per_us" in metadata:
        return _lossy_passage_reference(metadata)
    if "peak_rad_per_us" in metadata:
        return _passage_reference(metadata)
    if "phase_rad" in metadata:
        return _path_reference(metadata)
    if "receiver_correction" in metadata:
        return _qubit_transfer_reference(metadata)
    if "left_rad_per_us" in metadata:
        return _transfer_reference(metadata)
    if "tau_us" in metadata:
        return _leggett_garg_reference(metadata)
    if "measurements" in metadata:
        return _zeno_reference(metadata)
    if "memory_weights" in metadata:
        return _memory_model(metadata)[0]
    if "resource_weights" in metadata:
        return _teleportation_reference(metadata)
    if "bell_weights" in metadata:
        return _purification_reference(metadata)
    if "left_weights" in metadata:
        return _swap_reference(metadata)
    if "t1_interval_us" in metadata:
        bounds = metadata["bounds"]
        return {"excited": [exp(-p["check_time_us"] / p["t1_us"]) for p in bounds],
                "contrast": [exp(-p["check_time_us"] / p["t2_us"]) for p in bounds]}
    if "switch_rate_per_us" in metadata:
        return _telegraph_reference(metadata)
    if "waits_us" in metadata:
        return _double_passage_reference(metadata)
    if "factorial_moment" in metadata:
        if metadata["readout"] == "overflow":
            return {"scaled_moments": []}
        k = len(metadata["histogram"])-1
        return {"scaled_moments": [metadata["mean_photons"]/k, metadata["variance_photons"]/k**2,
                                   metadata["factorial_moment"]/max(1, k*(k-1))]}
    if "parity_range" in metadata:
        endpoints = [(2*metadata["even"]/metadata["trials"]-1)/pi,
                     (1-2*metadata["odd"]/metadata["trials"])/pi]
        return {"fock_01": endpoints, "fock_23": endpoints.copy()}
    if "pair_indices" in metadata:
        return _sideband_reference(metadata)
    if "variance_ratio" in metadata:
        return _homodyne_reference(metadata)
    if "bin_ends_ns" in metadata:
        return _lifetime_reference(metadata)
    if "offsets_rad_per_us" in metadata:
        return _fluorescence_reference(metadata)
    if "xx_counts" in metadata:
        return _bell_reference(metadata)
    if "state_a" in metadata:
        return _helstrom_reference(metadata)
    if "x_counts" in metadata:
        return _tomography_reference(metadata)
    if "gap_ghz" in metadata:
        return _thermometry_reference(metadata)
    if "gyro_rad_per_us_per_uT" in metadata:
        return _field_reference(metadata)
    if "efficiency" in metadata:
        return _detector_reference(metadata)
    if "absorbing_count" in metadata:
        return _count_reference(metadata)
    if "pump_per_us" in metadata:
        total = metadata["pump_per_us"]+metadata["emission_per_us"]
        excited = metadata["pump_per_us"]/total
        g2 = [-expm1(-total*t) for t in metadata["times_us"]]
        return {"g2": g2, "steady_excited": [excited]*len(g2),
                "conditional_excited": [excited*v for v in g2]}
    if "leakage_per_us" in metadata:
        return _emission_reference(metadata)
    if "coupling_rad_per_us" in metadata:
        return _cavity_reference(metadata)
    if "half_span_rad_per_us" in metadata:
        return _sweep_reference(metadata)
    if "drive_rad_per_us" in metadata:
        frequency, peak, _ = _rabi_parameters(metadata)
        excited = [peak*sin(frequency*t/2)**2 for t in metadata["times_us"]]
        return {"excited": excited, "ground": [1-p for p in excited],
                "purity": [1.0]*len(excited), "trace": [1.0]*len(excited)}
    if "detuning_rad_per_us" in metadata:
        offset = metadata["detuning_rad_per_us"]
        times = metadata["times_us"]
        envelope = [exp(-metadata["gamma_per_us"] * t) for t in times]
        return {"ramsey_x": [a*cos(offset*t) for a, t in zip(envelope, times, strict=True)],
                "echo_x": envelope}
    if "decay_per_us" in metadata:
        rate = metadata["decay_per_us"]
        times = metadata["times_us"]
        excited = [exp(-rate * t) for t in times]
        ground = [-expm1(-rate * t) for t in times]
        return {"excited": excited, "ground": ground, "trace": [1.0] * len(times),
                "purity": [a*a + b*b for a, b in zip(excited, ground, strict=True)]}
    omega = metadata["omega_rad_per_us"]
    gamma = metadata["gamma_per_us"]
    times = metadata["times_us"]
    return {
        "x": [exp(-gamma * t) * cos(omega * t) for t in times],
        "y": [exp(-gamma * t) * sin(omega * t) for t in times],
        "z": [0.0] * len(times),
        "purity": [(1 + exp(-2 * gamma * t)) / 2 for t in times],
        "trace": [1.0] * len(times),
    }


def check_result(metadata, result):
    """Verify series lengths, provenance and dynamics against an independent reference."""
    fields = {"execution_kind", "versions", "series"}
    if "variance_ratio" in metadata:
        fields.add("lower_f_quantiles")
    if "bloch" in metadata:
        reference, ergotropy_summary = _ergotropy_model(metadata)
    elif "cold_gap_ghz" in metadata:
        reference, otto_summary = _otto_model(metadata)
    elif "wait_limits_rounds" in metadata:
        reference, window_summary = _restart_policy_model(metadata)
    elif "rounds" in metadata:
        reference, window_summary = _parallel_links_model(metadata)
    elif "attempts" in metadata:
        reference, window_summary = _link_window_model(metadata)
    elif "memory_weights" in metadata:
        reference, entangled = _memory_model(metadata)
    else:
        reference = _reference(metadata)
    if (type(result) is not dict or result.keys() != metadata.keys() | fields
            or result["execution_kind"] != "local-dynamics"
            or result["versions"] != {"qutip": qutip_engine.SDK}
            or digest({k: result[k] for k in metadata}) != digest(metadata)
            or type(result["series"]) is not dict or result["series"].keys() != reference.keys()):
        raise RuntimeError("Unexpected QuTiP worker result")
    maximum = 0.0
    for name, expected in reference.items():
        # Dimensionless quadrature variances can exceed one in the
        # illustrative state. The observed variance ratio is separate.
        lo, hi = (0., 2.) if "variance_ratio" in metadata else (-1., 1.)
        if "cold_gap_ghz" in metadata:
            lo, hi = 0., metadata["hot_gap_ghz"] if name == "energy_ghz" else 1.
        if "wait_limits_rounds" in metadata:
            if name == "mean_restarts":
                lo, hi = 0., metadata["rounds"]-1
            elif name == "mean_source_attempts":
                lo, hi = 2., 2*metadata["rounds"]
        values = result["series"][name]
        if type(values) is not list or len(values) != len(expected):
            raise RuntimeError("Missing or extra QuTiP time points")
        for value, target in zip(values, expected, strict=True):
            if type(value) not in (int, float) or not lo - TOLERANCE <= value <= hi + TOLERANCE:
                raise RuntimeError("Invalid QuTiP observable")
            maximum = max(maximum, abs(value - target))
    if maximum > TOLERANCE:
        raise RuntimeError("QuTiP dynamics differ from the reference solution")
    checked = {**result, "reference": reference, "max_abs_error": maximum,
               "abs_tolerance": TOLERANCE}
    if "cold_gap_ghz" in metadata:
        _check_otto(result["series"], reference)
        checked.update(otto_summary)
    elif "wait_limits_rounds" in metadata:
        _check_restart_policy(result["series"], window_summary)
        checked.update(window_summary)
    elif "rounds" in metadata or "attempts" in metadata:
        _check_link_window(result["series"], window_summary, parallel="rounds" in metadata)
        checked.update(window_summary)
    elif "memory_weights" in metadata:
        checked.update(_memory_summary(metadata, result["series"], entangled))
    elif "resource_weights" in metadata:
        checked.update(_teleportation_summary(metadata, result["series"], reference))
    elif "bell_weights" in metadata:
        checked.update(_purification_summary(metadata, result["series"]))
    elif "left_weights" in metadata:
        checked.update(_swap_summary(metadata, result["series"]))
    elif "t1_interval_us" in metadata:
        checked.update(physical_device=False, sampling=False, calibration_verified=False,
                       dynamics_checked=bool(metadata["bounds"]),
                       max_abs_error=maximum if metadata["bounds"] else None)
    elif "decay_per_us" in metadata:
        rate = metadata["decay_per_us"]
        half = log(2) / rate if rate else None
        # Use the continuous crossing, independent of numerical noise at the grid points.
        first = next((t for t in metadata["times_us"] if half is not None and t >= half), None)
        checked.update(t1_us=1 / rate if rate else None, half_life_us=half,
                       first_at_or_below_half_us=first, physical_device=False, sampling=False)
    if "factorial_moment" in metadata:
        checked.update(physical_device=False, sampling=False, support_verified=False,
                       calibration_verified=False, loss_corrected=False)
    elif "parity_range" in metadata:
        checked.update(physical_device=False, sampling=False, state_reconstructed=False,
                       calibration_verified=False, loss_corrected=False)
    elif "pair_indices" in metadata:
        if any(not 0 <= v <= 1 for seq in result["series"].values() for v in seq):
            raise RuntimeError("Invalid sideband strength")
        checked.update(physical_device=False, sampling=False, calibration_verified=False,
                       thermal_assumption_verified=False)
    elif "variance_ratio" in metadata:
        checked.update(_homodyne_summary(metadata, result["lower_f_quantiles"]))
    elif "bin_ends_ns" in metadata:
        _check_lifetime(metadata, result["series"], reference)
        checked.update(physical_device=False, sampling=False)
    elif "offsets_rad_per_us" in metadata:
        checked.update(_fluorescence_summary(metadata, result["series"], reference))
    elif "xx_counts" in metadata:
        checked.update(_bell_summary(metadata, reference))
    elif "state_a" in metadata:
        checked.update(_helstrom_summary(metadata, reference))
    elif "x_counts" in metadata:
        checked.update(_tomography_summary(metadata, reference))
    elif "bloch" in metadata:
        if maximum > 1e-12:
            raise RuntimeError("Inconsistent qubit rotation or density spectrum")
        checked.update(ergotropy_summary, abs_tolerance=1e-12)
    elif "gap_ghz" in metadata:
        checked.update(_thermometry_summary(metadata, result["series"]))
    elif "gyro_rad_per_us_per_uT" in metadata:
        checked.update(_field_summary(metadata, result["series"], reference))
    elif "efficiency" in metadata:
        checked.update(_detector_summary(metadata, result["series"], reference))
    elif "absorbing_count" in metadata:
        checked.update(_count_summary(metadata, result["series"], reference))
    elif "pump_per_us" in metadata:
        checked.update(_g2_summary(metadata, result["series"]))
    elif "leakage_per_us" in metadata:
        checked.update(_emission_summary(metadata, result["series"]))
    elif "coupling_rad_per_us" in metadata:
        series = result["series"]
        for i, total in enumerate(series["total_excitation"]):
            p, q = series["one_photon"][i], series["emitter_excited"][i]
            if not (0 <= p <= 1 and 0 <= q <= 1 and .5 <= series["emitter_purity"][i] <= 1
                    and 0 <= series["entanglement_bits"][i] <= 1 and abs(total-1) <= TOLERANCE
                    and abs(p+q-1) <= TOLERANCE and abs(p+q-total) <= TOLERANCE):
                raise RuntimeError("Invalid one-excitation dynamics")
        _, amplitude, _, first = _cavity_parameters(metadata)
        checked.update(peak_photon_probability=amplitude**2, first_peak_us=first,
                       peak_in_window=first is not None and first <= metadata["times_us"][-1],
                       physical_device=False, sampling=False)
    elif "waits_us" in metadata:
        checked.update(_double_passage_summary(metadata, result["series"], reference))
    elif "durations_us" in metadata:
        checked.update(_passage_plan_summary(metadata, result["series"]))
    elif "middle_decay_per_us" in metadata:
        checked.update(_lossy_passage_summary(metadata, result["series"]))
    elif "peak_rad_per_us" in metadata:
        checked.update(_passage_summary(metadata, result["series"]))
    elif "phase_rad" in metadata:
        checked.update(_path_summary(metadata, result["series"], maximum))
    elif "receiver_correction" in metadata:
        checked.update(_qubit_transfer_summary(result["series"], maximum))
    elif "left_rad_per_us" in metadata:
        checked.update(_transfer_summary(metadata, result["series"], maximum))
    elif "tau_us" in metadata:
        checked.update(_leggett_garg_summary(result["series"], maximum))
    elif "measurements" in metadata:
        checked.update(_zeno_summary(result["series"], maximum))
    elif "drive_rad_per_us" in metadata:
        for p, q in zip(result["series"]["excited"], result["series"]["ground"], strict=True):
            if not (0 <= p <= 1 and 0 <= q <= 1 and abs(p+q-1) <= TOLERANCE):
                raise RuntimeError("Invalid driven populations")
        if "half_span_rad_per_us" in metadata:
            span, duration = metadata["half_span_rad_per_us"], metadata["duration_us"]
            checked.update(final_excited_probability=result["series"]["excited"][-1],
                           detuning_rad_per_us=[span*(2*t/duration-1) for t in metadata["times_us"]],
                           resonance_time_us=duration/2 if span else None,
                           sweep_rate_rad_per_us2=2*span/duration, reference_method="Bloch power series",
                           physical_device=False, sampling=False)
        else:
            frequency, peak, first = _rabi_parameters(metadata)
            checked.update(effective_rad_per_us=frequency, peak_excited_probability=peak,
                           first_peak_us=first, peak_in_window=first is not None and first <= metadata["times_us"][-1],
                           physical_device=False, sampling=False)
    elif "detuning_rad_per_us" in metadata:
        # Opposite detunings cancel the ensemble Y component. Bound only roundoff at unity.
        contrast = {key: [min(1., abs(v)) for v in result["series"][key + "_x"]]
                    for key in ("ramsey", "echo")}
        checked.update(contrast=contrast, physical_device=False, sampling=False)
        if "switch_rate_per_us" in metadata:
            gain = [e - r for e, r in zip(contrast["echo"], contrast["ramsey"], strict=True)]
            # Pick the earliest tied sample using the analytic reference.
            gains = [abs(e) - abs(r) for e, r in zip(reference["echo_x"], reference["ramsey_x"], strict=True)]
            best = max(gains)
            first = next(i for i, v in enumerate(gains) if best - v <= TOLERANCE)
            checked.update(contrast_gain=gain, best_gain_time_us=metadata["times_us"][first],
                           reference_method="conditional spin closed form")
    return checked


def serve():
    """Expose local QuTiP models over stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · QuTiP",
                     instructions="Inspect qutip_capabilities and qutip_example. "
                                  "Use microseconds. Start time grids at zero. "
                                  "For qutip_ramsey_field supply positive interrogation times.",
                     log_level="WARNING")

    async def qutip_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Compute Pauli expectations, purity and trace of a dephasing two-level system."""
        return await runtime.execute("qutip_simulate", request)

    async def qutip_relaxation(request: dict[str, Any]) -> dict[str, Any]:
        """Start in |1> and predict energy loss to |0> with no drive or re-excitation.

        Supply schema_version 1, decay_per_us (zero or 1e-9 to 5) and times_us
        starting at zero. Return populations, T1, exact model half-life and the
        first requested time at or below half population. No device or sampling.
        """
        return await runtime.execute("qutip_relaxation", request)

    async def qutip_coherence_budget(request: dict[str, Any]) -> dict[str, Any]:
        """Can T1 and T2 agree with exponential relaxation and pure dephasing?

        See coherence_budget.example in qutip_capabilities. Supply t1_interval_us
        and t2_interval_us as [low, high] in 0.01 to 1000 us, schema_version 1.
        Report all, some or none, signed and physical rate ranges per us, and
        checks at the physical bounds. No confidence or calibration is inferred.
        """
        return await runtime.execute("qutip_coherence_budget", request)

    async def qutip_telegraph_echo(request: dict[str, Any]) -> dict[str, Any]:
        """Compare Ramsey contrast and a midpoint echo under random telegraph noise.

        See telegraph_echo.example in qutip_capabilities. Both signs are equally
        likely at preparation. switch_rate_per_us is the jump rate out of either
        sign. The pulse preserves sign memory. Return signed X, contrast and
        the earliest sampled time with the largest contrast gain.
        """
        return await runtime.execute("qutip_telegraph_echo", request)

    async def qutip_hahn_echo(request: dict[str, Any]) -> dict[str, Any]:
        """Compare Ramsey and Hahn echo for equally weighted opposite static offsets.

        Use schema_version 1, detuning_rad_per_us from 0 to 10, gamma_per_us
        from 0 to 5 and times_us starting at zero. Each total duration has its
        own midpoint X pulse. Return signed means and contrast without sampling.
        """
        return await runtime.execute("qutip_hahn_echo", request)

    async def qutip_path_interference(request: dict[str, Any]) -> dict[str, Any]:
        """Can opening a second path block an excitation from reaching D?

        Start with path_interference.example in qutip_capabilities. Change
        phase_rad from pi to zero to restore transfer. Compare site_d with
        one_arm_d at the same times. The C to D link carries the phase.
        Synthetic local dynamics with no loss or intermediate measurement.
        """
        return await runtime.execute("qutip_path_interference", request)

    async def qutip_passage_plan(request: dict[str, Any]) -> dict[str, Any]:
        """Which listed pulse is fastest while meeting arrival and loss limits?

        Use passage_plan.example in qutip_capabilities. Test both orders
        of qutip_lossy_passage at each of 1 to 16 distinct durations_us.
        min_arrival and max_loss are inclusive probabilities. Check
        near_boundary for results within 1e-9 of either limit. Ties favor
        receiver_first. If no option qualifies, selected is null and
        alternatives still explains each decision. Synthetic local model.
        """
        return await runtime.execute("qutip_passage_plan", request)

    async def qutip_lossy_passage(request: dict[str, Any]) -> dict[str, Any]:
        """How often is an excitation lost en route from site 1 to site 3?

        Use lossy_passage.example in qutip_capabilities. Only the middle
        site decays to vacuum, at population rate middle_decay_per_us.
        Compare both pulse orders with the same sine and cosine envelopes.
        Each reports unconditional arrival, cumulative loss, population
        left on sites 1 and 2 and arrival for the corresponding ideal chain.
        """
        return await runtime.execute("qutip_lossy_passage", request)

    async def qutip_adiabatic_passage(request: dict[str, Any]) -> dict[str, Any]:
        """How much does the middle site fill while moving an excitation from 1 to 3?

        Use adiabatic_passage.example in qutip_capabilities. Compare turning
        on the receiver link first with the reverse order at the same peak
        exchange rate and duration. Each order reports final arrival and
        both the sampled and analytic continuous peak population of site 2.
        Assumes three resonant, lossless sites with sine and cosine pulses.
        """
        return await runtime.execute("qutip_adiabatic_passage", request)

    async def qutip_qubit_transfer(request: dict[str, Any]) -> dict[str, Any]:
        """Does a three-site chain preserve a qubit, including its phase?

        Use qubit_transfer.example in qutip_capabilities. Compare mean_raw
        with mean_corrected and the six individual Pauli input fidelities.
        Z on site 3 restores the phase but cannot recover missing population.
        Assumes ideal resonant exchange and a stationary vacuum.
        """
        return await runtime.execute("qutip_qubit_transfer", request)

    async def qutip_excitation_transfer(request: dict[str, Any]) -> dict[str, Any]:
        """Can one excitation cross a resonant chain of three sites?

        Use excitation_transfer.example in qutip_capabilities. Compare the
        ideal continuous peak with the best sampled arrival probability.
        Inspect the sign of the end amplitude in the specified basis.
        This lossless model does not certify arbitrary qubit transfer.
        """
        return await runtime.execute("qutip_excitation_transfer", request)

    async def qutip_leggett_garg(request: dict[str, Any]) -> dict[str, Any]:
        """How does a midpoint readout affect two-time Z correlations?

        Use leggett_garg.example in qutip_capabilities. Compare K3 = C01 +
        C12 - C02 for three separately measured pairs at 0, tau and 2*tau
        with the marginals of one triple. Ideal simulations only. The
        midpoint measurement can alter the final outcome distribution.
        """
        return await runtime.execute("qutip_leggett_garg", request)

    async def qutip_zeno(request: dict[str, Any]) -> dict[str, Any]:
        """How does measuring a driven qubit change the probability of finding it in |0>?

        See zeno.example in qutip_capabilities. Start in |0> and measure in Z
        after every equal interval, including the last. Compare the final
        population, all-zero record, return paths and uninterrupted evolution.
        Ideal instantaneous projections without reset, feedback or sampling.
        """
        return await runtime.execute("qutip_zeno", request)

    async def qutip_rabi(request: dict[str, Any]) -> dict[str, Any]:
        """Predict excitation from |0> during a constant pulse, without damping.

        Use rabi.example in qutip_capabilities. Angular rates are in rad/us.
        Times start at zero. The first peak is analytic and may fall between
        samples or beyond the window. With zero drive there is no distinct peak.
        """
        return await runtime.execute("qutip_rabi", request)

    async def qutip_double_passage(request: dict[str, Any]) -> dict[str, Any]:
        """Compare final excitation with and without phase memory on a return sweep.

        Use double_passage.example from qutip_capabilities. Both ramps take
        duration_us each. The drive is off at +A during each independent wait.
        Report excitation for each wait, its difference from the Z-dephased
        control and the earliest best and worst supplied waits within tolerance.
        """
        return await runtime.execute("qutip_double_passage", request)

    async def qutip_frequency_sweep(request: dict[str, Any]) -> dict[str, Any]:
        """Sweep detuning from -A to +A over one pulse, starting in |0>.

        Use frequency_sweep.example in qutip_capabilities. A is half_span_rad_per_us.
        Supply times from zero through duration_us, including both endpoints.
        Return the final excitation and the trajectory without damping or sampling.
        """
        return await runtime.execute("qutip_frequency_sweep", request)

    async def qutip_cavity_exchange(request: dict[str, Any]) -> dict[str, Any]:
        """Follow one excitation between an emitter and an initially empty mode.

        See cavity_exchange.example in qutip_capabilities. Coupling and signed
        detuning (emitter minus cavity) are in rad/us. Times start at zero.
        Return the first ideal photon maximum, joint coherence, populations,
        reduced emitter purity and entanglement in bits. No loss or sampling.
        """
        return await runtime.execute("qutip_cavity_exchange", request)

    async def qutip_cavity_emission(request: dict[str, Any]) -> dict[str, Any]:
        """How likely is one photon to have left a cavity by the last observation?

        Use cavity_emission.example from qutip_capabilities. Times are in us.
        leakage_per_us is the photon number decay rate through the only port.
        Return emitter, intracavity and emitted probabilities, output flux
        per us and probability in each interval. No other losses or detection.
        """
        return await runtime.execute("qutip_cavity_emission", request)

    async def qutip_fano(request: dict[str, Any]) -> dict[str, Any]:
        """Do photon counts per pulse fluctuate less than a Poisson source?

        Use fano.example from qutip_capabilities. Include zero-count pulses.
        Set readout to bounded only for a known physical maximum at the last
        bin. Use unbounded for exact counts with unknown support, or overflow
        for a pooled last bin. The estimate requires exact counts and a
        positive mean. Only bounded data yield conservative 95% limits.
        """
        return await runtime.execute("qutip_fano", request)

    async def qutip_wigner_origin(request: dict[str, Any]) -> dict[str, Any]:
        """Is the Wigner function of one oscillator negative at the origin?

        Use wigner_origin.example from qutip_capabilities. Count even and
        odd occupation outcomes over independent trials, including every
        unclassified trial in the total. Those trials widen the 95% bounds
        and suppress the point estimate. Assumes correct parity labels.
        W(0,0) equals mean parity divided by pi for [x,p]=i. A positive
        value at the origin leaves the sign elsewhere undetermined.
        """
        return await runtime.execute("qutip_wigner_origin", request)

    async def qutip_sideband(request: dict[str, Any]) -> dict[str, Any]:
        """How many phonons remain in a thermal oscillator?

        Use sideband.example from qutip_capabilities. Supply independent
        counts for isolated first red and blue sidebands with matched
        pulses and negligible background. Returns simultaneous 95% bounds
        and ground-state probability. A null upper_phonons means no finite
        upper bound. Check status for incompatible data or one-sided limits.
        Illustrative weak-pulse strengths assume thermal populations.
        """
        return await runtime.execute("qutip_sideband", request)

    async def qutip_homodyne(request: dict[str, Any]) -> dict[str, Any]:
        """Is homodyne noise below the vacuum reference?

        Use homodyne.example from qutip_capabilities. Supply independent
        Gaussian records as sample counts, positive variances in mV^2
        (divisor n-1) and identical linear voltage gains. Hold phase, local
        oscillator power and bandwidth fixed. Positive reduction_db means
        less noise. Check status and the 95% interval. The ideal example
        in series is illustrative only. No calibration or state inference.
        """
        return await runtime.execute("qutip_homodyne", request)

    async def qutip_lifetime(request: dict[str, Any]) -> dict[str, Any]:
        """How long does an excited emitter survive before emitting its photon?

        Use lifetime.example from qutip_capabilities. Supply first photon
        counts per time bin and the number of trials still excited at the
        last endpoint. Assume independent trials and perfect detection.
        Read the status before using lifetime_ns. One-sided, unresolved
        and incompatible histograms have no point estimate.
        """
        return await runtime.execute("qutip_lifetime", request)

    async def qutip_fluorescence(request: dict[str, Any]) -> dict[str, Any]:
        """Does this resonant drive produce two resolved sidebands?

        Use fluorescence.example from qutip_capabilities. Supply a positive
        half-span in rad/us and an odd sample count. The inelastic density
        excludes the elastic line at zero. A null peak count means the
        grid is too coarse or too narrow for classification.
        """
        return await runtime.execute("qutip_fluorescence", request)

    async def qutip_photon_g2(request: dict[str, Any]) -> dict[str, Any]:
        """How quickly does photon emission recover after an emission at zero delay?

        Use photon_g2.example from qutip_capabilities. Both incoherent rates
        are per us. Compare conditional and steady flux, g2 and the half
        recovery time. Intervening emissions are allowed. No waiting-time
        distribution, detector effects or hardware sampling.
        """
        return await runtime.execute("qutip_photon_g2", request)

    async def qutip_photon_counts(request: dict[str, Any]) -> dict[str, Any]:
        """Which supplied window gives the best chance of exactly one photon?

        Use photon_counts.example from qutip_capabilities. Count emissions in
        (0, t] after a known emission or from a stationary start. Both rates
        are per us. Compare zero, one and at least two emitted photons.
        The triggering photon is excluded. No detector effects or sampling.
        """
        return await runtime.execute("qutip_photon_counts", request)

    async def qutip_photon_detector(request: dict[str, Any]) -> dict[str, Any]:
        """What fraction of positive windows contains only detector noise?

        Use photon_detector.example from qutip_capabilities. The efficiency
        is the probability of registering each emitted photon. Independent
        Poisson dark events occur at dark_per_us. A missed photon resets the
        source. No dead time. dark_only_given_click is null if clicks are impossible.
        """
        return await runtime.execute("qutip_photon_detector", request)

    async def qutip_ramsey_field(request: dict[str, Any]) -> dict[str, Any]:
        """Which signed static fields agree with these Ramsey observations?

        Use ramsey_field.example from qutip_capabilities. Specify a signed
        gyromagnetic ratio in rad/us per microtesla. The first X/Y pair
        anchors all phase wraps. An optional second time filters them.
        field_uT is null for ambiguous or incompatible readings. Assumes
        positive contrast, known zero phase and no other frequency offset.
        """
        return await runtime.execute("qutip_ramsey_field", request)

    async def qutip_ergotropy(request: dict[str, Any]) -> dict[str, Any]:
        """How much of the energy of one qubit can a unitary extract as work?

        See ergotropy.example in qutip_capabilities. Supply gap_ghz and a physical
        Bloch vector with the ground state at +Z. Returns energies in joules
        and one rotation attaining the passive state. Exact synthetic input,
        without baths, control costs or propagation of measurement uncertainty.
        """
        return await runtime.execute("qutip_ergotropy", request)

    async def qutip_otto_cycle(request: dict[str, Any]) -> dict[str, Any]:
        """Can an ideal qubit Otto cycle deliver work or extract heat from a cold bath?

        See otto_cycle.example in qutip_capabilities. Provide cold and hot bath
        temperatures in K and transition frequencies in GHz. Heat is positive
        into the qubit, work positive out. Returns joules per stroke and cycle.
        Assumes full equilibration and adiabatic changes. No power estimate.
        """
        return await runtime.execute("qutip_otto_cycle", request)

    async def qutip_thermometry(request: dict[str, Any]) -> dict[str, Any]:
        """Which temperature is consistent with these two-level transition rates?

        Use thermometry.example from qutip_capabilities. Supply the ordinary
        frequency gap in GHz, rates per microsecond and an initial excited
        population. Report the stationary limit separately from the transient.
        Equal rates and inversion give null temperature_k with distinct regimes.
        This model assumes detailed balance for thermometry. It cannot establish
        that a physical bath is thermal.
        """
        return await runtime.execute("qutip_thermometry", request)

    async def qutip_restart_policy(request: dict[str, Any]) -> dict[str, Any]:
        """How long should the first source wait before discarding its pair?

        See restart_policy.example in qutip_capabilities. Same inputs as
        qutip_parallel_links. Try all fixed limits including zero and waiting
        to the deadline. Return every maximizing limit, gain in entanglement
        probability over waiting, mean source attempts and restarts per trial.
        After a discard both sources retry next round. Local ideal model only.
        """
        return await runtime.execute("qutip_restart_policy", request)

    async def qutip_parallel_links(request: dict[str, Any]) -> dict[str, Any]:
        """How often do two sources starting together leave the endpoints entangled?

        See parallel_links.example in qutip_capabilities. Send schema_version 1,
        left_weights and right_weights in Phi+, Phi-, Psi+, Psi- order, rounds,
        interval_us, left_success_probability, right_success_probability and a
        common dephasing_per_us. Each side stops at its first success. Only the
        earlier pair waits. Return probabilities for ties, waiting side, missed
        deadlines and entangled endpoints after an ideal swap. Local model only.
        """
        return await runtime.execute("qutip_parallel_links", request)

    async def qutip_link_window(request: dict[str, Any]) -> dict[str, Any]:
        """Will the second link arrive in time to entangle the endpoints?

        See link_window.example in qutip_capabilities. Send schema_version 1,
        left_weights and right_weights in Phi+, Phi-, Psi+, Psi- order, B's
        dephasing_per_us, attempts, interval_us and success_probability per try.
        AB waits until the first CD success. The corrected swap is ideal.
        Return entangled, separable and timeout probabilities plus the Bell
        populations and negativity at each possible arrival. Local model only.
        """
        return await runtime.execute("qutip_link_window", request)

    async def qutip_entanglement_memory(request: dict[str, Any]) -> dict[str, Any]:
        """How long can a Bell pair wait before it becomes separable?

        See entanglement_memory.example in qutip_capabilities. Send schema_version 1,
        memory_weights in Phi+, Phi-, Psi+, Psi- order, dephasing_per_us for B
        and times_us starting at zero. Compare the continuous loss time with
        the requested samples. Pure dephasing only, no device measurements.
        """
        return await runtime.execute("qutip_entanglement_memory", request)

    async def qutip_noisy_teleportation(request: dict[str, Any]) -> dict[str, Any]:
        """Which Pauli eigenstates survive teleportation through an imperfect pair?

        Use noisy_teleportation.example in qutip_capabilities. Send schema_version 1
        and four resource_weights in Phi+, Phi-, Psi+, Psi- order. Integers from
        0 to 1000000, positive total. Compare six state fidelities and their
        minimum and mean with full corrections. Ideal local model, no sampling.
        """
        return await runtime.execute("qutip_noisy_teleportation", request)

    async def qutip_bell_purification(request: dict[str, Any]) -> dict[str, Any]:
        """Does one bilateral parity check improve Phi+ fidelity, and at what yield?

        See bell_purification.example in qutip_capabilities. Use schema_version 1
        and bell_weights in Phi+, Phi-, Psi+, Psi- order. Supply four integers
        from 0 to 1000000 with positive sum for two identical independent sources.
        Ideal local CNOTs, keep equal Z outcomes, no rotations, device or sampling.
        """
        return await runtime.execute("qutip_bell_purification", request)

    async def qutip_entanglement_swap(request: dict[str, Any]) -> dict[str, Any]:
        """Will connecting two imperfect pairs leave the end qubits entangled?

        See entanglement_swap.example in qutip_capabilities. Use schema_version 1
        and left_weights and right_weights in Phi+, Phi-, Psi+, Psi- order.
        Each list holds four nonnegative integers up to 1000000 with positive
        total. Assume independent Bell mixtures and an ideal central measurement.
        Compare corrected AD with discarding the outcome. No device or sampling.
        """
        return await runtime.execute("qutip_entanglement_swap", request)

    async def qutip_bell_witness(request: dict[str, Any]) -> dict[str, Any]:
        """Do XX, YY and ZZ counts witness entanglement near Phi+?

        Use bell_witness.example from qutip_capabilities. Each histogram maps
        two-bit outcomes to integer counts (0 means +1, 1 means -1). Assume
        independent identical pairs, trusted axes and fixed totals without
        postselection. Only a simultaneous 95% lower bound above 0.5 detects
        entanglement. Inconclusive never proves separability. Incompatible
        counts mean no Bell populations fit the three parity measurements
        within the intervals. This checks neither marginals nor hardware.
        """
        return await runtime.execute("qutip_bell_witness", request)

    async def qutip_helstrom(request: dict[str, Any]) -> dict[str, Any]:
        """How well can one measurement distinguish two known qubit states?

        Use helstrom.example from qutip_capabilities. Supply prior_a and two
        density matrices in qutip_tomography format. For decision measure,
        measure along axis and guess A for +1 or B for -1. Otherwise the best
        constant guess suffices. Probabilities are ideal single-copy predictions
        with equal costs, treating the inputs as known, without sampling.
        """
        return await runtime.execute("qutip_helstrom", request)

    async def qutip_tomography(request: dict[str, Any]) -> dict[str, Any]:
        """Which qubit state fits the observed Pauli counts?

        Use tomography.example from qutip_capabilities. Give x_counts, y_counts
        and z_counts in [+1, -1] order on separate, identically prepared copies.
        A nonpositive raw estimate returns null density_matrix and purity.
        intervals_allow_state tests whether the simultaneous 95% intervals
        intersect the Bloch ball. Counts are supplied directly, with no new shots.
        """
        return await runtime.execute("qutip_tomography", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (qutip_capabilities, qutip_example, qutip_simulate, qutip_relaxation,
               qutip_hahn_echo, qutip_rabi, qutip_zeno, qutip_leggett_garg,
               qutip_path_interference, qutip_excitation_transfer, qutip_qubit_transfer,
               qutip_adiabatic_passage, qutip_lossy_passage, qutip_passage_plan,
               qutip_frequency_sweep, qutip_cavity_exchange,
               qutip_cavity_emission, qutip_photon_g2, qutip_photon_counts, qutip_photon_detector,
               qutip_ramsey_field, qutip_thermometry, qutip_tomography, qutip_helstrom,
               qutip_bell_witness, qutip_fluorescence, qutip_lifetime, qutip_homodyne,
               qutip_sideband, qutip_wigner_origin, qutip_fano, qutip_double_passage,
               qutip_telegraph_echo, qutip_coherence_budget, qutip_entanglement_swap,
               qutip_bell_purification, qutip_noisy_teleportation, qutip_entanglement_memory,
               qutip_link_window, qutip_parallel_links, qutip_restart_policy, qutip_otto_cycle,
               qutip_ergotropy):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
