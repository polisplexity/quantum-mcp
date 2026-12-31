"""CLI de las herramientas de histograma ya medido (compare, marginal, conditional).

Mismos oraculos a mano que por MCP: 00:50,11:50 contra 00:150,11:50 da 0.25; condicionar
q0=1 en 00:50,11:50 deja q1="1" con probabilidad 1 y 50 restantes. Sin circuitos ni hardware.
"""

import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _cli(action, payload):
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", action], input=raw,
                          capture_output=True, cwd=ROOT, timeout=60)
    return done.returncode, done.stdout.decode(), done.stderr.decode()


class HistogramCliTests(unittest.TestCase):
    def test_compare_oracle(self):
        code, out, _ = _cli("circuit-compare-histograms", {
            "first": {"00": 50, "11": 50}, "second": {"00": 150, "11": 50}})
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["total_variation_distance"], 0.25)

    def test_marginal_oracle(self):
        code, out, _ = _cli("circuit-marginal", {"counts": {"00": 50, "11": 50}, "qubits": [0]})
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertEqual(result["marginal"], {"0": 0.5, "1": 0.5})
        self.assertEqual(result["parity_expectation"], 0.0)

    def test_conditional_oracle(self):
        code, out, _ = _cli("circuit-conditional", {
            "counts": {"00": 50, "11": 50}, "given_qubit": 0, "given_value": 1, "qubits": [1]})
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertEqual(result["remaining"], 50)
        self.assertEqual(result["conditional"], {"1": 1.0})

    def test_negatives_exit_2_without_result(self):
        casos = [
            ("circuit-compare-histograms", {"first": {"00": True}, "second": {"11": 5}}),
            ("circuit-compare-histograms", {"first": {"00": "3"}, "second": {"11": 5}}),
            ("circuit-compare-histograms", {"first": {"00": 1.0}, "second": {"11": 5}}),
            ("circuit-marginal", {"counts": {"00": 5}, "qubits": [True]}),
            ("circuit-marginal", {"counts": {"00": 5}, "qubits": [0], "extra": 1}),
            ("circuit-marginal", {"counts": {"00": 5}}),
            ("circuit-conditional", {"counts": {"00": 100}, "given_qubit": 0,
                                     "given_value": 1, "qubits": [1]}),
            ("circuit-conditional", {"counts": {"00": 5}, "given_qubit": 0,
                                     "given_value": 1.0, "qubits": [1]}),
            ("circuit-marginal", [1, 2]),
        ]
        for action, payload in casos:
            with self.subTest(action=action, payload=payload):
                code, out, err = _cli(action, payload)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("error", json.loads(err))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)

    def test_invalid_json_and_listed_in_help(self):
        code, out, err = _cli("circuit-marginal", b"{no json")
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "")
        done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "--help"],
                              capture_output=True, cwd=ROOT, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace"))
        text = done.stdout.decode()
        self.assertIn("95%", text)
        self.assertNotIn("95%%", text)
        for name in ("qutip-ergotropy", "perceval-hbt", "circuit-compare-histograms", "circuit-marginal", "circuit-conditional"):
            self.assertIn(name, text)


HAVE_AER = all(find_spec(name) is not None for name in ("qiskit", "qiskit_aer"))


def _bell():
    from quantum_mcp import circuit_api
    return {**circuit_api.circuit_example(), "shots": 4096, "seed": 77}


