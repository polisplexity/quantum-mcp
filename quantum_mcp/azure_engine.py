"""Azure Quantum job objects without a workspace, storage or a remote target."""

from importlib.metadata import version
import json


def compute(request):
    from azure.quantum._client.models import JobDetails
    from azure.quantum.job import Job
    from azure.quantum.target.ionq import IonQ, int_to_bitstring
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    from .azure_api import SDK, STATUSES, program_for
    from .circuit_checks import digest

    target = IonQ(workspace=None)
    program = json.loads(target._encode_input_data(program_for(request)))
    width = program["qubits"]
    circuit = QuantumCircuit(width)
    for op in program["circuit"]:
        wire, = op["targets"]
        if "controls" in op:
            control, = op["controls"]
            circuit.cx(control, wire)
        else:
            getattr(circuit, op["gate"])(wire)
    histogram = {str(i): float(p) for i, p in enumerate(Statevector.from_instruction(circuit).probabilities())}
    payload = json.dumps({"histogram": histogram}, allow_nan=False).encode("ascii")

    class MemoryJob(Job):
        def download_data(self, uri):
            if uri != "memory://offline/result":
                raise RuntimeError("Expected an in-memory fixture")
            return payload

    statuses = {}
    for status in STATUSES:
        details = JobDetails(id="fixture-" + digest(request), name="local", container_uri="memory://offline",
                             target=target.name, provider_id=target.provider_id, status=status,
                             input_data_format=target.input_data_format, output_data_format=target.output_data_format,
                             output_data_uri="memory://offline/result")
        job = MemoryJob(workspace=None, job_details=details)
        statuses[status] = {"completed": job.has_completed(), "succeeded": job.has_succeeded()}
        if status == "Succeeded" and job.has_completed() and job.has_succeeded():
            record = details.as_dict()
            artifact = job.get_results()

    probabilities = {}
    for decimal, value in artifact["histogram"].items():
        label = int_to_bitstring(int(decimal), width, request["readout"])
        probabilities[label] = probabilities.get(label, 0.) + value
    return {"versions": {k: version(k) for k in SDK}, "program": program, "statuses": statuses,
            "job": record, "artifact": artifact, "probabilities": probabilities}
