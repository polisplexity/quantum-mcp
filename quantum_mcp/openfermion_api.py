"""Spinful Hubbard dimer with analytic energies and occupation-basis verification."""

from importlib.metadata import PackageNotFoundError, version
from math import cos, exp, fsum, hypot, isfinite, log, pi, sin
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest

SDK = {"openfermion": "1.8.1", "numpy": "2.4.6", "scipy": "1.17.1", "cirq-core": "1.6.1"}
HOPPING = (0, 1, 2)
INTERACTION = (-4, -2, 0, 2, 4, 8)
SECTOR = (3, 6, 9, 12)
MAPPINGS = ("jordan_wigner", "bravyi_kitaev")
MODES = ("left_up", "left_down", "right_up", "right_down")
TOLERANCE = 1e-9
MAX_BETA = 1000
MAX_BETAS = 101
MAX_TIME = 1000
MAX_TIMES = 101


def _installed():
    found = {}
    for key in SDK:
        try:
            found[key] = version(key)
        except PackageNotFoundError:
            found[key] = None
    return found


def openfermion_capabilities() -> dict[str, Any]:
    """Describe two encodings of a four-mode dimer and the available couplings."""
    installed = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["openfermion_capabilities", "openfermion_example",
                           "openfermion_spectrum", "openfermion_gaps", "openfermion_thermal_occupancy",
                           "openfermion_pair_transport"],
            "transport": {"initial": "left_pair", "hbar": 1, "time_unit": "inverse_model_energy",
                          "time_range": [0, MAX_TIME], "max_points": MAX_TIMES,
                          "example": {"request": dict(openfermion_example(), interaction=0,
                                                      initial="left_pair", times=[0, pi/4, pi/2])}},
            "thermal": {"electron_count": 2, "spin_projection": "unrestricted", "state_count": 6,
                        "beta_unit": "inverse_model_energy", "beta_range": [0, MAX_BETA],
                        "max_points": MAX_BETAS,
                        "example": {"request": {"schema_version": 1, "model": "hubbard_dimer",
                                                "hopping": 0, "interaction": 4, "electron_count": 2,
                                                "energy_unit": "model", "betas": [0, log(2)/4, 1]}}},
            "execution": "local-only", "physical_device": False, "sampling": False,
            "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
            "mappings": list(MAPPINGS), "modes": list(MODES), "particles": [1, 1], "energy_unit": "model",
            "limits": {"hopping": list(HOPPING), "interaction": list(INTERACTION),
                       "absolute_tolerance": TOLERANCE, "worker_seconds": runtime.WORKER_SECONDS,
                       "concurrent_workers": runtime.MAX_WORKERS}}


def openfermion_example() -> dict[str, Any]:
    """Return a dimer with unit hopping and repulsive interaction."""
    return {"schema_version": 1, "model": "hubbard_dimer", "hopping": 1, "interaction": 4,
            "particles": [1, 1], "energy_unit": "model"}


def _validate(request):
    default = openfermion_example()
    if (type(request) is not dict or request.keys() != default.keys()
            or any(type(request[k]) is not int for k in ("schema_version", "hopping", "interaction"))
            or request["hopping"] not in HOPPING or request["interaction"] not in INTERACTION
            or any(request[k] != default[k] for k in ("schema_version", "model", "energy_unit"))
            or type(request["particles"]) is not list or request["particles"] != [1, 1]
            or any(type(n) is not int for n in request["particles"])):
        raise ValueError("Expected a version 1 Hubbard dimer, allowed couplings, [1,1] and model units")
    data = dict(request, particles=[1, 1])
    return {"request": data, "input_sha256": digest(data)}


def prepare(request):
    meta = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned openfermion-local extra")
    return meta


def reference(t, u):
    """Combine the analytic sectors for zero through four electrons."""
    gap = hypot(u, 4*t)
    sector = sorted([0., float(u), (u-gap)/2, (u+gap)/2])
    full = sorted(sector + [0., 0., 0., 2*u] + [-t, t, u-t, u+t]*2)
    occupancy = (1-u/gap)/2 if gap else None
    return sector, full, occupancy


def encode(name, n):
    if name == "jordan_wigner":
        return n
    if name != "bravyi_kitaev":
        raise ValueError("Unknown encoding")
    return (n & 10) | (((n >> 3) ^ (n >> 2)) & 1) << 2 | (n.bit_count() & 1)


