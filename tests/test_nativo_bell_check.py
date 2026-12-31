# test_nativo_bell_check.py
# Prueba de humo de tools/nativo_bell_check.py: evaluación de eventos (pura), digest,
# archivo histórico de la etapa 02 (solo si existe junto al script) y Aer CPU local.
# Simulación local; no hay hardware ni proveedores.
import importlib.util, os, sys, unittest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_bell_check as nb

L = nb.LABELS


def case(values):
    return nb.evaluate("synthetic", dict(zip(L, values)))


class TestEvaluate(unittest.TestCase):
    def test_unidades_de_distancia(self):
        casos = [(512, 0, 0, 512), (308, 204, 0, 512), (307, 205, 0, 512),
                 (307, 0, 0, 717), (0, 512, 512, 0), (500, 10, 7, 507), (507, 0, 0, 517)]
        self.assertEqual([case(v)["distance_units"] for v in casos], [0, 204, 205, 205, 1024, 17, 5])

    def test_umbral_y_conservacion_de_11(self):
        # 204*5 <= 1024 pasa; 205*5 > 1024 no pasa. La masa de 11 se mantiene en su etiqueta.
        self.assertTrue(case((308, 204, 0, 512))["passed"])
        self.assertFalse(case((307, 205, 0, 512))["passed"])
        self.assertEqual(case((307, 205, 0, 512))["request"]["counts"]["11"], 512)

    def test_intervalo(self):
        r = case((500, 10, 7, 507))
        self.assertAlmostEqual(r["interval"][0], max(0.0, r["tvd"] - nb.RADIUS))
        self.assertEqual(case((0, 512, 512, 0))["interval"][1], 1.0)
        self.assertEqual(case((512, 0, 0, 512))["interval"][0], 0.0)

    def test_histograma_invalido(self):
        for malo in ((512, 0, 0, 511), (512.0, 0, 0, 512), (-1, 513, 0, 512)):
            with self.assertRaises(RuntimeError):
                case(malo)
        with self.assertRaises(RuntimeError):
            nb.evaluate("x", {"00": 1024})

    def test_digest_estable(self):
        self.assertEqual(nb.digest({"b": 1, "a": 2}), nb.digest({"a": 2, "b": 1}))
        self.assertEqual(len(nb.digest({})), 64)


class TestArchivo(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(nb.ARCHIVE), "archivo histórico de la etapa 02 ausente")
    def test_archivo_historico(self):
        rec = nb.archive()
        self.assertEqual(rec["counts"], {"00": 507, "11": 517})


