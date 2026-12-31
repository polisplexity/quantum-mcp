"""Collect two local Lightning CPU parameter shifts per angle under Intel MPI.

The caller provides a local-only two-rank launcher and owns the timeout. Each
rank holds its own complete state vector. MPI distributes independent tasks.
"""

import json
import math
import sys
from importlib.metadata import version
from tempfile import gettempdir
from unittest.mock import patch


def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "http.client.connect"}:
        raise PermissionError("Offline Lightning simulation")


def measure(qml, np, angles, sign):
    n = len(angles)
    dev = qml.device("lightning.qubit", wires=n, c_dtype=np.complex128)
    if dev.name != "lightning.qubit" or dev.shots.total_shots is not None:
        raise RuntimeError("Expected exact Lightning CPU expectations")

    def prepare(theta):
        qml.RY(theta[0], wires=0)
        if n == 2:
            qml.RY(theta[1], wires=1)
            qml.CNOT(wires=[0, 1])

    @qml.qnode(dev, interface=None, diff_method=None, shots=None)
    def state(theta):
        prepare(theta)
        return qml.state()

    @qml.qnode(dev, interface=None, diff_method=None, shots=None)
    def objective(theta):
        prepare(theta)
        return qml.expval(qml.PauliZ(n - 1))

    values = []
    for index in range(n):
        theta = np.array(angles, dtype=np.float64)
        theta[index] += sign * math.pi / 2
        vector = state(theta)
        if vector.dtype != np.complex128 or vector.shape != (2 ** n,):
            raise RuntimeError("Unexpected Lightning state representation")
        value = float(objective(theta))
        if not math.isfinite(value) or abs(value) > 1 + 1e-12:
            raise RuntimeError("Invalid Pauli Z expectation")
        values.append(value)
    return values


def main():
    sys.addaudithook(offline)
    from mpi4py import MPI

    world = MPI.COMM_WORLD
    if world.size != 2:
        raise RuntimeError("Exactly two local ranks are required")
    local = world.Split_type(MPI.COMM_TYPE_SHARED)
    same_host = local.size == world.size
    local.Free()
    if not same_host:
        raise RuntimeError("Both ranks must share the same host")
    vendor, _ = MPI.get_vendor()
    if vendor != "Intel MPI":
        raise RuntimeError("Expected Intel MPI")
    pins = {"mpi4py": "4.1.2", "pennylane": "0.45.1", "pennylane_lightning": "0.45.0"}
    installed = {name: version(name) for name in pins}
    if installed != pins:
        raise RuntimeError("Unexpected MPI or Lightning package version")

    import appdirs
    import numpy as np
    with patch.object(appdirs, "user_config_dir", return_value=gettempdir()):
        import pennylane as qml

    cases = []
    sign = 1 if world.rank == 0 else -1
    for circuit, angles in (("ry-z", [0.7]), ("pair-z", [-0.4, 0.8])):
        values = measure(qml, np, angles, sign)
        rows = world.allgather({"rank": world.rank, "shift": sign, "values": values})
        request = {"schema_version": 1, "circuit": circuit, "angles": angles}
        cases.append({"request": request, "ranks": rows})
    if world.rank == 0:
        print(json.dumps({
            "schema_version": 1, **installed, "mpi_vendor": vendor, "world_size": world.size,
            "single_host": same_host, "precision": "complex128", "device": "lightning.qubit",
            "cases": cases,
        }, allow_nan=False))


if __name__ == "__main__":
    main()
