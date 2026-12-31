"""Use Microsoft QDK's resource estimator on one fixed program in a fresh worker."""

from importlib.metadata import version
import os


def compute(request):
    os.environ["QDK_PYTHON_TELEMETRY"] = os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"
    from .estimator_api import model_for, prepare, program_for
    data = prepare(request)["request"]
    from qdk import qsharp, telemetry
    from qdk.qre import LatticeSurgery, PSSPC, estimate
    from qdk.qre.application import QSharpApplication
    from qdk.qre.models import GateBased, RoundBasedFactory, SurfaceCode

    if telemetry.TELEMETRY_ENABLED:
        raise RuntimeError("Expected QDK telemetry to be disabled")
    model = model_for(data)
    program = program_for(data)
    qsharp.init()
    qsharp.eval(program)
    from qdk.code import AdderStudy

    arch = GateBased(error_rate=model["error_rate"], gate_time=model["gate_ns"],
                     measurement_time=model["measurement_ns"])
    table = estimate(QSharpApplication(AdderStudy), arch, SurfaceCode.q() * RoundBasedFactory.q(),
                     trace_query=PSSPC.q() * LatticeSurgery.q(slow_down_factor=model["slow_down_factor"]),
                     max_error=model["max_error"])
    points = [dict(qubits=row.qubits, runtime_ns=row.runtime, error=row.error)
              for row in sorted(table, key=lambda p: p.qubits)]
    return dict(program=program, versions={"qdk": version("qdk")}, model=model, points=points)