def _check_words(terms, name, t, u):
    """Apply every Pauli word, including Y phases, to all occupation vectors."""
    if type(terms) is not dict or len(terms) > 11:
        raise RuntimeError("Unexpected Pauli expansion")
    for word, weight in terms.items():
        if (type(word) is not str or len(word) != 4 or any(c not in "IXYZ" for c in word)
                or type(weight) is not float or not isfinite(weight) or not 0 < abs(weight) <= 16):
            raise RuntimeError("Invalid Pauli term")
    for n in range(16):
        column = encode(name, n)
        actual = [0j]*16
        for word, weight in terms.items():
            row, value = column, weight
            for axis, mask in zip(word, (8, 4, 2, 1)):
                if axis in "XY":
                    row ^= mask
                if axis == "Y":
                    value *= 1j
                if axis in "YZ" and column & mask:
                    value *= -1
            actual[row] += value
        expected = [0]*16
        expected[column] = u*((n & 12 == 12) + (n & 3 == 3))
        # Hopping crosses the other spin's intermediate mode.
        for left, right, between in ((8, 2, 4), (4, 1, 2)):
            if bool(n & left) != bool(n & right):
                expected[encode(name, n ^ left ^ right)] = t if n & between else -t
        if actual != expected:
            raise RuntimeError("The Pauli expansion changes the signed Hubbard matrix")


def check_result(meta, result):
    data = meta["request"]
    t, u = data["hopping"], data["interaction"]
    fixed = {**meta, "versions": SDK, "execution_kind": "local-openfermion-spectrum",
             "physical_device": False, "sampling": False, "energy_unit": "model",
             "qubits": 4, "sector_indices": list(SECTOR)}
    spectra = {"sector_energies", "full_energies"}
    if (type(result) is not dict or result.keys() != fixed.keys() | spectra | {"mappings", "double_occupancy"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)
            or type(result["mappings"]) is not dict or set(result["mappings"]) != set(MAPPINGS)):
        raise RuntimeError("Unexpected OpenFermion model, sector or metadata")
    sector, full, probability = reference(t, u)
    observed = result["double_occupancy"]
    if ((probability is None and observed is not None)
            or (probability is not None and (type(observed) is not float or not 0 <= observed <= 1
                                           or abs(observed-probability) > TOLERANCE))):
        raise RuntimeError("Invalid ground state double occupancy")
    for name, mapped in result["mappings"].items():
        if (type(mapped) is not dict or mapped.keys() != spectra | {"pauli_terms", "sector_indices"}
                or digest(mapped["sector_indices"]) != digest([encode(name, n) for n in SECTOR])):
            raise RuntimeError("Invalid mapped occupation indices")
        _check_words(mapped["pauli_terms"], name, t, u)
    errors = []
    for obj in (result, *result["mappings"].values()):
        for key, expected in (("sector_energies", sector), ("full_energies", full)):
            values = obj[key]
            if (type(values) is not list or len(values) != len(expected)
                    or not all(type(v) is float and isfinite(v) for v in values) or values != sorted(values)):
                raise RuntimeError("Invalid energy levels")
            errors.extend(abs(a-b) for a, b in zip(values, expected))
    if max(errors) > TOLERANCE:
        raise RuntimeError("Dimer spectrum differs from the analytic solution")
    return {**result, "mode_order": list(MODES), "mode_zero": "most significant bit",
            "max_abs_error": max(errors), "tolerance": TOLERANCE,
            "operator_sha256": digest({k: obj["pauli_terms"] for k, obj in result["mappings"].items()})}


def openfermion_spectrum(request: dict[str, Any]) -> dict[str, Any]:
    """Compare the occupation, Jordan-Wigner and Bravyi-Kitaev spectra."""
    return runtime.execute_sync("openfermion_spectrum", request)


def openfermion_gaps(request: dict[str, Any]) -> dict[str, Any]:
    """Compare the spin and charge gaps at half filling in the local two-site Hubbard model."""
    meta = _validate(request)
    t, u = meta["request"]["hopping"], meta["request"]["interaction"]
    # The singly occupied and single-hole sectors each have a bonding level.
    one, three = float(-t), float(u - t)
    # One up and one down includes the lowest singlet and the M_s=0 triplet.
    # Parallel spins are blocked from hopping, with zero interaction energy.
    levels, _, _ = reference(t, u)
    two, triplet = levels[0], 0.0
    # Count both parallel states as well as the four states in the M_s=0 block.
    multiplicity = sum(e == two for e in levels) + 2 * (triplet == two)
    spin = triplet - two
    charge = three + one - 2*two
    lower = "equal" if abs(spin-charge) <= TOLERANCE else ("spin" if spin < charge else "charge")
    return {**meta, "execution_kind": "local-analytic-hubbard-sectors",
            "physical_device": False, "sampling": False, "energy_unit": "model",
            "ground_energies": {"N1": one, "N2": two, "N3": three},
            "n2_ground_degeneracy": multiplicity, "n2_triplet_energy": triplet,
            "spin_gap": spin, "charge_gap": charge, "lower_gap": lower,
            "tolerance": TOLERANCE}


