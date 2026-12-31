"""Run both cities via Quantum MCP and check native parity before IBM execution."""
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
import sys
from run_bell_pilot import open_session, call
from quantum_walking import save, OUT, CITIES, simulate
from collect import collect, new_run


async def run(action):
    source = OUT
    if action in ("local", "reproduce"):
        destination = new_run()
        print("Local output:", destination, flush=True)
    if action == "reproduce":
        await collect(destination)
        source = destination
        action = "local"
    args = [str(Path(__file__).with_name("quantum_walking.py"))]
    if source != OUT:
        args.extend(["--matrix-dir", str(source)])
    if action == "submit":
        args.append("--enable-one-open-job")
    async with AsyncExitStack() as stack:
        session = await open_session(stack, args)
        if action == "local":
            for city in CITIES:
                r = await call(session, "simulate_walking", {"city": city})
                native = simulate(city, source)
                if any(r[k] != native[k] for k in ("matrix_sha256", "model", "pairs", "winners", "aer")):
                    raise ValueError("Quantum MCP mismatch")
                save(destination / f"{city}-aer.json", r)
                print(city, "Aer native = MCP", [x["optimal"] for x in r["aer"]])
            if not (await session.call_tool("simulate_walking", {"city": "invalid"})).isError:
                raise ValueError("Unexpected city accepted")
        elif action == "submit":
            print(await call(session, "submit_open_walking", {}))
        elif action == "result":
            r = await call(session, "walking_hardware_result", {})
            print(r["status"], r.get("usage_ru"), r.get("usage_seconds"))
            for t in r.get("tasks", []):
                print(t["city"], t["isa_depth"], t["qpu"])
        else:
            raise ValueError("Choose reproduce, local, submit or result")


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
