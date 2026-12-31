"""Harness-only: let single-use workers (`-I -S`) see SDKs that the host reaches via .pth.

Workers start with `-S`, so they ignore `.pth` files. When the test interpreter finds
Qiskit through a `.pth` (a read-only external environment) instead of its own
site-packages, every Qiskit worker dies with "Use Qiskit 2.6.2 ...". That is an
environment artefact, not a product defect. Here the directory that really holds
Qiskit is appended to the worker roots; the product code is untouched and the
operations with their own native site (mitiq, perceval, iqm) keep their command.
"""

from pathlib import Path
from unittest.mock import patch

import pytest

from quantum_mcp import runtime

_MARK = "sys.argv[2:]"
_original_command = runtime._command


def _extra_roots():
    try:
        import qiskit
    except ImportError:
        return ()
    return (str(Path(qiskit.__file__).resolve().parents[1]),)


def _command_with_sdk_roots(operation):
    command = _original_command(operation)
    if len(command) > 5 and command[3] == "-S" and _MARK in command[5]:
        known = {str(Path(item).resolve()).lower() for item in command[7:]}
        command = command + [root for root in _extra_roots()
                             if str(Path(root).resolve()).lower() not in known]
    return command


@pytest.fixture(autouse=True, scope="class")
def _workers_see_host_sdk(request):
    # test_runtime_command asserts the exact roots of the real command: leave it intact.
    if request.module.__name__ == "test_runtime_command":
        yield
        return
    with patch.object(runtime, "_command", _command_with_sdk_roots):
        yield
