"""Local QuTiP dynamics of two-level systems and an emitter coupled to a cavity."""

from decimal import Decimal
from fractions import Fraction
from importlib.metadata import PackageNotFoundError, version
from math import atan2, ceil, cos, expm1, floor, fsum, hypot, isfinite, log, log1p, pi, sin, sqrt, tau, ulp

from . import circuits
from .circuit_checks import digest


SDK = "5.3.0"
HELSTROM_TIE = 1e-13
MIN_DECAY = 1e-9
MIN_DRIVE = 1e-9
MIN_DETECTOR = 1e-9
MIN_COUPLING = 1e-9
SOURCE_RATE_RANGE = (0.01, 5)
CAVITY_SERIES = ("emitter_excited", "one_photon", "total_excitation", "emitter_purity",
                 "entanglement_bits", "coherence_real", "coherence_imag")
_PHYSICAL_ATOL = 1e-9
_MIN_STEP = Decimal("0.000001")


def _installed():
    try:
        return version("qutip")
    except PackageNotFoundError:
        return None


def require_sdk():
    installed = _installed()
    if installed != SDK:
        raise RuntimeError(f"Local dynamics requires qutip=={SDK}")
    return installed


def _bounded(value, name, low, high):
    # Check the interval before any conversion of possibly large integers.
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"{name} must be a finite number in [{low}, {high}]")


