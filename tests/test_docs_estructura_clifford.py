"""docs/local-circuits.md: los ejemplos de estructura Clifford coinciden con la API."""

import pathlib
import unittest

from quantum_mcp import circuit_api as api

DOC = (pathlib.Path(__file__).resolve().parent.parent / "docs" / "local-circuits.md")
TOOLS = ("circuit_clifford_tableau", "circuit_stabilizers", "circuit_stabilizer_group",
         "circuit_t_depth", "circuit_entangling_layers")


class DocsEstructuraCliffordTests(unittest.TestCase):
    def test_herramientas_anunciadas_estan_documentadas(self):
        texto = DOC.read_text(encoding="utf-8")
        anunciadas = api.circuit_capabilities()["operations"]
        for nombre in TOOLS:
            self.assertIn(f"`{nombre}`", texto)
            self.assertIn(nombre, anunciadas)

    def test_ejemplos_del_documento_con_bell(self):
        bell = api.circuit_example()
        st = api.circuit_stabilizers(bell)
        self.assertEqual([(g["pauli"], g["sign"]) for g in st["stabilizers"]],
                         [("XX", 1), ("ZZ", 1)])
        grupo = api.circuit_stabilizer_group(bell)
        self.assertEqual(grupo["group_size"], 4)
        self.assertEqual({(e["pauli"], e["sign"]) for e in grupo["elements"]},
                         {("XX", 1), ("YY", -1), ("ZZ", 1)})
        tab = api.circuit_clifford_tableau(bell)
        self.assertTrue(tab["clifford"])
        self.assertEqual(tab["tableau"][0]["z"]["output"], "XX")
        self.assertEqual(api.circuit_t_depth(bell)["t_depth"], 0)
        capas = api.circuit_entangling_layers(bell)
        self.assertEqual((capas["entangling_depth"], capas["layers"][0]["gates"],
                          capas["layers"][0]["pairs"]), (1, [1], [[0, 1]]))

    def test_ejemplo_de_cuatro_qubits_en_dos_capas(self):
        req = {**api.circuit_example(), "qubits": 4, "gates": [
            {"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]},
            {"gate": "cx", "qubits": [2, 3]}, {"gate": "cx", "qubits": [1, 2]}]}
        out = api.circuit_entangling_layers(req)
        self.assertEqual(out["entangling_depth"], 2)
        self.assertEqual([c["gates"] for c in out["layers"]], [[1, 2], [3]])

    def test_t_marca_no_clifford(self):
        req = {**api.circuit_example(), "gates": [{"gate": "t", "qubits": [0]}]}
        self.assertFalse(api.circuit_clifford_tableau(req)["clifford"])


if __name__ == "__main__":
    unittest.main()
