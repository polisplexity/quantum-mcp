"""Synthetic relaxation-time fixtures analyzed by the original Qiskit Experiments T1."""

from importlib.metadata import PackageNotFoundError, version
from math import isclose

from . import circuits
from .circuit_checks import digest


SDK = {"qiskit-experiments": "0.14.2", "qiskit": "2.6.2", "numpy": "2.4.6",
       "scipy": "1.17.1", "lmfit": "1.3.4", "uncertainties": "3.2.3"}
DELAYS = tuple(range(0, 201, 8))
AMPLITUDE = 0.94
BASELINE = 0.03
INSTRUCTIONS = ("x", "barrier", "delay", "barrier", "measure")


def _installed():
    found = {}
    for name in SDK:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def require_sdk():
    found = _installed()
    if found != SDK:
        raise RuntimeError("Synthetic T1 fitting requires the pinned experiments-local extra")
    return found


def prepare(request: dict) -> dict:
    """Validate the closed fixture without importing any experiment library."""
    if type(request) is not dict or request.keys() != {"schema_version", "t1_us", "shots", "seed"}:
        raise ValueError("Expected exactly schema_version, t1_us, shots and seed")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    circuits._integer(request["shots"], "shots", 1024, 8192)
    circuits._integer(request["seed"], "seed", 0, 2**32 - 1)
    if type(request["t1_us"]) not in (int, float) or not 20 <= request["t1_us"] <= 60:
        raise ValueError("Expected t1_us between 20 and 60 microseconds")
    return {
        **request, "input_sha256": digest(request), "experiment": "T1", "time_unit": "us",
        "delays_us": list(DELAYS), "total_shots": request["shots"] * len(DELAYS),
        "signal": {"amplitude": AMPLITUDE, "baseline": BASELINE},
        "generator": "PCG64", "circuit_operations": list(INSTRUCTIONS),
        "qubit": 0, "physical_device": False, "backend": None, "initial_fit_us": DELAYS[-1] / 4,
    }


def synthetic_counts(metadata):
    """Generate a fixed sequence of independent binomial counts, one pair per delay."""
    import numpy as np

    p_one = BASELINE + AMPLITUDE * np.exp(-np.asarray(DELAYS) / metadata["t1_us"])
    rng = np.random.Generator(np.random.PCG64(metadata["seed"]))
    ones = rng.binomial(metadata["shots"], p_one)
    return [{"0": metadata["shots"] - int(n), "1": int(n)} for n in ones]


def _validate_circuit(circuit, delay_s):
    if (circuit.num_qubits != 1 or circuit.num_clbits != 1
            or tuple(inst.operation.name for inst in circuit.data) != INSTRUCTIONS
            or circuit.data[2].operation.unit != "s"
            or circuit.data[2].operation.duration != delay_s
            or circuit.metadata.get("xval") != delay_s):
        raise RuntimeError("Unexpected T1 circuit family or delay unit")


def _analyze(counts, shots):
    # Only the synthetic counts and delay grid enter the fit. The true lifetime,
    # baseline and amplitude are intentionally absent from the initial guesses.
    from qiskit_experiments.framework import ExperimentData
    from qiskit_experiments.library import T1

    seconds = [delay * 1e-6 for delay in DELAYS]
    experiment = T1(physical_qubits=(0,), delays=seconds)
    data = ExperimentData(experiment=experiment)
    rows = []
    for circuit, delay, pair in zip(experiment.circuits(), seconds, counts, strict=True):
        _validate_circuit(circuit, delay)
        rows.append({"metadata": circuit.metadata, "counts": dict(pair),
                     "shots": shots, "meas_level": 2})
    data.add_data(rows)
    # Run the analysis only. No experiment.run, backend, sampler or service.
    # Seed tau at a quarter of the same sweep for all inputs. The SDK's
    # log-slope initializer can converge to a sub-grid lifetime without covariance.
    analyzed = experiment.analysis.run(data, plot=False, replace_results=True,
                                       p0={"tau": seconds[-1] / 4})
    analyzed.block_for_results(timeout=15)
    if analyzed.errors():
        raise RuntimeError("Synthetic T1 analysis failed")
    table = analyzed.analysis_results(dataframe=True, columns="all")
    if len(table) != 1 or table.iloc[0]["name"] != "T1" or table.iloc[0]["unit"] != "s":
        raise RuntimeError("Missing T1 estimate in seconds")
    row = table.iloc[0]
    value = row["value"]
    summary = analyzed.artifacts("fit_summary").data
    if (not summary.success or not isclose(summary.params["tau"], value.nominal_value)
            or not isclose(summary.ufloat_params["tau"].std_dev, value.std_dev)
            or not isclose(summary.reduced_chisq, row["chisq"])):
        raise RuntimeError("Inconsistent T1 fit summary")
    return {"t1_us": float(value.nominal_value * 1e6), "std_us": float(value.std_dev * 1e6),
            "amplitude": float(summary.params["amp"]), "baseline": float(summary.params["base"]),
            "reduced_chi_square": float(row["chisq"]), "quality": str(row["quality"])}


def fit(request: dict) -> dict:
    """Construct the T1 circuits locally and fit their generated one-bit counts."""
    metadata = prepare(request)
    installed = require_sdk()
    counts = synthetic_counts(metadata)
    return {**metadata, "execution_kind": "synthetic-characterization", "versions": installed,
            "counts": counts, "counts_sha256": digest(counts), "fit": _analyze(counts, metadata["shots"])}
