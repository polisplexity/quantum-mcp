"""Parse an in-memory, closed subset of OpenQASM 3 without resolving includes."""

import re

from . import circuits


MAX_BYTES = 16384
BIT_ORDER = "q[n-1]...q[0]"

# Each match starts at the current cursor. Whitespace never overlaps a
# following token, and the only quoted token is the literal stdgates marker.
_HEADER = re.compile(r"[ \t\r\n]*OPENQASM[ \t\r\n]+3\.0[ \t\r\n]*;[ \t\r\n]*")
_INCLUDE = re.compile(r'include[ \t\r\n]+"stdgates\.inc"[ \t\r\n]*;[ \t\r\n]*')
_REGISTER = re.compile(
    r"qubit[ \t\r\n]*\[[ \t\r\n]*([1-6])[ \t\r\n]*\][ \t\r\n]*q[ \t\r\n]*;[ \t\r\n]*"
)
_GATE = re.compile(r"([a-z]{1,4})[ \t\r\n]+")
_WIRE = re.compile(r"q[ \t\r\n]*\[[ \t\r\n]*([0-9])[ \t\r\n]*\][ \t\r\n]*")
_COMMA = re.compile(r",[ \t\r\n]*")
_END = re.compile(r";[ \t\r\n]*")


def validate(circuit: dict) -> dict:
    """Validate only the three circuit fields and preserve the caller's data."""
    if type(circuit) is not dict or circuit.keys() != {"schema_version", "qubits", "gates"}:
        raise ValueError("Expected exactly schema_version, qubits and gates")
    circuits._integer(circuit["qubits"], "qubits", 1, 6)
    circuits._plan({**circuit, "shots": 1, "seed": 0, "readout_error": 0})
    return circuit


def parse(program: str) -> dict:
    """Read a bounded ASCII program as data. Never load external definitions."""
    if type(program) is not str:
        raise ValueError("Expected OpenQASM source text")
    if len(program) > MAX_BYTES:
        raise ValueError("OpenQASM source exceeds 16384 bytes")
    if not program.isascii():
        raise ValueError("OpenQASM source must be ASCII")

    position = 0

    def consume(pattern, message):
        nonlocal position
        match = pattern.match(program, position)
        if match is None:
            raise ValueError(f"{message} at byte {position}")
        position = match.end()
        return match

    consume(_HEADER, "Expected OPENQASM 3.0 header")
    consume(_INCLUDE, "Expected the single standard gates include")
    width = int(consume(_REGISTER, "Expected one qubit register q of size 1 to 6").group(1))
    gates = []
    while position < len(program):
        if len(gates) >= 128:
            raise ValueError("OpenQASM gate limit is 128")
        name = consume(_GATE, "Expected a supported gate instruction").group(1)
        if name not in circuits.GATE_ARITY:
            raise ValueError(f"Unsupported gate at instruction {len(gates) + 1}")
        indices = []
        for index in range(circuits.GATE_ARITY[name]):
            if index:
                consume(_COMMA, "Expected a comma between qubits")
            wire = consume(_WIRE, "Expected q with a one-digit literal index")
            indices.append(int(wire.group(1)))
        consume(_END, "Expected a semicolon after the final qubit")
        gates.append({"gate": name, "qubits": indices})
    return validate({"schema_version": 1, "qubits": width, "gates": gates})
