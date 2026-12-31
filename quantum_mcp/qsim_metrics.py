"""Time a fixed number of state simulations and report whole-worker peak memory."""

from math import isclose
from statistics import median
import sys
from time import perf_counter_ns


REPEATS = 5
_SOURCES = {"win32": "PeakWorkingSetSize", "linux": "ru_maxrss (KiB to bytes)",
            "darwin": "ru_maxrss (bytes)"}


def _peak_bytes():
    if sys.platform == "win32":
        import ctypes as ct
        from ctypes import wintypes as wt

        class ProcessMemoryCounters(ct.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                        ("PeakWorkingSetSize", ct.c_size_t), ("remaining", ct.c_size_t * 7)]

        kernel = ct.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wt.HANDLE
        query = kernel.K32GetProcessMemoryInfo
        query.argtypes = (wt.HANDLE, ct.POINTER(ProcessMemoryCounters), wt.DWORD)
        query.restype = wt.BOOL
        counters = ProcessMemoryCounters()
        counters.cb = ct.sizeof(counters)
        if not query(kernel.GetCurrentProcess(), ct.byref(counters), counters.cb):
            raise ct.WinError(ct.get_last_error())
        return counters.PeakWorkingSetSize
    if sys.platform in ("linux", "darwin"):
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak * 1024 if sys.platform == "linux" else peak
    raise RuntimeError("Peak memory measurement is unavailable on this platform")


def measure(simulate):
    """Include simulation and result retrieval. Imports and sampling are separate."""
    durations = []
    for _ in range(1 + REPEATS):
        start = perf_counter_ns()
        state = simulate()
        durations.append(perf_counter_ns() - start)
    return state, {"first_simulation_ns": durations[0], "warm_simulation_ns": durations[1:],
                   "median_warm_ns": median(durations[1:]), "statevector_bytes": int(state.nbytes),
                   "process_peak_rss_bytes": _peak_bytes(), "memory_source": _SOURCES[sys.platform]}


def check_profile(data, width):
    """Reject missing or inconsistent metrics before sending the worker response."""
    if not isinstance(data, dict):
        raise RuntimeError("Missing qsim profile")
    warm = data.get("warm_simulation_ns")
    norm = data.get("raw_squared_norm")
    fields = ("first_simulation_ns", "median_warm_ns", "statevector_bytes", "process_peak_rss_bytes")
    if (not isinstance(warm, list) or len(warm) != REPEATS
            or type(norm) is not float or not isclose(norm, 1, abs_tol=1e-5, rel_tol=0)
            or any(type(t) is not int or t < 1 for t in warm)
            or any(type(data.get(k)) is not int or data[k] < 1 for k in fields)
            or data["median_warm_ns"] != median(warm)
            or data["statevector_bytes"] != 8 * (1 << width)
            or data["process_peak_rss_bytes"] < data["statevector_bytes"]
            or data.get("memory_source") != _SOURCES.get(sys.platform)):
        raise RuntimeError("Invalid qsim profile")
