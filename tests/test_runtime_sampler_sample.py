"""runtime_sampler._sample y sample_in_worker: enlace local fail-closed, sin el SDK de Runtime.

Se inyectan módulos mínimos de qiskit_ibm_runtime y se sustituyen la construcción del circuito
y _collect, para ejercer la comprobación de deriva de la API privada y el etiquetado local.
Oráculos escritos a mano. Simulación local; sin proveedores ni hardware.
"""

import sys
import types
from unittest.mock import patch

import pytest

from quantum_mcp import runtime_sampler as rs


class LocalService:
    is_local = True


class Backend:
    pass


def _sdk(calls):
    """Módulos falsos; el SamplerV2 falso enlaza el backend recibido y no tiene modo."""

    class SamplerV2:
        def __init__(self, mode=None, options=None):
            calls["init"] = (mode, options)
            self._service = LocalService()
            self.mode = None
            self._backend = mode

        def backend(self):
            return self._backend

        def run(self, pubs, shots=None):
            calls["run"] = (pubs, shots)
            return "job"

    top = types.ModuleType("qiskit_ibm_runtime")
    top.SamplerV2 = SamplerV2
    fp = types.ModuleType("qiskit_ibm_runtime.fake_provider")
    ls = types.ModuleType("qiskit_ibm_runtime.fake_provider.local_service")
    ls.QiskitRuntimeLocalService = LocalService
    return {"qiskit_ibm_runtime": top, "qiskit_ibm_runtime.fake_provider": fp,
            "qiskit_ibm_runtime.fake_provider.local_service": ls}


def _run(modules, backend, calls):
    metadata = {"seed": 7, "shots": 33, "versions": {}}
    seen = {}

    def collect(job, meta):
        seen["job"], seen["meta"] = job, meta
        return {"ok": True}

    with patch.object(rs, "require_sdk"), \
            patch.object(rs.circuits, "_experiment", return_value=("circ", backend, metadata)), \
            patch.object(rs, "_collect", collect), \
            patch.dict(sys.modules, modules):
        return rs._sample({}), seen


def test_enlace_local_valido_ejecuta_con_semilla_y_disparos_y_etiqueta_local():
    calls, backend = {}, Backend()
    modules = _sdk(calls)
    result, seen = _run(modules, backend, calls)
    assert result == {"ok": True}
    assert calls["init"] == (backend, {"simulator": {"seed_simulator": 7}})
    assert calls["run"] == (["circ"], 33)
    assert seen["job"] == "job"
    meta = seen["meta"]
    for key, value in rs.LOCAL.items():
        assert meta[key] == value
    assert meta["physical_device"] is False
    assert meta["versions"]["qiskit_ibm_runtime"] == rs.SDK


class OtroServicio:
    is_local = True


class NoLocal(LocalService):
    is_local = False


class SinBool(LocalService):
    is_local = 1  # verdadero pero no el booleano True


@pytest.mark.parametrize("service", [OtroServicio(), NoLocal(), SinBool(), None],
                         ids=["tipo-distinto", "is_local-falso", "is_local-no-bool", "sin-servicio"])
def test_deriva_del_servicio_falla_cerrado(service):
    calls, backend = {}, Backend()
    modules = _sdk(calls)
    sampler_cls = modules["qiskit_ibm_runtime"].SamplerV2
    original = sampler_cls.__init__

    def init(self, mode=None, options=None):
        original(self, mode, options)
        if service is None:
            del self._service  # el atributo privado desapareció
        else:
            self._service = service

    sampler_cls.__init__ = init
    with pytest.raises(RuntimeError, match="not bound to this local Aer backend"):
        _run(modules, backend, calls)
    assert "run" not in calls  # no se ejecuta nada si la comprobación falla


def test_deriva_de_backend_o_modo_falla_cerrado():
    for tweak in ("mode", "backend"):
        calls, backend = {}, Backend()
        modules = _sdk(calls)
        sampler_cls = modules["qiskit_ibm_runtime"].SamplerV2
        original = sampler_cls.__init__

        def init(self, mode=None, options=None, tweak=tweak, original=original):
            original(self, mode, options)
            if tweak == "mode":
                self.mode = "remoto"
            else:
                self._backend = Backend()

        sampler_cls.__init__ = init
        with pytest.raises(RuntimeError, match="not bound"):
            _run(modules, backend, calls)
        assert "run" not in calls


def test_sample_in_worker_instala_el_gancho_sin_red_y_delega():
    hooks = []
    with patch.object(rs.sys, "addaudithook", hooks.append), \
            patch.object(rs, "_sample", return_value={"x": 1}) as sample:
        assert rs.sample_in_worker({"r": 2}) == {"x": 1}
    assert hooks == [rs._offline]
    sample.assert_called_once_with({"r": 2})
