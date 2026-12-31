"""Compare the installed SDK, the official wheel and the tagged Qiskit source."""

import argparse
from hashlib import sha1, sha256
from importlib.metadata import version
import inspect
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from zipfile import ZipFile


def offline(event, args):
    if event.startswith("socket.") and event != "socket.gethostname":
        raise RuntimeError("No network for API reference checks")


if __name__ == "__main__":  # solo como programa; al importar no se contamina el proceso (pytest)
    sys.addaudithook(offline)
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector


BLOBS = {QuantumCircuit: "510f07aff491743b065cb95bd000163ecccc5a84",
         Statevector: "c14ada1583c83530c8b1b3390d877c814a30c044"}
WHEEL = "b8e20c86399c916e0e0b515c4cb5d22721a851b97c536b2f7e2afa1ee1931590"


def check(cls, method, wheel, sdk):
    start = perf_counter_ns()
    request = dict(schema_version=1, symbol=cls.__name__+"."+method, sdk_version=sdk)
    if sdk != "2.6.2":
        return dict(request=request, status="version_unavailable", signature=None, module=None,
                    source_url=None, source_sha256=None, line=None, wall_ns=perf_counter_ns()-start)
    fn = getattr(cls, method)
    path = fn.__module__.replace(".", "/") + ".py"
    binary = wheel.read(path)
    if binary != Path(inspect.getsourcefile(fn)).read_bytes():
        raise ValueError("Installed Qiskit source differs from the wheel")
    normalized = binary.replace(b"\r\n", b"\n")
    blob = sha1(b"blob %d\x00" % len(normalized) + normalized).hexdigest()
    if blob != BLOBS[cls]:
        raise ValueError("Wheel differs from tag " + blob)
    lines, line = inspect.getsourcelines(fn)
    if normalized.decode().splitlines(True)[line-1:line-1+len(lines)] != lines:
        raise ValueError("Reference line span differs")
    return dict(request=request, status="found", signature=str(inspect.signature(fn)),
                module=fn.__module__, source_url=f"https://github.com/Qiskit/qiskit/blob/{sdk}/{path}#L{line}",
                source_sha256=sha256(normalized).hexdigest(), line=line, git_blob=blob,
                wall_ns=perf_counter_ns()-start)


def default_wheel_dir():
    return Path(__file__).resolve().parents[1] / "wheels"


def find_wheel(directory):
    files = sorted(Path(directory).glob("qiskit-2.6.2-*.whl"))
    if len(files) != 1:
        raise ValueError("Expected exactly one qiskit-2.6.2 wheel in %s, found %d" % (directory, len(files)))
    return files[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wheel-dir", type=Path, default=None,
                        help="carpeta con qiskit-2.6.2-*.whl (por defecto, wheels/ en la raíz del proyecto)")
    args = parser.parse_args()
    directory = args.wheel_dir or default_wheel_dir()
    file = find_wheel(directory)
    if sha256(file.read_bytes()).hexdigest() != WHEEL or version("qiskit") != "2.6.2":
        raise ValueError("Package version or wheel mismatch")
    with ZipFile(file) as wheel:
        cases = [check(cls, method, wheel, sdk)
                 for cls, method in [(QuantumCircuit, "cx"), (QuantumCircuit, "measure"),
                                     (Statevector, "from_instruction"), (Statevector, "probabilities")]
                 for sdk in ["2.6.2", "1.0.0"]]
    with args.output.open("x", encoding="utf8", newline="\n") as f:
        json.dump(dict(cases=cases, execution="direct-local", sdk="2.6.2", wheel_sha256=WHEEL,
                       physical_device=False, sampling=False, provider_execution=False), f, indent=2)
    print("4 method signatures and Git references, 4 historical misses")
