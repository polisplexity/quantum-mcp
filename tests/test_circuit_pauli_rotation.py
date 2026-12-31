"""Independent operator and live MCP checks for Pauli rotation synthesis."""

import cmath
import itertools
import json
import math
import sys
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client


def reference(word, quarters):
    """Build cos(theta/2) I - i sin(theta/2) P from P acting on each basis ket."""
    half = quarters * math.pi / 8
    size = 1 << len(word)
    matrix = [[complex(math.cos(half) if r == c else 0) for c in range(size)]
              for r in range(size)]
    for col in range(size):
        row = col
        amplitude = -1j * math.sin(half)
        for bit, axis in enumerate(reversed(word)):
            mask = 1 << bit
            if axis in "XY":
                row ^= mask
            if axis in "YZ" and col & mask:
                amplitude *= -1
            if axis == "Y":
                amplitude *= 1j
        matrix[row][col] += amplitude
    return matrix


class PauliRotationTests(unittest.TestCase):
    def test_complete_matrices_including_phase_and_idle_wires(self):
        for width in (1, 2, 3):
            for letters in itertools.product("IXYZ", repeat=width):
                word = "".join(letters)
                for k in range(-8, 9):
                    with self.subTest(pauli=word, quarters=k):
                        out = api.circuit_pauli_rotation(word, k, 4)
                        factor = cmath.exp(1j * math.pi * out["phase_correction_pi_over_8"] / 8)
                        matrix = api.circuit_unitary(out["request"])["matrix"]
                        target = reference(word, k)
                        self.assertEqual(len(matrix), len(target))
                        self.assertLess(max(abs(factor * complex(*value) - target[r][c])
                                            for r, row in enumerate(matrix)
                                            for c, value in enumerate(row)), 1e-10)

    def test_equivalent_ratios_and_little_endian(self):
        a = api.circuit_pauli_rotation("IzI", -6, 8)
        b = api.circuit_pauli_rotation("IZI", -3, 4)
        self.assertEqual(a["request"], b["request"])
        self.assertEqual(a["phase_correction_pi_over_8"], 3)
        self.assertEqual(a["pauli"], "IZI")
        self.assertEqual([g["qubits"] for g in a["request"]["gates"]], [[1], [1]])
        self.assertEqual(api.circuit_pauli_rotation("XI", 1)["request"]["gates"],
                         [{"gate": "x", "qubits": [1]}])

    def test_global_phase_and_full_turns(self):
        for word, n, d, phase in (("III", 1, 4, 15), ("XYZ", 2, 1, 8), ("X", 4, 1, 0),
                                  ("Y", 0, 1, 0)):
            out = api.circuit_pauli_rotation(word, n, d)
            self.assertEqual(out["request"]["gates"], [])
            self.assertEqual(out["phase_correction_pi_over_8"], phase)

    def test_maximum_width_and_resource_budget(self):
        out = api.circuit_pauli_rotation("Y" * 8, 3, 4, shots=4096, seed=2**32 - 1)
        self.assertEqual(out["gate_count"], 48)
        self.assertEqual(out["qubits"], 8)
        self.assertEqual(out["request"]["readout_error"], 0.0)
        api.circuit_validate(out["request"])

    def test_angles_never_rounded(self):
        for n, d in ((1, 3), (-1, 8), (2**50, 4 * 2**50 + 1), (1, 2**53 - 1)):
            with self.assertRaisesRegex(ValueError, "pi/4"):
                api.circuit_pauli_rotation("X", n, d)
        out = api.circuit_pauli_rotation("Z", 2**53 - 1)
        self.assertEqual(out["phase_correction_pi_over_8"], 4)
        self.assertEqual(out["request"]["gates"], [{"gate": "z", "qubits": [0]}])

    def test_strict_inputs_even_for_empty_circuit(self):
        for word in ("", "I" * 9, "ı", "XZ ", "A", None, ["Z"]):
            with self.assertRaisesRegex(ValueError, "pauli"):
                api.circuit_pauli_rotation(word, 0)
        for key, values in (("numerator", [True, 1.0, "1", -(2**53), 2**53]),
                            ("denominator", [True, 1.0, "1", 0, -1, 2**53]),
                            ("shots", [False, 0, 4097]), ("seed", [True, -1, 2**32])):
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    api.circuit_pauli_rotation(**{"pauli": "I", "numerator": 0, key: value})


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class PauliRotationMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_rotacion_pauli(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        tool = "circuit_pauli_rotation"
        params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                       args=["-B", "-m", "quantum_mcp", "circuit-serve"])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            self.assertIn(tool, {t.name for t in (await session.list_tools()).tools})

            async def call(name, **kwargs):
                result = await session.call_tool(name, kwargs)
                self.assertFalse(result.isError, result.content[0].text)
                return json.loads(result.content[0].text)

            self.assertIn(tool, (await call("circuit_capabilities"))["operations"])
            job = dict(pauli="YIX", numerator=-3, denominator=4, shots=81, seed=13)
            block = await call(tool, **job)
            for k in (-3, 3):
                target = [[[z.real, z.imag] for z in row] for row in reference("YIX", k)]
                check = await call("circuit_check_unitary", request=block["request"], matrix=target)
                self.assertTrue(check["target_is_unitary"])
                self.assertEqual(check["matches_up_to_phase"], k == -3)
                if k == -3:
                    self.assertAlmostEqual(check["global_phase_radians"], 3 * math.pi / 8)
            for edit, reason in ((dict(numerator=1, denominator=3), "pi/4"),
                                 (dict(pauli="QIX"), "pauli"), (dict(numerator=True), "numerator")):
                rejected = await session.call_tool(tool, dict(job, **edit))
                self.assertTrue(rejected.isError)
                self.assertIn(reason, rejected.content[0].text)
            recovered = await call(tool, **dict(job, numerator=4))
            self.assertEqual(recovered["request"]["seed"], 13)
            counts = await call("circuit_simulate", request=recovered["request"])
            self.assertEqual(counts["counts"], {"101": 81})


if __name__ == "__main__":
    unittest.main()