def prepare(request: dict) -> dict:
    """Check the bounded physical parameters and observation grid without QuTiP."""
    fields = {"schema_version", "omega_rad_per_us", "gamma_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, omega_rad_per_us, gamma_per_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    _bounded(request["omega_rad_per_us"], "omega_rad_per_us", -10, 10)
    _bounded(request["gamma_per_us"], "gamma_per_us", 0, 5)
    return _metadata(request, "+x")


def prepare_rabi(request: dict) -> dict:
    """A single square pulse in the rotating frame, starting in |0>."""
    fields = {"schema_version", "drive_rad_per_us", "detuning_rad_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, drive_rad_per_us, detuning_rad_per_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    drive = request["drive_rad_per_us"]
    _bounded(drive, "drive_rad_per_us", 0, 10)
    if 0 < drive < MIN_DRIVE:
        raise ValueError(f"Use zero or drive_rad_per_us of at least {MIN_DRIVE}")
    _bounded(request["detuning_rad_per_us"], "detuning_rad_per_us", -10, 10)
    return {**_metadata(request, "|0>"), "pulse": "constant",
            "hamiltonian_over_hbar": "(drive_rad_per_us * X + detuning_rad_per_us * Z) / 2"}


def prepare_cavity(request: dict) -> dict:
    """One excited emitter in a lossless, initially empty cavity."""
    return _cavity_metadata(request, output_port=False)


def prepare_emission(request: dict) -> dict:
    """One initially empty mode coupled to a single vacuum output port."""
    return _cavity_metadata(request, output_port=True)


def _cavity_metadata(request, *, output_port):
    fields = {"schema_version", "coupling_rad_per_us", "detuning_rad_per_us", "times_us"}
    if output_port:
        fields.add("leakage_per_us")
    if type(request) is not dict or request.keys() != fields:
        names = "schema_version, coupling_rad_per_us, detuning_rad_per_us"
        if output_port:
            names += ", leakage_per_us"
        raise ValueError(f"Expected exactly {names} and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    coupling = request["coupling_rad_per_us"]
    _bounded(coupling, "coupling_rad_per_us", 0, 10)
    if 0 < coupling < MIN_COUPLING:
        raise ValueError(f"Use zero or coupling_rad_per_us of at least {MIN_COUPLING}")
    _bounded(request["detuning_rad_per_us"], "detuning_rad_per_us", -10, 10)
    if output_port:
        rate = request["leakage_per_us"]
        _bounded(rate, "leakage_per_us", 0, 5)
        if 0 < rate < MIN_DECAY:
            raise ValueError(f"Use zero or leakage_per_us of at least {MIN_DECAY}")
    common = {**_metadata(request, "|e,0>"), "detuning_convention": "emitter minus cavity",
              "photon_levels": 2, "hamiltonian_over_hbar": (
                  "detuning_rad_per_us * s.dag()*s + coupling_rad_per_us * (s.dag()*a + s*a.dag())")}
    if output_port:
        return {**common, "model": "single-port Jaynes-Cummings", "collapse": "sqrt(leakage_per_us) * a"}
    return {**common, "solver": "sesolve", "model": "lossless Jaynes-Cummings"}


def prepare_sweep(request: dict) -> dict:
    """Validate one complete linear traversal of resonance on a fixed time grid."""
    fields = {"schema_version", "drive_rad_per_us", "half_span_rad_per_us", "duration_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected schema_version, drive_rad_per_us, half_span_rad_per_us, duration_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    _bounded(request["drive_rad_per_us"], "drive_rad_per_us", 0, 10)
    if 0 < request["drive_rad_per_us"] < MIN_DRIVE:
        raise ValueError(f"Use zero or drive_rad_per_us of at least {MIN_DRIVE}")
    _bounded(request["half_span_rad_per_us"], "half_span_rad_per_us", 0, 10)
    _bounded(request["duration_us"], "duration_us", 1e-6, 10)
    metadata = _metadata(request, "|0>")
    if metadata["times_us"][-1] != request["duration_us"]:
        raise ValueError("The last observation must equal duration_us")
    return {**metadata, "pulse": "linear detuning sweep",
            "hamiltonian_over_hbar": "(drive_rad_per_us * X + half_span_rad_per_us * (2*t/duration_us - 1) * Z) / 2"}


def prepare_double_passage(request: dict) -> dict:
    """Validate two opposite ramps separated by a drive-free hold at +A."""
    fields = {"schema_version", "drive_rad_per_us", "half_span_rad_per_us", "duration_us", "waits_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected schema_version, drive_rad_per_us, half_span_rad_per_us, duration_us and waits_us")
    params = request.copy()
    waits = params.pop("waits_us")
    # A single ramp must satisfy the same bounds as qutip_frequency_sweep.
    prepare_sweep({**params, "times_us": [0, params["duration_us"]]})
    _bounded(params["half_span_rad_per_us"], "half_span_rad_per_us", 1e-9, 10)
    _validate_grid(waits, "waits_us")
    return {**params, "waits_us": waits.copy(), "input_sha256": digest(request),
            "initial_state": "|0>", "solver": "sesolve", "method": "vern9",
            "atol": 1e-12, "rtol": 1e-12, "time_unit": "us", "observable_unit": "dimensionless",
            "pulse": "linear -A to +A, hold +A with drive off, linear +A to -A",
            "control": "complete Z dephasing after the first ramp"}


def prepare_coherence_budget(request: dict) -> dict:
    """Find attainable pure dephasing rates over a closed T1 by T2 rectangle."""
    names = ("t1_interval_us", "t2_interval_us")
    if type(request) is not dict or request.keys() != {"schema_version", *names}:
        raise ValueError("Expected exactly schema_version, t1_interval_us and t2_interval_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for name in names:
        pair = request[name]
        if type(pair) is not list or len(pair) != 2:
            raise ValueError(f"{name} must be [lower, upper] in microseconds")
        for t in pair:
            _bounded(t, name, 0.01, 1000)
        if pair[0] > pair[1]:
            raise ValueError(f"{name} must be ordered")

    def rate(t1, t2):
        # Preserve the sign on either side of T2 = 2 T1, even one float away.
        return float(1 / Fraction(t2) - 1 / (2 * Fraction(t1)))

    def witness(t1, t2):
        return {"t1_us": t1, "t2_us": t2, "check_time_us": min(t1, t2),
                "pure_dephasing_per_us": rate(t1, t2)}

    a, b = request["t1_interval_us"]
    c, d = request["t2_interval_us"]
    # The rate increases with T1 and decreases with T2.
    signed = [rate(a, d), rate(b, c)]
    bounds = []
    if c > 2 * b:
        status = "none"
    elif d <= 2 * a:
        status = "all"
        bounds = [witness(a, d), witness(b, c)]
    else:
        status = "some"
        # The boundary intersects the rectangle. Pick its first feasible point.
        first = max(a, c / 2)
        bounds = [witness(first, 2 * first), witness(b, c)]
    return {"schema_version": 1, "input_sha256": digest(request), "time_unit": "us",
            "t1_interval_us": [a, b], "t2_interval_us": [c, d], "status": status,
            "model": "Markovian exponential relaxation to ground and independent pure dephasing",
            "support": "all pairs in the supplied closed intervals",
            "signed_rate_range_per_us": signed,
            "pure_dephasing_range_per_us": [p["pure_dephasing_per_us"] for p in bounds] or None,
            "bounds": bounds}


def prepare_telegraph_echo(request: dict) -> dict:
    """Check the offset magnitude and the jumping rate out of either sign."""
    fields = {"schema_version", "detuning_rad_per_us", "switch_rate_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, detuning_rad_per_us, switch_rate_per_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for key in ("detuning_rad_per_us", "switch_rate_per_us"):
        _bounded(request[key], key, 0, 10)
    return {**_metadata(request, "+x"), "model": "symmetric random telegraph detuning",
            "offset_weights": [0.5, 0.5], "switch_rate_convention": "out of either sign",
            "pulse": "instantaneous X on the qubit at half time, sign process uninterrupted"}


def prepare_echo(request: dict) -> dict:
    """Validate the magnitude of two equally weighted, opposite static offsets."""
    fields = {"schema_version", "detuning_rad_per_us", "gamma_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, detuning_rad_per_us, gamma_per_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    _bounded(request["detuning_rad_per_us"], "detuning_rad_per_us", 0, 10)
    _bounded(request["gamma_per_us"], "gamma_per_us", 0, 5)
    return {**_metadata(request, "+x"), "offset_weights": [0.5, 0.5],
            "pulse": "instantaneous X at half of each total duration"}


def prepare_relaxation(request: dict) -> dict:
    """Validate a zero-temperature relaxation model with the same observation grid."""
    fields = {"schema_version", "decay_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, decay_per_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    rate = request["decay_per_us"]
    _bounded(rate, "decay_per_us", 0, 5)
    if 0 < rate < MIN_DECAY:
        raise ValueError(f"Use zero or decay_per_us of at least {MIN_DECAY}")
    return _metadata(request, "|1>")


def _validate_grid(times, field):
    if type(times) is not list or not 2 <= len(times) <= 101:
        raise ValueError("Expected a list of 2 to 101 observation times")
    previous = None
    for t in times:
        _bounded(t, field, 0, 10)
        # Honor exact decimal spacings such as 1.000001 minus 1 in JSON.
        current = Decimal(str(t))
        if previous is None and current != 0:
            raise ValueError("Observation times must start at zero")
        if previous is not None and current - previous < _MIN_STEP:
            raise ValueError("Observation times must increase by at least 1e-6 us")
        previous = current


def _metadata(request, initial_state):
    times = request["times_us"]
    _validate_grid(times, "times_us")
    return {
        **request, "times_us": times.copy(), "input_sha256": digest(request),
        "initial_state": initial_state, "solver": "mesolve", "time_unit": "us",
        "observable_unit": "dimensionless", "method": "vern9", "atol": 1e-12, "rtol": 1e-12,
    }


def _real(value):
    scalar = complex(value)
    if not isfinite(scalar.real) or not abs(scalar.imag) <= _PHYSICAL_ATOL:
        raise RuntimeError("Expected a finite real observable")
    return scalar.real


def _check_state(state, dimension=2):
    import numpy as np

    matrix = state.full()
    if matrix.shape != (dimension, dimension) or not np.isfinite(matrix).all():
        raise RuntimeError("Invalid density matrix")
    if np.max(np.abs(matrix - matrix.conj().T)) > _PHYSICAL_ATOL:
        raise RuntimeError("Density matrix is not Hermitian")
    trace = _real(state.tr())
    if abs(trace - 1.0) > _PHYSICAL_ATOL:
        raise RuntimeError("Density matrix trace differs from one")
    if np.linalg.eigvalsh(matrix)[0] < -_PHYSICAL_ATOL:
        raise RuntimeError("Density matrix is not positive semidefinite")
    return trace


def simulate(request: dict) -> dict:
    """Solve the master equation and check the unnormalized solver output at every time."""
    metadata = prepare(request)
    installed = require_sdk()
    import qutip as qt

    x, y, z = qt.sigmax(), qt.sigmay(), qt.sigmaz()
    initial = qt.ket2dm((qt.basis(2, 0) + qt.basis(2, 1)) / sqrt(2))
    hamiltonian = (metadata["omega_rad_per_us"] / 2) * z
    gamma = metadata["gamma_per_us"]
    collapse = [sqrt(gamma / 2) * z] if gamma else []
    return _solve(metadata, installed, initial, hamiltonian, collapse, {"x": x, "y": y, "z": z})


def prepare_ramsey_field(request: dict) -> dict:
    """Find all phase wraps of the first reading in a closed signed field range."""
    fields = {"schema_version", "gyro_rad_per_us_per_uT", "field_range_uT", "readings"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, gyro_rad_per_us_per_uT, field_range_uT and readings")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    gyro = request["gyro_rad_per_us_per_uT"]
    _bounded(gyro, "gyro_rad_per_us_per_uT", -10, 10)
    if abs(gyro) < .001:
        raise ValueError("Absolute gyro_rad_per_us_per_uT must be at least 0.001")
    limits = request["field_range_uT"]
    if type(limits) is not list or len(limits) != 2:
        raise ValueError("field_range_uT must contain two ordered bounds")
    for value in limits:
        _bounded(value, "field_range_uT", -10000, 10000)
        _bounded(gyro*value, "precession rate in rad/us", -10, 10)
    low, high = limits
    if low >= high:
        raise ValueError("field_range_uT must be strictly increasing")

    readings = request["readings"]
    if type(readings) is not list or len(readings) not in (1, 2):
        raise ValueError("Expected one or two Ramsey readings")
    contrasts = []
    for point in readings:
        if type(point) is not dict or point.keys() != {"time_us", "x", "y"}:
            raise ValueError("Each reading needs exactly time_us, x and y")
        _bounded(point["time_us"], "time_us", .01, 10)
        for key in ("x", "y"):
            _bounded(point[key], key, -1, 1)
        contrast = hypot(point["x"], point["y"])
        if not 1e-6 <= contrast <= 1+1e-12:
            raise ValueError("Ramsey contrast must be between 1e-6 and one")
        contrasts.append(contrast)
    if len(readings) == 2 and readings[0]["time_us"] == readings[1]["time_us"]:
        raise ValueError("Use distinct interrogation times")

    anchor = readings[0]
    phase = atan2(anchor["y"], anchor["x"])
    slope = gyro*anchor["time_us"]
    # |gyro*B*t| <= 100 rad. Include one extra turn on either side for roundoff.
    lower, upper = sorted((low*slope, high*slope))
    candidates = []
    for k in range(floor((lower-phase)/tau), ceil((upper-phase)/tau)+1):
        angle = phase+tau*k
        field = angle/slope
        # Admit an endpoint rounded just outside, never a tolerance-wide band.
        if field < low and abs(angle-low*slope) > 16*ulp(max(abs(angle), abs(low*slope))):
            continue
        if field > high and abs(angle-high*slope) > 16*ulp(max(abs(angle), abs(high*slope))):
            continue
        candidates.append(max(low, min(high, field)))
    return {**request, "readings": [dict(point) for point in readings], "field_range_uT": limits.copy(),
            "input_sha256": digest(request), "time_unit": "us", "field_unit": "uT",
            "initial_state": "+x", "solver": "Qobj.expm", "contrasts": contrasts,
            "first_candidates_uT": sorted(candidates), "alias_spacing_uT": tau/abs(slope),
            "direction_tolerance": 1e-7}


def ramsey_field(request: dict) -> dict:
    """Predict both normalized quadratures at each trial field using QuTiP."""
    meta = prepare_ramsey_field(request)
    installed = require_sdk()
    import qutip as qt

    plus = (qt.basis(2, 0) + qt.basis(2, 1)).unit()
    x, y, z = qt.sigmax(), qt.sigmay(), qt.sigmaz()
    series = {"x": [], "y": []}
    for field in meta["first_candidates_uT"]:
        h = (meta["gyro_rad_per_us_per_uT"]*field/2)*z
        for point in meta["readings"]:
            state = (-1j*point["time_us"]*h).expm()*plus
            _check_state(state.proj())
            series["x"].append(_real(qt.expect(x, state)))
            series["y"].append(_real(qt.expect(y, state)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


PATH_SERIES = ("site_a", "site_b", "site_c", "site_d", "amplitude_d_real",
               "amplitude_d_imag", "one_arm_d", "arrival_difference")


def prepare_path_interference(request: dict) -> dict:
    """Compare a resonant diamond with its open A-B-D arm."""
    fields = {"schema_version", "link_rad_per_us", "phase_rad", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    _bounded(request["link_rad_per_us"], "link_rad_per_us", MIN_COUPLING, 10)
    _bounded(request["phase_rad"], "phase_rad", -pi, pi)
    _validate_grid(request["times_us"], "times_us")
    return {**request, "times_us": request["times_us"].copy(), "input_sha256": digest(request),
            "basis": ["A", "B", "C", "D"], "initial_state": "A", "time_unit": "us",
            "paths": ["A-B-D", "A-C-D"], "control_path": "A-B-D",
            "phase_convention": "H[D,C]/hbar = g exp(i phase_rad), other forward links real",
            "solver": "unitary propagation in the one-excitation subspace",
            "intermediate_measurements": False, "loss": False}


def path_interference(request: dict) -> dict:
    """Evolve the entire loop coherently and a separate single-arm control."""
    meta = prepare_path_interference(request)
    installed = require_sdk()
    import qutip as qt

    g, phi = meta["link_rad_per_us"], meta["phase_rad"]
    dark = abs(phi) == pi
    z = -g if dark else g*complex(cos(phi), sin(phi))
    loop = qt.Qobj([[0, g, g, 0], [g, 0, 0, g],
                    [g, 0, 0, z.conjugate()], [0, g, z, 0]]).to("dense")
    arm = qt.Qobj([[0, g, 0], [g, 0, g], [0, g, 0]]).to("dense")

    def evolve(h, start, t):
        state = (-1j*t*h).expm()*start
        norm = state.norm()
        if not abs(norm-1) <= 1e-12:
            raise RuntimeError("Excitation probability is not conserved")
        return state.full().ravel()/norm

    start, control = qt.basis(4, 0), qt.basis(3, 0)
    series = {key: [] for key in PATH_SERIES}
    for t in meta["times_us"]:
        a, b, c, d = evolve(loop, start, t)
        if dark:
            # Only the exact half-flux case decouples D for every time.
            if not abs(d) <= 1e-12:
                raise RuntimeError("Unexpected arrival at the dark site")
            d = 0j
        weights = [float(abs(x)**2) for x in (a, b, c, d)]
        total = fsum(weights)
        row = [p/total for p in weights]
        single = [float(abs(x)**2) for x in evolve(arm, control, t)]
        one = single[-1]/fsum(single)
        row.extend([float(d.real), float(d.imag), one, row[-1]-one])
        for key, value in zip(PATH_SERIES, row, strict=True):
            series[key].append(value)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


PAULI_INPUTS = ("X+", "X-", "Y+", "Y-", "Z+", "Z-")
QUBIT_TRANSFER_SERIES = ("coherence_factor", "mean_raw", "mean_corrected",
                         *(label+"_"+name for label in ("raw", "corrected") for name in PAULI_INPUTS))


TRANSFER_SERIES = ("site_1", "site_2", "site_3", "amplitude_1_real",
                   "amplitude_2_imag", "amplitude_3_real")


def prepare_excitation_transfer(request: dict) -> dict:
    """One localized excitation on a resonant three-site chain with open ends."""
    fields = {"schema_version", "left_rad_per_us", "right_rad_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for key in ("left_rad_per_us", "right_rad_per_us"):
        x = request[key]
        _bounded(x, key, 0, 10)
        if 0 < x < MIN_COUPLING:
            raise ValueError(f"Use zero or {key} of at least {MIN_COUPLING}")
    _validate_grid(request["times_us"], "times_us")
    left, right = request["left_rad_per_us"], request["right_rad_per_us"]
    return {**request, "times_us": request["times_us"].copy(), "input_sha256": digest(request),
            "basis": ["|100>", "|010>", "|001>"], "initial_state": "|100>",
            "hamiltonian_over_hbar": [[0, left, 0], [left, 0, right], [0, right, 0]],
            "time_unit": "us", "solver": "unitary propagation in the one-excitation subspace",
            "intermediate_measurements": False, "loss": False}


def excitation_transfer(request: dict) -> dict:
    """Compute site populations and signed amplitudes in a fixed basis."""
    meta = prepare_excitation_transfer(request)
    installed = require_sdk()
    import qutip as qt

    h = qt.Qobj(meta["hamiltonian_over_hbar"]).to("dense")
    start = qt.basis(3, 0)
    series = {key: [] for key in TRANSFER_SERIES}
    for t in meta["times_us"]:
        state = (-1j*t*h).expm()*start
        norm = state.norm()
        if not abs(norm-1) <= 1e-12:
            raise RuntimeError("The excitation must remain in the chain")
        a, b, c = state.full().ravel()/norm
        # Odd numbers of hops contribute only to the middle site's imaginary part.
        if max(abs(a.imag), abs(b.real), abs(c.imag)) > 1e-12:
            raise RuntimeError("Unexpected phase in resonant transport")
        weights = [float(abs(z)**2) for z in (a, b, c)]
        total = fsum(weights)
        row = [p/total for p in weights] + [float(a.real), float(b.imag), float(c.real)]
        for key, value in zip(TRANSFER_SERIES, row, strict=True):
            series[key].append(value)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


PASSAGE_ORDERS = ("receiver_first", "sender_first")
PASSAGE_SERIES = tuple(f"{order}_{site}" for order in PASSAGE_ORDERS for site in (1, 2, 3))


def prepare_adiabatic_passage(request: dict) -> dict:
    """Check the complete pulse window and peak exchange rate before loading QuTiP."""
    fields = {"schema_version", "peak_rad_per_us", "duration_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    peak = request["peak_rad_per_us"]
    _bounded(peak, "peak_rad_per_us", 0, 10)
    if 0 < peak < MIN_COUPLING:
        raise ValueError(f"Use zero or peak_rad_per_us of at least {MIN_COUPLING}")
    _bounded(request["duration_us"], "duration_us", 1e-6, 10)
    times = request["times_us"]
    _validate_grid(times, "times_us")
    if times[-1] != request["duration_us"]:
        raise ValueError("times_us must end at duration_us")
    return {**request, "times_us": times.copy(), "input_sha256": digest(request),
            "basis": ["|100>", "|010>", "|001>"], "initial_state": "|100>",
            "time_unit": "us", "solver": "sesolve", "method": "vern9",
            "pulse_angle": "theta = pi*t/(2*duration_us)",
            "links_12_23_over_peak": {"receiver_first": ["sin(theta)", "cos(theta)"],
                                      "sender_first": ["cos(theta)", "sin(theta)"]},
            "loss": False, "intermediate_measurements": False}


def _passage_pulses(meta):
    # On x = t/T the Hamiltonian acquires a factor T, even for very short pulses.
    grid = [t/meta["duration_us"] for t in meta["times_us"]]
    strength = meta["peak_rad_per_us"]*meta["duration_us"]

    def rising(t):
        return strength*sin(pi*t/2)

    def falling(t):
        return strength*cos(pi*t/2)

    opts = {"method": meta["method"], "nsteps": 10000, "max_step": .02,
            "rtol": 1e-13, "atol": 1e-13, "store_states": True, "normalize_output": False}
    orders = (("receiver_first", rising, falling), ("sender_first", falling, rising))
    return grid, orders, opts


def adiabatic_passage(request: dict) -> dict:
    """Integrate both pulse orders in the site basis with the same initial excitation."""
    meta = prepare_adiabatic_passage(request)
    installed = require_sdk()
    import qutip as qt

    grid, orders, opts = _passage_pulses(meta)
    one, two, three = (qt.basis(3, i) for i in range(3))
    left, right = one*two.dag(), two*three.dag()
    series = {name: [] for name in PASSAGE_SERIES}
    for order, u, v in orders:
        h = [[left + left.dag(), u], [right + right.dag(), v]]
        result = qt.sesolve(h, one, grid, options=opts)
        if list(result.times) != grid or len(result.states) != len(grid):
            raise RuntimeError("Incomplete pulse evolution")
        for state in result.states:
            weights = [float(abs(z)**2) for z in state.full().ravel()]
            total = fsum(weights)
            if not isfinite(total) or abs(total-1) > _PHYSICAL_ATOL:
                raise RuntimeError("Excitation probability was not conserved")
            for site, weight in enumerate(weights, 1):
                series[f"{order}_{site}"].append(weight/total)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


LOSSY_PASSAGE_SERIES = tuple(f"{order}_{site}" for order in PASSAGE_ORDERS
                             for site in (1, 2, 3, "lost"))


def prepare_lossy_passage(request: dict) -> dict:
    """Reuse the two pulse schedules, with irreversible decay on site 2."""
    if type(request) is not dict or "middle_decay_per_us" not in request:
        raise ValueError("Expected middle_decay_per_us and the adiabatic passage fields")
    pulse = request.copy()
    rate = pulse.pop("middle_decay_per_us")
    _bounded(rate, "middle_decay_per_us", 0, 5)
    if 0 < rate < MIN_DECAY:
        raise ValueError(f"Use zero or middle_decay_per_us of at least {MIN_DECAY}")
    meta = prepare_adiabatic_passage(pulse)
    return {**meta, "middle_decay_per_us": rate, "input_sha256": digest(request),
            "basis": [*meta["basis"], "|000>"], "solver": "mesolve", "loss": rate > 0,
            "decay_channel": "|010> to |000>", "rate_convention": "population per us"}


def lossy_passage(request: dict) -> dict:
    """Track all outcomes, including transfers that end in the absorbing vacuum."""
    meta = prepare_lossy_passage(request)
    installed = require_sdk()
    import qutip as qt

    grid, orders, opts = _passage_pulses(meta)
    one, two, three, vacuum = (qt.basis(4, i) for i in range(4))
    left, right = one*two.dag(), two*three.dag()
    jump = sqrt(meta["middle_decay_per_us"]*meta["duration_us"])*vacuum*two.dag()
    series = {name: [] for name in LOSSY_PASSAGE_SERIES}
    for order, u, v in orders:
        h = [[left + left.dag(), u], [right + right.dag(), v]]
        result = qt.mesolve(h, one.proj(), grid, c_ops=[jump], options=opts)
        if list(result.times) != grid or len(result.states) != len(grid):
            raise RuntimeError("Incomplete dissipative pulse evolution")
        previous = 0.
        for state in result.states:
            diag = state.full().diagonal()
            if any(not isfinite(abs(z)) or abs(z.imag) > _PHYSICAL_ATOL
                   or z.real < -_PHYSICAL_ATOL for z in diag):
                raise RuntimeError("Invalid density matrix populations")
            weights = [float(z.real) for z in diag]
            if abs(fsum(weights)-1) > _PHYSICAL_ATOL or weights[3] < previous-_PHYSICAL_ATOL:
                raise RuntimeError("Invalid trace or decreasing vacuum probability")
            # Remove integration noise only after checking the unconditional trace.
            lost = min(1., max(previous, weights[3]))
            series[order+"_lost"].append(lost)
            previous = lost
            sites = [max(0., p) for p in weights[:3]]
            total = fsum(sites)
            for site, p in enumerate(sites, 1):
                series[f"{order}_{site}"].append((1-lost)*(p/total) if total else 0.)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


MAX_PASSAGE_DURATIONS = 16


def passage_trial(plan: dict, duration: float) -> dict:
    """Observe both endpoints of a single candidate with the same loss model."""
    return {"schema_version": plan["schema_version"], "peak_rad_per_us": plan["peak_rad_per_us"],
            "middle_decay_per_us": plan["middle_decay_per_us"], "duration_us": duration,
            "times_us": [0, duration]}


def prepare_passage_plan(request: dict) -> dict:
    """Check all candidates and both probability limits before starting a worker."""
    fields = {"schema_version", "peak_rad_per_us", "middle_decay_per_us", "durations_us",
              "min_arrival", "max_loss"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    for name in ("min_arrival", "max_loss"):
        _bounded(request[name], name, 0, 1)
    times = request["durations_us"]
    if type(times) is not list or not 1 <= len(times) <= MAX_PASSAGE_DURATIONS:
        raise ValueError(f"Expected a list of 1 to {MAX_PASSAGE_DURATIONS} durations_us")
    for t in times:
        _bounded(t, "durations_us", 1e-6, 10)
    if len(set(times)) != len(times):
        raise ValueError("Each duration must be distinct")
    # Inherit the single-transfer contract for the common physical parameters.
    meta = prepare_lossy_passage(passage_trial(request, times[0]))
    del meta["duration_us"], meta["times_us"]
    return {**meta, **request, "durations_us": times.copy(), "input_sha256": digest(request)}


def passage_plan(request: dict) -> dict:
    """Calculate final populations in input order without assuming monotonicity."""
    meta = prepare_passage_plan(request)
    series = {name: [] for name in LOSSY_PASSAGE_SERIES}
    for duration in meta["durations_us"]:
        trial = lossy_passage(passage_trial(meta, duration))
        for name, values in series.items():
            values.append(trial["series"][name][-1])
    return {**meta, "execution_kind": "local-dynamics", "versions": trial["versions"],
            "series": series}


def prepare_qubit_transfer(request: dict) -> dict:
    """Use the same links and time grid as the single-excitation experiment."""
    chain = prepare_excitation_transfer(request)
    return {**chain, "basis": ["|000>", *chain["basis"]],
            "initial_state": "alpha |000> + beta |100>", "input_order": list(PAULI_INPUTS),
            "hamiltonian_over_hbar": [[0]*4, *[[0, *row] for row in chain["hamiltonian_over_hbar"]]],
            "solver": "unitary exchange on three qubits, trace out sites 1 and 2",
            "receiver_site": 3, "receiver_correction": "Z", "vacuum_phase_rad": 0,
            "fidelity": "overlap of the receiver density matrix with the input projector"}


def _pauli_probes(qt):
    identity = qt.qeye(2)
    return [(identity + sign*axis)/2 for axis in (qt.sigmax(), qt.sigmay(), qt.sigmaz())
            for sign in (1, -1)]


def qubit_transfer(request: dict) -> dict:
    """Evolve each sender preparation with the other two qubits in the ground state."""
    meta = prepare_qubit_transfer(request)
    installed = require_sdk()
    import qutip as qt

    identity, z = qt.qeye(2), qt.sigmaz()
    # (XX + YY)/2 exchanges |01> and |10> and annihilates the vacuum.
    exchange = sum(qt.tensor(op, op) for op in (qt.sigmax(), qt.sigmay()))/2
    h = (meta["left_rad_per_us"]*qt.tensor(exchange, identity)
         + meta["right_rad_per_us"]*qt.tensor(identity, exchange)).to("dense")
    ground = qt.basis(2, 0).proj()
    probes = dict(zip(PAULI_INPUTS, _pauli_probes(qt), strict=True))
    starts = {name: qt.tensor(p, ground, ground).to("dense") for name, p in probes.items()}
    series = {key: [] for key in QUBIT_TRANSFER_SERIES}
    for t in meta["times_us"]:
        u = (-1j*t*h).expm()
        for name, probe in probes.items():
            rho = (u*starts[name]*u.dag()).ptrace(2)
            trace = _check_state(rho)
            if abs(trace-1) > 1e-12:
                raise RuntimeError("Unnormalized receiver state")
            rho = rho/trace
            if name == "X+":
                series["coherence_factor"].append(_real(qt.expect(qt.sigmax(), rho)))
            for label, state in (("raw", rho), ("corrected", z*rho*z)):
                score = _real(qt.expect(probe, state))
                if not -1e-12 <= score <= 1+1e-12:
                    raise RuntimeError("Invalid state fidelity")
                series[label+"_"+name].append(min(1., max(0., score)))
        for label in ("raw", "corrected"):
            scores = (series[label+"_"+name][-1] for name in probes)
            series["mean_"+label].append(fsum(scores)/len(probes))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_leggett_garg(request: dict) -> dict:
    """Set the three times and specify exactly which measurements occur in each run."""
    fields = {"schema_version", "drive_rad_per_us", "detuning_rad_per_us", "tau_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    dt = request["tau_us"]
    _bounded(dt, "tau_us", 1e-6, 5)
    times = [0, dt, 2*dt]
    pulse = prepare_rabi({k: request[k] for k in fields - {"tau_us"}} | {"times_us": times})
    return {**request, "input_sha256": digest(request), "initial_state": "|0>",
            "hamiltonian_over_hbar": pulse["hamiltonian_over_hbar"], "pulse": "constant",
            "time_unit": "us", "times_us": times, "solver": "unitary propagation and ideal Z projections",
            "record_order": "binary ascending, earliest readout first", "z_values": [1, -1],
            "separate_pair_runs": True, "reset": False, "feedback": False,
            "measurement_duration_us": 0}


def leggett_garg(request: dict) -> dict:
    """Evolve a fresh preparation per schedule and sum unnormalized projective branches."""
    meta = prepare_leggett_garg(request)
    installed = require_sdk()
    import qutip as qt

    projectors = [qt.basis(2, i).proj().to("dense") for i in (0, 1)]
    h = (meta["drive_rad_per_us"]*qt.sigmax() + meta["detuning_rad_per_us"]*qt.sigmaz())/2
    propagators = [(-1j*t*h).expm().to("dense") for t in meta["times_us"]]

    def records(schedule):
        states = [projectors[0]]
        last = 0
        for index in schedule:
            # A gap of two steps evolves coherently, with no hidden midpoint readout.
            u = propagators[index-last]
            evolved = [u*rho*u.dag() for rho in states]
            states = [p*rho*p for rho in evolved for p in projectors]
            _check_state(sum(states))
            last = index
        weights = [_real(rho.tr()) for rho in states]
        total = fsum(weights)
        if min(weights) < 0 or abs(total-1) > 1e-12:
            raise RuntimeError("Invalid sequential measurement weights")
        return [x/total for x in weights]

    series = {"pair_01": records((0, 1)), "pair_12": records((1, 2)),
              "pair_02": records((0, 2)), "triple_012": records((0, 1, 2))}
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_zeno(request: dict) -> dict:
    """Define N ideal Z readouts, including the pulse endpoint but not preparation."""
    fields = {"schema_version", "drive_rad_per_us", "detuning_rad_per_us", "duration_us", "measurements"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    n = circuits._integer(request["measurements"], "measurements", 1, 100)
    duration = request["duration_us"]
    _bounded(duration, "duration_us", 1e-6, 10)
    pulse = prepare_rabi({k: request[k] for k in ("schema_version", "drive_rad_per_us",
                          "detuning_rad_per_us")} | {"times_us": [0, duration]})
    return {**request, "input_sha256": digest(request), "initial_state": "|0>",
            "hamiltonian_over_hbar": pulse["hamiltonian_over_hbar"], "pulse": "constant",
            "solver": "unitary propagation and ideal Z projections", "time_unit": "us",
            "times_us": [duration*(i/n) for i in range(1, n+1)], "interval_us": duration/n,
            "reset": False, "feedback": False, "measurement_duration_us": 0}


def zeno(request: dict) -> dict:
    """Keep the unbroken all-zero history separate from paths that visited |1>."""
    meta = prepare_zeno(request)
    installed = require_sdk()
    import qutip as qt

    p0, p1 = (qt.basis(2, i).proj().to("dense") for i in range(2))
    h = ((meta["drive_rad_per_us"]*qt.sigmax() + meta["detuning_rad_per_us"]*qt.sigmaz())/2).to("dense")
    u = (-1j*meta["interval_us"]*h).expm()
    from_zero = u*p0*u.dag()
    _check_state(from_zero)
    # Both branches are unnormalized. The second sums all histories with
    # an earlier excitation, even when their current state is ground.
    unbroken, visited = 1., 0*p0
    series = {k: [] for k in ("ground", "excited", "all_ground", "returned_ground", "uninterrupted_ground")}
    for t in meta["times_us"]:
        prior = u*visited*u.dag()
        first = unbroken*from_zero
        _check_state(prior + first)
        stay = _real(qt.expect(p0, first))
        returned = _real(qt.expect(p0, prior))
        excited = _real(qt.expect(p1, prior + first))
        total = fsum((stay, returned, excited))
        if min(stay, returned, excited) < 0 or abs(total-1) > 1e-12:
            raise RuntimeError("Invalid projected history weights")
        unbroken, returned, excited = stay/total, returned/total, excited/total
        visited = returned*p0 + excited*p1
        free = (-1j*t*h).expm()*qt.basis(2, 0)
        free_state = free.proj()
        _check_state(free_state)
        series["ground"].append(min(1., unbroken + returned))
        series["excited"].append(excited)
        series["all_ground"].append(unbroken)
        series["returned_ground"].append(returned)
        series["uninterrupted_ground"].append(_real(qt.expect(p0, free_state))/_real(free_state.tr()))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def rabi(request: dict) -> dict:
    """Evolve a driven two-level system with no collapse operators."""
    metadata = prepare_rabi(request)
    installed = require_sdk()
    import qutip as qt

    ground, excited = qt.basis(2, 0).proj(), qt.basis(2, 1).proj()
    h = (metadata["drive_rad_per_us"] * qt.sigmax() + metadata["detuning_rad_per_us"] * qt.sigmaz()) / 2
    return _solve(metadata, installed, ground, h, [], {"excited": excited, "ground": ground})


def _cavity_model(metadata, qt):
    # Emitter first, then field. Without a drive, the field has at most one photon.
    s = qt.tensor(qt.destroy(2), qt.qeye(2))
    a = qt.tensor(qt.qeye(2), qt.destroy(2))
    initial = qt.tensor(qt.basis(2, 1), qt.basis(2, 0))
    h = (metadata["detuning_rad_per_us"] * s.dag()*s
         + metadata["coupling_rad_per_us"] * (s.dag()*a + s*a.dag()))
    options = {key: metadata[key] for key in ("method", "atol", "rtol")}
    options.update(store_states=True, normalize_output=False, nsteps=10000)
    return h, initial, a, options


def _prepare_source(request, detector=False):
    fields = {"schema_version", "pump_per_us", "emission_per_us", "start", "times_us"}
    if detector:
        fields.update(("efficiency", "dark_per_us"))
    if type(request) is not dict or request.keys() != fields:
        if detector:
            raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
        raise ValueError("Expected exactly schema_version, pump_per_us, emission_per_us, start and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for name in ("pump_per_us", "emission_per_us"):
        _bounded(request[name], name, *SOURCE_RATE_RANGE)
    if request["start"] not in ("after_emission", "stationary"):
        raise ValueError("start must be after_emission or stationary")
    initial = "|g,0>" if request["start"] == "after_emission" else "stationary, count zero"
    return {**_metadata(request, initial), "model": "incoherently pumped two-level emitter",
            "count_window": "(0, t]"}


def prepare_counts(request: dict) -> dict:
    """Count additional emissions from a known reset or a stationary start."""
    return {**_prepare_source(request), "absorbing_count": 2}


def prepare_detector(request: dict) -> dict:
    """Independently retain each emission and add Poisson dark events."""
    meta = _prepare_source(request, detector=True)
    for name, high in (("efficiency", 1), ("dark_per_us", 5)):
        value = request[name]
        _bounded(value, name, 0, high)
        if 0 < value < MIN_DETECTOR:
            raise ValueError(f"Use zero or {name} of at least {MIN_DETECTOR}")
    return {**meta, "detector": "binary", "background": "independent Poisson",
            "dead_time_us": 0, "atol": 1e-14}


def photon_detector(request: dict) -> dict:
    """Accumulate the first detected photon, allowing any number of missed emissions."""
    meta = prepare_detector(request)
    installed = require_sdk()
    import qutip as qt

    pump, emission, eta = meta["pump_per_us"], meta["emission_per_us"], meta["efficiency"]
    ground, excited, seen = (qt.basis(3, i) for i in range(3))
    # A missed photon resets the source. A registered one fixes the signal flag.
    jumps = [sqrt(pump)*excited*ground.dag()]
    if eta < 1:
        jumps.append(sqrt(emission*(1-eta))*ground*excited.dag())
    if eta > 0:
        jumps.append(sqrt(emission*eta)*seen*excited.dag())
    initial = pump/(pump+emission) if meta["start"] == "stationary" else 0.
    rho = (1-initial)*ground.proj() + initial*excited.proj()
    options = {k: meta[k] for k in ("method", "atol", "rtol")}
    options.update(normalize_output=False, nsteps=10000)
    times = meta["times_us"]
    solution = qt.mesolve(0*qt.qeye(3), rho, times, c_ops=jumps, options=options)
    if len(solution.states) != len(times) or list(solution.times) != times:
        raise RuntimeError("Incomplete detector evolution")
    series = {"no_signal": [], "signal": []}
    for state in solution.states:
        _check_state(state, dimension=3)
        g, e, detected = (_real(state[i, i]) for i in range(3))
        # Keep each probability directly, including very small detection rates.
        for key, value in zip(series, (g+e, detected), strict=True):
            if not -_PHYSICAL_ATOL <= value <= 1+_PHYSICAL_ATOL:
                raise RuntimeError("Invalid detector probability")
            series[key].append(min(1., max(0., value)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def photon_counts(request: dict) -> dict:
    """Solve a number-resolved master equation with an absorbing second emission."""
    meta = prepare_counts(request)
    installed = require_sdk()
    import qutip as qt

    pump, emission = meta["pump_per_us"], meta["emission_per_us"]
    # The basis is |g,0>, |e,0>, |g,1>, |e,1>, then all histories with >=2 photons.
    # After the second emission no later transition can change the requested bin.
    states = [qt.basis(5, i) for i in range(5)]
    jumps = [sqrt(rate)*states[i+1]*states[i].dag()
             for i, rate in enumerate((pump, emission, pump, emission))]
    excited = pump/(pump+emission) if meta["start"] == "stationary" else 0.
    rho = (1-excited)*states[0].proj() + excited*states[1].proj()
    options = {k: meta[k] for k in ("method", "atol", "rtol")}
    options.update(normalize_output=False, nsteps=10000)
    times = meta["times_us"]
    solution = qt.mesolve(0*qt.qeye(5), rho, times, c_ops=jumps, options=options)
    if len(solution.states) != len(times) or list(solution.times) != times:
        raise RuntimeError("Incomplete photon count evolution")
    series = {"zero": [], "one": [], "two_or_more": []}
    for state in solution.states:
        _check_state(state, dimension=5)
        populations = [_real(state[i, i]) for i in range(5)]
        bins = (populations[0]+populations[1], populations[2]+populations[3], populations[4])
        for key, value in zip(series, bins, strict=True):
            if not -_PHYSICAL_ATOL <= value <= 1+_PHYSICAL_ATOL:
                raise RuntimeError("Invalid photon count probability")
            series[key].append(min(1., max(0., value)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def _binned_lifetime(times, counts, tail, low, high):
    """Maximize the grouped exponential likelihood within the joint bounds."""
    bins = [(right-left, n, left) for left, right, n in zip([0]+times[:-1], times, counts, strict=True)]
    exposure = times[-1]*tail + sum(left*n for _, n, left in bins)

    def score(tau_ns):
        # Derivative with respect to rate. A bin (a,b] contributes
        # -a + (b-a)/expm1((b-a)/tau). Censored trials contribute -T.
        return fsum(n*width/expm1(width/tau_ns) for width, n, _ in bins
                    if n and width/tau_ns < 700) - exposure

    # The rate score increases with lifetime. A root beyond a bound
    # places the constrained maximum at that bound.
    if score(low) >= 0:
        return low
    if score(high) <= 0:
        return high
    for _ in range(100):
        mid = (low+high)/2
        if score(mid) < 0:
            low = mid
        else:
            high = mid
    return (low+high)/2


def _excitation_interval(k, n, *, tails=4):
    """Invert a Chernoff bound for [0,1] observations with sum k and equal tail budgets."""
    p = k/n
    cutoff = log(20*tails)

    def endpoint(outside):
        inside = p
        if outside == inside:
            return outside
        for _ in range(64):
            x = (inside+outside)/2
            if x == inside or x == outside:
                break
            # n times Bernoulli KL divergence. Skip terms with zero count.
            dev = k*log(p/x) if k else 0.
            if k < n:
                dev += (n-k)*(log1p(-p)-log1p(-x))
            if dev > cutoff:
                outside = x
            else:
                inside = x
        return outside

    return [endpoint(0.), endpoint(1.)]


def prepare_fano(request: dict) -> dict:
    """Compare the dispersion of photon counts with the Poisson benchmark."""
    if type(request) is not dict or request.keys() != {"schema_version", "pulses", "histogram", "readout"}:
        raise ValueError("Expected schema_version, pulses, histogram and readout")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    n = circuits._integer(request["pulses"], "pulses", 1, 1_000_000)
    hist, mode = request["histogram"], request["readout"]
    if type(mode) is not str or mode not in ("bounded", "unbounded", "overflow"):
        raise ValueError("readout must be bounded, unbounded or overflow")
    if type(hist) is not list or not 2 <= len(hist) <= 65:
        raise ValueError("histogram requires 2 to 65 bins starting at zero photons")
    for i, count in enumerate(hist):
        circuits._integer(count, f"histogram[{i}]", 0, n)
    if sum(hist) != n:
        raise ValueError("histogram must account for all pulses including zero detections")
    k = len(hist)-1
    meta = {**request, "histogram": hist.copy(), "input_sha256": digest(request),
            "model": "independent identical pulses, number-resolving detection",
            "solver": "number moments of the empirical diagonal Fock mixture",
            "method": "empirical variance (divisor pulses) divided by empirical mean",
            "mean_photons": None, "variance_photons": None, "factorial_moment": None,
            "fano": None, "lower_fano": None, "upper_fano": None, "confidence": None}
    if mode == "overflow":
        return dict(meta, status="overflow")
    total = sum(j*c for j, c in enumerate(hist))
    pairs = sum(j*(j-1)*c for j, c in enumerate(hist))
    # Keep cancellation exact, even for a nearly deterministic source.
    numerator = (pairs+total)*n-total**2
    meta.update(mean_photons=total/n, variance_photons=numerator/n**2, factorial_moment=pairs/n)
    if not total:
        return dict(meta, status="zero_mean")
    meta["fano"] = numerator/(n*total)
    if mode == "unbounded":
        return dict(meta, status="unknown_support")

    # Both X/K and X(X-1)/(K(K-1)) lie in [0,1]. Bound their expectations
    # simultaneously, then use F = 1 + E[X(X-1)]/mean - mean.
    ml, mh = [k*v for v in _excitation_interval(total/k, n)]
    b = k*(k-1)
    fl, fh = [b*v for v in _excitation_interval(pairs/b, n)] if b else (0., 0.)
    lo = max(0., 1+fl/mh-mh)
    # X^2 <= K X gives F <= K - mean even if the lower mean rounds to zero.
    hi = k-ml
    if ml > 0:
        hi = min(hi, 1+fh/ml-ml)
    status = "sub_poisson" if hi < 1-1e-12 else "super_poisson" if lo > 1+1e-12 else "inconclusive"
    return dict(meta, status=status, lower_fano=lo, upper_fano=hi, confidence=.95,
                interval_method="bounded-mean Chernoff intervals, four tails")


def fano(request: dict) -> dict:
    """Check normalized histogram moments using the QuTiP number operator."""
    meta = prepare_fano(request)
    installed = require_sdk()
    import qutip as qt

    values = []
    if meta["readout"] != "overflow":
        h, n = meta["histogram"], meta["pulses"]
        k = len(h)-1
        rho = qt.qdiags([v/n for v in h], 0)
        number = qt.num(len(h))
        factorial = number*(number-qt.qeye(len(h)))
        values = [float(qt.expect(number, rho)/k), float(qt.variance(number, rho)/k**2),
                  float(qt.expect(factorial, rho)/max(1, k*(k-1)))]
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": {"scaled_moments": values}}


def prepare_wigner_origin(request: dict) -> dict:
    """Infer single-mode W(0,0), keeping every unclassified trial in the bounds."""
    if type(request) is not dict or request.keys() != {"schema_version", "even", "odd", "trials"}:
        raise ValueError("Expected schema_version, even, odd and trials")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    n = circuits._integer(request["trials"], "trials", 1, 1_000_000)
    even = circuits._integer(request["even"], "even", 0, n)
    odd = circuits._integer(request["odd"], "odd", 0, n)
    if even + odd > n:
        raise ValueError("even + odd cannot exceed trials")
    missing = n-even-odd
    # With unknown outcomes the latent even count lies between even and n-odd.
    # Take the envelope of two monotone endpoints. The two tails share 5%.
    low = _excitation_interval(even, n, tails=2)[0]
    high = _excitation_interval(n-odd, n, tails=2)[1]
    parity = (even-odd)/n if not missing else None
    lo, hi = 2*low-1, 2*high-1
    status = "negative" if hi < -1e-12 else "positive" if lo > 1e-12 else "inconclusive"
    return {**request, "input_sha256": digest(request), "unclassified": missing,
            "model": "single oscillator, independent trials, correct classified parity",
            "convention": "dimensionless x,p with [x,p]=i and W(0,0)=parity/pi",
            "method": "binomial Chernoff interval over all assignments of unclassified trials",
            "confidence": .95, "status": status,
            "parity_range": [(even-odd-missing)/n, (even-odd+missing)/n],
            "parity": parity, "lower_parity": lo, "upper_parity": hi,
            "wigner_origin": parity/pi if parity is not None else None,
            "lower_wigner": lo/pi, "upper_wigner": hi/pi,
            "solver": "QuTiP Wigner at origin for two illustrative Fock mixtures per endpoint"}


def wigner_origin(request: dict) -> dict:
    """Evaluate both extreme assignments using different occupations of each parity."""
    meta = prepare_wigner_origin(request)
    installed = require_sdk()
    import qutip as qt

    series = {}
    for i, key in ((0, "fock_01"), (2, "fock_23")):
        even, odd = qt.fock_dm(4, i), qt.fock_dm(4, i+1)
        values = []
        for parity in meta["parity_range"]:
            rho = ((1+parity)*even+(1-parity)*odd)/2
            values.append(float(qt.wigner(rho, [0.], [0.], g=sqrt(2))[0, 0]))
        series[key] = values
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_sideband(request: dict) -> dict:
    """Bound the mean motion of a thermal oscillator using matched first sidebands."""
    if type(request) is not dict or request.keys() != {"schema_version", "red", "blue"}:
        raise ValueError("Expected schema_version, red and blue")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for color in ("red", "blue"):
        obs = request[color]
        if type(obs) is not dict or obs.keys() != {"excited", "trials", "pulse_ns"}:
            raise ValueError(f"{color} requires excited, trials and pulse_ns")
        circuits._integer(obs["trials"], color+".trials", 1, 1_000_000)
        circuits._integer(obs["excited"], color+".excited", 0, obs["trials"])
        circuits._integer(obs["pulse_ns"], color+".pulse_ns", 1, 1_000_000)
    red, blue = request["red"].copy(), request["blue"].copy()
    if red["pulse_ns"] != blue["pulse_ns"]:
        raise ValueError("The two pulse_ns durations must match")
    rl, ru = _excitation_interval(red["excited"], red["trials"])
    bl, bu = _excitation_interval(blue["excited"], blue["trials"])
    # Each thermal pair has p(k+1)/p(k) = q. Matched transition
    # probabilities cancel in the red/blue ratio, even with unequal trials.
    num = red["excited"]*blue["trials"]
    den = blue["excited"]*red["trials"]
    compatible = rl < bu
    lower = rl/(bu-rl) if compatible else None
    upper = ru/(bl-ru) if ru < bl else None
    if not compatible:
        status = "incompatible"
    elif upper is None:
        status = "lower_bound" if lower else "unresolved"
    else:
        status = "bounded" if num else "upper_bound"
    mean = num/(den-num) if status == "bounded" else None
    return {"schema_version": 1, "red": red, "blue": blue, "input_sha256": digest(request),
            "model": "thermal oscillator, isolated first sidebands with matched pulses, no background",
            "method": "simultaneous binomial Chernoff intervals, four tails", "confidence": .95,
            "red_interval": [rl, ru], "blue_interval": [bl, bu],
            "observed_ratio": num/den if den else None, "status": status,
            "mean_phonons": mean, "lower_phonons": lower, "upper_phonons": upper,
            "ground_probability": (den-num)/den if mean is not None else None,
            "lower_ground": (1/(1+upper) if upper is not None else 0.) if compatible else None,
            "upper_ground": 1/(1+lower) if compatible else None,
            "solver": "thermal populations and ladder matrix elements, 13 Fock levels",
            "strength_unit": "weak-pulse contributions divided by full blue strength",
            "pair_indices": list(range(12)) if mean is not None else []}


def sideband(request: dict) -> dict:
    """Resolve the first twelve paired transitions without normalizing a truncated state."""
    meta = prepare_sideband(request)
    installed = require_sdk()
    import qutip as qt

    mean = meta["mean_phonons"]
    series = {"red_strength": [], "blue_strength": []}
    if mean is not None:
        weights = qt.thermal_dm(13, mean, method="analytic").diag()
        lower = qt.destroy(13)
        raise_op = lower.dag()
        for k in meta["pair_indices"]:
            red = weights[k+1]*abs(lower[k, k+1])**2
            blue = weights[k]*abs(raise_op[k+1, k])**2
            series["red_strength"].append(float(red/(1+mean)))
            series["blue_strength"].append(float(blue/(1+mean)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_homodyne(request: dict) -> dict:
    """Validate two independent homodyne records at matched voltage gain."""
    if type(request) is not dict or request.keys() != {"schema_version", "signal", "vacuum"}:
        raise ValueError("Expected schema_version, signal and vacuum")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for key in ("signal", "vacuum"):
        record = request[key]
        if type(record) is not dict or record.keys() != {"samples", "variance_mv2", "gain"}:
            raise ValueError(f"{key} requires samples, variance_mv2 and gain")
        circuits._integer(record["samples"], key+".samples", 2, 1_000_000)
        _bounded(record["variance_mv2"], key+".variance_mv2", 1e-12, 1e12)
        _bounded(record["gain"], key+".gain", 1e-6, 1e6)
    signal, vacuum = request["signal"].copy(), request["vacuum"].copy()
    if signal["gain"] != vacuum["gain"]:
        raise ValueError("signal and vacuum must have the same voltage gain")
    ratio = signal["variance_mv2"] / vacuum["variance_mv2"]
    return {"schema_version": 1, "signal": signal, "vacuum": vacuum, "input_sha256": digest(request),
            "variance_ratio": ratio, "confidence": .95, "variance_unit": "mV^2",
            "model": "independent Gaussian samples, stable phase and matched detection settings",
            "method": "two-sided F interval using sample variances with divisor n-1",
            "solver": "vacuum and illustrative squeezed vacuum, 64 Fock levels",
            "illustration": "ideal pure example" if .25 <= ratio <= 4 else "outside model range",
            "quadrature_order": ["X", "P"], "quadrature_unit": "dimensionless, vacuum variance 1/2"}


def homodyne(request: dict) -> dict:
    """Compare with vacuum and, in range, an illustrative minimum-uncertainty state."""
    meta = prepare_homodyne(request)
    installed = require_sdk()
    import qutip as qt

    from scipy.special import betaincinv

    def lower_f(a, b):
        # For F(a,b), a*F/(a*F+b) follows Beta(a/2,b/2). Use the
        # reciprocal F(b,a) for the upper tail to avoid cancellation.
        q = float(betaincinv(a/2, b/2, .025))
        return b*q / (a*(1-q))

    a, b = meta["signal"]["samples"]-1, meta["vacuum"]["samples"]-1
    tails = [lower_f(a, b), lower_f(b, a)]
    dim = 64
    vac = qt.basis(dim, 0)
    axes = (qt.position(dim), qt.momentum(dim))

    def moments(state):
        return [float(qt.variance(q, state)) for q in axes]

    # A single quadrature measurement cannot determine the conjugate
    # variance. This example places the measured ratio along X by design.
    ratio = meta["variance_ratio"]
    series = {"vacuum_variance": moments(vac), "illustrative_variance": []}
    if .25 <= ratio <= 4:
        series["illustrative_variance"] = moments(qt.squeeze(dim, -.5*log(ratio))*vac)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series, "lower_f_quantiles": tails}


def prepare_lifetime(request: dict) -> dict:
    """Invert simultaneous survival bounds for a single radiative decay."""
    fields = {"schema_version", "bin_ends_ns", "counts", "no_emission"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected schema_version, bin_ends_ns, counts and no_emission")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    times, counts, tail = (request[k] for k in ("bin_ends_ns", "counts", "no_emission"))
    if type(times) is not list or not 2 <= len(times) <= 64:
        raise ValueError("bin_ends_ns must contain 2 to 64 increasing positive integer endpoints")
    if type(counts) is not list or len(counts) != len(times):
        raise ValueError("Provide one count per time interval")
    circuits._integer(tail, "no_emission", 0, 1_000_000)
    last = 0
    for t, n in zip(times, counts, strict=True):
        circuits._integer(t, "bin_ends_ns", last+1, 1_000_000)
        circuits._integer(n, "counts", 0, 1_000_000)
        last = t
    trials = sum(counts)+tail
    circuits._integer(trials, "total trials", 1, 1_000_000)

    # One cohort. The DKW band covers every observed endpoint at once,
    # including those where the empirical survival is exactly zero or one.
    radius = sqrt(log(40)/(2*trials))
    remaining, low, high = trials, 0., None
    for t, n in zip(times, counts, strict=True):
        remaining -= n
        survival = remaining/trials
        if survival > radius:
            low = max(low, -t/log(survival-radius))
        if survival+radius < 1:
            bound = -t/log(survival+radius)
            high = bound if high is None else min(high, bound)
    estimate = None
    if high is not None and low > high:
        status, low, high = "incompatible", None, None
    elif high is None:
        status = "lower_bound" if low else "unresolved"
    elif not low:
        status = "upper_bound"
    else:
        status = "estimated"
        estimate = _binned_lifetime(times, counts, tail, low, high)
    return {**request, "bin_ends_ns": times.copy(), "counts": counts.copy(),
            "input_sha256": digest(request), "trials": trials, "status": status,
            "confidence": .95, "survival_radius": radius, "lifetime_ns": estimate,
            "lower_ns": low, "upper_ns": high,
            "fit_on_boundary": estimate is not None and estimate in (low, high),
            "model": "single radiative decay, perfect detection, common observation window",
            "initial_state": "|1>", "solver": "no-jump Qobj.expm"}


def lifetime(request: dict) -> dict:
    """Predict survival at the fitted lifetime and the finite positive bounds."""
    meta = prepare_lifetime(request)
    installed = require_sdk()
    import qutip as qt

    times = meta["bin_ends_ns"]
    excited = qt.basis(2, 1)
    lower = qt.destroy(2)
    generator = -.5*lower.dag()*lower
    series = {"observed_survival": []}
    remaining = meta["trials"]
    for n in meta["counts"]:
        remaining -= n
        series["observed_survival"].append(remaining/meta["trials"])
    for key in ("lifetime", "lower", "upper"):
        tau_ns = meta[key+"_ns"]
        # The squared norm under the effective Hamiltonian is the probability
        # that the only jump has not occurred by this endpoint.
        series[key+"_survival"] = [float(((t/tau_ns*generator).expm()*excited).norm()**2)
                                   for t in times] if tau_ns else []
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_fluorescence(request: dict) -> dict:
    """Validate a symmetric frequency grid around a resonant continuous drive."""
    fields = {"schema_version", "drive_rad_per_us", "emission_per_us", "span_rad_per_us", "points"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected schema_version, drive_rad_per_us, emission_per_us, span_rad_per_us and points")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    drive, rate, span = (request[k] for k in ("drive_rad_per_us", "emission_per_us", "span_rad_per_us"))
    _bounded(drive, "drive_rad_per_us", .05, 20)
    _bounded(rate, "emission_per_us", .25, 4)
    _bounded(span, "span_rad_per_us", .1, 40)
    if not Decimal(".1")*Decimal(str(rate)) <= Decimal(str(drive)) <= 10*Decimal(str(rate)):
        raise ValueError("Drive divided by emission rate must be in [0.1, 10]")
    n = request["points"]
    circuits._integer(n, "points", 5, 401)
    if n % 2 == 0:
        raise ValueError("An odd number of points is required to include zero offset")
    mid = n//2
    return {**request, "input_sha256": digest(request), "initial_state": "stationary",
            "model": "resonantly driven two-level emitter", "solver": "liouvillian",
            "offsets_rad_per_us": [span*i/mid for i in range(-mid, mid+1)],
            "step_rad_per_us": span/mid, "flux_unit": "photons/us",
            "density_unit": "(photons/us)/(rad/us)", "elastic_offset_rad_per_us": 0}


def fluorescence(request: dict) -> dict:
    """Solve the connected dipole correlation in the frequency domain."""
    meta = prepare_fluorescence(request)
    installed = require_sdk()
    import numpy as np
    import qutip as qt

    rate = meta["emission_per_us"]
    lower, identity = qt.destroy(2), qt.qeye(2)
    h = .5*meta["drive_rad_per_us"]*qt.sigmax()
    jumps = [sqrt(rate)*lower]
    rho = qt.steadystate(h, jumps)
    _check_state(rho)
    mean = qt.expect(lower, rho)
    excited = _real(qt.expect(lower.dag()*lower, rho))

    def vec(operator):
        return qt.operator_to_vector(operator).full().ravel()

    # The centered seed is traceless. Shift only the stationary mode to
    # invert the generator at zero offset without smearing the elastic line.
    seed = vec((lower-mean*identity)*rho)
    generator = qt.liouvillian(h, jumps).full()-rate*np.outer(vec(rho), vec(identity).conj())
    detector = vec(lower)
    density = []
    for w in meta["offsets_rad_per_us"]:
        propagated = np.linalg.solve(1j*w*np.eye(4)-generator, seed)
        value = float(2*rate/tau*np.vdot(detector, propagated).real)
        if not isfinite(value) or value < -1e-12:
            raise RuntimeError("Invalid fluorescence density")
        density.append(max(0., value))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": {"density": density, "excited": [excited], "elastic": [float(abs(mean)**2)]}}


def prepare_g2(request: dict) -> dict:
    """A stationary, incoherently pumped source with a nonzero photon flux."""
    fields = {"schema_version", "pump_per_us", "emission_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, pump_per_us, emission_per_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for name in ("pump_per_us", "emission_per_us"):
        _bounded(request[name], name, *SOURCE_RATE_RANGE)
    meta = _metadata(request, "stationary")
    # Diagonalization uses no adaptive time step or integration tolerances.
    del meta["atol"], meta["rtol"]
    return {**meta, "solver": "coherence_function_g2", "method": "diag",
            "model": "incoherently pumped two-level emitter", "flux_unit": "photons/us"}


def photon_g2(request: dict) -> dict:
    """Compute two-time photon correlations by quantum regression in steady state."""
    meta = prepare_g2(request)
    installed = require_sdk()
    import qutip as qt

    lower = qt.destroy(2)
    h = 0*qt.qeye(2)
    jumps = [sqrt(meta["pump_per_us"])*lower.dag(), sqrt(meta["emission_per_us"])*lower]
    rho = qt.steadystate(h, jumps)
    _check_state(rho)
    excited = _real(qt.expect(lower.dag()*lower, rho))
    if not 0 < excited < 1:
        raise RuntimeError("Invalid stationary population")
    times = meta["times_us"]
    normalized, raw = qt.coherence_function_g2(
        h, rho, times, jumps, lower, options={"method": meta["method"], "normalize_output": False})
    if len(normalized) != len(times) or len(raw) != len(times):
        raise RuntimeError("Incomplete QuTiP photon correlation")
    series = {"g2": [], "steady_excited": [excited]*len(times), "conditional_excited": []}
    # The operator is |g><e|. The unnormalized correlator is the joint
    # population, so dividing once conditions on the initial emission.
    for i, (value, joint) in enumerate(zip(normalized, raw, strict=True)):
        g2 = _real(value)
        conditional = _real(joint)/excited
        if (not -_PHYSICAL_ATOL <= g2 <= 1+_PHYSICAL_ATOL
                or abs(g2-conditional/excited) > _PHYSICAL_ATOL
                or (i == 0 and abs(g2) > _PHYSICAL_ATOL)):
            raise RuntimeError("Invalid stationary photon correlation")
        # At zero delay the lowering operator squared is exactly zero.
        series["g2"].append(min(1., max(0., g2)) if i else 0.)
        series["conditional_excited"].append(min(excited, max(0., conditional)) if i else 0.)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def cavity_emission(request: dict) -> dict:
    """Evolve the joint density matrix, including the state reached after emission."""
    metadata = prepare_emission(request)
    installed = require_sdk()
    import qutip as qt

    h, initial, a, options = _cavity_model(metadata, qt)
    times = metadata["times_us"]
    rate = metadata["leakage_per_us"]
    collapse = [sqrt(rate)*a] if rate else []
    solution = qt.mesolve(h, initial.proj(), times, c_ops=collapse, options=options)
    if len(solution.states) != len(times) or list(solution.times) != times:
        raise RuntimeError("Incomplete emission evolution from QuTiP")
    # |g,0> is absorbing. With no other loss channel, this entry is the
    # integrated output probability, even on a sparse observation grid.
    populations = {"emitted": 0, "one_photon": 1, "emitter_excited": 2}
    series = {name: [] for name in populations}
    previous = 0.
    for state in solution.states:
        _check_state(state, dimension=4)
        if abs(_real(state[3, 3])) > _PHYSICAL_ATOL:
            raise RuntimeError("Unexpected double excitation")
        for name, index in populations.items():
            value = _real(state[index, index])
            if not -_PHYSICAL_ATOL <= value <= 1 + _PHYSICAL_ATOL:
                raise RuntimeError("Unphysical emission probability")
            if name == "emitted":
                if value < previous - _PHYSICAL_ATOL:
                    raise RuntimeError("Cumulative photon output decreased")
                value = max(previous, value)
            series[name].append(min(1., max(0., value)))
        previous = series["emitted"][-1]
    return {**metadata, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def cavity_exchange(request: dict) -> dict:
    """Track the excitation and the entanglement of both parts of a pure state."""
    metadata = prepare_cavity(request)
    installed = require_sdk()
    import qutip as qt

    h, initial, _, options = _cavity_model(metadata, qt)
    times = metadata["times_us"]
    solution = qt.sesolve(h, initial, times, options=options)
    if len(solution.states) != len(times) or list(solution.times) != times:
        raise RuntimeError("Incomplete cavity evolution from QuTiP")
    series = {key: [] for key in CAVITY_SERIES}
    for ket in solution.states:
        if not (abs(ket.norm()-1) <= _PHYSICAL_ATOL and abs(ket[0, 0])+abs(ket[3, 0]) <= _PHYSICAL_ATOL):
            raise RuntimeError("Cavity state left the one-excitation sector")
        emitter, field = ket.ptrace(0), ket.ptrace(1)
        _check_state(emitter)
        _check_state(field)
        entropy = _real(qt.entropy_vn(emitter, base=2))
        if abs(entropy - _real(qt.entropy_vn(field, base=2))) > _PHYSICAL_ATOL:
            raise RuntimeError("Reduced entropies disagree")
        excited, photon = _real(emitter[1, 1]), _real(field[1, 1])
        purity = _real(emitter.purity())
        for key, value, low in (("emitter_excited", excited, 0.), ("one_photon", photon, 0.),
                                ("emitter_purity", purity, .5), ("entanglement_bits", entropy, 0.)):
            if not low - _PHYSICAL_ATOL <= value <= 1 + _PHYSICAL_ATOL:
                raise RuntimeError("Unphysical cavity observable")
            series[key].append(min(1., max(low, value)))
        series["total_excitation"].append(excited + photon)
        coherence = ket[2, 0] * ket[1, 0].conjugate()
        series["coherence_real"].append(float(coherence.real))
        series["coherence_imag"].append(float(coherence.imag))
    return {**metadata, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def double_passage(request: dict) -> dict:
    """Evolve both finite ramps separately and reuse them across independent waits."""
    meta = prepare_double_passage(request)
    installed = require_sdk()
    import qutip as qt

    span, duration = meta["half_span_rad_per_us"], meta["duration_us"]
    drive = (meta["drive_rad_per_us"]/2)*qt.sigmax()
    z = qt.sigmaz()
    identity = qt.qeye(2)
    options = {key: meta[key] for key in ("method", "atol", "rtol")}
    options.update(store_states=True, normalize_output=False, nsteps=10000)

    def ramp(direction):
        def detuning(t):
            return direction*span*(2*t/duration-1)

        result = qt.sesolve([drive, [z/2, detuning]], identity, [0, duration], options=options)
        if len(result.states) != 2 or list(result.times) != [0, duration]:
            raise RuntimeError("Incomplete frequency ramp")
        u = result.states[-1]
        if not (u.dag()*u-identity).norm() <= _PHYSICAL_ATOL:
            raise RuntimeError("Nonunitary frequency ramp")
        return u

    def populations(state):
        _check_state(state)
        return [min(1., max(0., _real(state[i, i]))) for i in (0, 1)]

    first = (ramp(1)*qt.basis(2, 0)).proj()
    p0, p1 = populations(first)
    mixture = qt.qdiags([p0, p1], 0)
    reverse = ramp(-1)
    series = {"first_excited": [p1], "excited": [], "ground": [],
              "dephased_excited": [], "dephased_ground": []}
    for wait in meta["waits_us"]:
        u = reverse * (-.5j*span*wait*z).expm()
        for prefix, state in (("", first), ("dephased_", mixture)):
            ground, excited = populations(u*state*u.dag())
            series[prefix+"excited"].append(excited)
            series[prefix+"ground"].append(ground)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def frequency_sweep(request: dict) -> dict:
    """Use the time-dependent Hamiltonian throughout the finite pulse."""
    metadata = prepare_sweep(request)
    installed = require_sdk()
    import qutip as qt

    x, y, z = qt.sigmax(), qt.sigmay(), qt.sigmaz()
    ground, excited = qt.basis(2, 0).proj(), qt.basis(2, 1).proj()

    def detuning(t):
        return metadata["half_span_rad_per_us"] * (2*t/metadata["duration_us"] - 1)

    h = [(metadata["drive_rad_per_us"]/2)*x, [z/2, detuning]]
    return _solve(metadata, installed, ground, h, [],
                  {"excited": excited, "ground": ground, "x": x, "y": y})


def coherence_budget(request: dict) -> dict:
    """Check both physical rate bounds with separate excited and +X preparations."""
    meta = prepare_coherence_budget(request)
    installed = require_sdk()
    series = {"excited": [], "contrast": []}
    if meta["bounds"]:
        import qutip as qt

        excited = qt.basis(2, 1).proj()
        x, z = qt.sigmax(), qt.sigmaz()
        plus = (qt.qeye(2) + x) / 2
        for bound in meta["bounds"]:
            gamma = bound["pure_dephasing_per_us"]
            jumps = [sqrt(1 / bound["t1_us"]) * qt.destroy(2)]
            # D[Z] damps off-diagonal terms at twice the jump rate.
            if gamma:
                jumps.append(sqrt(gamma / 2) * z)
            propagator = (bound["check_time_us"] * qt.liouvillian(0 * z, jumps)).expm()
            for key, initial, obs in (("excited", excited, excited), ("contrast", plus, x)):
                rho = qt.vector_to_operator(propagator * qt.operator_to_vector(initial))
                _check_state(rho)
                series[key].append(_real(qt.expect(obs, rho)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def telegraph_echo(request: dict) -> dict:
    """Evolve a qubit coupled to a classical two-state fluctuator."""
    meta = prepare_telegraph_echo(request)
    installed = require_sdk()
    import qutip as qt

    # The second factor stays diagonal in Z. Its unbiased initial sign
    # flips at rate k in each direction, including across the echo pulse.
    identity, x, z = qt.qeye(2), qt.sigmax(), qt.sigmaz()
    initial = qt.tensor((identity + x) / 2, identity / 2)
    pulse = qt.tensor(x, identity)
    h = (meta["detuning_rad_per_us"] / 2) * qt.tensor(z, z)
    rate = meta["switch_rate_per_us"]
    jumps = [sqrt(rate) * qt.tensor(identity, x)] if rate else []
    options = {key: meta[key] for key in ("method", "atol", "rtol")}
    options.update(store_states=True, normalize_output=False, nsteps=10000)

    def evolve(state, grid):
        result = qt.mesolve(h, state, grid, c_ops=jumps, options=options)
        if len(result.states) != len(grid) or list(result.times) != grid:
            raise RuntimeError("Incomplete telegraph evolution from QuTiP")
        for rho in result.states:
            _check_state(rho, dimension=4)
        return result.states

    def signal(rho):
        value = _real(qt.expect(pulse, rho))
        if abs(value) > 1 + _PHYSICAL_ATOL:
            raise RuntimeError("Invalid telegraph X expectation")
        return max(-1., min(1., value))

    times = meta["times_us"]
    halves = [t / 2 for t in times]
    free = evolve(initial, times)
    midpoints = evolve(initial, halves)
    echo = [signal(initial)]
    for dt, rho in zip(halves[1:], midpoints[1:], strict=True):
        final = evolve(pulse * rho * pulse, [0, dt])[-1]
        echo.append(signal(final))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": {"ramsey_x": [signal(rho) for rho in free], "echo_x": echo}}


def hahn_echo(request: dict) -> dict:
    """Average two static frequency offsets with and without refocusing."""
    metadata = prepare_echo(request)
    installed = require_sdk()
    import qutip as qt

    times = metadata["times_us"]
    half_times = [t/2 for t in times]
    options = {key: metadata[key] for key in ("method", "atol", "rtol")}
    options.update(store_states=True, normalize_output=False, nsteps=10000)
    x, z = qt.sigmax(), qt.sigmaz()
    initial = qt.ket2dm((qt.basis(2, 0) + qt.basis(2, 1)) / sqrt(2))
    gamma = metadata["gamma_per_us"]
    collapse = [sqrt(gamma / 2) * z] if gamma else []

    def evolve(h, state, grid):
        result = qt.mesolve(h, state, grid, c_ops=collapse, options=options)
        if len(result.states) != len(grid) or list(result.times) != grid:
            raise RuntimeError("Incomplete echo evolution from QuTiP")
        for rho in result.states:
            _check_state(rho)
        return result.states

    series = {"ramsey_x": [0.] * len(times), "echo_x": [0.] * len(times)}
    for sign in (-1, 1):
        h = (sign * metadata["detuning_rad_per_us"] / 2) * z
        free = evolve(h, initial, times)
        midpoints = evolve(h, initial, half_times)
        for i, dt in enumerate(half_times):
            # Each endpoint is a separate experiment. The instantaneous pi pulse
            # conjugates the density matrix by X, with no change of detuning.
            flipped = x * midpoints[i] * x
            final = evolve(h, flipped, [0, dt])[-1] if dt else initial
            series["ramsey_x"][i] += .5 * _real(qt.expect(x, free[i]))
            series["echo_x"][i] += .5 * _real(qt.expect(x, final))
    return {**metadata, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def _density_input(state, name):
    if type(state) is not dict or state.keys() != {"real", "imag"}:
        raise ValueError(f"{name} requires real and imag matrices")
    for rows in state.values():
        if (type(rows) is not list or len(rows) != 2
                or any(type(row) is not list or len(row) != 2 for row in rows)):
            raise ValueError(f"{name} requires two 2x2 arrays")
        for row in rows:
            for value in row:
                _bounded(value, name, -1, 1)
    r, i = state["real"], state["imag"]
    if i[0][0] or i[1][1] or r[0][1] != r[1][0] or i[0][1] != -i[1][0]:
        raise ValueError(f"{name} must be Hermitian")
    a, b = r[0][0], r[1][1]
    if min(a, b) < 0 or abs(a + b - 1) > 1e-14 or a*b - r[0][1]**2 - i[0][1]**2 < -1e-14:
        raise ValueError(f"{name} must be positive semidefinite with trace one")
    return {key: [row.copy() for row in rows] for key, rows in state.items()}


def _bell_weights(weights, key):
    if type(weights) is not list or len(weights) != 4:
        raise ValueError(f"{key} must be four integer weights in Phi+, Phi-, Psi+, Psi- order")
    for weight in weights:
        circuits._integer(weight, key, 0, 1_000_000)
    if not sum(weights):
        raise ValueError(f"{key} must have positive total weight")
    return weights.copy()


def _stored_states(qt, rho, meta):
    initial = qt.operator_to_vector(rho)
    collapse = sqrt(meta["dephasing_per_us"] / 2) * qt.tensor(qt.qeye(2), qt.sigmaz())
    generator = qt.liouvillian(None, [collapse])
    for t in meta["times_us"]:
        state = qt.vector_to_operator((generator * t).expm() * initial)
        _check_state(state, dimension=4)
        yield state


def _swap_branches(qt, joint, bell, labels):
    _check_state(joint, dimension=16)
    identity, x, z = qt.qeye(2), qt.sigmax(), qt.sigmaz()
    names = ["corrected_" + label for label in labels]
    series = {key: [] for key in ("probability", "raw_phi_plus", "negativity", *names)}
    discarded = 0 * bell[0]
    for projector, action in zip(bell, (identity, z, x, x*z), strict=True):
        measure = qt.tensor(identity, projector, identity)
        branch = (measure * joint * measure).ptrace([0, 3])
        discarded += branch
        probability = _real(branch.tr())
        if not 0 < probability <= 1:
            raise RuntimeError("Invalid Bell outcome probability")
        raw = branch / probability
        _check_state(raw, dimension=4)
        correction = qt.tensor(identity, action)
        corrected = correction * raw * correction.dag()
        _check_state(corrected, dimension=4)
        spectrum = qt.partial_transpose(corrected, [0, 1]).eigenenergies()
        series["probability"].append(probability)
        series["raw_phi_plus"].append(_real(qt.expect(bell[0], raw)))
        series["negativity"].append(fsum(max(0., -_real(v)) for v in spectrum))
        for key, p in zip(names, bell, strict=True):
            series[key].append(_real(qt.expect(p, corrected)))
    _check_state(discarded, dimension=4)
    if (discarded - qt.tensor(identity, identity)/4).norm() > _PHYSICAL_ATOL:
        raise RuntimeError("Ignoring the Bell outcome must leave a maximally mixed pair")
    return series


def _link_inputs(request, *, parallel):
    fields = {"schema_version", "left_weights", "right_weights", "interval_us", "dephasing_per_us"}
    count_key = "rounds" if parallel else "attempts"
    chances = ("left_success_probability", "right_success_probability") if parallel else ("success_probability",)
    fields.update((count_key, *chances))
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    left = _bell_weights(request["left_weights"], "left_weights")
    right = _bell_weights(request["right_weights"], "right_weights")
    rate = request["dephasing_per_us"]
    _bounded(rate, "dephasing_per_us", 0, 5)
    if 0 < rate < MIN_DECAY:
        raise ValueError(f"Use zero or dephasing_per_us of at least {MIN_DECAY}")
    for key in chances:
        _bounded(request[key], key, 0, 1)
    n = request[count_key]
    circuits._integer(n, count_key, 1, 32)
    _bounded(request["interval_us"], "interval_us", 1e-6, 10)
    interval = Decimal(str(request["interval_us"]))
    if n * interval > 10:
        raise ValueError("The last attempt must finish within 10 us")
    return {**request, "left_weights": left, "right_weights": right,
            "input_sha256": digest(request), "time_unit": "us", "observable_unit": "dimensionless",
            "bell_order": ["Phi+", "Phi-", "Psi+", "Psi-"]}


def prepare_link_window(request: dict) -> dict:
    """Validate a finite train of independent attempts while AB waits."""
    meta = _link_inputs(request, parallel=False)
    interval = Decimal(str(meta["interval_us"]))
    return {**meta, "times_us": [float(k * interval) for k in range(1, meta["attempts"]+1)],
            "model": "AB dephases on B until first CD success, then ideal corrected swap on BC"}


def prepare_parallel_links(request: dict) -> dict:
    """Validate independent sources starting together with a common memory rate."""
    meta = _link_inputs(request, parallel=True)
    interval = Decimal(str(meta["interval_us"]))
    return {**meta, "wait_us": [float(k * interval) for k in range(meta["rounds"])],
            "model": "AB and CD start together, first pair dephases until ideal corrected swap on BC"}


def _link_dynamics(qt, meta, times):
    """Average over the four corrected swap branches for each storage duration."""
    bell = [qt.bell_state(label).proj() for label in ("00", "01", "10", "11")]

    def source(weights):
        return sum(w * projector for w, projector in zip(weights, bell, strict=True)) / sum(weights)

    left, right = source(meta["left_weights"]), source(meta["right_weights"])
    keys = meta["bell_order"]
    series = {key: [] for key in (*keys, "negativity")}
    for stored in _stored_states(qt, left, {**meta, "times_us": times}):
        branches = _swap_branches(qt, qt.tensor(stored, right), bell, keys)
        probs = branches["probability"]
        if abs(fsum(probs) - 1) > _PHYSICAL_ATOL:
            raise RuntimeError("Unnormalized swap outcomes")
        for label in (*keys, "negativity"):
            name = label if label == "negativity" else "corrected_" + label
            values = branches[name]
            if max(values) - min(values) > _PHYSICAL_ATOL:
                raise RuntimeError("Corrected end states disagree")
            series[label].append(fsum(p*v for p, v in zip(probs, values, strict=True)))
    return series


def _first_arrivals(p, count):
    pending = 1.
    for _ in range(count):
        success = pending * p
        yield success
        pending -= success


def link_window(request: dict) -> dict:
    """Wait for the first success of one source with the other pair already stored."""
    meta = prepare_link_window(request)
    installed = require_sdk()
    import qutip as qt

    series = _link_dynamics(qt, meta, meta["times_us"])
    series["first_success"] = list(_first_arrivals(meta["success_probability"], meta["attempts"]))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def parallel_links(request: dict) -> dict:
    """Combine all pairs of first arrivals by their absolute separation in rounds."""
    meta = prepare_parallel_links(request)
    installed = require_sdk()
    import qutip as qt

    n = meta["rounds"]
    left = list(_first_arrivals(meta["left_success_probability"], n))
    right = list(_first_arrivals(meta["right_success_probability"], n))
    groups = [[] for _ in range(n)]
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            groups[abs(i-j)].append(a*b)

    # For independent Bell mixtures and equal rates, a phase flip on B
    # or C has the same effect on AD after the ideal corrected Bell swap.
    # Evolve once per gap, including the zero-duration simultaneous case.
    series = _link_dynamics(qt, meta, meta["wait_us"])
    series["gap_probability"] = [fsum(group) for group in groups]
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_restart_policy(request: dict) -> dict:
    """Compare all fixed wait limits on the same finite source clock."""
    meta = prepare_parallel_links(request)
    return {**meta, "wait_limits_rounds": list(range(meta["rounds"])),
            "model": "Discard after the wait limit, retry both next round, stop at first corrected swap"}


def _restart_distribution(p, q, n, limit):
    """Advance the free state and both waiting queues, one clock tick at a time."""
    a, b = 1-p, 1-q
    free = 1.
    left, right = [0.]*limit, [0.]*limit
    gaps = [0.]*n
    restarts = attempts = 0.
    for tick in range(n):
        attempts += 2*free + fsum(left) + fsum(right)
        gaps[0] += free*p*q
        for age, (x, y) in enumerate(zip(left, right, strict=True), 1):
            gaps[age] += x*q + y*p
        if tick+1 == n:
            break
        left = [free*p*b] + [x*b for x in left]
        right = [free*q*a] + [y*a for y in right]
        expired = left.pop() + right.pop()
        restarts += expired
        free = free*a*b + expired
    # Only remove representational overshoot at the unit boundary.
    if (max(gaps) > 1 + _PHYSICAL_ATOL or restarts > n-1 + _PHYSICAL_ATOL
            or attempts > 2*n + _PHYSICAL_ATOL):
        raise RuntimeError("Invalid restart probability")
    return [min(v, 1.) for v in gaps], min(restarts, n-1), min(attempts, 2*n)


def restart_policy(request: dict) -> dict:
    """Compare probabilities and source effort for every fixed memory cutoff."""
    meta = prepare_restart_policy(request)
    installed = require_sdk()
    import qutip as qt

    # Bell-diagonal sources and the common rate make the final state depend
    # on the last storage duration, independent of previous discarded pairs.
    series = _link_dynamics(qt, meta, meta["wait_us"])
    series.update(gap_probability=[], mean_restarts=[], mean_source_attempts=[])
    for limit in meta["wait_limits_rounds"]:
        gaps, restarts, attempts = _restart_distribution(
            meta["left_success_probability"], meta["right_success_probability"], meta["rounds"], limit)
        series["gap_probability"].extend(gaps)
        series["mean_restarts"].append(restarts)
        series["mean_source_attempts"].append(attempts)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_entanglement_memory(request: dict) -> dict:
    """Check a Bell mixture and the coherence decay rate of the stored qubit."""
    fields = {"schema_version", "memory_weights", "dephasing_per_us", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected schema_version, memory_weights, dephasing_per_us and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    weights = _bell_weights(request["memory_weights"], "memory_weights")
    rate = request["dephasing_per_us"]
    _bounded(rate, "dephasing_per_us", 0, 5)
    if 0 < rate < MIN_DECAY:
        raise ValueError(f"Use zero or dephasing_per_us of at least {MIN_DECAY}")
    _validate_grid(request["times_us"], "times_us")
    return {**request, "memory_weights": weights, "times_us": request["times_us"].copy(),
            "input_sha256": digest(request), "time_unit": "us", "observable_unit": "dimensionless",
            "bell_order": ["Phi+", "Phi-", "Psi+", "Psi-"],
            "model": "Bell mixture AB, pure dephasing of B only, coherence exp(-rate*time)",
            "solver": "Lindblad propagator and partial transpose on B"}


def entanglement_memory(request: dict) -> dict:
    """Evolve the pair and sum the negative spectrum of its partial transpose."""
    meta = prepare_entanglement_memory(request)
    installed = require_sdk()
    import qutip as qt

    bell = [qt.bell_state(label).proj() for label in ("00", "01", "10", "11")]
    weights = meta["memory_weights"]
    rho = sum(w * p for w, p in zip(weights, bell, strict=True)) / sum(weights)
    series = {key: [] for key in (*meta["bell_order"], "negativity")}
    for state in _stored_states(qt, rho, meta):
        spectrum = qt.partial_transpose(state, [0, 1]).eigenenergies()
        series["negativity"].append(fsum(max(0., -_real(v)) for v in spectrum))
        for key, projector in zip(meta["bell_order"], bell, strict=True):
            series[key].append(_real(qt.expect(projector, state)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


TELEPORT_INPUTS = PAULI_INPUTS


def prepare_noisy_teleportation(request: dict) -> dict:
    """Validate the single shared Bell-diagonal resource before loading QuTiP."""
    if type(request) is not dict or request.keys() != {"schema_version", "resource_weights"}:
        raise ValueError("Expected exactly schema_version and resource_weights")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    weights = _bell_weights(request["resource_weights"], "resource_weights")
    return {"schema_version": 1, "resource_weights": weights, "input_sha256": digest(request),
            "model": "Bell measurement on SA, shared Bell mixture AB, ideal corrections on B",
            "bell_order": ["Phi+", "Phi-", "Psi+", "Psi-"],
            "correction_on_b": ["I", "Z", "X", "XZ"], "input_order": list(TELEPORT_INPUTS)}


def noisy_teleportation(request: dict) -> dict:
    """Resolve each sender outcome for six separate input preparations."""
    meta = prepare_noisy_teleportation(request)
    installed = require_sdk()
    import qutip as qt

    bell = [qt.bell_state(label).proj() for label in ("00", "01", "10", "11")]
    weights = meta["resource_weights"]
    resource = sum(w * p for w, p in zip(weights, bell, strict=True)) / sum(weights)
    _check_state(resource, dimension=4)
    identity, x, z = qt.qeye(2), qt.sigmax(), qt.sigmaz()
    probes = _pauli_probes(qt)
    series = {}
    for name, probe in zip(TELEPORT_INPUTS, probes, strict=True):
        state = qt.tensor(probe, resource)
        probabilities, raw, corrected = [], [], []
        for projector, action in zip(bell, (identity, z, x, x*z), strict=True):
            measure = qt.tensor(projector, identity)
            branch = (measure * state * measure).ptrace(2)
            p = _real(branch.tr())
            if not 0 < p <= 1:
                raise RuntimeError("Invalid teleportation outcome probability")
            receiver = branch / p
            _check_state(receiver)
            output = action * receiver * action.dag()
            _check_state(output)
            probabilities.append(p)
            raw.append(_real(qt.expect(probe, receiver)))
            corrected.append(_real(qt.expect(probe, output)))
        series["probability_" + name] = probabilities
        series["raw_" + name] = raw
        series["corrected_" + name] = corrected
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_bell_purification(request: dict) -> dict:
    """Validate the common distribution of two independently prepared pairs."""
    if type(request) is not dict or request.keys() != {"schema_version", "bell_weights"}:
        raise ValueError("Expected exactly schema_version and bell_weights")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    return {"schema_version": 1, "bell_weights": _bell_weights(request["bell_weights"], "bell_weights"),
            "input_sha256": digest(request), "bell_order": ["Phi+", "Phi-", "Psi+", "Psi-"],
            "model": "two iid Bell mixtures AB and CD, ideal CNOT A to C and B to D, measure CD in Z",
            "outcome_order": ["00", "01", "10", "11"], "keep_outcomes": ["00", "11"]}


def bell_purification(request: dict) -> dict:
    """One bilateral parity check, retaining AB only for equal CD bits."""
    meta = prepare_bell_purification(request)
    installed = require_sdk()
    import qutip as qt

    bell = [qt.bell_state(label).proj() for label in ("00", "01", "10", "11")]
    weights = meta["bell_weights"]
    source = sum(w * p for w, p in zip(weights, bell, strict=True)) / sum(weights)
    zero, one = (qt.basis(2, i).proj() for i in range(2))
    cnot = qt.tensor(zero, qt.qeye(2)) + qt.tensor(one, qt.sigmax())
    unitary = qt.expand_operator(cnot, [2]*4, [0, 2]) * qt.expand_operator(cnot, [2]*4, [1, 3])
    state = unitary * qt.tensor(source, source) * unitary.dag()
    _check_state(state, dimension=16)

    # Joint probabilities remain well defined for impossible outcomes.
    names = ["joint_" + label for label in meta["bell_order"]]
    series = {key: [] for key in ("probability", *names)}
    kept = 0 * source
    for bits in meta["outcome_order"]:
        p = qt.tensor(qt.qeye([2, 2]), *(qt.basis(2, int(bit)).proj() for bit in bits))
        branch = (p * state * p).ptrace([0, 1])
        series["probability"].append(_real(branch.tr()))
        for key, projector in zip(names, bell, strict=True):
            series[key].append(_real(qt.expect(projector, branch)))
        if bits in meta["keep_outcomes"]:
            kept += branch
    success = _real(kept.tr())
    if not .5 - _PHYSICAL_ATOL <= success <= 1 + _PHYSICAL_ATOL:
        raise RuntimeError("Invalid bilateral success probability")
    _check_state(kept / success, dimension=4)
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_entanglement_swap(request: dict) -> dict:
    """Validate two independent Bell-diagonal sources without loading the SDK."""
    names = ("left_weights", "right_weights")
    if type(request) is not dict or request.keys() != {"schema_version", *names}:
        raise ValueError("Expected exactly schema_version, left_weights and right_weights")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    weights = {key: _bell_weights(request[key], key) for key in names}
    return {"schema_version": 1, "input_sha256": digest(request), **weights,
            "model": "independent Bell-diagonal AB and CD, ideal Bell measurement on BC",
            "outcome_order": ["Phi+", "Phi-", "Psi+", "Psi-"],
            "correction_on_d": ["I", "Z", "X", "XZ"]}


def prepare_bell_witness(request: dict) -> dict:
    """Validate sparse two-bit histograms from three separate Pauli settings."""
    fields = ("xx_counts", "yy_counts", "zz_counts")
    if type(request) is not dict or request.keys() != {"schema_version", *fields}:
        raise ValueError("Expected exactly schema_version, xx_counts, yy_counts and zz_counts")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    histograms = {}
    for key in fields:
        counts = request[key]
        if type(counts) is not dict or not counts or not counts.keys() <= {"00", "01", "10", "11"}:
            raise ValueError(f"{key} must contain two-bit outcome counts")
        for outcome, count in counts.items():
            circuits._integer(count, f"{key}.{outcome}", 0, 1_000_000)
        circuits._integer(sum(counts.values()), f"{key} total", 1, 1_000_000)
        histograms[key] = counts.copy()
    return {"schema_version": 1, "solver": "Bell projectors", "target": "Phi+",
            **histograms, "input_sha256": digest(request)}


def entanglement_swap(request: dict) -> dict:
    """Project BC, retain AD and correct D using the observed Bell label."""
    meta = prepare_entanglement_swap(request)
    installed = require_sdk()
    import qutip as qt

    bell = [qt.bell_state(label).proj() for label in ("00", "01", "10", "11")]

    def source(weights):
        return sum(w * p for w, p in zip(weights, bell, strict=True)) / sum(weights)

    joint = qt.tensor(source(meta["left_weights"]), source(meta["right_weights"]))
    series = _swap_branches(qt, joint, bell, meta["outcome_order"])
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def bell_witness(request: dict) -> dict:
    """Evaluate Pauli products and Bell projectors on the measured subspace."""
    meta = prepare_bell_witness(request)
    installed = require_sdk()
    import qutip as qt

    operators = []
    # This linear estimate can have negative eigenvalues. Preserve the raw data.
    estimate = qt.tensor(qt.qeye(2), qt.qeye(2))
    for key, spin in (("xx_counts", qt.sigmax), ("yy_counts", qt.sigmay), ("zz_counts", qt.sigmaz)):
        counts = meta[key]
        total = sum(counts.values())
        even = counts.get("00", 0) + counts.get("11", 0)
        operator = qt.tensor(spin(), spin())
        operators.append(operator)
        estimate += ((2*even-total)/total) * operator
    estimate /= 4
    projectors = [qt.bell_state(label).proj() for label in ("00", "01", "10", "11")]
    series = {"correlations": [_real(qt.expect(op, estimate)) for op in operators],
              "bell_overlaps": [_real(qt.expect(op, estimate)) for op in projectors]}
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_helstrom(request: dict) -> dict:
    """Check two candidate preparations and the probability of receiving A."""
    fields = {"schema_version", "prior_a", "state_a", "state_b"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, prior_a, state_a and state_b")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    _bounded(request["prior_a"], "prior_a", 0, 1)
    return {"schema_version": 1, "solver": "Helstrom", "prior_a": request["prior_a"],
            "state_a": _density_input(request["state_a"], "state_a"),
            "state_b": _density_input(request["state_b"], "state_b"),
            "input_sha256": digest(request)}


def helstrom(request: dict) -> dict:
    """Optimize the binary decision by diagonalizing the weighted difference."""
    meta = prepare_helstrom(request)
    installed = require_sdk()
    import numpy as np
    import qutip as qt

    a, b = meta["state_a"], meta["state_b"]
    states = [qt.Qobj(np.array(d["real"]) + 1j*np.array(d["imag"])) for d in (a, b)]
    for state in states:
        _check_state(state)
    # Subtract decimal entries before conversion to double. Nearly identical
    # preparations would otherwise lose digits in the measurement direction.
    p = Fraction(str(meta["prior_a"]))

    def weighted(key):
        return [[p*Fraction(str(x)) - (1-p)*Fraction(str(y))
                 for x, y in zip(ra, rb, strict=True)]
                for ra, rb in zip(a[key], b[key], strict=True)]

    real, imag = weighted("real"), weighted("imag")
    delta = qt.Qobj(np.array(real, dtype=float) + 1j*np.array(imag, dtype=float))
    eigenvalues, kets = delta.eigenstates()
    low, high = map(_real, eigenvalues)
    # Test the sign exactly at both edges of the numerical tie interval.
    # det(delta +/- t I) < 0 at both edges iff low < -t and high > t.
    t = Fraction(str(HELSTROM_TIE))
    coherence = real[0][1]**2 + imag[0][1]**2
    if all((real[0][0]+s)*(real[1][1]+s) < coherence for s in (-t, t)):
        effect = kets[1].proj()
        axis = [_real(qt.expect(op, effect)) for op in (qt.sigmax(), qt.sigmay(), qt.sigmaz())]
    else:
        effect = qt.qeye(2) * int(p >= .5)
        axis = []
    probs = [_real(qt.expect(effect, rho)) for rho in states]
    if any(not -_PHYSICAL_ATOL <= v <= 1 + _PHYSICAL_ATOL for v in probs):
        raise RuntimeError("Invalid binary decision probability")
    aa, ab = [min(1., max(0., v)) for v in probs]
    success = float(p)*aa + float(1-p)*(1-ab)
    series = {"eigenvalues": [low, high], "axis": axis, "guess_a": [aa, ab], "success": [success]}
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_tomography(request: dict) -> dict:
    """Validate independent (+1, -1) count pairs without converting counts to floats."""
    fields = {"schema_version", "x_counts", "y_counts", "z_counts"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, x_counts, y_counts and z_counts")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    meta = {"schema_version": 1, "solver": "Pauli linear inversion", "count_order": ["+1", "-1"]}
    for key in ("x_counts", "y_counts", "z_counts"):
        pair = request[key]
        if type(pair) is not list or len(pair) != 2:
            raise ValueError(f"{key} must contain two counts in [+1, -1] order")
        for count in pair:
            circuits._integer(count, key, 0, 1_000_000)
        circuits._integer(sum(pair), key + " total", 1, 1_000_000)
        meta[key] = pair.copy()
    meta["input_sha256"] = digest(request)
    return meta


def tomography(request: dict) -> dict:
    """Construct the raw Hermitian estimate, including nonpositive estimates for diagnostics."""
    meta = prepare_tomography(request)
    installed = require_sdk()
    import qutip as qt

    pauli = (qt.sigmax(), qt.sigmay(), qt.sigmaz())
    rho = qt.qeye(2)
    for axis, op in zip("xyz", pauli, strict=True):
        plus, minus = meta[axis + "_counts"]
        rho += ((plus - minus) / (plus + minus)) * op
    rho = rho / 2
    if not rho.isherm or abs(_real(rho.tr()) - 1) > _PHYSICAL_ATOL:
        raise RuntimeError("Invalid linear inversion")
    matrix = rho.full()
    series = {"pauli": [_real(qt.expect(op, rho)) for op in pauli],
              "real": matrix.real.ravel().tolist(), "imag": matrix.imag.ravel().tolist(),
              "min_eigenvalue": [_real(rho.eigenenergies()[0])], "trace": [_real(rho.tr())]}
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_ergotropy(request: dict) -> dict:
    """Validate a synthetic Bloch vector without projecting it onto the sphere."""
    if type(request) is not dict or request.keys() != {"schema_version", "gap_ghz", "bloch"}:
        raise ValueError("Expected exactly schema_version, gap_ghz and bloch")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    _bounded(request["gap_ghz"], "gap_ghz", .1, 20)
    vector = request["bloch"]
    if type(vector) is not dict or vector.keys() != {"x", "y", "z"}:
        raise ValueError("bloch must contain exactly x, y and z")
    for k, v in vector.items():
        _bounded(v, k, -1, 1)
        if 0 < abs(v) < 1e-100:
            raise ValueError("Use zero or a coordinate of magnitude at least 1e-100")
    # Compare the parsed decimal coordinates exactly, even at a pole.
    if sum(Fraction(str(v))**2 for v in vector.values()) > 1:
        raise ValueError("Bloch vector lies outside the unit ball")
    x, y, z = (vector[k] for k in "xyz")
    transverse = hypot(x, y)
    axis = [y/transverse, -x/transverse, 0.] if transverse else [1., 0., 0.]
    angle = atan2(transverse, z) if transverse or z < 0 else 0.
    return {**request, "input_sha256": digest(request),
            "model": "one isolated qubit, unrestricted unitary, same initial and final Hamiltonian",
            "energy_convention": "ground |0> at +Z, excited |1> at h times the transition frequency",
            "states": ["initial", "passive"], "axis_order": ["x", "y", "z"],
            "rotation_axis": axis, "rotation_angle_rad": angle}


def ergotropy(request: dict) -> dict:
    """Rotate the state toward +Z and verify its spectrum with QuTiP."""
    meta = prepare_ergotropy(request)
    installed = require_sdk()
    import qutip as qt

    x, y, z = (meta["bloch"][k] for k in "xyz")
    rho = qt.Qobj([[(1 + z)/2, (x - 1j*y)/2], [(x + 1j*y)/2, (1 - z)/2]])
    pauli = [op.to("dense") for op in (qt.sigmax(), qt.sigmay(), qt.sigmaz())]
    generator = sum(a * op for a, op in zip(meta["rotation_axis"], pauli, strict=True))
    unitary = (-.5j * meta["rotation_angle_rad"] * generator).expm()
    if (unitary.dag() * unitary - qt.qeye(2)).norm() > 1e-12:
        raise RuntimeError("Invalid qubit rotation")
    target = unitary * rho * unitary.dag()
    excited = qt.basis(2, 1).proj().to("dense")
    series = {"trace": [], "excited": [], "min_eigenvalue": [], "x": [], "y": [], "z": []}
    for state in (rho, target):
        series["trace"].append(_check_state(state))
        series["excited"].append(_real(qt.expect(excited, state)))
        series["min_eigenvalue"].append(_real(state.eigenenergies()[0]))
        for key, op in zip("xyz", pauli, strict=True):
            series[key].append(_real(qt.expect(op, state)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_otto_cycle(request: dict) -> dict:
    """Bound a two-level Otto cycle with positive, ordered gaps and bath temperatures."""
    fields = {"schema_version", "cold_gap_ghz", "hot_gap_ghz", "cold_temperature_k", "hot_temperature_k"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly " + ", ".join(sorted(fields)))
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    for side in ("cold", "hot"):
        _bounded(request[side+"_gap_ghz"], side+"_gap_ghz", .1, 20)
        _bounded(request[side+"_temperature_k"], side+"_temperature_k", .02, 5)
    if request["cold_gap_ghz"] >= request["hot_gap_ghz"]:
        raise ValueError("cold_gap_ghz must be smaller than hot_gap_ghz")
    if request["cold_temperature_k"] >= request["hot_temperature_k"]:
        raise ValueError("cold_temperature_k must be smaller than hot_temperature_k")
    return {**request, "input_sha256": digest(request),
            "model": "ideal qubit Otto cycle, population-preserving gap changes, full Gibbs equilibration",
            "strokes": ["compression", "hot_contact", "expansion", "cold_contact"],
            "states": ["cold_start", "compressed", "hot_equilibrium", "expanded", "cold_end"],
            "energy_convention": "ground at zero, energy_ghz is mean energy divided by h in GHz",
            "sign_convention": "positive heat enters the qubit, positive work leaves it"}


def otto_cycle(request: dict) -> dict:
    """Evaluate Gibbs density operators at the four corners and return to the initial state."""
    meta = prepare_otto_cycle(request)
    installed = require_sdk()
    import qutip as qt

    # Use dense operators to preserve very small excited populations in cold baths.
    excited = qt.basis(2, 1).proj().to("dense")
    ground = qt.basis(2, 0).proj().to("dense")
    low, high = (meta[s+"_gap_ghz"] * excited for s in ("cold", "hot"))

    def gibbs(hamiltonian, temperature):
        h_ghz_over_kb = 6.62607015e-25 / 1.380649e-23
        weights = (-h_ghz_over_kb / temperature * hamiltonian).expm()
        return weights / _real(weights.tr())

    cold = gibbs(low, meta["cold_temperature_k"])
    hot = gibbs(high, meta["hot_temperature_k"])
    series = {"excited": [], "ground": [], "energy_ghz": [], "trace": []}
    for rho, hamiltonian in ((cold, low), (cold, high), (hot, high), (hot, low), (cold, low)):
        series["trace"].append(_check_state(rho))
        series["excited"].append(_real(qt.expect(excited, rho)))
        series["ground"].append(_real(qt.expect(ground, rho)))
        series["energy_ghz"].append(_real(qt.expect(hamiltonian, rho)))
    return {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}


def prepare_thermometry(request: dict) -> dict:
    """Validate ordinary transition frequency and two independent jump rates."""
    fields = {"schema_version", "gap_ghz", "up_per_us", "down_per_us", "initial_excited", "times_us"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected exactly schema_version, gap_ghz, up_per_us, down_per_us, "
                         "initial_excited and times_us")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    _bounded(request["gap_ghz"], "gap_ghz", .001, 100)
    _bounded(request["initial_excited"], "initial_excited", 0, 1)
    for key in ("up_per_us", "down_per_us"):
        _bounded(request[key], key, 0, 5)
        if 0 < request[key] < MIN_DECAY:
            raise ValueError(f"Use zero or {key} of at least {MIN_DECAY}")
    if not (request["up_per_us"] or request["down_per_us"]):
        raise ValueError("At least one jump rate must be positive for a unique stationary population")
    return {**_metadata(request, "diagonal mixture"), "stationary_solver": "steadystate",
            "gap_definition": "E_excited - E_ground = h * gap_ghz * 1e9 Hz"}


def thermometry(request: dict) -> dict:
    """Evolve a diagonal state and separately solve for the stationary population."""
    meta = prepare_thermometry(request)
    installed = require_sdk()
    import qutip as qt

    ground, excited = qt.basis(2, 0), qt.basis(2, 1)
    p = meta["initial_excited"]
    initial = (1 - p) * ground.proj() + p * excited.proj()
    # In the energy basis the diagonal Hamiltonian commutes with every state here.
    hamiltonian = 0 * qt.qeye(2)
    jumps = []
    if meta["up_per_us"]:
        jumps.append(sqrt(meta["up_per_us"]) * excited * ground.dag())
    if meta["down_per_us"]:
        jumps.append(sqrt(meta["down_per_us"]) * ground * excited.dag())
    steady = qt.steadystate(hamiltonian, jumps)
    _check_state(steady)
    pe = _real(qt.expect(excited.proj(), steady))
    if not -_PHYSICAL_ATOL <= pe <= 1 + _PHYSICAL_ATOL:
        raise RuntimeError("Stationary population outside the physical interval")
    result = _solve(meta, installed, initial, hamiltonian, jumps,
                    {"excited": excited.proj(), "ground": ground.proj()})
    result["series"]["steady_excited"] = [min(1.0, max(0.0, pe))] * len(meta["times_us"])
    return result


def relax(request: dict) -> dict:
    """Decay from |1> to |0> without excitation or drive, in the rotating frame."""
    metadata = prepare_relaxation(request)
    installed = require_sdk()
    import qutip as qt

    ground, excited = qt.basis(2, 0), qt.basis(2, 1)
    rate = metadata["decay_per_us"]
    collapse = [sqrt(rate) * ground * excited.dag()] if rate else []
    return _solve(metadata, installed, excited.proj(), 0 * qt.qeye(2), collapse,
                  {"excited": excited.proj(), "ground": ground.proj()})


def _solve(metadata, installed, initial, hamiltonian, collapse, observables):
    import qutip as qt

    options = {key: metadata[key] for key in ("method", "atol", "rtol")}
    options.update(store_states=True, normalize_output=False, nsteps=10000)
    times = metadata["times_us"]
    solution = qt.mesolve(hamiltonian, initial, times, c_ops=collapse, options=options)
    if len(solution.states) != len(times) or list(solution.times) != times:
        raise RuntimeError("Incomplete observation grid from QuTiP")
    series = {key: [] for key in (*observables, "purity", "trace")}
    for state in solution.states:
        series["trace"].append(_check_state(state))
        series["purity"].append(_real(state.purity()))
        for name, operator in observables.items():
            value = _real(qt.expect(operator, state))
            if name in ("excited", "ground"):
                if not -_PHYSICAL_ATOL <= value <= 1 + _PHYSICAL_ATOL:
                    raise RuntimeError("Population outside the physical interval")
                value = min(1.0, max(0.0, value))
            series[name].append(value)
    return {**metadata, "execution_kind": "local-dynamics", "versions": {"qutip": installed},
            "series": series}