class CompareNoiseCliTests(unittest.TestCase):
    """Bell con error de lectura e: P(01)+P(10)=2e(1-e); e=0.25 -> 0.375 (oraculo teorico)."""

    def test_negatives_never_simulate(self):
        for bad in (0, 0.0, -0.1, 0.51, True, "0.1"):
            with self.subTest(error=bad):
                code, out, err = _cli("circuit-compare-noise",
                                      {"request": _bell(), "readout_error": bad})
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertNotIn("Traceback", err)
        code, out, _ = _cli("circuit-compare-noise", {"request": _bell()})
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        code, out, _ = _cli("circuit-compare-noise",
                            {"request": _bell(), "readout_error": 0.1, "extra": 1})
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    @unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
    def test_bell_noise_matches_theory(self):
        # El worker corre aislado (-I -S): necesita un interprete con Qiskit propio.
        done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-compare-noise"],
                              input=json.dumps({"request": _bell(), "readout_error": 0.25}).encode(),
                              capture_output=True, cwd=ROOT, timeout=120,
                              )
        code, out, err = done.returncode, done.stdout.decode(), done.stderr.decode()
        self.assertEqual(code, 0, err)
        r = json.loads(out)
        self.assertEqual(r["execution_kind"], "local simulation")
        ideal, noisy = r["ideal"]["counts"], r["noisy"]["counts"]
        self.assertEqual(set(ideal), {"00", "11"})
        mixed = (noisy.get("01", 0) + noisy.get("10", 0)) / 4096
        sigma = (0.375 * 0.625 / 4096) ** 0.5
        self.assertLess(abs(mixed - 0.375), 5 * sigma)
        self.assertGreater(r["comparison"]["total_variation_distance"], 0.3)

    @unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
    def test_cli_lectura_asimetrica_uso_cli_ruido_asimetrico(self):
        # Oraculo a mano: X en 1 qubit, p=P(leer 1|0)=.1, q=P(leer 0|1)=.3 -> lee 1 con .7.
        ideal = {"schema_version": 1, "qubits": 1, "shots": 4096, "seed": 7,
                 "readout_error": 0.0, "gates": [{"gate": "x", "qubits": [0]}]}

        def run(payload):
            done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-compare-noise"],
                                  input=json.dumps(payload).encode(), capture_output=True,
                                  cwd=ROOT, timeout=120)
            return done.returncode, done.stdout.decode(), done.stderr.decode()

        base = {"request": ideal, "readout_error": 0.1}
        code, out, err = run({**base, "readout_error_one": 0.3, "correct_readout": True})
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertEqual(report["noisy"]["readout_error_one"], 0.3)
        self.assertEqual(report["ideal"]["counts"], {"1": 4096})
        self.assertAlmostEqual(report["noisy"]["counts"]["1"] / 4096, 0.7, delta=0.04)
        # Regresion: sin la clave el flip es simetrico (lee 1 con .9) y no se informa la clave.
        code, out, err = run(base)
        self.assertEqual(code, 0, err)
        plain = json.loads(out)
        self.assertNotIn("readout_error_one", plain["noisy"])
        self.assertAlmostEqual(plain["noisy"]["counts"]["1"] / 4096, 0.9, delta=0.04)
        # Negativos: tipo erroneo, fuera de rango y 0.5 con correccion -> codigo 2, sin salida ni rutas.
        for bad in ({"readout_error_one": "0.3"}, {"readout_error_one": True},
                    {"readout_error_one": 0.6}, {"readout_error_one": -0.1},
                    {"readout_error_one": 0.5, "correct_readout": True}):
            with self.subTest(bad=bad):
                code, out, err = run({**base, **bad})
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)

    @unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
    def test_significance_in_cli_matches_circuit_significance(self):
        # El veredicto chi-cuadrado sale por la CLI y coincide con circuit-significance sobre los
        # dos histogramas devueltos (oraculo independiente); simulacion local, sin hardware.
        request = {**_bell(), "shots": 1024, "seed": 11}
        done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-compare-noise"],
                              input=json.dumps({"request": request, "readout_error": 0.1}).encode(),
                              capture_output=True, cwd=ROOT, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr.decode())
        report = json.loads(done.stdout.decode())
        sig = report["significance"]
        self.assertIs(sig["significant"], True)
        code, out, _ = _cli("circuit-significance", {
            "first": report["ideal"]["counts"], "second": report["noisy"]["counts"]})
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), sig)
        # Negativo: readout invalido -> codigo 2, sin salida (ya cubierto arriba) tambien con 1024 disparos.
        code, out, err = _cli("circuit-compare-noise", {"request": request, "readout_error": 0.7})
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("Traceback", err)

    @unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
    def test_energy_terms_in_cli_oracle_negatives_and_regression(self):
        # Oraculo: Bell, <Z0 Z1> ideal = 1; con e=0.1 por bit, (1-2e)^2 = 0.64.
        request = {**_bell(), "shots": 4096, "seed": 11}

        def run(payload):
            done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-compare-noise"],
                                  input=json.dumps(payload).encode(), capture_output=True,
                                  cwd=ROOT, timeout=120)
            return done.returncode, done.stdout.decode(), done.stderr.decode()

        base = {"request": request, "readout_error": 0.1}
        code, out, err = run({**base, "energy_terms": [{"qubits": [0, 1], "weight": 1}]})
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        energy = report["energy"]
        self.assertEqual(energy["ideal"]["mean_energy"], 1.0)
        sigma = ((1 - 0.64 ** 2) / 4096) ** 0.5
        self.assertLess(abs(energy["noisy"]["mean_energy"] - 0.64), 6 * sigma, energy)
        self.assertAlmostEqual(energy["difference"],
                               energy["noisy"]["mean_energy"] - 1.0, places=12)
        # regresion: sin energy_terms no hay clave "energy" y los conteos ruidosos coinciden
        code, out, err = run(base)
        self.assertEqual(code, 0, err)
        plain = json.loads(out)
        self.assertNotIn("energy", plain)
        self.assertEqual(plain["noisy"]["counts"], report["noisy"]["counts"])
        # negativos: codigo 2, sin salida, sin traza ni rutas
        for bad in ([], [{"qubits": [0, 5], "weight": 1}], [{"qubits": [0, 1], "weight": True}],
                    [{"qubits": [0, 1]}]):
            with self.subTest(terms=bad):
                code, out, err = run({**base, "energy_terms": bad})
                self.assertEqual((code, out), (2, ""))
                self.assertIn("error", json.loads(err))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)

    @unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
    def test_cvar_alpha_in_cli_oracle_negatives_and_regression(self):
        # Oraculo a mano (como por MCP): Bell, e=0.1, alpha=0.1: P(ZZ=-1)=0.18 >= alpha, asi que
        # el CVaR ruidoso es -1 y el ideal 1; diferencia -2. Simulacion local, sin hardware.
        request = {**_bell(), "shots": 4096, "seed": 11}

        def run(action, payload):
            done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", action],
                                  input=json.dumps(payload).encode(), capture_output=True,
                                  cwd=ROOT, timeout=120)
            return done.returncode, done.stdout.decode(), done.stderr.decode()

        terms = [{"qubits": [0, 1], "weight": 1}]
        base = {"request": request, "readout_error": 0.1, "energy_terms": terms}
        code, out, err = run("circuit-compare-noise", {**base, "cvar_alpha": 0.1})
        self.assertEqual(code, 0, err)
        energy = json.loads(out)["energy"]
        self.assertEqual(energy["ideal"]["cvar"]["energy"], 1.0)
        self.assertEqual(energy["noisy"]["cvar"]["energy"], -1.0)
        self.assertEqual(energy["cvar_difference"], -2.0)
        # regresion: sin cvar_alpha no aparece ninguna clave cvar
        code, out, err = run("circuit-compare-noise", base)
        self.assertEqual(code, 0, err)
        plain = json.loads(out)["energy"]
        self.assertNotIn("cvar_difference", plain)
        self.assertNotIn("cvar", plain["ideal"])
        # circuit-ising-energy: histograma dado, sin simular. 0.25 de 100 disparos = los 25 de menor energia
        counts = {"00": 50, "01": 50}
        code, out, err = run("circuit-ising-energy",
                             {"counts": counts, "terms": [{"qubits": [0], "weight": 1}],
                              "cvar_alpha": 0.25})
        self.assertEqual(code, 0, err)
        self.assertIn("cvar", json.loads(out))
        # negativos: codigo 2, sin salida, sin traza ni rutas
        for payload in ({**base, "cvar_alpha": 0}, {**base, "cvar_alpha": 1.5},
                        {**base, "cvar_alpha": "0.1"}, {**base, "cvar_alpha": True},
                        {"request": request, "readout_error": 0.1, "cvar_alpha": 0.1}):
            with self.subTest(payload=payload.get("cvar_alpha")):
                code, out, err = run("circuit-compare-noise", payload)
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)


if __name__ == "__main__":
    unittest.main()
