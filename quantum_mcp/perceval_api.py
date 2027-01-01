"""Local single-photon interferometry and two-photon interference."""

from fractions import Fraction
from importlib.metadata import distributions
from math import atan2, cos, exp, hypot, isfinite, log, log1p, pi, sin, tau
import os
from pathlib import Path
import sys
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest


ENV = "QUANTUM_MCP_PERCEVAL_ENV"
SDK = {"perceval-quandela": "1.3.2", "exqalibur": "1.4.2", "protobuf": "7.34.1", "numpy": "2.4.6"}
LABELS = ("20", "11", "02")
SHOTS = 4096
MAX_PHASES = 129
_SOURCE_COUNTS = (1, 2, 4, 8, 16, 32, 64)
_DELAY_PS = {"fs": .001, "ps": 1., "ns": 1000.}


def _environment():
    """Only the operator can select the trusted native environment."""
    root = Path(os.environ.get(ENV, ""))
    minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    config = root / "pyvenv.cfg"
    site = root / ("Lib" if os.name == "nt" else f"lib/python{minor}") / "site-packages"
    if not root.is_absolute() or not config.is_file() or not site.is_dir():
        return None, {}
    if not any(line.startswith(f"version = {minor}.") for line in config.read_text(encoding="utf8").splitlines()):
        return None, {}
    found = {}
    for dist in distributions(path=[str(site)]):
        name = dist.metadata["Name"].lower().replace("_", "-")
        if name in SDK:
            if name in found:
                return None, {}
            found[name] = dist.version
    return site.resolve(), found


def require_native_site():
    site, found = _environment()
    if site is None or found != SDK:
        raise RuntimeError(f"Set {ENV} to the separate pinned Perceval environment")
    return str(site)


