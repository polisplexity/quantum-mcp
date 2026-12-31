"""Run one JAQCD probability task in the local, single-use worker."""

from importlib.metadata import version
import json


def compute(request):
    from braket.default_simulator.state_vector_simulator import StateVectorSimulator
    from braket.ir.jaqcd import Probability, Program
    from braket.task_result import GateModelTaskResult
    from .braket_api import SDK

    program = Program(instructions=request["gates"], results=[Probability()])
    result = StateVectorSimulator().run(program, shots=request["shots"])
    if not isinstance(result, GateModelTaskResult):
        raise RuntimeError("Expected a native gate-model result")
    native = json.loads(result.json(exclude_none=True, encoder=lambda array: array.tolist(), allow_nan=False))
    return {"native": native, "versions": {package: version(package) for package in SDK}}