def openfermion_thermal_occupancy(request: dict[str, Any]) -> dict[str, Any]:
    """Return the chance that two electrons share a site at each inverse temperature.

    Use the thermal example from openfermion_capabilities. Include all six two-electron
    states, with no fixed spin projection. Beta zero denotes infinite temperature.
    """
    keys = {"schema_version", "model", "hopping", "interaction", "electron_count", "energy_unit", "betas"}
    if (type(request) is not dict or request.keys() != keys
            or any(type(request[k]) is not int for k in ("schema_version", "hopping", "interaction",
                                                         "electron_count"))
            or request["schema_version"] != 1 or request["model"] != "hubbard_dimer"
            or request["hopping"] not in HOPPING or request["interaction"] not in INTERACTION
            or request["electron_count"] != 2 or request["energy_unit"] != "model"):
        raise ValueError("Expected a version 1 Hubbard dimer with allowed couplings and two electrons")
    betas = request["betas"]
    if (type(betas) is not list or not 1 <= len(betas) <= MAX_BETAS
            or any(type(b) not in (int, float) or not 0 <= b <= MAX_BETA for b in betas)):
        raise ValueError(f"Expected 1 to {MAX_BETAS} inverse temperatures in [0, {MAX_BETA}]")

    u = request["interaction"]
    levels, _, occupancy = reference(request["hopping"], u)
    low, high = levels[0], levels[-1]
    # The two mixed singlets have complementary double-occupancy weights.
    # When all levels coincide only their sum matters in a canonical mixture.
    p = 0.5 if occupancy is None else occupancy
    series = []
    for beta in betas:
        # Shift by the lowest energy. Its weight is one even for strong attraction.
        upper = exp(-beta*(high-low))
        # The other singlet (energy U) has both electrons on the same site.
        # Each of the three triplets (energy zero) has one electron per site.
        # Compute both contributions directly to preserve rare probabilities.
        same = fsum((p, (1-p)*upper, exp(-beta*(u-low))))
        apart = fsum((1-p, p*upper, 3*exp(beta*low)))
        total = same + apart
        series.append({"beta": beta, "same_site_probability": same/total,
                       "separate_sites_probability": apart/total})

    data = dict(request, betas=list(betas))
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-canonical-hubbard",
            "physical_device": False, "sampling": False, "energy_unit": "model",
            "beta_unit": "inverse_model_energy", "ensemble": "canonical", "electron_count": 2,
            "spin_projection": "unrestricted", "state_count": 6, "series": series}


def _pair_probabilities(hopping: int, u: int, time: float) -> tuple[float, float, float]:
    """Evolve the even and odd superpositions of the two paired configurations."""
    if hopping == 0 or time == 0:
        return 1.0, 0.0, 0.0
    gap = hypot(u, 4*hopping)
    x, y = gap*time/2, u*time/2
    # After removing a common phase, the odd pair evolves as exp(-iy).
    # The even pair mixes only with the separated spin singlet.
    sx, sy = sin(x), sin(y)
    even_imag = -(u/gap)*sx
    split = 0.5*((4*hopping/gap)*sx)**2
    # Half-angle products preserve the tiny transfer at early times.
    a, b = (x+y)/2, (x-y)/2
    left = (cos(a)*cos(b))**2 + ((even_imag-sy)/2)**2
    right_imag = (even_imag+sy)/2
    if x < 1e-3:
        # y/2 times sinc(y)-sinc(x), with x²-y² = 4*hopping²*time².
        right_imag = y*(hopping*time)**2/3 * (1-(x*x+y*y)/20)
    right = (sin(a)*sin(b))**2 + right_imag**2
    total = fsum((left, split, right))
    return left/total, split/total, right/total


def openfermion_pair_transport(request: dict[str, Any]) -> dict[str, Any]:
    """Track two electrons prepared together on the left of an isolated Hubbard dimer.

    See transport.example in openfermion_capabilities. Times are in inverse
    model energy units with hbar = 1. Each row starts from the same preparation.
    """
    if type(request) is not dict or request.get("initial") != "left_pair":
        raise ValueError("Prepare the two electrons together with initial=left_pair")
    times = request.get("times")
    if (type(times) is not list or not 1 <= len(times) <= MAX_TIMES
            or any(type(t) not in (int, float) or not 0 <= t <= MAX_TIME for t in times)):
        raise ValueError(f"Expected 1 to {MAX_TIMES} times in [0, {MAX_TIME}]")
    base = _validate({k: v for k, v in request.items() if k not in ("initial", "times")})
    data = dict(base["request"], initial="left_pair", times=list(times))
    series = []
    for time in times:
        left, split, right = _pair_probabilities(data["hopping"], data["interaction"], time)
        series.append({"time": time, "left_pair_probability": left,
                       "split_probability": split, "right_pair_probability": right})
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-coherent-hubbard",
            "physical_device": False, "sampling": False, "energy_unit": "model",
            "time_unit": "inverse_model_energy", "hbar": 1, "series": series}


def serve():
    """Expose the dimer experiment over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · OpenFermion",
                     instructions="Explore Hubbard dimer spectra, gaps, thermal occupancy and pair transport locally.",
                     log_level="WARNING")

    async def openfermion_spectrum(request: dict[str, Any]) -> dict[str, Any]:
        """Return the full and spin-sector spectra with both Pauli expansions."""
        return await runtime.execute("openfermion_spectrum", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (openfermion_capabilities, openfermion_example, openfermion_spectrum, openfermion_gaps,
               openfermion_thermal_occupancy, openfermion_pair_transport):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
