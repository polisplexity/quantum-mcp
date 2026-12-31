"""Read-only Urban MCP walking extension, mounted in the original image."""
import json
import math
import sys

import networkx as nx
import osmnx as ox
from pyproj import Transformer
from urban_mcp_walking import engine, data
from urban_mcp_walking.server import mcp, READ


@mcp.tool(annotations=READ)
def walking_site_matrix(city: str) -> dict:
    """Return school distances to eight hypothetical network nodes in a locked study area."""
    cfg = data.city_config(city)
    info = engine.graph_info(city)
    lock = json.loads((data.CASE / "snapshot.lock.json").read_text())[city]
    if info["snapshot_manifest_sha256"] != lock["manifest_sha256"]:
        raise ValueError("Use the original 20261110 walking snapshot")
    graph, _, manifest = engine.load(city)
    schools, _, diagnostics = engine.prepare(city)
    crs = cfg["analysis_crs"]
    x, y = Transformer.from_crs(4326, crs, always_xy=True).transform(cfg["center_lon"], cfg["center_lat"])
    back = Transformer.from_crs(crs, 4326, always_xy=True)
    sites = []
    for k, label in enumerate(("N", "NE", "E", "SE", "S", "SW", "W", "NW")):
        a = k * math.pi / 4
        lon, lat = back.transform(x + 900 * math.sin(a), y + 900 * math.cos(a))
        node, offset = ox.distance.nearest_nodes(graph, X=lon, Y=lat, return_dist=True)
        # The hypothetical site IS the graph node, not the ring target.
        sites.append(dict(id=label, node=int(node), lon=graph.nodes[node]["x"], lat=graph.nodes[node]["y"],
                          target_offset_m=float(offset), destination_connector_m=0))
    if len({s["node"] for s in sites}) != 8:
        raise ValueError("Duplicate hypothetical sites")
    rows = []
    for school in schools:
        rows.append(dict(id=school["feature_id"], snap=school["snap"], lon=school["longitude"],
                         lat=school["latitude"], distances_m=[], status=[]))
    for site in sites:
        distances = nx.single_source_dijkstra_path_length(graph.reverse(copy=False), site["node"], weight="length")
        for row in rows:
            snap = row["snap"]
            length, status = None, "snap_rejected"
            if snap and snap["accepted"]:
                status = "unreachable"
                if snap["node"] in distances:
                    length = distances[snap["node"]] + snap["distance_m"]
                    status = "routed"
            row["distances_m"].append(length)
            row["status"].append(status)
    return dict(version=1, city=city, graph=info, files=manifest["files"]["network.graphml"],
                attribution=data.recipe()["attribution"], license="ODbL-1.0", threshold_m=1200,
                recipe=cfg, diagnostics=diagnostics, sites=sites, schools=rows)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(walking_site_matrix(sys.argv[1]), allow_nan=False))
    else:
        mcp.run(transport="stdio", show_banner=False)
