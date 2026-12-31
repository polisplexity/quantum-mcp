"""Build the offline viewer from the completed IBM job and matching Urban MCP snapshots."""
import json
import math
from pathlib import Path
from xml.etree.ElementTree import iterparse
from collect import OUT, URBAN, new_run, output_path
from pair_model import digest, oracle, decode, decision_summary, recorded_result


def streets(city, d):
    cfg = d["recipe"]
    scale = math.cos(math.radians(cfg["center_lat"]))

    def xy(lon, lat):
        return [round(300 + (lon - cfg["center_lon"]) * scale * 111320 * .14, 1),
                round(300 - (lat - cfg["center_lat"]) * 111320 * .14, 1)]

    for record in d["schools"] + d["sites"]:
        record["xy"] = xy(record["lon"], record["lat"])
    graph = URBAN / ".urban-mcp/walking/inputs" / city / "network.graphml"
    if digest(graph.read_bytes()) != d["files"]["sha256"]:
        raise ValueError("Graph mismatch")
    keys, nodes, paths = {}, {}, []
    for _, e in iterparse(graph):
        tag = e.tag.split("}")[-1]
        if tag == "data":
            continue
        if tag == "key":
            keys[e.get("id")] = e.get("attr.name")
        if tag == "node":
            point = {keys[a.get("key")]: a.text for a in e}
            x, y = xy(float(point["x"]), float(point["y"]))
            if -8 < x < 608 and -8 < y < 608:
                nodes[e.get("id")] = f"{x},{y}"
        if tag == "edge":
            u, v = e.get("source"), e.get("target")
            if u < v and u in nodes and v in nodes:
                paths.append(f"M{nodes[u]}L{nodes[v]}")
        e.clear()
    return "".join(paths)


def build(destination=None, source=OUT):
    job = recorded_result(source)
    destination = output_path(destination if destination is not None else new_run() / "mapa.html")
    panels = []
    for task in job["tasks"]:
        city = task["city"]
        raw = (source / f"{city}.json").read_bytes()
        d = json.loads(raw)
        if digest(raw) != task["matrix_sha256"] or oracle(d) != task["pairs"]:
            raise ValueError("Matrix mismatch")
        q = task["qpu"]
        if decode(q["counts"], task["pairs"], task["model"]["ideal"]) != q:
            raise ValueError("IBM receipt mismatch")
        lines = streets(city, d)
        panels.append(dict(city=city, streets=lines, sites=d["sites"], schools=d["schools"],
                           pairs=task["pairs"], q=q, decision=decision_summary(q, task["pairs"]),
                           optimum=task["pairs"].index(task["winners"][0])))
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
    html = template.replace("/*DATA*/", json.dumps(panels).replace("</", "<\\/"))
    html = html.replace("@JOB@", job["job_id"]).replace("@RU@", str(job["usage_ru"])).replace("@QPU@", job["backend"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf8") as output:
        output.write(html)
    return destination


if __name__ == "__main__":
    print(build())