def perceval_capabilities() -> dict[str, Any]:
    """Describe the local two-mode circuit, input occupations and output filters."""
    _, installed = _environment()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["perceval_capabilities", "perceval_example", "perceval_simulate",
                       "perceval_overlap", "perceval_interferometer", "perceval_visibility",
                       "perceval_phase", "perceval_coherence", "perceval_hbt",
                       "perceval_heralding", "perceval_heralded_hbt", "perceval_multiplex",
                       "perceval_herald_detector"],
        "herald_detector": {
            "requires_native_sdk": False, "sampling": False,
            "pair_order": [0, 1, 2], "weight_range": [0, 1_000_000], "herald_efficiency": [0, 1],
            "example": {"schema_version": 1, "pair_weights": [7, 2, 1], "herald_efficiency": .5}},
        "multiplex": {
            "requires_native_sdk": False, "sampling": False,
            "source_probability": [0, 1], "stage_transmission": [0, 1],
            "allowed_source_counts": list(_SOURCE_COUNTS),
            "example": {"schema_version": 1, "source_probability": .25, "stage_transmission": .8,
                        "source_counts": [1, 2, 4, 8, 16]}},
        "heralded_hbt": {
            "requires_native_sdk": False, "sampling": False, "confidence": .95,
            "pulses": [1, 1_000_000], "bit_order": ["herald", "a", "b"],
            "change_status": ["lower", "higher", "inconclusive", "no_herald", "no_reference"],
            "example": {"schema_version": 1, "pulses": 100000,
                        "click_counts": {"000": 90000, "001": 0, "010": 0, "011": 0,
                                         "100": 6100, "101": 1900, "110": 1900, "111": 100}}},
        "heralding": {"requires_native_sdk": False, "sampling": False, "confidence": .95,
                      "pulses_per_setting": [1, 1_000_000], "bit_order": ["a", "b"],
                      "status": ["excess", "deficit", "inconclusive", "no_trigger", "no_control"],
                      "example": {"schema_version": 1,
                                  "prompt": {"pulses": 10000,
                                             "click_counts": {"00": 8200, "01": 800, "10": 200, "11": 800}},
                                  "shifted": {"pulses": 10000,
                                              "click_counts": {"00": 7560, "01": 1440, "10": 840, "11": 160}}}},
        "hbt": {"requires_native_sdk": False, "sampling": False, "confidence": .95,
                "pulses": [1, 1_000_000], "bit_order": ["a", "b"],
                "status": ["anticorrelated", "excess", "inconclusive", "no_reference"],
                "example": {"schema_version": 1, "pulses": 10000,
                            "click_counts": {"00": 6100, "01": 1900, "10": 1900, "11": 100}}},
        "coherence": {"requires_native_sdk": False, "sampling": False, "confidence": .95,
                      "delay_units": list(_DELAY_PS), "scan_length": [3, 65], "time_unit": "ps",
                      "status": ["resolved", "no_resolved_decay", "insufficient_signal", "incompatible_scan"],
                      "example": {"schema_version": 1, "input": [1, 0], "delay_unit": "ps",
                                  "scan": [{"delay": t, "zero_counts": {"10": k, "01": 100000-k},
                                            "quarter_counts": {"10": 50000, "01": 50000}}
                                           for t, k in enumerate((90000, 74261, 64715, 58925))]}},
        "phase": {"requires_native_sdk": False, "sampling": False, "confidence": .95,
                  "offsets_rad": [0., pi/2], "phase_mode": 0, "trials_per_setting": [1, 1_000_000],
                  "status": ["resolved", "insufficient_contrast", "incompatible_counts"],
                  "example": {"schema_version": 1, "input": [1, 0],
                              "zero_counts": {"10": 500, "01": 500},
                              "quarter_counts": {"10": 0, "01": 1000}}},
        "visibility": {"requires_native_sdk": False, "sampling": False, "confidence": .95,
                       "trials_per_setting": [1, 1_000_000],
                       "status": ["dip_detected", "excess_detected", "inconclusive", "no_reference"],
                       "example": {"schema_version": 1,
                                   "zero_delay": {"coincidences": 10, "trials": 100},
                                   "delayed": {"coincidences": 50, "trials": 100}}},
        "interferometer": {"input": [[1, 0], [0, 1]], "outputs": ["10", "01"], "photons": 1,
                           "splitters": ["BS.H", "BS.H"], "phase_mode": 0,
                           "phase_range_rad": [-tau, tau], "phase_count": [1, MAX_PHASES],
                           "sampling": False, "requires_native_sdk": False,
                           "example": {"schema_version": 1, "input": [1, 0],
                                       "phases_rad": [0, pi/2, pi, tau]}},
        "analytic_overlap": {"input": [1, 1], "reflectivity": [0, 1], "overlap_squared": [0, 1],
                             "sampling": False, "requires_native_sdk": False},
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "physical_device": False, "sampling": True,
        "modes": 2, "photons": 2, "outputs": list(LABELS),
        "postselect": {"split": ["11"], "bunched": ["20", "02"]},
        "limits": {"input": [[1, 1], [2, 0], [0, 2]], "reflectivity": [0, 1], "seed": [1, 65535],
                   "shots": SHOTS, "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def perceval_example() -> dict[str, Any]:
    """Return a balanced Hong-Ou-Mandel experiment selecting coincidences."""
    return {"schema_version": 1, "input": [1, 1], "reflectivity": 0.5,
            "postselect": "split", "seed": 812, "shots": SHOTS}


def prepare(request):
    keys = {"schema_version", "input", "reflectivity", "postselect", "seed", "shots"}
    if type(request) is not dict or request.keys() != keys:
        raise ValueError("Expected schema_version, input, reflectivity, postselect, seed and shots")
    if (any(type(request[k]) is not int for k in ("schema_version", "shots", "seed"))
            or request["schema_version"] != 1 or request["shots"] != SHOTS
            or not 1 <= request["seed"] <= 65535):
        raise ValueError("Expected version 1, 4096 shots and integer seed in 1..65535")
    photons = request["input"]
    if (type(photons) is not list or len(photons) != 2
            or any(type(n) is not int or not 0 <= n <= 2 for n in photons) or sum(photons) != 2):
        raise ValueError("Expected two photons across exactly two modes")
    r = request["reflectivity"]
    if type(r) not in (int, float) or not 0 <= r <= 1 or request["postselect"] not in ("split", "bunched"):
        raise ValueError("Expected reflectivity in [0,1] and postselect split or bunched")
    data = {**request, "input": photons.copy()}
    require_native_site()
    return {"request": data, "input_sha256": digest(data)}


def reference(request):
    """Analytic lossless splitter probabilities in occupation order 20, 11, 02."""
    r = float(request["reflectivity"])
    t = 1 - r
    if request["input"] == [1, 1]:
        values = (2*r*t, (2*r-1)**2, 2*r*t)
    elif request["input"] == [2, 0]:
        values = (r*r, 2*r*t, t*t)
    else:
        values = (t*t, 2*r*t, r*r)
    return dict(zip(LABELS, values))


def check_result(metadata, result):
    fixed = {**metadata, "versions": SDK, "execution_kind": "local-perceval", "modes": 2,
             "physical_device": False, "sampling": True, "backend": "Naive", "splitter": "BS.Rx"}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"counts", "probabilities"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched photonic receipt")
    counts, probabilities = result["counts"], result["probabilities"]
    if (any(type(row) is not dict or row.keys() != set(LABELS) for row in (counts, probabilities))
            or any(type(v) is not int or v < 0 for v in counts.values()) or sum(counts.values()) != SHOTS
            or any(type(v) is not float or not isfinite(v) or not 0 <= v <= 1 for v in probabilities.values())):
        raise RuntimeError("Invalid photon outcomes")
    data = metadata["request"]
    expected = reference(data)
    error = max(abs(expected[k] - probabilities[k]) for k in LABELS)
    sample_error = max(abs(counts[k]/SHOTS - expected[k]) for k in LABELS)
    if error > 1e-12 or sample_error > 0.05 or any(counts[k] and expected[k] == 0 for k in LABELS):
        raise RuntimeError("Photon outcomes failed analytic verification")
    keep = {"11"} if data["postselect"] == "split" else {"20", "02"}
    selected = {k: counts[k] if k in keep else 0 for k in LABELS}
    accepted = sum(selected.values())
    mass = sum(expected[k] for k in keep)
    return {**result, "reference": expected, "max_abs_error": error, "max_frequency_error": sample_error,
            "accepted": accepted, "rejected": SHOTS - accepted, "acceptance_probability": mass,
            "conditional_counts": selected,
            "conditional": {k: expected[k]/mass if k in keep else 0.0 for k in LABELS} if mass else None,
            "observed_conditional": {k: selected[k]/accepted for k in LABELS} if accepted else None}


def perceval_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Simulate two indistinguishable photons and filter the original events."""
    return runtime.execute_sync("perceval_simulate", request)


def perceval_overlap(request: dict[str, Any]) -> dict[str, Any]:
    """Predict split and bunched probabilities for one photon per input.

    Set reflectivity and overlap_squared in [0, 1]. The latter is the squared
    magnitude of the inner product of the normalized internal photon states.
    Zero means distinguishable, one means indistinguishable. No sampling.
    """
    if (type(request) is not dict or request.keys() != {"reflectivity", "overlap_squared"}
            or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in request.values())):
        raise ValueError("Expected only reflectivity and overlap_squared as numbers in [0, 1]")
    data = request.copy()
    r, x = float(data["reflectivity"]), float(data["overlap_squared"])
    t = 1 - r
    # Unresolved internal states give an incoherent mixture of the interfering
    # and orthogonal components. Add nonnegative terms near the balanced dip.
    ideal = reference({"input": [1, 1], "reflectivity": r})["11"]
    distinguishable = r*r + t*t
    split = ideal + 2*r*t*(1-x)
    same_port = r*t*(1+x)
    return {"request": data, "input_sha256": digest(data),
            "execution_kind": "local-analytic-two-photon", "sampling": False,
            "physical_device": False, "input": [1, 1], "splitter": "BS.Rx",
            "probabilities": {"20": same_port, "11": split, "02": same_port},
            "distinguishable_coincidence": distinguishable,
            "indistinguishable_coincidence": ideal,
            "relative_coincidence_drop": 2*r*t*x / distinguishable}


def _coincidence_lower(k, n, *, tails=4):
    """Invert a binomial Chernoff tail with budget 0.05/tails."""
    if k == 0:
        return 0.
    threshold = log(20*tails)
    if k == n:
        return exp(-threshold/n)
    # n * KL(k/n || q) decreases from infinity to zero for 0 < q <= k/n.
    # Return the outside end of the bracket for a conservative lower limit.
    p = k/n
    left, right = 0., p
    for _ in range(64):
        q = (left + right)/2
        if q == left or q == right:
            break
        deviance = k*log1p((p-q)/q) + (n-k)*log1p((q-p)/(1-q))
        if deviance > threshold:
            left = q
        else:
            right = q
    return left


def _coincidence_sample(sample, name):
    if type(sample) is not dict or sample.keys() != {"coincidences", "trials"}:
        raise ValueError(f"{name} requires coincidences and trials")
    k, n = sample["coincidences"], sample["trials"]
    if type(n) is not int or not 1 <= n <= 1_000_000:
        raise ValueError(f"{name}.trials must be an integer from 1 to 1000000")
    if type(k) is not int or not 0 <= k <= n:
        raise ValueError(f"{name}.coincidences must be an integer from 0 to trials")
    return {"estimate": k/n, "low": _coincidence_lower(k, n),
            "high": 1 - _coincidence_lower(n-k, n)}


def perceval_visibility(request: dict[str, Any]) -> dict[str, Any]:
    """Does a zero-delay dip survive counting uncertainty?

    Use visibility.example from perceval_capabilities. Supply coincidence
    counts and all pair trials before filtering for zero_delay and delayed.
    Each setting needs independent Bernoulli trials with a fixed sample size.
    Visibility is one minus the ratio of coincidence rates. A negative value
    means an excess. Zero delayed coincidences give no_reference and null
    visibility bounds. The result does not infer photon overlap or remove
    background, loss or drift.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "zero_delay", "delayed"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected exactly schema_version 1, zero_delay and delayed")
    zero = _coincidence_sample(request["zero_delay"], "zero_delay")
    ref = _coincidence_sample(request["delayed"], "delayed")
    a, b = request["zero_delay"].copy(), request["delayed"].copy()
    data = {"schema_version": 1, "zero_delay": a, "delayed": b}
    visibility = low = high = None
    status = "no_reference"
    if b["coincidences"]:
        # Cross-multiply before division to preserve tiny signed differences.
        baseline = b["coincidences"] * a["trials"]
        visibility = (baseline - a["coincidences"] * b["trials"]) / baseline
        low = 1 - zero["high"]/ref["low"]
        high = 1 - zero["low"]/ref["high"]
        status = "dip_detected" if low > 0 else "excess_detected" if high < 0 else "inconclusive"
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-count-analysis",
            "physical_device": False, "sampling": False, "confidence": .95,
            "method": "simultaneous binomial Chernoff bounds",
            "rates": {"zero_delay": zero, "delayed": ref}, "visibility": visibility,
            "lower_bound": low, "upper_bound": high, "status": status,
            "assumptions": "Independent trials, fixed totals and stable optics, no postselection",
            "background_corrected": False}


