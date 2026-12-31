"""Portable JSON receipts. Keep the expected digest separate from the receipt."""

from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
import platform

from . import api, runtime


def _canonical(value):
    """Match the v1 request digest, rejecting implicit JSON type conversions."""
    def check(item):
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ValueError("Expected string JSON keys")
                check(child)
        elif isinstance(item, list):
            for child in item:
                check(child)
        elif item is not None and not isinstance(item, (str, int, float, bool)):
            raise ValueError("Expected a JSON value")

    try:
        check(value)
        return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                          separators=(",", ":")).encode("ascii")
    except (TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid receipt JSON") from exc


def _digest(value):
    return sha256(_canonical(value)).hexdigest()


def _stable(result, operation):
    """Validate and normalize only the exact timing paths defined by compare v1."""
    if operation != "compare":
        return _canonical(result)

    def clear(record, keys):
        for key in keys:
            value = record.get(key)
            if type(value) not in (int, float) or value < 0 or not isfinite(value):
                raise ValueError(f"Invalid duration: {key}")
            record[key] = 0

    copy = deepcopy(result)
    try:
        classical = copy["classical_s"]
        keys = {"exact", "greedy", "uniform_references"}
        if not isinstance(classical, dict) or set(classical) != keys:
            raise ValueError("Unexpected classical timings")
        clear(classical, keys)
        simulation = copy["simulation"]
        clear(simulation, ("preparation_s", "compilation_s", "sampling_s", "total_s"))
        samples = simulation["samples"]
        if not isinstance(samples, list) or not samples:
            raise ValueError("Missing simulation samples")
        for sample in samples:
            clear(sample, ("sampling_s",))
    except (AttributeError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Invalid comparison timings") from exc
    return _canonical(copy)


def _envelope(request, result):
    if not isinstance(result, dict):
        raise ValueError("Expected an API result")
    kind = result.get("execution_kind")
    if kind not in ("classical-exact", "local-comparison"):
        raise ValueError("Unsupported execution kind")
    operation = "solve" if kind == "classical-exact" else "compare"
    if result.get("operation") in runtime.SCENARIOS:
        from .scenarios import prepare
        operation = result["operation"]
        metadata, _ = prepare(operation, request)
        request_digest = metadata["request_sha256"]
    else:
        metadata = api.validate(request)
        metadata.pop("valid")
        request_digest = metadata["input_sha256"]
    if _canonical({key: result.get(key) for key in metadata}) != _canonical(metadata):
        raise ValueError("Result metadata disagrees with the request")

    info = api.capabilities()
    config = {key: info[key] for key in ("execution", "decision_method", "route_rule", "limits")}
    versions = {"quantum_mcp": info["version"], "python": platform.python_version(),
                "api_schema": info["schema_version"]}
    if operation == "compare":
        config["experiment"] = info["experiment"]
        simulation = result.get("simulation")
        if not isinstance(simulation, dict) or not isinstance(simulation.get("versions"), dict):
            raise ValueError("Missing simulator versions")
        versions["simulation"] = simulation["versions"]
    return {
        "receipt_version": 1, "versions": versions, "operation": operation,
        "configuration": config,
        "request": request, "request_sha256": request_digest,
        "result": result, "result_sha256": _digest(result),
    }


def create(request: dict, result: dict) -> dict:
    """Snapshot an existing calculation result without running it again."""
    body = _envelope(request, result)
    _stable(result, body["operation"])
    return deepcopy({**body, "receipt_sha256": _digest(body)})


def verify(receipt: dict, expected_sha256: str) -> dict:
    """Check a separately supplied digest before replaying the local operation."""
    if (not isinstance(receipt, dict) or not isinstance(expected_sha256, str)
            or len(expected_sha256) != 64 or receipt.get("receipt_sha256") != expected_sha256):
        raise ValueError("Expected the original external receipt SHA-256")
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    if _digest(body) != expected_sha256:
        raise ValueError("Receipt SHA-256 mismatch")
    request, result = body.get("request"), body.get("result")
    envelope = _envelope(request, result)
    if _digest(envelope) != expected_sha256:
        raise ValueError("Receipt configuration, metadata or component digest mismatch")
    operation = envelope["operation"]
    stored = _stable(result, operation)
    replay = getattr(api, operation)(request)  # Operation came from the closed list in _envelope.
    if stored != _stable(replay, operation):
        raise ValueError("Result differs from local replay")
    return {"valid": True, "receipt_sha256": expected_sha256}
