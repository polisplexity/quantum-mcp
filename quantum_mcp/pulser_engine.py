"""Two sequential local pi pulses using Pulser's QuTiP backend."""

from importlib.metadata import version
from math import pi


def compute(request):
    from pulser import BlackmanWaveform, Pulse, Register, Sequence
    from pulser.backend.default_observables import CorrelationMatrix
    from pulser.devices import DigitalAnalogDevice
    from pulser_simulation import QutipBackendV2, QutipConfig

    coords = request["coordinates_um"]
    duration = request["duration_ns"]
    register = Register({"a": tuple(coords[0]), "b": tuple(coords[1])})
    DigitalAnalogDevice.validate_register(register)
    sequence = Sequence(register, DigitalAnalogDevice)
    sequence.declare_channel("ryd", "rydberg_local", "a")
    pulse = Pulse.ConstantDetuning(BlackmanWaveform(duration, pi), 0.0, 0.0)
    sequence.add(pulse, "ryd")
    sequence.target("b", "ryd")
    sequence.add(pulse, "ryd")
    if sequence.get_duration() != 2 * duration:
        raise RuntimeError("Unexpected Pulser schedule")
    times = list(range(0, 2 * duration + 1, 100))
    fractions = [t / (2 * duration) for t in times]
    observable = CorrelationMatrix(evaluation_times=fractions, one_state="r")
    config = QutipConfig(observables=[observable])
    results = QutipBackendV2(sequence, config=config).run()
    actual = results.get_result_times(observable)
    if len(actual) != len(times) or any(abs(x - y) > 1e-10 for x, y in zip(actual, fractions)):
        raise RuntimeError("Unexpected Pulser time grid")
    values = getattr(results, observable.tag)
    return {"versions": {name: version(name) for name in ("pulser-core", "pulser-simulation", "qutip")},
            "times_ns": times, "rr_probability": [float(m[0][1]) for m in values],
            "c6_rad_um6_per_us": float(DigitalAnalogDevice.interaction_coeff),
            "backend": "QutipBackendV2", "device": DigitalAnalogDevice.name}
