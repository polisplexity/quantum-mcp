"""Capture a native and stdio Urban MCP result from the same locked snapshot."""
import asyncio
from contextlib import AsyncExitStack
import json
from pathlib import Path
import subprocess
from tempfile import mkdtemp

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from run_bell_pilot import call

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "runs" / "walking-v1"
URBAN = ROOT.parent / "urban-mcp"
CITIES = ("helsinki", "amsterdam")


def new_run():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    return Path(mkdtemp(prefix="walking-local-", dir=OUT.parent))


def output_path(path):
    target = Path(path).resolve()
    if target.is_relative_to(OUT.resolve()):
        raise ValueError("Keep walking-v1 read-only")
    return target


def args():
    return ["run", "--rm", "-i", "--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--memory=3g", "--cpus=2", "--pids-limit=128",
            "--tmpfs=/tmp:rw,noexec,nosuid,size=128m",
            "-v", f"{URBAN / '.urban-mcp/walking/inputs'}:/data/inputs:ro",
            "-v", f"{HERE / 'walking_matrix.py'}:/tmp_matrix.py:ro",
            "--entrypoint", "python", "urban-mcp-walking:dev", "/tmp_matrix.py"]


async def collect(destination=None):
    destination = new_run() if destination is None else output_path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    print("Matrices:", destination, flush=True)
    locked = json.loads((URBAN / "cases/two-city-walking/snapshot.lock.json").read_text())
    for city in CITIES:
        native = json.loads(subprocess.check_output(["docker", *args(), city]))
        async with AsyncExitStack() as stack:
            config = StdioServerParameters(command="docker", args=args())
            read, write = await stack.enter_async_context(stdio_client(config))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            await call(session, "walking_status", {})
            graph = await call(session, "walking_graph_info", {"city": city})
            result = await call(session, "walking_site_matrix", {"city": city})
            if (result != native or graph != result["graph"] or
                    graph["snapshot_manifest_sha256"] != locked[city]["manifest_sha256"]):
                raise ValueError("Native/MCP mismatch or wrong snapshot")
            path = destination / f"{city}.json"
            raw = json.dumps(result, sort_keys=True, allow_nan=False).encode()
            if path.exists() and path.read_bytes() != raw:
                raise ValueError("Refusing to replace a different matrix")
            if not path.exists():
                with path.open("xb") as target:
                    target.write(raw)
            print(city, len(result["schools"]), "schools, native = MCP", flush=True)


if __name__ == "__main__":
    asyncio.run(collect())
