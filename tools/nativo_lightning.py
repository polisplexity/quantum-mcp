"""Direct Lightning CPU and two isolated local Intel MPI ranks on Windows."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch


def serial(qml, angles):
    n = len(angles)
    dev = qml.device("lightning.qubit", wires=n, c_dtype=qml.numpy.complex128)

    @qml.qnode(dev, interface="autograd", diff_method="parameter-shift",
               gradient_kwargs={"fallback_fn": None}, shots=None)
    def objective(theta):
        for wire in range(n):
            qml.RY(theta[wire], wires=wire)
        if n == 2:
            qml.CNOT(wires=[0, 1])
        return qml.expval(qml.PauliZ(n - 1))

    theta = qml.numpy.array(angles, dtype="float64", requires_grad=True)
    gradient = qml.grad(objective)(theta).tolist()
    rows = []
    for sign in (1, -1):
        rows.append([float(objective(theta + sign * math.pi / 2 * row))
                     for row in qml.numpy.eye(n)])
    return dict(values=rows, gradient=gradient)


def run(profile):
    import appdirs
    with patch.object(appdirs, "user_config_dir", return_value=str(profile)):
        import pennylane as qml

    pins = {"mpi4py": "4.1.2", "impi-rt": "2021.19.3", "modified-libfabric": "2.6.14",
            "pennylane": "0.45.1", "pennylane-lightning": "0.45.0", "autograd": "1.8.0"}
    if sys.platform != "win32" or sys.prefix == sys.base_prefix or any(
            version(k) != v for k, v in pins.items()):
        raise RuntimeError("Use the pinned Windows environment")
    start = perf_counter_ns()
    direct = [serial(qml, angles) for angles in ([0.7], [-0.4, 0.8])]
    serial_ns = perf_counter_ns() - start
    lib = Path(sys.prefix) / "Library"
    script = Path(__file__).with_name("lightning_mpi.py").resolve(strict=True)
    launcher = lib / "bin" / "mpiexec.exe"
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "COMSPEC")}
    env.update({key: str(profile) for key in (
        "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "HOME", "MPLCONFIGDIR")})
    system = Path(env["SYSTEMROOT"])
    env.update(PATH=os.pathsep.join(map(str, [lib / "bin", Path(sys.prefix) / "Scripts",
                                              system / "System32", system])),
               I_MPI_ROOT=str(lib), I_MPI_FABRICS="shm", I_MPI_PIN="0", I_MPI_WAIT_MODE="1",
               OMP_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    start = perf_counter_ns()
    proc = subprocess.run([launcher, "-localonly", "-n", "2", sys.executable, "-B", "-I", script],
                          stdin=subprocess.DEVNULL, env=env, cwd=profile, timeout=90,
                          capture_output=True, check=True)
    elapsed = perf_counter_ns() - start
    if proc.stderr:
        raise RuntimeError("Unexpected MPI diagnostics")
    mpi = json.loads(proc.stdout)
    errors = []
    for case, ref in zip(mpi["cases"], direct, strict=True):
        for rank, expected in zip(case["ranks"], ref["values"], strict=True):
            errors.extend(abs(x - y) for x, y in zip(rank["values"], expected, strict=True))
        for plus, minus, expected in zip(*ref["values"], ref["gradient"], strict=True):
            errors.append(abs((plus - minus) / 2 - expected))
    if not all(err <= 1e-10 for err in errors):
        raise RuntimeError("Shift or gradient mismatch")
    return dict(mpi=mpi, serial=direct, serial_wall_ns=serial_ns, mpi_wall_ns=elapsed,
                versions=pins, max_abs_error=max(errors), mpi_fabrics="shm", localonly=True,
                launcher_sha256=sha256(launcher.read_bytes()).hexdigest(),
                rank_script_sha256=sha256(script.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Provide a new output path")
    with TemporaryDirectory(dir=os.environ["TEMP"]) as temp:
        evidence = run(Path(temp))
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, allow_nan=False, indent=2)
    print(evidence["max_abs_error"], evidence["mpi_wall_ns"])
