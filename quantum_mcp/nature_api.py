"""Local hydrogen spectra, vibrational spacings and diatomic rigid-rotor inference."""

from fractions import Fraction
from importlib.metadata import PackageNotFoundError, version
from itertools import combinations
from math import erf, exp, hypot, isfinite, pi, sqrt
from typing import Any

try:
    from pydantic import StrictInt
except ImportError:  # Python and CLI without the MCP extra
    StrictInt = int

from . import __version__, runtime
from .circuit_checks import digest

SDK = {"qiskit-nature": "0.8.0", "qiskit": "2.6.2", "qiskit-algorithms": "0.4.0",
       "numpy": "2.4.6", "scipy": "1.17.1", "h5py": "3.16.0"}
DISTANCES = (6, 8, 10, 12, 14, 16, 18, 20, 24, 30, 40)
TOLERANCE = 1e-9
MAX_NUCLEAR_MASS = 1_000_000
MAX_GAPS = 32
MAX_J = 100
MAX_LOWER_V = 100
MIN_GAP = 1e-12
MAX_GAP = 1


def _installed():
    found = {}
    for key in SDK:
        try:
            found[key] = version(key)
        except PackageNotFoundError:
            found[key] = None
    return found


def nature_capabilities() -> dict[str, Any]:
    """Describe the H2 basis, vibrational models and diatomic rotor inputs."""
    installed = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["nature_capabilities", "nature_example", "nature_spectrum", "nature_binding_curve",
                           "nature_vibrational_shift", "nature_rotational_distance", "nature_anharmonicity"],
            "anharmonicity": {
                "model": "One vibrational mode with constant or linearly changing spacings",
                "lower_v_range": [0, MAX_LOWER_V], "gap_range_hartree": [MIN_GAP, MAX_GAP],
                "constraints": "Three v to v+1 gaps in ascending v. Absolute error from zero to below gap.",
                "example": {"request": {"schema_version": 1,
                    "gaps": [{"lower_v": 0, "gap_hartree": 0.018, "abs_error_hartree": 0.0001},
                             {"lower_v": 1, "gap_hartree": 0.016, "abs_error_hartree": 0.0001},
                             {"lower_v": 2, "gap_hartree": 0.014, "abs_error_hartree": 0.0001}]}}},
            "rotation": {
                "model": "diatomic rigid rotor", "distance_unit": "bohr",
                "mass_unit": "electron mass", "mass_range": [1, MAX_NUCLEAR_MASS],
                "gap_count": [1, MAX_GAPS], "j_range": [0, MAX_J],
                "gap_range_hartree": [MIN_GAP, MAX_GAP],
                "constraints": "Distinct pairs lower_j < upper_j. Absolute error from zero to below each gap.",
                "example": {"request": {"schema_version": 1, "masses_me": [2000, 2000],
                    "gaps": [{"lower_j": 0, "upper_j": 2, "gap_hartree": 0.00075, "abs_error_hartree": 0.000015},
                             {"lower_j": 2, "upper_j": 4, "gap_hartree": 0.00175, "abs_error_hartree": 0.000014}]}}},
            "vibration": {"mass_unit": "electron mass", "mass_range": [1, MAX_NUCLEAR_MASS],
                          "example": {"request": {"schema_version": 1, "exponent_half_units": 1,
                                                  "reference_masses_me": [1800, 1800],
                                                  "comparison_masses_me": [3600, 3600]}}},
            "execution": "local-only", "physical_device": False, "sampling": False,
            "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
            "basis": "one normalized Gaussian s primitive per H atom", "molecule": "H2",
            "particles": [1, 1], "energy_unit": "hartree", "mapper": "jordan_wigner",
            "limits": {"distance_tenths_bohr": list(DISTANCES), "exponent_half_units": [1, 2],
                       "absolute_tolerance_hartree": TOLERANCE,
                       "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS}}


def nature_example() -> dict[str, Any]:
    """Return a 1.4 bohr H2 geometry in the one-alpha one-beta sector."""
    return {"schema_version": 1, "molecule": "H2", "distance_tenths_bohr": 14,
            "exponent_half_units": 1, "particles": [1, 1], "energy_unit": "hartree",
            "mapper": "jordan_wigner"}


def _validate(request):
    default = nature_example()
    if (type(request) is not dict or request.keys() != default.keys()
            or any(type(request[k]) is not int for k in ("schema_version", "distance_tenths_bohr",
                                                        "exponent_half_units"))
            or request["distance_tenths_bohr"] not in DISTANCES or request["exponent_half_units"] not in (1, 2)
            or any(request[k] != default[k] for k in ("schema_version", "molecule", "energy_unit", "mapper"))
            or type(request["particles"]) is not list or request["particles"] != [1, 1]
            or any(type(n) is not int for n in request["particles"])):
        raise ValueError("Expected a version 1 H2 geometry, [1,1] particles, hartree and jordan_wigner")
    data = dict(request, particles=[1, 1])
    return {"request": data, "input_sha256": digest(data)}


def prepare(request):
    meta = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned nature-local extra")
    return meta


def reference(r, a):
    """Reduce the two-site Coulomb integrals to four scalars and diagonalize by parity."""
    def f(x):
        return sqrt(pi)*erf(sqrt(x))/(2*sqrt(x))

    b = a*r*r
    s = exp(-b/2)
    h0 = 1.5*a - 2*sqrt(2*a/pi)*(1+f(2*b))
    h1 = s*(a*(3-b)/2 - 4*sqrt(2*a/pi)*f(b/2))
    hg, hu = (h0+h1)/(1+s), (h0-h1)/(1-s)
    # (AA|AA), (AA|BB), (AA|AB), (AB|AB) in the original atomic basis.
    u = 2*sqrt(a/pi)
    v, w, k = u*f(b), s*u*f(b/4), s*s*u
    even_g = 2*hg + (u+v+4*w+2*k)/(2*(1+s)**2)
    even_u = 2*hu + (u+v-4*w+2*k)/(2*(1-s)**2)
    odd = hg+hu + (u+v-2*k)/(2*(1-s*s))
    coupling = (u-v)/(2*(1-s*s))
    center = (even_g+even_u)/2
    spread = hypot((even_g-even_u)/2, coupling)
    matrix = [[even_g, 0., 0., coupling], [0., odd, coupling, 0.],
              [0., coupling, odd, 0.], [coupling, 0., 0., even_u]]
    return matrix, sorted([center-spread, center+spread, odd-coupling, odd+coupling])


def check_result(meta, result):
    data = meta["request"]
    r, a = data["distance_tenths_bohr"]/10, data["exponent_half_units"]/2
    fixed = {**meta, "versions": SDK, "execution_kind": "local-nature-spectrum",
             "physical_device": False, "sampling": False, "energy_unit": "hartree", "qubits": 4,
             "distance_bohr": r, "exponent_bohr_minus_two": a, "mapping": "jordan_wigner",
             "sector_indices": [5, 6, 9, 10], "nuclear_repulsion": 1/r}
    fields = {"sector_matrix", "electronic_energies", "total_energies"}
    if (type(result) is not dict or result.keys() != fixed.keys() | fields
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected H2 model, units, sector or energy offset")

    def vector(values):
        return (type(values) is list and len(values) == 4
                and all(type(v) is float and isfinite(v) for v in values))

    block, elec, totals = (result[k] for k in ("sector_matrix", "electronic_energies", "total_energies"))
    if (type(block) is not list or len(block) != 4 or not all(vector(row) for row in block)
            or not vector(elec) or not vector(totals) or sorted(elec) != elec or sorted(totals) != totals):
        raise RuntimeError("Expected a finite four-state block and ordered spectra")
    matrix, spectrum = reference(r, a)
    errors = [abs(block[i][j]-matrix[i][j]) for i in range(4) for j in range(4)]
    for expected, electronic, total in zip(spectrum, elec, totals):
        errors.extend([abs(expected-electronic), abs(total-expected-1/r), abs(total-electronic-1/r)])
    if max(errors) > TOLERANCE:
        raise RuntimeError("The molecular spectrum disagrees with the parity blocks")
    return {**result, "basis": "two normalized s primitives, one per atom",
            "orbital_order": ["g_alpha", "u_alpha", "g_beta", "u_beta"], "spin_projection": 0,
            "max_abs_error_hartree": max(errors), "tolerance_hartree": TOLERANCE,
            "sector_sha256": digest(block)}


def nature_spectrum(request: dict[str, Any]) -> dict[str, Any]:
    """Return four electronic and total H2 energies in hartree by local diagonalization."""
    return runtime.execute_sync("nature_spectrum", request)


def nature_binding_curve(exponent_half_units: StrictInt) -> dict[str, Any]:
    """Compare H2 with two isolated H atoms at all 11 distances. Use 1 or 2 for twice the exponent."""
    if type(exponent_half_units) is not int or exponent_half_units not in (1, 2):
        raise ValueError("Expected exponent_half_units to be the integer 1 or 2")
    a = exponent_half_units / 2
    # <T> + <V> for the same normalized s primitive on an isolated H.
    atom = 1.5*a - 2*sqrt(2*a/pi)
    threshold = 2*atom
    points = []
    brackets = []
    for distance in DISTANCES:
        r = distance / 10
        _, electronic = reference(r, a)
        total = electronic[0] + 1/r
        if not isfinite(total):
            raise RuntimeError("Non-finite H2 energy")
        delta = total - threshold
        side = "within_tolerance" if abs(delta) <= TOLERANCE else ("below" if delta < 0 else "above")
        if points and {points[-1]["relative_to_atoms"], side} == {"above", "below"}:
            brackets.append([points[-1]["distance_bohr"], r])
        points.append({"distance_bohr": r, "total_hartree": total, "delta_hartree": delta,
                       "relative_to_atoms": side})

    minimum = min(points, key=lambda point: point["total_hartree"])
    return {"schema_version": 1, "molecule": "H2", "particles": [1, 1],
            "execution_kind": "local-analytic-parity-blocks", "physical_device": False,
            "sampling": False, "basis": "one normalized Gaussian s primitive per H atom",
            "exponent_half_units": exponent_half_units, "exponent_bohr_minus_two": a,
            "isolated_h_hartree": atom, "two_isolated_h_hartree": threshold,
            "delta_convention": "E_total(H2) - 2 E(H)", "tolerance_hartree": TOLERANCE,
            "points": points, "sign_change_brackets_bohr": brackets,
            "grid_minimum": dict(minimum), "grid_well_depth_hartree": -minimum["delta_hartree"],
            "scope": "Fixed nuclei and finite basis. Grid minimum only, without interpolation."}


def _vibration_curvature(points):
    """Three-point second derivative of the total energy, including nuclear repulsion."""
    if len(points) < 3 or any(not isfinite(p[key]) for p in points
                              for key in ("distance_bohr", "total_hartree")):
        raise RuntimeError("Expected a finite binding curve with at least three points")
    y = [p["total_hartree"] for p in points]
    r = [p["distance_bohr"] for p in points]
    if r[0] <= 0 or any(b <= a for a, b in zip(r, r[1:])):
        raise RuntimeError("Expected strictly increasing positive distances")
    i = y.index(min(y))
    if i == 0 or i == len(y)-1 or y.count(y[i]) != 1:
        raise RuntimeError("A unique interior grid minimum is required")
    left_slope = (y[i]-y[i-1])/(r[i]-r[i-1])
    right_slope = (y[i+1]-y[i])/(r[i+1]-r[i])
    curvature = 2*(right_slope-left_slope)/(r[i+1]-r[i-1])
    if not isfinite(curvature) or curvature <= 0:
        raise RuntimeError("Expected a positive finite force constant")
    return r[i-1:i+2], y[i-1:i+2], curvature


def _check_masses(pair):
    if (type(pair) is not list or len(pair) != 2
            or any(type(m) not in (int, float) or not 1 <= m <= MAX_NUCLEAR_MASS for m in pair)):
        raise ValueError("Use two nuclear masses in [1, 1000000] electron masses per pair")


def nature_vibrational_shift(request: dict[str, Any]) -> dict[str, Any]:
    """Compare two mass pairs on one H2 curve. Use electron masses and exponent_half_units 1 or 2."""
    fields = {"schema_version", "exponent_half_units", "reference_masses_me", "comparison_masses_me"}
    if (type(request) is not dict or request.keys() != fields
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected a version 1 basis and two pairs of nuclear masses")
    for key in ("reference_masses_me", "comparison_masses_me"):
        _check_masses(request[key])

    curve = nature_binding_curve(request["exponent_half_units"])
    distances, energies, curvature = _vibration_curvature(curve["points"])

    def prediction(masses):
        a, b = masses
        reduced = a*b/(a+b)
        gap = sqrt(curvature/reduced)
        if not isfinite(gap) or gap <= 0:
            raise RuntimeError("Expected a positive finite level spacing")
        return {"masses_me": list(masses), "reduced_mass_me": reduced,
                "gap_hartree": gap, "zero_point_hartree": gap/2}

    ref = prediction(request["reference_masses_me"])
    cmp = prediction(request["comparison_masses_me"])
    return {"schema_version": 1, "molecule": "H2", "basis": curve["basis"],
            "exponent_half_units": curve["exponent_half_units"],
            "execution_kind": "local-harmonic-approximation", "physical_device": False, "sampling": False,
            "distances_bohr": distances, "total_energies_hartree": energies,
            "grid_minimum_bohr": distances[1], "curvature_hartree_per_bohr2": curvature,
            "reference": ref, "comparison": cmp,
            "gap_ratio": cmp["gap_hartree"]/ref["gap_hartree"],
            "shift_hartree": cmp["gap_hartree"]-ref["gap_hartree"],
            "scope": "Synthetic nuclear masses on a common, coarse H2 curve. Local harmonic estimate only. "
                     "No anharmonicity, finite-mass electronic corrections or measured spectrum."}


def _gap_values(row):
    gap, error = row["gap_hartree"], row["abs_error_hartree"]
    if type(gap) not in (int, float) or not MIN_GAP <= gap <= MAX_GAP:
        raise ValueError(f"Use a gap in [{MIN_GAP}, {MAX_GAP}] hartree")
    if type(error) not in (int, float) or not 0 <= error < gap:
        raise ValueError("Use 0 <= abs_error_hartree < gap_hartree")
    return Fraction(str(gap)), Fraction(str(error))


def _vibrational_gaps(rows):
    if type(rows) is not list or len(rows) != 3:
        raise ValueError("Supply exactly three assigned vibrational gaps")
    previous = -1
    for row in rows:
        if type(row) is not dict or row.keys() != {"lower_v", "gap_hartree", "abs_error_hartree"}:
            raise ValueError("Supply lower_v, gap_hartree and abs_error_hartree for each gap")
        v = row["lower_v"]
        if type(v) is not int or not previous < v <= MAX_LOWER_V:
            raise ValueError(f"Use strictly increasing integer lower_v values in [0, {MAX_LOWER_V}]")
        gap, error = _gap_values(row)
        yield v, gap - error, gap + error
        previous = v


def nature_anharmonicity(request: dict[str, Any]) -> dict[str, Any]:
    """Predict a third vibrational spacing from two earlier gaps in the same mode.

    Supply schema_version 1 and three v to v+1 gaps in ascending lower_v.
    See nature_capabilities anharmonicity.example. Compare constant spacing
    with E(v) = E(0) + a*v + b*v*(v-1) under closed absolute error bounds.
    The third gap tests the prediction and constrains b only after that test.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "gaps"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected a version 1 request with gaps")
    rows = list(_vibrational_gaps(request["gaps"]))
    (i, left, right), (j, low, high), (k, held_low, held_high) = rows

    def check(lo, hi):
        if lo > hi:
            return {"prediction_hartree": None, "compatible": False, "miss_hartree": None}
        miss = max(0, held_low - hi, lo - held_high)
        return {"prediction_hartree": [float(lo), float(hi)],
                "compatible": miss == 0, "miss_hartree": float(miss)}

    harmonic = check(max(left, low), min(right, high))
    # The weight of the first gap is negative when extrapolating beyond j.
    t = Fraction(k - j, j - i)
    lower = (1 + t)*low - t*right
    upper = (1 + t)*high - t*left
    quadratic = check(lower, upper)
    nominal = (lower + upper)/2
    coefficient = (low + high - left - right)/(4*(j - i))

    # At fixed b, every row defines a closed interval for a = gap(v) - 2*b*v.
    # Pairwise intersection of these intervals implies one common intercept.
    bounds = [((l2 - h1)/(2*(v2 - v1)), (h2 - l1)/(2*(v2 - v1)))
              for (v1, l1, h1), (v2, l2, h2) in combinations(rows, 2)]
    b_min = max(lo for lo, _ in bounds)
    b_max = min(hi for _, hi in bounds)
    if not quadratic["compatible"]:
        status = "neither_compatible"
    elif harmonic["compatible"]:
        status = "harmonic_compatible"
    else:
        status = "decreasing_spacing" if b_max < 0 else "increasing_spacing"
    quadratic.update(nominal_prediction_hartree=float(nominal),
                     nominal_residual_hartree=float((held_low + held_high)/2 - nominal),
                     nominal_coefficient_hartree=float(coefficient),
                     compatible_coefficient_hartree=[float(b_min), float(b_max)] if b_min <= b_max else None)
    data = {"schema_version": 1, "gaps": [dict(g) for g in request["gaps"]]}
    return {"schema_version": 1, "request": data, "input_sha256": digest(data),
            "execution_kind": "local-vibrational-spacing-check", "physical_device": False, "sampling": False,
            "status": status, "harmonic": harmonic, "quadratic": quadratic,
            "held_out": {"lower_v": k, "interval_hartree": [float(held_low), float(held_high)]},
            "scope": "One assigned mode. The first two gaps predict the third. Only positive spacings "
                     "are physical. These local models do not identify lines or establish dissociation."}


def _rotor_gap(row):
    """Return the J pair, central rotational constant and absolute bound in hartree."""
    if type(row) is not dict or row.keys() != {"lower_j", "upper_j", "gap_hartree", "abs_error_hartree"}:
        raise ValueError("Supply lower_j, upper_j, gap_hartree and abs_error_hartree for each gap")
    lo, hi = row["lower_j"], row["upper_j"]
    if type(lo) is not int or type(hi) is not int or not 0 <= lo < hi <= MAX_J:
        raise ValueError(f"Use integer levels 0 <= lower_j < upper_j <= {MAX_J}")
    gap, error = _gap_values(row)
    factor = hi*(hi+1) - lo*(lo+1)
    # Exact arithmetic on the parsed numbers' decimal representations preserves
    # a shared endpoint when the two gaps have different J factors.
    return (lo, hi), gap/factor, error/factor


def nature_rotational_distance(request: dict[str, Any]) -> dict[str, Any]:
    """Infer a rigid diatomic distance in bohr from assigned rotational gaps in hartree.

    See nature_capabilities rotation.example. Supply nuclear masses in electron masses.
    Absolute errors are hard bounds. Disjoint intervals identify a conflicting pair.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "masses_me", "gaps"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected a version 1 request with masses_me and gaps")
    masses, gaps = request["masses_me"], request["gaps"]
    _check_masses(masses)
    if type(gaps) is not list or not 1 <= len(gaps) <= MAX_GAPS:
        raise ValueError(f"Supply 1 to {MAX_GAPS} rotational gaps")
    a, b = (Fraction(str(m)) for m in masses)
    mu = a*b/(a+b)

    def distance(constant):
        return sqrt(float(1/(2*mu*constant)))

    def interval(low, high):
        # Distance decreases as the rotational constant increases.
        return {"constant_hartree": [float(low), float(high)],
                "distance_bohr": [distance(high), distance(low)]}

    pairs = set()
    results = []
    bounds = []
    for row in gaps:
        pair, center, error = _rotor_gap(row)
        if pair in pairs:
            raise ValueError("Supply each ordered level pair only once")
        pairs.add(pair)
        bounds.append((center-error, center+error))
        results.append({"lower_j": pair[0], "upper_j": pair[1],
                        "nominal_distance_bohr": distance(center),
                        **interval(center-error, center+error)})

    i = max(range(len(bounds)), key=lambda k: bounds[k][0])
    j = min(range(len(bounds)), key=lambda k: bounds[k][1])
    low, high = bounds[i][0], bounds[j][1]
    data = {"schema_version": 1, "masses_me": list(masses), "gaps": [dict(g) for g in gaps]}
    return {"schema_version": 1, "request": data, "input_sha256": digest(data),
            "execution_kind": "local-diatomic-rigid-rotor", "physical_device": False, "sampling": False,
            "reduced_mass_me": float(mu), "per_gap": results,
            "status": "compatible" if low <= high else "incompatible",
            "common": interval(low, high) if low <= high else None,
            "conflict_indices": [] if low <= high else [i, j],
            "constant_shortfall_hartree": float(max(0, low-high)),
            "scope": "Fixed masses and assigned levels in one rigid rotor. Closed absolute bounds. "
                     "Zero-based conflict indices. No line identification, intensities or distortion."}


def serve():
    """Expose local molecular calculations over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Qiskit Nature",
                     instructions="Compute H2 energies, binding, vibrational gaps and rigid-rotor distances locally.",
                     log_level="WARNING")

    async def nature_spectrum(request: dict[str, Any]) -> dict[str, Any]:
        """Map H2 with Jordan-Wigner and diagonalize its one-alpha one-beta sector."""
        return await runtime.execute("nature_spectrum", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (nature_capabilities, nature_example, nature_spectrum, nature_binding_curve,
               nature_vibrational_shift, nature_rotational_distance, nature_anharmonicity):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
