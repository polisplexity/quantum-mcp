"""circuit_mirror con verify: certifica de forma exacta que el espejo se cancela. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


SOURCE = _req(("h", [0]), ("t", [0]), ("cx", [0, 1]), ("s", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MirrorVerifyMcpTests(unittest.TestCase):
    def test_mcp_espejo_certificado_uso_mirror_verify(self):
        _, err, text = asyncio.run(_call("circuit_mirror", {"request": SOURCE, "verify": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["gate_count"], 8)
        self.assertTrue(out["verified"]["identity"])
        # el espejo devuelto, pasado a circuit_is_identity, coincide con la certificacion
        _, err, text = asyncio.run(_call("circuit_is_identity", {"request": out["request"]}))
        self.assertFalse(err, text)
        self.assertTrue(json.loads(text)["identity"])

    def test_mcp_sin_verify_no_trae_verified(self):
        _, err, text = asyncio.run(_call("circuit_mirror", {"request": SOURCE}))
        self.assertFalse(err, text)
        self.assertNotIn("verified", json.loads(text))

    def test_mcp_rechaza_verify_no_booleano(self):
        _, err, _ = asyncio.run(_call("circuit_mirror", {"request": SOURCE, "verify": "si"}))
        self.assertTrue(err)


class MirrorVerifyUnitTests(unittest.TestCase):
    def test_vacio_y_ancho_grande(self):
        self.assertTrue(api.circuit_mirror(_req(), verify=True)["verified"]["identity"])
        wide = _req(("x", [7]), ("h", [7]), qubits=8)
        self.assertTrue(api.circuit_mirror(wide, verify=True)["verified"]["identity"])

    def test_mas_de_seis_tocados_se_omite(self):
        gates = [("x", [q]) for q in range(7)]
        out = api.circuit_mirror(_req(*gates, qubits=8), verify=True)
        self.assertIsNone(out["verified"]["identity"])
        self.assertIn("skipped", out["verified"])

    def test_verify_invalido(self):
        with self.assertRaises(ValueError):
            api.circuit_mirror(SOURCE, verify="si")

    def test_mirror_previo_intacto(self):
        out = api.circuit_mirror(SOURCE)
        self.assertEqual(out["expected"], "00")
        self.assertNotIn("verified", out)


if __name__ == "__main__":
    unittest.main()
