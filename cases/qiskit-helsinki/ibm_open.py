"""IBM access belongs only to Quantum MCP. No tokens in files or MCP parameters."""
import logging
import keyring
from qiskit_ibm_runtime import QiskitRuntimeService


def select_open(instances):
    matches = [x["crn"] for x in instances if x["name"] == "open-instance"
               and x["plan"] == "open" and ":us-east:" in x["crn"]]
    if len(matches) != 1:
        raise RuntimeError("Expected one us-east open-instance with plan=open")
    return matches[0]


def connect():
    logging.getLogger("qiskit_ibm_runtime").setLevel(logging.ERROR)
    token = keyring.get_password("Quantum-MCP", "open-instance")
    if not token:
        raise RuntimeError("Missing Quantum-MCP credential")
    params = dict(channel="ibm_quantum_platform", token=token, region="us-east", plans_preference=["open"])
    service = QiskitRuntimeService(**params)
    crn = select_open(service.instances())
    service = QiskitRuntimeService(**params, instance=crn)
    if service.active_instance() != crn:
        raise RuntimeError("IBM instance mismatch")
    return service


if __name__ == "__main__":
    s = connect()
    print("Open plan verified", {k: v for k, v in s.usage().items() if isinstance(v, (int, float))})
    for b in s.backends(instance=s.active_instance(), simulator=False):
        print(b.name, b.status().operational, b.status().pending_jobs)
