"""Convert a wide, UTF-8 distance table into a validated v1 request."""

import csv
from decimal import Decimal
from io import StringIO
import re

from . import api


def metres(text: str, decimal_comma=False):
    """Reject any decimal that would silently change on a JSON float round trip."""
    pattern = r"[0-9]+(?:,[0-9]+)?" if decimal_comma else r"[0-9]+(?:\.[0-9]+)?"
    if len(text) > 128 or not re.fullmatch(pattern, text):
        raise ValueError("Expected nonnegative metres as plain decimal digits")
    value = Decimal(text.replace(",", "."))
    if value == value.to_integral_value():
        return int(value)
    number = float(value)
    if Decimal(str(number)) != value:
        raise ValueError("Distance cannot be represented without changing its decimal value")
    return number


def _check_id(value, seen, row, column):
    try:
        api._identifier(value)
    except ValueError as exc:
        raise ValueError(f"CSV row {row}, column {column}: {exc}") from exc
    if value in seen:
        raise ValueError(f"CSV row {row}, column {column}: duplicate identifier")
    seen.add(value)


def from_csv(raw: bytes, *, name: str, threshold_m: int | float, dialect="standard") -> dict:
    """Keep row order, column order and explicit route states. No distance inference."""
    if not isinstance(raw, bytes) or len(raw) > api.MAX_BYTES:
        raise ValueError("Expected at most 4 MiB of UTF-8 CSV")
    if dialect not in ("standard", "decimal-comma"):
        raise ValueError("Choose standard or decimal-comma")
    comma = dialect == "decimal-comma"
    stream = StringIO(raw.decode("utf-8-sig"), newline="")
    reader = csv.reader(stream, delimiter=";" if comma else ",", strict=True)
    sites, origins = set(), set()
    records = []
    try:
        header = next(reader, [])
        if not 3 <= len(header) <= 9 or header[0] != "origin_id":
            raise ValueError("CSV row 1 must start with origin_id followed by 2 to 8 site IDs")
        for column, site in enumerate(header[1:], 2):
            _check_id(site, sites, 1, column)
        for row, cells in enumerate(reader, 2):
            if row > 10001:
                raise ValueError("CSV exceeds 10000 origins")
            if len(cells) != len(header):
                raise ValueError(f"CSV row {row}: expected {len(header)} columns")
            _check_id(cells[0], origins, row, 1)
            distances, states = [], []
            for column, text in enumerate(cells[1:], 2):
                if text in ("unreachable", "snap_rejected"):
                    distances.append(None)
                    states.append(text)
                else:
                    try:
                        distances.append(metres(text, comma))
                    except ValueError as exc:
                        raise ValueError(f"CSV row {row}, column {column}: {exc}") from exc
                    states.append("routed")
            records.append({"id": cells[0], "distances_m": distances, "status": states})
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV near line {reader.line_num}: {exc}") from exc
    request = {"schema_version": 1, "name": name, "threshold_m": threshold_m,
               "matrix": {"sites": [{"id": site} for site in header[1:]], "schools": records}}
    api.validate(request)
    return request