_AB = ("00", "01", "10", "11")
_HAB = tuple(h + ab for h in ("0", "1") for ab in _AB)


def _click_histogram(table, name, *, labels=_AB):
    if type(table) is not dict or table.keys() != {"pulses", "click_counts"}:
        raise ValueError(f"{name} requires pulses and click_counts")
    n, counts = table["pulses"], table["click_counts"]
    if type(n) is not int or not 1 <= n <= 1_000_000:
        raise ValueError("pulses must be an integer from 1 to 1000000")
    if (type(counts) is not dict or counts.keys() != set(labels)
            or any(type(k) is not int or not 0 <= k <= n for k in counts.values())
            or sum(counts.values()) != n):
        raise ValueError(f"click_counts needs integer counts {', '.join(labels)} summing to pulses")
    return {"pulses": n, "click_counts": counts.copy()}


def _herald_rate(table, single):
    counts = table["click_counts"]
    c = counts["11"]
    n = counts[single] + c
    # Conditional on n triggers, the coincidence count is binomial. Four
    # conditional probabilities get two tails each, including both arms.
    return {"triggers": n, "coincidences": c, "estimate": c/n if n else None,
            "low": _coincidence_lower(c, n, tails=8) if n else None,
            "high": 1 - _coincidence_lower(n-c, n, tails=8) if n else None}


