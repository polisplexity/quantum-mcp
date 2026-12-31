"""Turn one pinned walking scenario into a local OLDT Canvas alternative."""

from copy import deepcopy
from typing import Any
from uuid import UUID, NAMESPACE_URL, uuid5

from . import __version__, urban_api as urban
from .circuit_checks import digest


def canvas_capabilities() -> dict[str, Any]:
    """Describe the offline Canvas alternative format and accepted snapshots."""
    info = urban.urban_capabilities()
    return {
        "product": info["product"], "version": __version__, "schema_version": 1,
        "operations": ["canvas_capabilities", "canvas_export"], "canvas_version": "1.0.0",
        "matrix_sha256": info["matrix_sha256"], "sites": info["sites"],
        "required": ["schema_version", "matrix", "threshold_m", "sites", "study_id", "parent_id"],
        "input": "Two distinct site IDs in matrix order. Use the study and baseline revision UUIDs.",
        "limits": {"threshold_m": [0, 2000], "matrix_bytes": urban.MAX_BYTES, "changes": 2},
        "geometry": "GeoJSON Point, longitude then latitude in WGS84",
        "execution": "local-only", "writes": False, "physical_device": False,
        "license": info["license"], "attribution": info["attribution"],
    }


def _uuid(value):
    if type(value) is not str or len(value) != 36:
        raise ValueError("Expected a canonical UUID")
    parsed = UUID(value)
    if not parsed.int or str(parsed) != value:
        raise ValueError("Expected a nonzero lowercase UUID")
    return value


def _id(kind, identity):
    return str(uuid5(NAMESPACE_URL, f"urn:polisplexity:quantum-mcp:canvas:v1:{kind}:{identity}"))


def canvas_export(request: dict[str, Any]) -> dict[str, Any]:
    """Prepare a new two-point alternative in memory without contacting a Twin."""
    if type(request) is not dict or request.keys() != {
            "schema_version", "matrix", "threshold_m", "sites", "study_id", "parent_id"}:
        raise ValueError("Expected version, matrix, threshold_m, sites, study_id and parent_id")
    study, parent = _uuid(request["study_id"]), _uuid(request["parent_id"])
    if study == parent:
        raise ValueError("Study and parent revision must be distinct")
    sites = request["sites"]
    if (type(sites) is not list or len(sites) != 2
            or any(type(s) is not str or s not in urban.SITES for s in sites)
            or urban.SITES.index(sites[0]) >= urban.SITES.index(sites[1])):
        raise ValueError("Choose two distinct site IDs in matrix order")
    query = {k: request[k] for k in ("schema_version", "matrix", "threshold_m")}
    meta, _, matrix = urban.prepare(query)
    result = urban.check_result(meta, matrix, urban.compute({**query, "matrix": matrix}))
    row = next(pair for pair in result["pairs"] if pair["sites"] == sites)
    limit = meta["threshold_m"]
    if int(limit) == limit:
        limit = int(limit)
    city, pin = meta["city"], meta["matrix_sha256"]
    parameters = {
        "city": city, "thresholdM": limit, "sitePair": "+".join(sites),
        "coveredObjects": row["coverage"], "totalObjects": meta["origins"],
        "bestCoverage": result["optimum"], "coverageGap": row["gap"],
        "matrixSha256": pin, "snapshotSha256": meta["snapshot_manifest_sha256"],
    }
    changes, features = [], []
    for site in matrix["sites"]:
        name = site["id"]
        if name not in sites:
            continue
        entity = "proposed:" + _id("site", f"{study}:{pin}:{name}")
        geometry = {"type": "Point", "coordinates": [site["lon"], site["lat"]]}
        props = {"siteId": name, "nodeId": str(site["node"]), "hypothetical": True,
                 "city": city, "thresholdM": limit, "matrixSha256": pin,
                 "studyId": study, "parentRevisionId": parent,
                 "license": meta["license"], "attribution": meta["attribution"]}
        changes.append({"op": "add", "entityId": entity, "geometry": geometry, "properties": props})
        features.append({"type": "Feature", "id": entity, "geometry": deepcopy(geometry),
                         "properties": props.copy()})
    body = {
        "title": f"{city.title()} · {' + '.join(sites)} · {limit} m",
        "parentId": parent, "changes": changes, "parameters": parameters,
        "provenance": {"provider": "Polisplexity Quantum MCP", "externalId": pin,
                       "note": f"Hypothetical walking sites. {meta['attribution']} · {meta['license']}"},
    }
    body["eventId"] = _id("event", digest({"study": study, "alternative": body}))
    return {
        "schema_version": 1, "version": __version__, "city": city, "study_id": study,
        "parent_id": parent, "matrix_sha256": pin, "threshold_m": limit, **row,
        "origins": meta["origins"], "optimum": result["optimum"], "optimal_pairs": result["optimal_pairs"],
        "attribution": meta["attribution"], "license": meta["license"],
        "geojson": {"type": "FeatureCollection", "features": features}, "alternative": body,
        "execution_kind": "local-canvas-export", "physical_device": False, "writes": False,
    }


def serve():
    """Expose offline exports over stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · OLDT Canvas",
                     instructions="Use canvas_capabilities first. Review the target study and baseline "
                                  "separately. Exports contain hypothetical sites only.",
                     log_level="WARNING")
    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (canvas_capabilities, canvas_export):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
