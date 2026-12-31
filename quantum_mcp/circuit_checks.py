"""Common checks for unmeasured circuit compilation and interchange."""

from hashlib import sha256
import json


TOLERANCE = 1e-9


def digest(obj):
    """Return the SHA-256 of a compact, key-sorted ASCII JSON document."""
    encoded = json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                         allow_nan=False).encode("ascii")
    return sha256(encoded).hexdigest()


def unitary_error(source, compiled, n):
    """Align one global phase over all basis columns in the same wire order."""
    import numpy as np

    shape = (1 << n, 1 << n)
    if (source.shape != shape or compiled.shape != shape
            or not np.isfinite(source).all() or not np.isfinite(compiled).all()):
        raise RuntimeError("Invalid circuit unitary")
    overlap = np.vdot(source, compiled)
    if not abs(overlap) > 0:
        raise RuntimeError("Circuit has zero overlap with its source")
    phase = overlap / abs(overlap)
    error = float(np.max(np.abs(compiled - phase * source)))
    if not error <= TOLERANCE:
        raise RuntimeError("Compiled circuit differs from the source beyond global phase")
    return error
