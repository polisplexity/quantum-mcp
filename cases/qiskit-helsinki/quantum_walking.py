"""Quantum MCP stdio server. One explicit, bounded Open Plan job for both matrices."""
import json
import logging
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from mcp.server.fastmcp import FastMCP
from qiskit import transpile, qasm2
from qiskit_ibm_runtime import SamplerV2
from collect import output_path
from pair_model import CITIES, OUT, SHOTS, TVD_LIMIT, simulate, decode, prepare, digest, recorded_result
from ibm_open import connect

server = FastMCP("Quantum MCP walking pilot", log_level="WARNING")
logging.getLogger("qiskit").setLevel(logging.WARNING)
MATRIX_DIR = OUT
LIVE = OUT.parent / "walking-hardware"
JOB = LIVE / "job.json"
RESULT = LIVE / "hardware.json"
LOCK = LIVE / "submit.lock"


def save(path, data):
    payload = json.dumps(data, indent=2, allow_nan=False)
    target = output_path(path)
    # Publish a complete file atomically, leaving any existing receipt untouched.
    temp = NamedTemporaryFile(dir=target.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with temp:
            temp.write(payload)
        os.link(temp.name, target)
    finally:
        Path(temp.name).unlink(missing_ok=True)


@server.tool()
def simulate_walking(city: str) -> dict:
    """Run the locked two-of-eight city experiment locally with Qiskit Aer."""
    return simulate(city, MATRIX_DIR)


def submit():
    if any(p.exists() or (OUT / p.name).exists() for p in (JOB, LOCK, RESULT)):
        raise RuntimeError("Job already attempted. Retrieve it instead of resubmitting.")
    start = time.perf_counter()
    circuits, tasks = [], []
    for city in CITIES:
        qc, task = prepare(city)
        local = json.loads((OUT / f"{city}-aer.json").read_text())
        if (local["matrix_sha256"] != task["matrix_sha256"] or local["model"] != task["model"]
                or not all(r["passes"] for r in local["aer"])):
            raise RuntimeError("Run and verify the local pilot first")
        tasks.append(task)
        circuits.append(qc)
    service = connect()
    crn = service.active_instance()
    usage = service.usage()
    if usage.get("usage_limit_reached", True) or usage.get("usage_remaining_seconds", 0) < 30:
        raise RuntimeError("Insufficient verified Open Plan quota")
    backend = service.least_busy(instance=crn, operational=True, simulator=False, min_num_qubits=5)
    if crn != service.active_instance() or getattr(backend, "_instance", None) != crn:
        raise RuntimeError("Refusing a backend outside the selected instance")
    compiled = []
    for qc, task in zip(circuits, tasks):
        isa = transpile(qc, backend=backend, optimization_level=3, seed_transpiler=8142)
        if isa.depth() > 550 or isa.num_nonlocal_gates() > 200:
            raise RuntimeError("ISA budget exceeded")
        task.update(isa_depth=isa.depth(), gates=dict(isa.count_ops()), layout=isa.layout.final_index_layout(),
                    isa_sha256=digest(qasm2.dumps(isa).encode()))
        compiled.append(isa)
    sampler = SamplerV2(mode=backend, options={"max_execution_time": 30})
    record = dict(instance="open-instance", plan="open", region="us-east", backend=backend.name,
                  calibration=str(backend.properties().last_update_date), tasks=tasks, shots=SHOTS,
                  tvd_limit=TVD_LIMIT, prepare_s=time.perf_counter() - start)
    output_path(LIVE).mkdir(parents=True, exist_ok=True)
    with output_path(LOCK).open("x") as f:
        json.dump(record, f)
    job = sampler.run(compiled, shots=SHOTS)
    record.update(job_id=job.job_id())
    save(JOB, record)
    return dict(job_id=job.job_id(), backend=backend.name, shots_each=SHOTS)


def walking_hardware_result() -> dict:
    """Read the pinned receipt offline. An absent or changed receipt is an error."""
    return recorded_result(OUT)


def live_result() -> dict:
    """Recover only a separate job from the explicitly enabled hardware session."""
    if any((OUT / p.name).exists() for p in (JOB, LOCK, RESULT)):
        return walking_hardware_result()
    if RESULT.exists():
        return json.loads(RESULT.read_text())
    if not JOB.exists():
        return {"status": "not submitted"}
    data = json.loads(JOB.read_text())
    service = connect()
    job = service.job(data["job_id"])
    status = job.status()
    if status != "DONE":
        return {"job_id": data["job_id"], "status": status}
    observations = job.result()
    if len(observations) != len(data["tasks"]):
        raise RuntimeError("Incomplete IBM result")
    for pub, task in zip(observations, data["tasks"]):
        task["qpu"] = decode(pub.data.meas.get_counts(), task["pairs"], task["model"]["ideal"])
    data.update(status=status, usage_ru=job.usage(resource_units=True), usage_seconds=job.usage(),
                timestamps=job.metrics().get("timestamps"))
    save(RESULT, data)
    return data


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--matrix-dir", type=Path, default=OUT)
    mode.add_argument("--enable-one-open-job", action="store_true")
    options = parser.parse_args()
    MATRIX_DIR = options.matrix_dir
    if options.enable_one_open_job:
        server.tool(name="submit_open_walking", description="Submit one free Open job with both cities.")(submit)
        server.tool(name="walking_hardware_result")(live_result)
    else:
        server.tool()(walking_hardware_result)
    server.run(transport="stdio")
