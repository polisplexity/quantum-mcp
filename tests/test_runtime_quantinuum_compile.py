"""Enrutado de runtime.execute para quantinuum_compile con worker fabricado.

Oraculo independiente escrito a mano: Rz(1 media vuelta) = -i·Z y PhasedX(1, 0) = -i·X (salvo fase
global), con probabilidades 1/0 conocidas. El SDK se declara instalado solo en la prueba; no se compila nada.
Simulacion local, sin proveedores ni hardware.
"""

import asyncio
from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import quantinuum_api as api, runtime
from test_runtime_gates import free_slots

WIRE = ["q", [0]]


def artifact(kind, params, phase="0.0"):
    return dict(qubits=[WIRE], bits=[], created_qubits=[], discarded_qubits=[],
                implicit_permutation=[[WIRE, WIRE]], phase=phase,
                commands=[dict(op=dict(type=kind, params=params), args=[WIRE])])


Z = {"schema_version": 1, "qubits": 1, "level": 2, "gates": [{"type": "z", "target": 0}]}
X = {"schema_version": 1, "qubits": 1, "level": 1, "gates": [{"type": "x", "target": 0}]}
# solicitud -> (artefacto nativo, probabilidades escritas a mano)
CASES = {"z": (Z, artifact("Rz", ["1.0"]), {"0": 1., "1": 0.}),
         "x": (X, artifact("PhasedX", ["1.0", "0.0"]), {"0": 0., "1": 1.})}


class CompileRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "_installed", return_value=api.SDK)
        patcher.start()
        self.addCleanup(patcher.stop)

    def receipt(self, request, compiled, probs):
        return dict(api._validate(request), versions=api.SDK, sampling=False, physical_device=False,
                    execution_kind="local-quantinuum-h2", compiled=deepcopy(compiled), valid=True,
                    unitary_error=0., probabilities=dict(probs))

    def execute(self, request, result):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
            return result
        with patch.object(runtime, "_invoke", fake):
            return asyncio.run(runtime.execute("quantinuum_compile", request)), seen

    def test_valid_receipts_are_routed_to_check_result_and_stamped(self):
        for label, (request, compiled, probs) in CASES.items():
            with self.subTest(label):
                out, seen = self.execute(request, self.receipt(request, compiled, probs))
                self.assertEqual(seen, ["quantinuum_compile"])
                self.assertEqual(out["reference"], probs)
                self.assertEqual(out["target"], "H2-offline")
                self.assertIs(out["offline_fixture"], True)
                self.assertEqual(out["compiled_gates"], 1)
                self.assertLess(out["independent_error"], 1e-12)
                self.assertEqual(len(out["compiled_sha256"]), 64)
                self.assertEqual(out["tolerance"], api.TOLERANCE)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_global_phase_is_accepted_but_wrong_gate_is_not(self):
        out, _ = self.execute(Z, self.receipt(Z, artifact("Rz", ["1.0"], "1.5"), {"0": 1., "1": 0.}))
        self.assertLess(out["independent_error"], 1e-12)
        # Rz(0.5 vueltas) es S, no Z: la matriz compilada no coincide con la solicitada
        with self.assertRaises(RuntimeError):
            self.execute(Z, self.receipt(Z, artifact("Rz", ["0.5"]), {"0": 1., "1": 0.}))
        # PhasedX es X, no Z
        with self.assertRaises(RuntimeError):
            self.execute(Z, self.receipt(Z, CASES["x"][1], {"0": 1., "1": 0.}))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        def change(edit, key="z"):
            request, compiled, probs = CASES[key]
            result = self.receipt(request, compiled, probs)
            edit(result)
            return request, result
        cases = {
            "no valido": change(lambda r: r.update(valid=False)),
            "valid no booleano": change(lambda r: r.update(valid=1)),
            "error entero": change(lambda r: r.update(unitary_error=0)),
            "error sobre tolerancia": change(lambda r: r.update(unitary_error=1.)),
            "error negativo": change(lambda r: r.update(unitary_error=-1e-9)),
            "probabilidades de X en Z": change(lambda r: r.update(probabilities={"0": 0., "1": 1.})),
            "probabilidades no suman 1": change(lambda r: r.update(probabilities={"0": 1., "1": .5})),
            "probabilidad entera": change(lambda r: r.update(probabilities={"0": 1, "1": 0})),
            "falta una clave": change(lambda r: r.update(probabilities={"0": 1.})),
            "muestreo declarado": change(lambda r: r.update(sampling=True)),
            "dispositivo fisico": change(lambda r: r.update(physical_device=True)),
            "otro tipo de ejecucion": change(lambda r: r.update(execution_kind="local-quantinuum-pecos")),
            "versiones alteradas": change(lambda r: r.update(versions=dict(api.SDK, pytket="0"))),
            "metadatos de otra solicitud": change(lambda r: r.update(input_sha256="0" * 64)),
            "campo extra": change(lambda r: r.update(extra=1)),
            "campo ausente": change(lambda r: r.pop("compiled")),
            "no es dict": (Z, [1]),
            "base no nativa": change(lambda r: r["compiled"]["commands"][0]["op"].update(type="CX")),
            "parametro invalido": change(lambda r: r["compiled"]["commands"][0]["op"].update(params=["nan"])),
            "sin comandos": change(lambda r: r["compiled"].update(commands=[]), "x"),
            "campo desconocido en artefacto": change(lambda r: r["compiled"].update(unknown=0)),
            "permutacion vacia": change(lambda r: r["compiled"].update(implicit_permutation=[])),
        }
        for label, (request, result) in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(request, result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_requests_never_reach_the_worker(self):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
        bad_requests = (dict(Z, level=3), dict(Z, schema_version=2), dict(Z, qubits=57), dict(Z, gates=[]),
                        dict(Z, shots=9), {k: v for k, v in Z.items() if k != "level"})
        for bad in bad_requests:
            with self.subTest(bad), patch.object(runtime, "_invoke", fake), self.assertRaises(ValueError):
                asyncio.run(runtime.execute("quantinuum_compile", bad))
        self.assertEqual(seen, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_missing_sdk_never_reaches_the_worker(self):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
        with patch.object(api, "_installed", return_value={}), patch.object(runtime, "_invoke", fake):
            with self.assertRaises(RuntimeError):
                asyncio.run(runtime.execute("quantinuum_compile", Z))
        self.assertEqual(seen, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
