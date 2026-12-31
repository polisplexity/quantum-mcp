"""Enrutado de runtime.execute para leap_compare con worker fabricado (sin dimod).

Oraculos escritos a mano e independientes de _enumerate: energias de los tres modelos fijadas como
tablas literales. Los conteos del archivo (QPU historico de D-Wave) se tratan como evidencia
historica; lo unico que se calcula aqui es enumeracion clasica local. Sin proveedores ni hardware.
"""

import asyncio
import unittest
from copy import deepcopy
from unittest.mock import patch

from quantum_mcp import leap_api as api, runtime
from test_runtime_gates import free_slots

# Tablas literales (bits en el orden de variables activas; spin: 0 -> -1, 1 -> +1).
EXPECTED = {
    "triangle-ising": {"000": 3, "001": -1, "010": -1, "011": -1, "100": -1, "101": -1, "110": -1, "111": 3},
    "triangle-qubo": {"000": 0, "001": 0, "010": 0, "011": 1, "100": 0, "101": 1, "110": 1, "111": 3},
    "single-ising": {"0": -1, "1": 1},
}
OPTIMA = {
    "triangle-ising": ["001", "010", "011", "100", "101", "110"],
    "triangle-qubo": ["000", "001", "010", "100"],
    "single-ising": ["0"],
}
MODEL_TYPE = {"triangle-ising": "ising", "triangle-qubo": "qubo", "single-ising": "ising"}


def request(fixture="triangle-ising"):
    return {"schema_version": 1, "fixture": fixture}


def receipt(fixture="triangle-ising"):
    req = request(fixture)
    return {"request": req, "input_sha256": api.prepare(req)["input_sha256"],
            "execution_kind": "local-leap-history", "versions": dict(api.SDK),
            "physical_device": False, "sampling": False,
            "exact": [{"bits": b, "energy": e} for b, e in EXPECTED[fixture].items()]}


class LeapRoutingTests(unittest.TestCase):
    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("leap_compare", req))
        return out, seen

    def rejected(self, result, req=None, exc=RuntimeError):
        req = req or result["request"]
        with self.assertRaises(exc):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_routing_minima_and_historical_flags(self):
        for name, table in EXPECTED.items():
            with self.subTest(fixture=name):
                out, seen = self.execute(receipt(name), request(name))
                self.assertEqual([op for op, _ in seen], ["leap_compare"])
                self.assertEqual(out["minimum"], min(table.values()))
                self.assertEqual(out["optima"], OPTIMA[name])
                self.assertEqual(out["model_type"], MODEL_TYPE[name])
                self.assertEqual(out["reads"], 100)
                self.assertEqual((out["physical_device"], out["sampling"], out["submitted"], out["hybrid"]),
                                 (False, False, False, False))
                self.assertEqual(out["historical_execution"], "direct-qpu")
                self.assertEqual(out["solver"], "Advantage2_system1.5")
                self.assertGreater(out["wall_ns"], 0)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_archived_samples_are_consistent_with_hand_tables(self):
        for name, table in EXPECTED.items():
            with self.subTest(fixture=name):
                out, _ = self.execute(receipt(name), request(name))
                samples = out["samples"]
                self.assertEqual(sum(s["occurrences"] for s in samples), 100)
                self.assertEqual([s["bits"] for s in samples], sorted({s["bits"] for s in samples}))
                for s in samples:
                    self.assertEqual(s["energy"], table[s["bits"]])
                    self.assertEqual(s["gap"], s["energy"] - min(table.values()))
                self.assertEqual(out["optimal_reads"], sum(s["occurrences"] for s in samples if s["gap"] == 0))
                self.assertLessEqual(out["optimal_reads"], 100)
                self.assertGreater(out["timing"]["qpu_access_time"], 0)

    def test_payload_is_the_exact_request(self):
        _, seen = self.execute(receipt("triangle-qubo"), request("triangle-qubo"))
        self.assertEqual(seen[0][1], b'{"schema_version":1,"fixture":"triangle-qubo"}')

    def test_tampered_energy_table(self):
        base = receipt()
        wrong = deepcopy(base)
        wrong["exact"][0]["energy"] = -1
        self.rejected(wrong)
        short = deepcopy(base)
        short["exact"].pop()
        self.rejected(short)
        swapped = deepcopy(base)
        swapped["exact"][1], swapped["exact"][2] = swapped["exact"][2], swapped["exact"][1]
        self.rejected(swapped)
        floating = deepcopy(base)
        floating["exact"][0]["energy"] = 3.0
        self.rejected(floating)
        # el modelo qubo no puede responder con la tabla del ising
        other = receipt("triangle-qubo")
        other["exact"] = receipt("triangle-ising")["exact"]
        self.rejected(other)

    def test_tampered_receipt_fields(self):
        for key, value in (("execution_kind", "remote"), ("input_sha256", "0" * 64),
                           ("versions", {"dimod": "0.0.0"}), ("physical_device", True),
                           ("sampling", True), ("request", request("single-ising"))):
            with self.subTest(field=key):
                wrong = receipt()
                wrong[key] = value
                self.rejected(wrong, request())
        extra = receipt()
        extra["submitted"] = True
        self.rejected(extra, request())
        missing = receipt()
        del missing["exact"]
        self.rejected(missing, request())
        self.rejected("no-es-un-dict", request())

    def test_tampered_archive_data(self):
        data = api._dataset()
        zero = deepcopy(data)
        zero["cases"][0]["answer"]["timing"]["qpu_access_time"] = 0
        fewer = deepcopy(data)
        fewer["cases"][0]["reads"] = 99
        wrong_energy = deepcopy(data)
        wrong_energy["cases"][1]["offset"] = 1
        cases = (("tiempo", zero, "triangle-ising", "triangle-qubo"),
                 ("lecturas", fewer, "triangle-ising", "single-ising"),
                 ("offset", wrong_energy, "triangle-qubo", "triangle-ising"))
        for label, tampered, hit, untouched in cases:
            with self.subTest(change=label), patch.object(api, "_dataset", return_value=tampered):
                self.rejected(receipt(hit), request(hit))
                # el modelo no alterado sigue pasando: el rechazo es especifico del caso adulterado
                out, _ = self.execute(receipt(untouched), request(untouched))
                self.assertEqual(out["minimum"], min(EXPECTED[untouched].values()))

    def test_invalid_requests_never_reach_worker(self):
        bad = [{}, {"schema_version": 1}, {"fixture": "triangle-ising"}, request("otro"),
               {"schema_version": 2, "fixture": "triangle-ising"},
               {"schema_version": True, "fixture": "triangle-ising"},
               {"schema_version": 1, "fixture": "triangle-ising", "reads": 10},
               {"schema_version": 1, "fixture": ["triangle-ising"]}, None, []]
        for req in bad:
            with self.subTest(req=req):
                seen = []

                async def fake(op, payload, scratch):
                    seen.append(op)
                    return {}
                with patch.object(runtime, "_invoke", fake), self.assertRaises((ValueError, TypeError)):
                    asyncio.run(runtime.execute("leap_compare", req))
                self.assertEqual(seen, [])
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