class TestGanchoYValidaciones(unittest.TestCase):
    def test_gancho_bloquea_red_procesos_y_perfiles(self):
        for evento in ("socket.connect", "socket.getaddrinfo", "http.client.request",
                       "os.exec", "os.spawn", "subprocess.Popen", "os.system", "os.fork"):
            with self.assertRaises(PermissionError, msg=evento):
                nb.offline(evento, ())
        for ruta in ("/home/u/.qiskit/qiskit-ibm.json", "C:/Users/u/.aws/credentials",
                     "x/.AZURE/config", "d/qiskit-ibm.json"):
            with self.assertRaises(PermissionError, msg=ruta):
                nb.offline("open", (ruta,))

    def test_gancho_permite_lecturas_normales(self):
        self.assertIsNone(nb.offline("open", ("datos/archivo.json",)))
        self.assertIsNone(nb.offline("open", (3,)))
        self.assertIsNone(nb.offline("import", ("json",)))

    def test_require(self):
        nb.require(True, "no debe fallar")
        with self.assertRaises(RuntimeError):
            nb.require(False, "falla")

    def test_archivo_alterado_se_rechaza(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            falso = pathlib.Path(d) / "sampler.json"
            falso.write_text("{}", encoding="utf8")
            original = nb.ARCHIVE
            nb.ARCHIVE = falso
            try:
                with self.assertRaisesRegex(RuntimeError, "Unexpected stage 02 archive"):
                    nb.archive()
            finally:
                nb.ARCHIVE = original

    def test_run_exige_versiones_fijadas(self):
        original = nb.version
        nb.version = lambda paquete: "0.0.0"
        try:
            with self.assertRaisesRegex(RuntimeError, "pinned"):
                nb.run()
        finally:
            nb.version = original


def archivo_sintetico():
    """Réplica construida a mano del archivo de la etapa 02 (no depende de la muestra
    original, que no vive en este repositorio): mismos campos y digests coherentes."""
    spec = dict(schema_version=1, gates=[dict(gate="h", qubits=[0]), dict(gate="cx", qubits=[0, 1])],
                qubits=2, shots=nb.SHOTS, seed=nb.SEED, readout_error=0.0)
    local = dict(primitive="SamplerV2", execution_mode="local-testing", physical_device=False)
    result = dict(backend="aer_simulator", device="CPU", method="statevector",
                  execution_kind="ideal-simulation", max_parallel_threads=1,
                  bit_order="q[n-1]...q[0]", seed=nb.SEED, shots=nb.SHOTS, qubits=2,
                  schema_version=1, gate_count=2, readout_error=0.0,
                  counts={"00": 507, "11": 517}, ideal_probabilities=nb.IDEAL,
                  expected_probabilities=nb.IDEAL, input_sha256=nb.digest(spec),
                  versions=dict(qiskit="2.6.2", qiskit_aer="0.18.4", qiskit_ibm_runtime="0.52.1"),
                  **local)
    common = {k: v for k, v in result.items() if k not in local}
    common["versions"] = {k: v for k, v in result["versions"].items() if k != "qiskit_ibm_runtime"}
    caso = dict(case="bell", request=spec, result=result,
                runtime_mcp_sha256=nb.digest(result),
                direct_sha256=nb.digest(common), common_sha256=nb.digest(common))
    return dict(launch="installed", direct_aer_equal=True,
                capabilities=dict(execution="local-only"), cases=[caso])


class TestArchivoManipuladoConHashFijado(unittest.TestCase):
    """Un archivo alterado cuyo SHA-256 se vuelve a fijar debe seguir rechazado por el
    contenido (origen, recibo, digests), no solo por el hash. Simulación local, sin hardware."""

    def _archive_con(self, mutar):
        import json, pathlib, tempfile
        from hashlib import sha256
        datos = archivo_sintetico()
        mutar(datos)
        payload = json.dumps(datos).encode("utf8")
        with tempfile.TemporaryDirectory() as d:
            falso = pathlib.Path(d) / "sampler.json"
            falso.write_bytes(payload)
            viejo = nb.ARCHIVE, nb.ARCHIVE_SHA256
            nb.ARCHIVE, nb.ARCHIVE_SHA256 = falso, sha256(payload).hexdigest()
            try:
                return nb.archive()
            finally:
                nb.ARCHIVE, nb.ARCHIVE_SHA256 = viejo

    def _bell(self, datos):
        return [c for c in datos["cases"] if c["case"] == "bell"][0]

    def test_sin_mutacion_se_acepta(self):
        # Control positivo: el mismo mecanismo de re-fijado acepta el archivo intacto.
        self.assertEqual(self._archive_con(lambda d: None)["counts"], {"00": 507, "11": 517})

    def test_origen_inesperado(self):
        for mutar in (lambda d: d.update(launch="source"),
                      lambda d: d.update(direct_aer_equal=False),
                      lambda d: d["capabilities"].update(execution="remote")):
            with self.assertRaisesRegex(RuntimeError, "Unexpected archive origin"):
                self._archive_con(mutar)

    def test_recibo_con_conteos_alterados(self):
        def mutar(d):
            self._bell(d)["result"]["counts"] = {"00": 508, "11": 516}
        with self.assertRaisesRegex(RuntimeError, "Invalid Bell receipt digest"):
            self._archive_con(mutar)

    def test_peticion_alterada(self):
        def mutar(d):
            self._bell(d)["request"]["seed"] = 1
        with self.assertRaisesRegex(RuntimeError, "Invalid Bell receipt digest"):
            self._archive_con(mutar)

    def test_dos_casos_bell_es_ambiguo(self):
        with self.assertRaises(ValueError):
            self._archive_con(lambda d: d["cases"].append(dict(self._bell(d))))


@unittest.skipUnless(importlib.util.find_spec("qiskit_aer"), "requiere qiskit-aer")
class TestDirecto(unittest.TestCase):
    def test_aer_cpu_reproduce_histograma(self):
        counts, probs = nb.direct()
        self.assertEqual(counts, {"00": 507, "01": 0, "10": 0, "11": 517})
        self.assertAlmostEqual(probs["00"], 0.5, places=12)

    def test_histograma_es_bell_y_conserva_disparos(self):
        # Oráculo independiente: un par de Bell solo da 00 y 11, y la suma es SHOTS.
        counts, probs = nb.direct()
        self.assertEqual(counts["01"] + counts["10"], 0)
        self.assertEqual(sum(counts.values()), nb.SHOTS)
        self.assertAlmostEqual(sum(probs.values()), 1.0, places=12)
        self.assertAlmostEqual(probs["01"] + probs["10"], 0.0, places=12)

    def test_distribucion_ideal_distinta_se_rechaza(self):
        # Control negativo: si la referencia analítica no coincide, direct() falla.
        original = nb.IDEAL
        nb.IDEAL = dict(original, **{"00": 0.4, "11": 0.6})
        try:
            with self.assertRaisesRegex(RuntimeError, "Statevector disagrees"):
                nb.direct()
        finally:
            nb.IDEAL = original

    def test_visibilidad_de_dispositivos_no_aislada_se_rechaza(self):
        # Control negativo: si Aer ve algo más que la CPU, no se acepta.
        import qiskit_aer
        original = qiskit_aer.AerSimulator.available_devices
        qiskit_aer.AerSimulator.available_devices = lambda self: ("CPU", "GPU")
        try:
            with self.assertRaisesRegex(RuntimeError, "isolated CPU"):
                nb.direct()
        finally:
            qiskit_aer.AerSimulator.available_devices = original
        self.assertEqual(nb.direct()[0]["00"], 507)  # regresión: restaurado


if __name__ == "__main__":
    unittest.main()
