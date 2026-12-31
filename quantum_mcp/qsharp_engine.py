"""Run a generated, finite Q# operation inside one local QDK context."""

from importlib.metadata import version
import os


def compute(request):
    os.environ["QDK_PYTHON_TELEMETRY"] = "none"
    os.environ["QSHARP_PYTHON_TELEMETRY"] = "none"
    from qdk import Context, Result, telemetry
    from .qsharp_api import SDK, program_for

    if telemetry.TELEMETRY_ENABLED:
        raise RuntimeError("Expected QDK telemetry to be disabled")
    program = program_for(request)
    context = Context()
    context.eval(program)
    rows = context.run("Pair()", shots=request["shots"], seed=request["seed"], type="sparse")
    counts = {"00": 0, "01": 0, "10": 0, "11": 0}
    for row in rows:
        if type(row) is not tuple or len(row) != 2 or not all(isinstance(v, Result) for v in row):
            raise RuntimeError("Expected two Q# Result values")
        counts["".join("1" if bit == Result.One else "0" for bit in row)] += 1
    return {"program": program, "counts": counts, "versions": {k: version(k) for k in SDK},
            "engine": "sparse", "telemetry": False, "shots": request["shots"], "seed": request["seed"]}