def _herald_contrast(prompt, shifted, single):
    signal = _herald_rate(prompt, single)
    control = _herald_rate(shifted, single)
    n, m = signal["triggers"], control["triggers"]
    excess = low = high = None
    if not n:
        status = "no_trigger"
    elif not m:
        status = "no_control"
    else:
        # Use exact integer products before subtraction, even near equality.
        excess = (signal["coincidences"]*m - control["coincidences"]*n)/(n*m)
        low = signal["low"] - control["high"]
        high = signal["high"] - control["low"]
        status = "excess" if low > 1e-12 else "deficit" if high < -1e-12 else "inconclusive"
    return {"prompt": signal, "shifted": control, "status": status,
            "excess": excess, "lower_bound": low, "upper_bound": high}


def perceval_heralding(request: dict[str, Any]) -> dict[str, Any]:
    """How often does a click in one arm predict a click in the other?

    Use heralding.example from perceval_capabilities. Include all 00, 01,
    10 and 11 outcomes (A first) for synchronized pulses and a matched
    time-shifted control with unrelated partners. Each setting requires
    independent pulse pairs, fixed trials and stable detectors. Report
    P(B|A) and P(A|B) separately, with simultaneous 95% bounds on both
    raw probabilities and signed differences from the control. These are
    click statistics, not a calibration of either detector.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "prompt", "shifted"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected exactly schema_version 1, prompt and shifted")
    prompt = _click_histogram(request["prompt"], "prompt")
    shifted = _click_histogram(request["shifted"], "shifted")
    data = {"schema_version": 1, "prompt": prompt, "shifted": shifted}
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-count-analysis",
            "physical_device": False, "sampling": False, "confidence": .95,
            "method": "simultaneous conditional binomial Chernoff bounds",
            "b_given_a": _herald_contrast(prompt, shifted, "10"),
            "a_given_b": _herald_contrast(prompt, shifted, "01"),
            "assumptions": "Independent trials within each setting, stable matched gates, unrelated shifted partners",
            "detector_calibrated": False, "loss_corrected": False, "control_verified": False}


def _hbt_summary(counts, n, *, tails):
    both = counts["11"]
    a, b = counts["10"] + both, counts["01"] + both

    def rate(k):
        return {"estimate": k/n, "low": _coincidence_lower(k, n, tails=tails),
                "high": 1 - _coincidence_lower(n-k, n, tails=tails)}

    left, right, joint = rate(a), rate(b), rate(both)
    ratio = low = high = None
    status = "no_reference"
    if a and b:
        ratio = n*both/(a*b)
        low = joint["low"] / (left["high"] * right["high"])
        # P(AB) <= min(P(A), P(B)) also caps the ratio for sparse data.
        high = min(joint["high"] / (left["low"] * right["low"]),
                   1 / max(left["low"], right["low"]))
        status = "anticorrelated" if high < 1 else "excess" if low > 1 else "inconclusive"
    return {"rates": {"a": left, "b": right, "both": joint},
            "expected_if_independent": a*b/n, "click_ratio": ratio,
            "lower_bound": low, "upper_bound": high, "status": status}


def perceval_hbt(request: dict[str, Any]) -> dict[str, Any]:
    """Are two detectors less likely to click together than under independence?

    Use hbt.example from perceval_capabilities. Include all pulses, even
    those without clicks. Each label gives one bit for A then one for B.
    For fixed independent pulses with stable statistics, compare the 95%
    interval for P(AB)/(P(A) P(B)) with one. A silent detector yields no
    reference. This raw click ratio alone cannot establish photon purity.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "pulses", "click_counts"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected exactly schema_version 1, pulses and click_counts")
    table = _click_histogram({"pulses": request["pulses"], "click_counts": request["click_counts"]}, "request")
    data = {"schema_version": 1, **table}
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-count-analysis",
            "physical_device": False, "sampling": False, "confidence": .95,
            "method": "simultaneous binomial Chernoff bounds",
            **_hbt_summary(table["click_counts"], table["pulses"], tails=6),
            "assumptions": "Fixed total, independent pulses, stable click probabilities, no selection",
            "observable": "same-pulse threshold clicks", "background_corrected": False}


