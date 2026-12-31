"""runtime_sampler._collect y require_sdk contra oráculos a mano, sin el SDK de Runtime.

El SDK qiskit-ibm-runtime es opcional y puede no estar instalado: se inyecta un módulo
mínimo con la clase LocalRuntimeJob para ejercer las ramas de validación. Simulación local;
sin proveedores ni hardware.
"""

import sys
import types
from unittest.mock import patch

import pytest

from quantum_mcp import runtime_sampler as rs


class LocalRuntimeJob:
    def __init__(self, pubs):
        self._pubs = pubs

    def result(self):
        return self._pubs


class OtherJob(LocalRuntimeJob):
    """Mismo aspecto, pero no es exactamente LocalRuntimeJob (type() is estricto)."""


class Bits:
    def __init__(self, num_bits, num_shots, counts):
        self.num_bits, self.num_shots, self._counts = num_bits, num_shots, counts

    def get_counts(self):
        return dict(self._counts)


def pub(bits):
    return types.SimpleNamespace(data=types.SimpleNamespace(meas=bits))


@pytest.fixture(autouse=True)
def fake_sdk_module():
    mods = {}
    for name in ("qiskit_ibm_runtime", "qiskit_ibm_runtime.fake_provider",
                 "qiskit_ibm_runtime.fake_provider.local_runtime_job"):
        mods[name] = types.ModuleType(name)
    mods["qiskit_ibm_runtime.fake_provider.local_runtime_job"].LocalRuntimeJob = LocalRuntimeJob
    with patch.dict(sys.modules, mods):
        yield


def meta(qubits=2, shots=10):
    return {"qubits": qubits, "shots": shots, "ideal_probabilities": {"00": 0.5, "11": 0.5},
            "seed": 1}


def test_valid_job_returns_sorted_counts_with_metadata():
    job = LocalRuntimeJob([pub(Bits(2, 10, {"11": 4, "00": 6}))])
    result = rs._collect(job, meta())
    assert list(result["counts"].items()) == [("00", 6), ("11", 4)]
    assert result["shots"] == 10 and result["qubits"] == 2


@pytest.mark.parametrize("job", [OtherJob([pub(Bits(2, 10, {"00": 10}))]), object(), None],
                         ids=["subclase", "objeto", "none"])
def test_rejects_job_that_is_not_exactly_local(job):
    with pytest.raises(RuntimeError, match="local Runtime job"):
        rs._collect(job, meta())


@pytest.mark.parametrize("count", [0, 2])
def test_rejects_wrong_number_of_primitive_results(count):
    one = pub(Bits(2, 10, {"00": 10}))
    with pytest.raises(RuntimeError, match="one local primitive result"):
        rs._collect(LocalRuntimeJob([one] * count), meta())


@pytest.mark.parametrize("bits", [Bits(3, 10, {"00": 10}), Bits(2, 11, {"00": 11}),
                                  Bits(1, 10, {"00": 10})],
                         ids=["bits-de-mas", "disparos-de-mas", "bits-de-menos"])
def test_rejects_shape_mismatch(bits):
    with pytest.raises(RuntimeError, match="shape mismatch"):
        rs._collect(LocalRuntimeJob([pub(bits)]), meta())


@pytest.mark.parametrize("counts", [{"00": 5, "11": 4},          # suma 9 != 10
                                    {"00": 10, "01": 0},          # 0 no es un conteo
                                    {"00": 5, "01": 5},           # clave imposible
                                    {"00": 10.0},                 # float
                                    {"00": True, "11": 9}],       # bool no es int
                         ids=["suma", "cero", "clave", "float", "bool"])
def test_invalid_histogram_is_rejected_after_shape_check(counts):
    with pytest.raises(RuntimeError, match="Invalid Aer measurement histogram"):
        rs._collect(LocalRuntimeJob([pub(Bits(2, 10, counts))]), meta())


@pytest.mark.parametrize("installed,ok", [("0.52.1", True), ("0.52.0", False),
                                          ("0.52.10", False), (None, False)])
def test_require_sdk_pins_exact_version(installed, ok):
    with patch.object(rs, "_installed", return_value=installed):
        if ok:
            rs.require_sdk()
            assert rs.runtime_capabilities()["sdk_matches"] is True
        else:
            with pytest.raises(RuntimeError, match="qiskit-ibm-runtime==0.52.1"):
                rs.require_sdk()
            assert rs.runtime_capabilities()["sdk_matches"] is False
    assert rs.runtime_capabilities()["required_sdk"] == "0.52.1"