def perceval_herald_detector(request: dict[str, Any]) -> dict[str, Any]:
    """Compare two ways to accept a pulse from a source of photon pairs.

    Pass herald_detector.example from perceval_capabilities. Supply relative
    weights for zero, one and two emitted pairs and a detection efficiency.
    A threshold detector accepts any click. A number-resolving detector
    accepts exactly one detected photon. The signal arm is lossless.
    This is a forward model, not an inference from measured clicks.
    """
    keys = {"schema_version", "pair_weights", "herald_efficiency"}
    if (type(request) is not dict or request.keys() != keys
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, pair_weights and herald_efficiency")
    weights = request["pair_weights"]
    if (type(weights) is not list or len(weights) != 3
            or any(type(w) is not int or not 0 <= w <= 1_000_000 for w in weights)
            or not sum(weights)):
        raise ValueError("Supply three integer weights in [0, 1000000] with positive sum")
    efficiency = request["herald_efficiency"]
    if type(efficiency) not in (int, float) or not 0 <= efficiency <= 1:
        raise ValueError("Expected herald_efficiency in [0, 1]")

    eta = Fraction(str(efficiency))
    # One detected photon may also come from two pairs with one missed herald.
    one = Fraction(weights[1], sum(weights)) * eta
    two = Fraction(weights[2], sum(weights))
    missed_one = two * 2 * eta * (1 - eta)
    detected_both = two * eta * eta

    def policy(doubles):
        accepted = one + doubles
        return {"status": "defined" if accepted else "no_herald",
                "accepted_per_pulse": float(accepted),
                "single_per_pulse": float(one), "double_per_pulse": float(doubles),
                "single_given_accepted": float(one / accepted) if accepted else None,
                "double_given_accepted": float(doubles / accepted) if accepted else None}

    any_click = one + missed_one + detected_both
    exactly_one = one + missed_one
    gain = one / exactly_one - one / any_click if exactly_one else None
    data = {**request, "pair_weights": list(weights)}
    return {"request": data, "input_sha256": digest(data), "schema_version": 1,
            "execution_kind": "local-analytic-herald-detector", "physical_device": False, "sampling": False,
            "assumptions": "Zero to two pairs, independent herald loss, no dark counts, ideal signal arm",
            "threshold": policy(missed_one + detected_both), "exactly_one": policy(missed_one),
            "two_detected_per_pulse": float(detected_both),
            "single_fraction_gain": float(gain) if gain is not None else None}


def perceval_multiplex(request: dict[str, Any]) -> dict[str, Any]:
    """Choose a source count for maximum single-photon delivery per pulse.

    Use multiplex.example from perceval_capabilities. For each size of a
    balanced binary selector, route one photon if any source succeeds.
    Assume independent identical zero-or-one photon sources, perfect heralds
    and equal power transmission at every stage. Supply probabilities, not
    detector counts. Analytic model only, with no sampling or hardware.
    """
    keys = {"schema_version", "source_probability", "stage_transmission", "source_counts"}
    if (type(request) is not dict or request.keys() != keys
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, source_probability, stage_transmission and source_counts")
    counts = request["source_counts"]
    if (type(counts) is not list or not 1 <= len(counts) <= len(_SOURCE_COUNTS)
            or any(type(n) is not int or n not in _SOURCE_COUNTS for n in counts)
            or len(set(counts)) != len(counts)):
        raise ValueError("Supply distinct source counts from 1, 2, 4, 8, 16, 32 and 64")
    for key in ("source_probability", "stage_transmission"):
        if type(request[key]) not in (int, float) or not 0 <= request[key] <= 1:
            raise ValueError(f"Expected {key} as a probability in [0, 1]")

    # Compare before rounding. Two near-certain probabilities can both print as 1.
    p = Fraction(str(request["source_probability"]))
    t = Fraction(str(request["stage_transmission"]))
    scores, rows = {}, []
    for n in counts:
        stages = n.bit_length() - 1
        empty = (1 - p) ** n
        available = 1 - empty
        transmission = t ** stages
        delivered = available * transmission
        scores[n] = delivered
        rows.append({"sources": n, "stages": stages, "no_herald_probability": float(empty),
                     "any_herald_probability": float(available), "path_transmission": float(transmission),
                     "routing_loss_probability": float(available - delivered),
                     "delivery_probability": float(delivered),
                     "difference_from_single": float(delivered - p)})

    best = max(scores.values())
    optimal = sorted(n for n in counts if scores[n] == best)
    data = {**request, "source_counts": list(counts)}
    return {"request": data, "input_sha256": digest(data), "schema_version": 1,
            "execution_kind": "local-analytic-multiplexing", "physical_device": False, "sampling": False,
            "assumptions": "Independent identical single-photon trials, perfect heralds, one balanced path",
            "candidates": rows, "optimal_sources": optimal, "fewest_optimal_sources": optimal[0],
            "best_delivery_probability": float(best), "improves_on_single": best > p}


def perceval_heralded_hbt(request: dict[str, Any]) -> dict[str, Any]:
    """Does selecting pulses by a third detector change the coincidence ratio?

    Use heralded_hbt.example from perceval_capabilities. Supply all eight
    threshold click counts in H,A,B order, including 000 and 100. Compare
    P(AB)/(P(A) P(B)) over all pulses and within H=1. The signed change
    is selected minus overall. Simultaneous 95% bounds allow the two
    samples to overlap. Use independent pulses, fixed gates and a fixed
    total. The result describes click statistics only.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "pulses", "click_counts"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected exactly schema_version 1, pulses and click_counts")
    table = _click_histogram({"pulses": request["pulses"], "click_counts": request["click_counts"]},
                             "request", labels=_HAB)
    data = {"schema_version": 1, **table}
    counts = table["click_counts"]
    joint = {ab: counts["0"+ab] + counts["1"+ab] for ab in _AB}
    selected = {ab: counts["1"+ab] for ab in _AB}
    n, h = table["pulses"], sum(selected.values())

    # Conditional on h, the selected pulses give three binomial margins.
    # The union bound for both groups does not require independent groups.
    overall = _hbt_summary(joint, n, tails=12)
    heralded = _hbt_summary(selected, h, tails=12) if h else None
    delta = low = high = None
    if not h:
        status = "no_herald"
    elif heralded["click_ratio"] is None:
        status = "no_reference"
    else:
        # Subtract the two rational estimates before converting to float.
        def denominator(row):
            return (row["10"] + row["11"]) * (row["01"] + row["11"])

        d, e = denominator(joint), denominator(selected)
        delta = (h*selected["11"]*d - n*joint["11"]*e)/(d*e)
        low = heralded["lower_bound"] - overall["upper_bound"]
        high = heralded["upper_bound"] - overall["lower_bound"]
        status = "lower" if high < -1e-12 else "higher" if low > 1e-12 else "inconclusive"
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-count-analysis",
            "physical_device": False, "sampling": False, "confidence": .95,
            "method": "simultaneous binomial Chernoff bounds over both groups",
            "bit_order": ["herald", "a", "b"], "heralds": h, "excluded": n-h,
            "overall": {"pulses": n, "click_counts": joint, **overall},
            "heralded": {"pulses": h, "click_counts": selected, **heralded} if h else None,
            "change": {"selected_minus_overall": delta, "lower_bound": low, "upper_bound": high,
                       "status": status},
            "assumptions": "Fixed total, independent pulses, stable gates and click probabilities",
            "observable": "same-pulse threshold clicks", "background_corrected": False}


def _phase_component(counts, key, positive, settings=1):
    if type(counts) is not dict or counts.keys() != {"10", "01"}:
        raise ValueError(f"{key} requires exactly the two output counts 10 and 01")
    if any(type(k) is not int or not 0 <= k <= 1_000_000 for k in counts.values()):
        raise ValueError(f"{key} requires nonnegative integer counts up to 1000000")
    n = sum(counts.values())
    if not 1 <= n <= 1_000_000:
        raise ValueError(f"{key} must have between 1 and 1000000 trials")
    k = counts[positive]
    # Allocate four tails for every pair of settings in the whole scan.
    return {"trials": n, "estimate": (2*k-n)/n, "low": 2*_coincidence_lower(k, n, tails=4*settings)-1,
            "high": 1-2*_coincidence_lower(n-k, n, tails=4*settings)}


def perceval_phase(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate a signed phase from two single-photon output histograms.

    Use phase.example from perceval_capabilities. Keep the input port fixed.
    Supply both output counts at offsets 0 and +pi/2 on mode 0. The phase
    is modulo 2*pi. Use the shortest circular distance from phase_rad with
    arc_half_width_rad. Both fields are null if the simultaneous bounds
    contain zero contrast or exclude all physically possible contrasts.
    """
    fields = {"schema_version", "input", "zero_counts", "quarter_counts"}
    if (type(request) is not dict or request.keys() != fields
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, input, zero_counts and quarter_counts")
    port = request["input"]
    if (type(port) is not list or port not in ([1, 0], [0, 1])
            or any(type(k) is not int for k in port)):
        raise ValueError("Expected a single photon in input [1, 0] or [0, 1]")
    same, other = ("10", "01") if port[0] else ("01", "10")
    # The same-port signal at +pi/2 is -V*sin(phi), so use the other port.
    cosine = _phase_component(request["zero_counts"], "zero_counts", same)
    sine = _phase_component(request["quarter_counts"], "quarter_counts", other)
    x, y = cosine["estimate"], sine["estimate"]
    left, right = cosine["low"], cosine["high"]
    bottom, top = sine["low"], sine["high"]
    nearest = hypot(max(0., left, -right), max(0., bottom, -top))
    phase = width = None
    if nearest > 1:
        status = "incompatible_counts"
    elif nearest == 0:
        status = "insufficient_contrast"
    else:
        status = "resolved"
        phase = atan2(y, x)
        # A rectangle excluding the origin subtends less than pi. Its extreme
        # directions occur at corners. Cross/dot products avoid a branch cut.
        width = max(abs(atan2(x*v-y*u, x*u+y*v))
                    for u in (left, right) for v in (bottom, top))
    data = {"schema_version": 1, "input": port.copy(),
            "zero_counts": request["zero_counts"].copy(),
            "quarter_counts": request["quarter_counts"].copy()}
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-phase-estimation",
            "physical_device": False, "sampling": False, "status": status, "confidence": .95,
            "phase_rad": phase, "arc_half_width_rad": width, "period_rad": tau,
            "contrast_estimate": hypot(x, y), "offsets_rad": [0., pi/2],
            "quadratures": {"cosine": cosine, "sine": sine},
            "method": "simultaneous binomial Chernoff bounds and circular projection",
            "assumptions": "Balanced splitters, stable phase and contrast, calibrated offsets, "
                           "independent single photons, fixed sample sizes and no postselection"}


def _coherence_band(row, same, other, settings):
    if type(row) is not dict or row.keys() != {"delay", "zero_counts", "quarter_counts"}:
        raise ValueError("Each scan entry requires delay, zero_counts and quarter_counts")
    if type(row["delay"]) is not int or not 0 <= row["delay"] <= 1_000_000_000:
        raise ValueError("delay must be an integer from 0 through 1000000000")
    x = _phase_component(row["zero_counts"], "zero_counts", same, settings)
    y = _phase_component(row["quarter_counts"], "quarter_counts", other, settings)
    # Project the simultaneous quadrature rectangle onto the radial axis.
    near = hypot(*(max(0., q["low"], -q["high"]) for q in (x, y)))
    far = hypot(*(max(abs(q["low"]), abs(q["high"])) for q in (x, y)))
    return {"delay": row["delay"], "contrast": hypot(x["estimate"], y["estimate"]),
            "low": near, "high": far}


def _coherence_fit(bands, ps):
    # For rate r >= 0, every [log L_i + r*t_i, log U_i + r*t_i]
    # must contain a common log V0 <= 0. Intersect all pairwise constraints.
    lower, upper = 0., float("inf")
    points = []
    for row in bands:
        if row["low"] > 1:
            return "incompatible_scan", None, None, None
        if row["low"] == 0:
            continue
        points.append((row["delay"], log(row["contrast"])))
        for other in bands:
            dt = other["delay"] - row["delay"]
            if dt:
                rate = (log(row["low"]) - log(min(1., other["high"])))/dt
                if dt > 0:
                    lower = max(lower, rate)
                else:
                    upper = min(upper, rate)
    if lower > upper:
        return "incompatible_scan", None, None, None
    if not isfinite(upper):
        return "insufficient_signal", None, None, ps/lower if lower else None
    if lower == 0:
        return "no_resolved_decay", None, ps/upper if upper else None, None
    # Descriptive slope of the log contrasts that exclude zero. Keep it in
    # the feasible interval, using its midpoint with a single usable point.
    rate = (lower+upper)/2
    if len(points) > 1:
        center = sum(t for t, _ in points)/len(points)
        slope = sum((t-center)*v for t, v in points)/sum((t-center)**2 for t, _ in points)
        rate = min(upper, max(lower, -slope))
    return "resolved", ps/rate, ps/upper, ps/lower


def perceval_coherence(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate the optical 1/e coherence time from a variable-delay scan.

    See coherence.example in perceval_capabilities. Provide 3 to 65 strictly
    increasing integer delays from zero in fs, ps or ns. At each delay use
    both ports at offsets 0 and +pi/2 as in perceval_phase. The phase can
    change between delays. A null time means no finite two-sided estimate.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "input", "delay_unit", "scan"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, input, delay_unit and scan")
    port, unit, scan = request["input"], request["delay_unit"], request["scan"]
    if (type(port) is not list or port not in ([1, 0], [0, 1])
            or any(type(k) is not int for k in port)):
        raise ValueError("Expected a single photon in input [1, 0] or [0, 1]")
    if type(unit) is not str or unit not in _DELAY_PS:
        raise ValueError("delay_unit must be fs, ps or ns")
    if type(scan) is not list or not 3 <= len(scan) <= 65:
        raise ValueError("scan requires 3 to 65 entries")
    same, other = ("10", "01") if port[0] else ("01", "10")
    bands = [_coherence_band(row, same, other, len(scan)) for row in scan]
    if bands[0]["delay"] or any(a["delay"] >= b["delay"] for a, b in zip(bands, bands[1:])):
        raise ValueError("Start at zero and use strictly increasing delays")
    status, estimate, low, high = _coherence_fit(bands, _DELAY_PS[unit])
    data = {"schema_version": 1, "input": port.copy(), "delay_unit": unit,
            "scan": [{"delay": r["delay"], "zero_counts": r["zero_counts"].copy(),
                      "quarter_counts": r["quarter_counts"].copy()} for r in scan]}
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-coherence-estimation",
            "sampling": False, "physical_device": False, "status": status, "confidence": .95,
            "coherence_time_ps": estimate, "lower_ps": low, "upper_ps": high,
            "contrast_bands": bands, "delay_unit": unit, "model": "V(t) = V0 exp(-t/T), 0 <= V0 <= 1",
            "method": "Simultaneous binomial Chernoff bounds, radial projection and log-linear feasibility",
            "assumptions": "Balanced splitters, calibrated offsets, stable phase within each pair, "
                           "independent single photons, fixed trial counts, no loss or postselection"}


def perceval_interferometer(request: dict[str, Any]) -> dict[str, Any]:
    """Predict both output probabilities of an ideal one-photon Mach-Zehnder interferometer.

    Use input [1, 0] or [0, 1] and 1 to 129 phases_rad in [-2*pi, 2*pi].
    Two balanced BS.H splitters enclose a phase shift on mode 0.
    """
    if (type(request) is not dict or request.keys() != {"schema_version", "input", "phases_rad"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, input and phases_rad")
    occupation = request["input"]
    if (type(occupation) is not list or len(occupation) != 2
            or any(type(n) is not int for n in occupation) or occupation not in ([1, 0], [0, 1])):
        raise ValueError("Expected one photon with input [1, 0] or [0, 1]")
    phases = request["phases_rad"]
    if (type(phases) is not list or not 1 <= len(phases) <= MAX_PHASES
            or any(type(p) not in (int, float) or not -tau <= p <= tau for p in phases)):
        raise ValueError(f"Expected 1 to {MAX_PHASES} numeric phases_rad in [-2*pi, 2*pi]")

    data = {"schema_version": 1, "input": occupation.copy(), "phases_rad": phases.copy()}
    series = []
    for phi in phases:
        # H diag(exp(i*phi), 1) H. Evaluate the smaller probability directly
        # to retain faint outputs near a dark port, then conserve total probability.
        if abs(phi) in (pi/2, 3*pi/2):
            same, other = .5, .5
        elif abs(phi) == pi:
            same, other = 0., 1.
        elif abs(phi) == tau:
            same, other = 1., 0.
        elif pi/2 < abs(phi) < 3*pi/2:
            same = cos(phi/2)**2
            other = 1 - same
        else:
            other = sin(phi/2)**2
            same = 1 - other
        left, right = (same, other) if occupation[0] else (other, same)
        series.append({"phase_rad": phi, "probabilities": {"10": left, "01": right}})
    return {"request": data, "input_sha256": digest(data), "execution_kind": "local-analytic-mach-zehnder",
            "physical_device": False, "sampling": False, "splitters": ["BS.H", "BS.H"],
            "phase_mode": 0, "series": series}


def serve():
    """Serve local photonic models over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Perceval",
                     instructions="Read perceval_capabilities. Distinguish theoretical acceptance, "
                                  "accepted shots and the full histogram.", log_level="WARNING")

    async def perceval_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Return raw photon counts and post-selected outcomes from one sample."""
        return await runtime.execute("perceval_simulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (perceval_capabilities, perceval_example, perceval_simulate, perceval_overlap,
               perceval_interferometer, perceval_visibility, perceval_phase, perceval_coherence,
               perceval_hbt, perceval_heralding, perceval_heralded_hbt, perceval_multiplex,
               perceval_herald_detector):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
