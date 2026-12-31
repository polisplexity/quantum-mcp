"""quantum_mcp.worker.main (operacion "solve") observado EN PROCESO.

El worker solo se ejercitaba por subproceso, no observable en cobertura. Simulacion
local: stdin/stdout falsos, solo la operacion clasica "solve" (sin Qiskit, sin red,
sin hardware ni proveedores). Oraculo escrito a mano, independiente de exact/greedy.
"""

import io
import json
import math
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

from quantum_mcp import api, mapper_api, runtime, t1_engine, worker
from test_mapper import fixture as mapper_fixture

# Sitios X, Y, Z; umbral 1 m; 0.5 = alcanzable, 5 = fuera de umbral.
#   Z cubre o1-o4 (4), X cubre o1,o2,o5, Y cubre o3,o4,o6.
#   Optimo unico {X, Y} = 6 origenes; voraz toma Z (4) y luego X (empate, orden de entrada) = 5; lo informa ordenado: [X, Z].
FILAS = {"o1": [0.5, 5, 0.5], "o2": [0.5, 5, 0.5], "o3": [5, 0.5, 0.5],
         "o4": [5, 0.5, 0.5], "o5": [0.5, 5, 5], "o6": [5, 0.5, 5]}


def _peticion(nombre="Área"):
    return {"schema_version": 1, "name": nombre, "threshold_m": 1,
            "matrix": {"sites": [{"id": s} for s in "XYZ"],
                       "schools": [{"id": k, "distances_m": d, "status": ["routed"] * 3}
                                   for k, d in FILAS.items()]}}


def _correr(operacion, entrada):
    salida = io.BytesIO()
    with mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
            mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
        try:
            worker.main(operacion)
        finally:
            escrito = salida.getvalue()
    return escrito


class WorkerSolveTests(unittest.TestCase):
    def test_solve_coincide_con_oraculo(self):
        peticion = _peticion()
        crudo = _correr("solve", json.dumps(peticion).encode("utf-8"))
        crudo.decode("ascii")  # transporte ASCII puro
        self.assertNotIn(b" ", crudo)  # separadores compactos
        r = json.loads(crudo)
        self.assertEqual(r["execution_kind"], "classical-exact")
        self.assertEqual(r["exact"], [["X", "Y"]])
        self.assertEqual(r["optimum"], 6)
        self.assertEqual(r["greedy"], {"sites": ["X", "Z"], "coverage": 5, "gap": 1})  # se reporta en orden de indice
        self.assertEqual((r["name"], r["sites"], r["origins"], r["threshold_m"]),
                         ("Área", ["X", "Y", "Z"], 6, 1))
        self.assertEqual(r["input_sha256"], api.validate(peticion)["input_sha256"])

    def test_empate_de_optimos_se_conservan_todos(self):
        peticion = _peticion()
        # Si Z tambien alcanza o5 y o6, {X,Z}, {Y,Z} y {X,Y} cubren todo: tres optimos.
        peticion["matrix"]["schools"][4]["distances_m"] = [0.5, 5, 0.5]
        peticion["matrix"]["schools"][5]["distances_m"] = [5, 0.5, 0.5]
        r = json.loads(_correr("solve", json.dumps(peticion).encode()))
        self.assertEqual(r["optimum"], 6)
        self.assertEqual(r["exact"], [["X", "Y"], ["X", "Z"], ["Y", "Z"]])
        self.assertEqual(r["greedy"]["gap"], 0)

    def test_rechazos_no_escriben_nada(self):
        valido = json.dumps(_peticion()).encode()
        casos = {
            "operacion desconocida": ("no_existe", valido),
            "operacion vacia": ("", valido),
            "entrada sobre el limite": ("solve", b" " * (api.MAX_BYTES + 1)),
            "JSON corrupto": ("solve", b"{no es json"),
            "esquema invalido": ("solve", json.dumps({"schema_version": 2}).encode()),
        }
        for etiqueta, (operacion, entrada) in casos.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main(operacion)
                self.assertEqual(salida.getvalue(), b"")

    def test_limite_exacto_se_acepta_en_la_lectura(self):
        # Exactamente MAX_BYTES no es "sobre el limite": llega al analisis y falla por JSON, no por tamano.
        relleno = b"[" + b" " * (api.MAX_BYTES - 2) + b"]"
        self.assertEqual(len(relleno), api.MAX_BYTES)
        with mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(relleno))), \
                mock.patch("sys.stdout", SimpleNamespace(buffer=io.BytesIO())):
            with self.assertRaises((ValueError, TypeError, AttributeError)) as ctx:
                worker.main("solve")
        self.assertNotEqual(str(ctx.exception), "Invalid worker request")


def _aristas_johnson8_2_4():
    """Lee el grafo con un lector propio (independiente de load_graph)."""
    ruta = Path(worker.__file__).parent / "qoblib" / "johnson8-2-4.gph"
    lineas = ruta.read_text("ascii").splitlines()
    assert lineas[0] == "p edge 28 210"
    return {frozenset(map(int, l.split()[1:])) for l in lineas[1:]}


class WorkerQoblibTests(unittest.TestCase):
    """qoblib_solve en proceso: CP-SAT local sobre la instancia publicada johnson8-2-4.

    Oraculo independiente: el optimo publicado (7, del registro de QOBLIB) y la
    comprobacion de independencia con un lector de aristas propio. Simulacion local,
    sin hardware ni proveedores. sys.addaudithook se sustituye para no dejar el
    candado de red instalado en el proceso de pruebas.
    """

    def _resolver(self, instancia="johnson8-2-4"):
        peticion = {"schema_version": 1, "instance": instancia}
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("qoblib_solve", json.dumps(peticion).encode())
        return peticion, json.loads(crudo), gancho

    def test_optimo_publicado_y_conjunto_independiente(self):
        peticion, r, gancho = self._resolver()
        gancho.assert_called_once_with(runtime.worker_offline)
        self.assertEqual(r["request"], peticion)
        self.assertEqual(r["execution_kind"], "local-qoblib-mis")
        self.assertIs(r["physical_device"], False)
        self.assertIs(r["sampling"], False)
        self.assertEqual((r["source"]["vertices"], r["source"]["edges"]), (28, 210))
        obs = r["observed"]
        self.assertEqual((obs["status"], obs["objective"], obs["upper_bound"]), ("OPTIMAL", 7, 7))
        elegidos = obs["selected"]
        self.assertEqual(len(elegidos), 7)
        self.assertEqual(elegidos, sorted(set(elegidos)))
        aristas = _aristas_johnson8_2_4()
        for a, b in combinations(elegidos, 2):
            self.assertNotIn(frozenset((a, b)), aristas)

    def test_entrada_corrupta_o_instancia_desconocida_no_escribe(self):
        casos = {"instancia desconocida": json.dumps({"schema_version": 1, "instance": "otra"}).encode(),
                 "JSON corrupto": b"{no es json"}
        for etiqueta, entrada in casos.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((KeyError, ValueError)):
                        worker.main("qoblib_solve")
                self.assertEqual(salida.getvalue(), b"")


@unittest.skipUnless(mapper_api.mapper_capabilities()["sdk_ready"], "Mapper SDK unavailable")
class WorkerMapperTests(unittest.TestCase):
    """mapper_encode en proceso con el SDK real; oraculo: tabla de energias de test_mapper.fixture
    (suma por mano de k*(k-3)/2 por origen + penalizacion), independiente del convertidor del SDK.
    Simulacion local, sin hardware ni proveedores."""

    DATOS = {"schema_version": 1, "sites": ["A", "B", "C"],
             "origins": [["A"], ["B", "C"], ["A", "C"], []]}

    def _codificar(self, datos):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("mapper_encode", json.dumps(datos).encode())
        return json.loads(crudo), gancho

    def test_codificacion_coincide_con_oraculo(self):
        r, gancho = self._codificar(self.DATOS)
        gancho.assert_called_once_with(runtime.worker_offline)
        ref = mapper_fixture(self.DATOS)
        self.assertEqual(r["execution_kind"], "local-optimization-mapping")
        self.assertEqual(r["sites"], self.DATOS["sites"])
        self.assertEqual(r["origins"], self.DATOS["origins"])
        self.assertEqual(r["energies"], ref["energies"])
        self.assertEqual(r["qubo"], ref["qubo"])
        self.assertEqual(r["ising"], ref["ising"])
        # Pares factibles: energia = -cobertura (A+B cubre 3 de 4 origenes con [A],[B,C],[A,C]).
        self.assertEqual(r["energies"][0b011], -3)
        self.assertEqual(min(r["energies"]), -3)

    def test_entrada_corrupta_no_escribe(self):
        for etiqueta, entrada in {"JSON corrupto": b"{no", "sin sitios": b"{}"}.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((KeyError, ValueError)):
                        worker.main("mapper_encode")
                self.assertEqual(salida.getvalue(), b"")


@unittest.skipUnless(t1_engine._installed() == t1_engine.SDK, "Pinned Qiskit Experiments stack absent")
class WorkerT1Tests(unittest.TestCase):
    """t1_fit en proceso por worker.main. Oraculo independiente del ajuste: las cuentas devueltas
    deben ser compatibles (5 sigmas binomiales) con p1 = 0.03 + 0.94*exp(-t/T1) escrito a mano, y
    el T1 ajustado debe quedar a menos de 5 us del valor verdadero. Simulacion local, sin hardware."""

    PETICION = {"schema_version": 1, "t1_us": 30, "shots": 4096, "seed": 7}

    def _ajustar(self, datos):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("t1_fit", json.dumps(datos).encode())
        return json.loads(crudo), gancho

    def test_ajuste_compatible_con_oraculo(self):
        r, gancho = self._ajustar(self.PETICION)
        gancho.assert_called_once_with(runtime.worker_offline)
        self.assertEqual(r["execution_kind"], "synthetic-characterization")
        self.assertIsNone(r["backend"])
        self.assertIs(r["physical_device"], False)
        self.assertEqual(len(r["counts"]), 26)
        for retardo, par in zip(range(0, 201, 8), r["counts"]):
            self.assertEqual(par["0"] + par["1"], 4096)
            p1 = 0.03 + 0.94 * math.exp(-retardo / 30)
            sigma = math.sqrt(4096 * p1 * (1 - p1))
            self.assertLessEqual(abs(par["1"] - 4096 * p1), 5 * sigma + 1, retardo)
        self.assertAlmostEqual(r["fit"]["t1_us"], 30, delta=5)
        self.assertGreater(r["fit"]["std_us"], 0)

    def test_entrada_invalida_no_escribe(self):
        malas = {"JSON corrupto": b"{no",
                 "T1 fuera de rango": json.dumps({**self.PETICION, "t1_us": 100}).encode(),
                 "clave extra": json.dumps({**self.PETICION, "backend": "x"}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("t1_fit")
                self.assertEqual(salida.getvalue(), b"")


class WorkerQutipTests(unittest.TestCase):
    """qutip_simulate en proceso por worker.main. Oraculo analitico escrito a mano para un qubit en
    +x con H = (omega/2) Z y desfase puro de tasa gamma: <X> = e^(-g t) cos(w t),
    <Y> = e^(-g t) sin(w t), <Z> = 0, traza 1, pureza (1 + X^2 + Y^2)/2. Simulacion local."""

    PETICION = {"schema_version": 1, "omega_rad_per_us": 2.0, "gamma_per_us": 0.5,
                "times_us": [0, 0.25, 0.5, 1, 2]}

    def _simular(self, datos):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("qutip_simulate", json.dumps(datos).encode())
        return json.loads(crudo), gancho

    def setUp(self):
        try:
            import qutip
            if qutip.__version__ != "5.3.0":
                self.skipTest("qutip 5.3.0 ausente")
        except ImportError:
            self.skipTest("qutip ausente")

    def test_series_coinciden_con_oraculo_analitico(self):
        r, gancho = self._simular(self.PETICION)
        gancho.assert_called_once_with(runtime.worker_offline)
        self.assertEqual(r["execution_kind"], "local-dynamics")
        self.assertEqual(r["versions"], {"qutip": "5.3.0"})
        w, g, serie = 2.0, 0.5, r["series"]
        for i, t in enumerate(self.PETICION["times_us"]):
            x = math.exp(-g * t) * math.cos(w * t)
            y = math.exp(-g * t) * math.sin(w * t)
            etiqueta = f"t={t}"
            self.assertAlmostEqual(serie["x"][i], x, delta=1e-7, msg=etiqueta)
            self.assertAlmostEqual(serie["y"][i], y, delta=1e-7, msg=etiqueta)
            self.assertAlmostEqual(serie["z"][i], 0, delta=1e-7, msg=etiqueta)
            self.assertAlmostEqual(serie["trace"][i], 1, delta=1e-9, msg=etiqueta)
            self.assertAlmostEqual(serie["purity"][i], (1 + x * x + y * y) / 2, delta=1e-7, msg=etiqueta)

    def test_sin_desfase_la_pureza_se_conserva(self):
        r, _ = self._simular({**self.PETICION, "gamma_per_us": 0})
        for p in r["series"]["purity"]:
            self.assertAlmostEqual(p, 1, delta=1e-8)

    def test_entrada_invalida_no_escribe(self):
        malas = {"JSON corrupto": b"{no",
                 "gamma negativa": json.dumps({**self.PETICION, "gamma_per_us": -1}).encode(),
                 "tiempos sin cero inicial": json.dumps({**self.PETICION, "times_us": [0.5, 1]}).encode(),
                 "clave extra": json.dumps({**self.PETICION, "backend": "x"}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("qutip_simulate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerPennylaneTests(unittest.TestCase):
    """pennylane_gradient en proceso por worker.main. Oraculo escrito a mano: ry-z da <Z> = cos a con
    gradiente -sin a; pair-z (RY a, RY b, CNOT 0->1, Z1) da <Z0><Z1> = cos a cos b con gradiente
    [-sin a cos b, -cos a sin b]. Simulacion local sin disparos."""

    def setUp(self):
        from quantum_mcp import pennylane_engine
        if pennylane_engine._installed() != pennylane_engine.SDK:
            self.skipTest("pila PennyLane fijada ausente")

    def _evaluar(self, circuito, angulos):
        peticion = {"schema_version": 1, "circuit": circuito, "angles": angulos}
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("pennylane_gradient", json.dumps(peticion).encode())
        return json.loads(crudo), gancho

    def test_ry_z_coincide_con_oraculo_en_ambos_dispositivos(self):
        for a in (0, 0.7, -1.3, 3):
            with self.subTest(a=a):
                r, gancho = self._evaluar("ry-z", [a])
                gancho.assert_called_once_with(runtime.worker_offline)
                self.assertEqual(r["execution_kind"], "ideal-gradient")
                self.assertEqual(set(r["devices"]), {"default.qubit", "lightning.qubit"})
                for nombre, d in r["devices"].items():
                    self.assertAlmostEqual(d["expectation"], math.cos(a), delta=1e-9, msg=nombre)
                    self.assertAlmostEqual(d["gradient"][0], -math.sin(a), delta=1e-9, msg=nombre)

    def test_pair_z_coincide_con_oraculo(self):
        a, b = 0.9, -0.4
        r, _ = self._evaluar("pair-z", [a, b])
        for nombre, d in r["devices"].items():
            self.assertAlmostEqual(d["expectation"], math.cos(a) * math.cos(b), delta=1e-9, msg=nombre)
            self.assertAlmostEqual(d["gradient"][0], -math.sin(a) * math.cos(b), delta=1e-9, msg=nombre)
            self.assertAlmostEqual(d["gradient"][1], -math.cos(a) * math.sin(b), delta=1e-9, msg=nombre)

    def test_entrada_invalida_no_escribe(self):
        base = {"schema_version": 1, "circuit": "ry-z", "angles": [0.5]}
        malas = {"JSON corrupto": b"{no",
                 "circuito desconocido": json.dumps({**base, "circuit": "ghz"}).encode(),
                 "numero de angulos": json.dumps({**base, "angles": [0.1, 0.2]}).encode(),
                 "angulo fuera de rango": json.dumps({**base, "angles": [7]}).encode(),
                 "clave extra": json.dumps({**base, "shots": 10}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("pennylane_gradient")
                self.assertEqual(salida.getvalue(), b"")


class WorkerTketTests(unittest.TestCase):
    """tket_compile en proceso por worker.main. Oraculo escrito a mano: H.H y X.X se cancelan (0 puertas);
    H.CX al conjunto clifford conserva 2 puertas; al conjunto cx-rz-rx H se reescribe solo con Rz/Rx;
    T no es clifford y se rechaza antes de compilar. Simulacion local, sin hardware."""

    def setUp(self):
        from quantum_mcp import tket_engine
        if tket_engine._installed() != tket_engine.SDK:
            self.skipTest("pytket fijado ausente")

    def _compilar(self, puertas, destino, qubits=2):
        peticion = {"schema_version": 1, "qubits": qubits, "target": destino,
                    "gates": [{"gate": g.lower(), "qubits": q} for g, q in puertas]}
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("tket_compile", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    @staticmethod
    def _tipos(resultado):
        return [c["op"]["type"] for c in resultado["compiled_circuit"]["commands"]]

    def test_pares_se_cancelan_en_ambos_destinos(self):
        for destino in ("clifford", "cx-rz-rx"):
            for puertas in ([("H", [0]), ("H", [0])], [("X", [1]), ("X", [1])]):
                with self.subTest(destino=destino, puertas=puertas):
                    r = self._compilar(puertas, destino)
                    self.assertEqual(r["execution_kind"], "local-compilation")
                    self.assertEqual(r["gate_count"], 2)
                    self.assertEqual(r["compiled_gate_count"], 0)
                    self.assertEqual(self._tipos(r), [])
                    self.assertTrue(r["equivalent"])
                    self.assertLess(r["max_abs_unitary_error"], 1e-9)

    def test_clifford_conserva_bell(self):
        r = self._compilar([("H", [0]), ("CX", [0, 1])], "clifford")
        self.assertEqual(r["compiled_gate_count"], 2)
        self.assertEqual(self._tipos(r), ["H", "CX"])
        self.assertLess(r["max_abs_unitary_error"], 1e-9)

    def test_cx_rz_rx_reescribe_h_solo_con_el_conjunto(self):
        r = self._compilar([("H", [0]), ("CX", [0, 1])], "cx-rz-rx")
        tipos = self._tipos(r)
        self.assertNotIn("H", tipos)
        self.assertIn("CX", tipos)
        self.assertLessEqual(set(tipos), {"CX", "Rz", "Rx"})
        self.assertLess(r["max_abs_unitary_error"], 1e-9)
        self.assertNotEqual(r["source_sha256"], r["compiled_sha256"])

    def test_t_se_rechaza_en_clifford_pero_compila_a_rz_rx(self):
        with self.assertRaises(ValueError):
            self._compilar([("T", [0])], "clifford")
        r = self._compilar([("T", [0])], "cx-rz-rx", qubits=1)
        self.assertLessEqual(set(self._tipos(r)), {"CX", "Rz", "Rx"})
        self.assertLess(r["max_abs_unitary_error"], 1e-9)

    def test_entrada_invalida_no_escribe(self):
        base = {"schema_version": 1, "qubits": 1, "target": "clifford", "gates": []}
        malas = {"JSON corrupto": b"{no",
                 "destino desconocido": json.dumps({**base, "target": "ibm"}).encode(),
                 "puerta desconocida": json.dumps({**base, "gates": [{"gate": "foo", "qubits": [0]}]}).encode(),
                 "qubit fuera de rango": json.dumps({**base, "gates": [{"gate": "h", "qubits": [3]}]}).encode(),
                 "clave extra": json.dumps({**base, "shots": 10}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("tket_compile")
                self.assertEqual(salida.getvalue(), b"")


def _matriz(programa, n):
    """Reproduce el programa registrado con numpy puro (orden little-endian de Qiskit), sin Qiskit."""
    import numpy as np
    dim = 2 ** n
    u = np.eye(dim, dtype=complex)
    for op in programa["operations"]:
        nombre, q, p = op["name"], op["qubits"], op["params"]
        if nombre in ("barrier", "measure"):
            continue
        g = np.zeros((dim, dim), dtype=complex)
        for k in range(dim):
            bit = lambda i: (k >> i) & 1
            if nombre == "h":
                for b, amp in ((0, 1), (1, -1 if bit(q[0]) else 1)):
                    g[(k & ~(1 << q[0])) | (b << q[0]), k] += amp / math.sqrt(2)
            elif nombre == "cx":
                g[k ^ (1 << q[1]) if bit(q[0]) else k, k] = 1
            elif nombre == "cp":
                g[k, k] = complex(math.cos(p[0]), math.sin(p[0])) if bit(q[0]) and bit(q[1]) else 1
            elif nombre == "swap":
                a, b = bit(q[0]), bit(q[1])
                j = (k & ~(1 << q[0]) & ~(1 << q[1])) | (b << q[0]) | (a << q[1])
                g[j, k] = 1
            else:
                raise AssertionError(f"puerta no prevista {nombre}")
        u = g @ u
    return u


class WorkerMqtTests(unittest.TestCase):
    """mqt_generate en proceso por worker.main (mqt-bench 2.4.0 real). Oraculos independientes escritos a mano:
    GHZ = h + cadena de cx; QFT = n h, n(n-1)/2 cp de angulo pi/2^k y n//2 swap, con unitaria igual a la DFT
    calculada con numpy. Simulacion/generacion local, sin hardware."""

    def setUp(self):
        from quantum_mcp import mqt_engine
        if mqt_engine._installed() != mqt_engine.SDK:
            self.skipTest("mqt-bench fijado ausente")

    def _generar(self, benchmark, n):
        peticion = {"schema_version": 1, "benchmark": benchmark, "qubits": n}
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("mqt_generate", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_ghz_es_h_mas_cadena_de_cx(self):
        for n in (2, 4):
            with self.subTest(n=n):
                r = self._generar("ghz", n)
                self.assertEqual(r["execution_kind"], "local-benchmark")
                for lado in ("source", "compiled"):
                    c = r[lado]["metrics"]["count_ops"]
                    self.assertEqual((c["h"], c["cx"], c["measure"]), (1, n - 1, n))
                    self.assertEqual(r[lado]["metrics"]["nonlocal_gates"], n - 1)
                # unitaria compilada contra el estado GHZ: columna |0..0> -> (|0..0>+|1..1>)/sqrt2
                u = _matriz(r["compiled"]["program"], n)
                self.assertAlmostEqual(abs(u[0, 0]), 1 / math.sqrt(2), places=9)
                self.assertAlmostEqual(abs(u[2 ** n - 1, 0]), 1 / math.sqrt(2), places=9)
                self.assertAlmostEqual(sum(abs(u[:, 0]) ** 2), 1.0, places=9)
                self.assertLess(r["max_abs_unitary_error"], 1e-9)

    def test_qft_compilada_es_la_dft(self):
        import numpy as np
        for n in (2, 3):
            with self.subTest(n=n):
                r = self._generar("qft", n)
                ops = r["compiled"]["metrics"]["count_ops"]
                self.assertEqual((ops["h"], ops["cp"], ops["swap"], ops["measure"]),
                                 (n, n * (n - 1) // 2, n // 2, n))
                angulos = sorted(round(o["params"][0], 9) for o in r["compiled"]["program"]["operations"]
                                 if o["name"] == "cp")
                esperados = sorted(round(math.pi / 2 ** k, 9) for a in range(1, n) for k in range(1, n - a + 1))
                self.assertEqual(angulos, esperados)
                dim = 2 ** n
                dft = np.array([[np.exp(2j * np.pi * j * k / dim) for k in range(dim)]
                                for j in range(dim)]) / math.sqrt(dim)
                self.assertLess(np.max(np.abs(_matriz(r["compiled"]["program"], n) - dft)), 1e-9)
                self.assertLess(r["max_abs_unitary_error"], 1e-9)
                self.assertEqual(r["repetitions"], 2)
                self.assertEqual(r["source"]["metrics"]["count_ops"].get("qft"), 1)

    def test_control_negativo_la_dft_distingue_un_angulo_alterado(self):
        import copy
        import numpy as np
        r = self._generar("qft", 3)
        programa = copy.deepcopy(r["compiled"]["program"])
        for o in programa["operations"]:
            if o["name"] == "cp":
                o["params"][0] += 0.1
                break
        dim = 8
        dft = np.array([[np.exp(2j * np.pi * j * k / dim) for k in range(dim)] for j in range(dim)]) / math.sqrt(dim)
        self.assertGreater(np.max(np.abs(_matriz(programa, 3) - dft)), 1e-3)

    def test_entrada_invalida_no_escribe(self):
        base = {"schema_version": 1, "benchmark": "ghz", "qubits": 3}
        malas = {"JSON corrupto": b"{no",
                 "familia desconocida": json.dumps({**base, "benchmark": "grover"}).encode(),
                 "qubits 1": json.dumps({**base, "qubits": 1}).encode(),
                 "qubits 7": json.dumps({**base, "qubits": 7}).encode(),
                 "qubits bool": json.dumps({**base, "qubits": True}).encode(),
                 "clave extra": json.dumps({**base, "shots": 10}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("mqt_generate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerQaoaCompareTests(unittest.TestCase):
    """qaoa_compare en proceso por worker.main (qiskit/aer fijados reales, simulacion ideal local).
    Oraculo escrito a mano para el ejemplo A:{o1,o2} B:{o1,o3} C:{o2,o3} D:{o4} y un origen vacio:
    toda pareja cubre exactamente 3 de 5 origenes, asi que hay 6 optimos empatados y el voraz no tiene brecha."""

    EJEMPLO = {"schema_version": 1, "sites": ["A", "B", "C", "D"],
               "origins": [["A", "B"], ["A", "C"], ["B", "C"], ["D"], []]}

    def setUp(self):
        from quantum_mcp import qaoa_api
        if qaoa_api._installed() != qaoa_api.SDK:
            self.skipTest("qiskit/aer/numpy fijados ausentes")
        self.qaoa_api = qaoa_api

    def _correr_qaoa(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("qaoa_compare", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_comparacion_contra_oraculo_a_mano(self):
        r = self._correr_qaoa(self.EJEMPLO)
        self.assertEqual((r["execution_kind"], r["sampling"], r["physical_device"]),
                         ("local-direct-qaoa", True, False))
        self.assertEqual((r["origins"], r["optimum"]), (5, 3))
        parejas = [list(p) for p in combinations("ABCD", 2)]
        self.assertEqual(sorted(r["exact"]), parejas)  # seis optimos empatados
        self.assertEqual(r["greedy"]["coverage"], 3)
        self.assertEqual(r["greedy"]["gap"], 0)
        self.assertEqual(r["request"], self.EJEMPLO)
        self.assertEqual(r["input_sha256"], self.qaoa_api.as_case(self.EJEMPLO).input_sha256)

    def test_conteos_suman_los_disparos_del_protocolo(self):
        from quantum_mcp.protocol import load_protocol
        proto = load_protocol()
        r = self._correr_qaoa(self.EJEMPLO)
        sim = r["simulation"]
        self.assertEqual((sim["execution_kind"], sim["qubits"], sim["sites_by_bit"]),
                         ("local-ideal-aer-statevector", 4, ["A", "B", "C", "D"]))
        self.assertEqual([s["seed"] for s in sim["samples"]], list(proto.seeds))
        for s in sim["samples"]:
            self.assertEqual(sum(s["counts"].values()), proto.shots)
            self.assertTrue(all(len(k) == 4 and set(k) <= {"0", "1"} for k in s["counts"]))
        total = proto.shots * len(proto.seeds)
        self.assertEqual(r["pooled"]["shots"], total)
        self.assertEqual(sum(r["pooled"]["counts"].values()), total)
        # El agregado es la suma de las muestras por cadena de bits.
        suma = {}
        for s in sim["samples"]:
            for k, v in s["counts"].items():
                suma[k] = suma.get(k, 0) + v
        self.assertEqual(r["pooled"]["counts"], dict(sorted(suma.items())))

    def test_es_reproducible_con_las_semillas_fijas(self):
        a = self._correr_qaoa(self.EJEMPLO)
        b = self._correr_qaoa(self.EJEMPLO)
        self.assertEqual(a["pooled"]["counts"], b["pooled"]["counts"])
        self.assertEqual(a["input_sha256"], b["input_sha256"])

    def test_rechazos_sin_escritura(self):
        base = self.EJEMPLO
        # El worker confia en la peticion ya validada por qaoa_api.prepare (proceso padre): solo rechaza
        # lo que no puede ni modelar. Esquema 2, sitios repetidos y claves extra se frenan en prepare.
        for etiqueta, mala in {"esquema 2": {**base, "schema_version": 2},
                               "sitios repetidos": {**base, "sites": ["A", "A", "B", "C"]},
                               "clave extra": {**base, "shots": 10}}.items():
            with self.subTest(prepare=etiqueta):
                with self.assertRaises(ValueError):
                    self.qaoa_api.prepare(mala)
        malas = {"JSON corrupto": b"{no es json",
                 "un solo sitio": json.dumps({**base, "sites": ["A"]}).encode(),
                 "nueve sitios": json.dumps({**base, "sites": list("ABCDEFGHI")}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("qaoa_compare")
                self.assertEqual(salida.getvalue(), b"")


class WorkerCircuitSimulateTests(unittest.TestCase):
    """circuit_simulate en proceso por worker.main (qiskit/aer reales, simulacion ideal local).
    Oraculo escrito a mano, con el qubit 0 como bit mas a la derecha: X en q0 de 3 qubits da siempre
    '001'; X en q2 da '100'; Bell y GHZ solo producen los extremos."""

    def setUp(self):
        try:
            import qiskit  # noqa: F401
            import qiskit_aer  # noqa: F401
        except ImportError:
            self.skipTest("qiskit/aer ausentes")

    @staticmethod
    def _peticion(qubits, gates, shots=200, seed=7):
        return {"schema_version": 1, "qubits": qubits, "shots": shots, "seed": seed,
                "readout_error": 0.0, "gates": gates}

    def _correr_circuito(self, peticion):
        return json.loads(_correr("circuit_simulate", json.dumps(peticion).encode()))

    def test_x_determinista_con_qubit_cero_a_la_derecha(self):
        for qubit, esperado in ((0, "001"), (2, "100")):
            with self.subTest(x_en=qubit):
                r = self._correr_circuito(self._peticion(3, [{"gate": "x", "qubits": [qubit]}]))
                self.assertEqual(r["counts"], {esperado: 200})
                self.assertEqual(r["ideal_probabilities"][esperado], 1.0)

    def test_bell_y_ghz_solo_extremos_y_suman_disparos(self):
        casos = {"bell": (2, [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]}], {"00", "11"}),
                 "ghz": (3, [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]},
                             {"gate": "cx", "qubits": [1, 2]}], {"000", "111"})}
        for nombre, (n, puertas, extremos) in casos.items():
            with self.subTest(caso=nombre):
                r = self._correr_circuito(self._peticion(n, puertas, shots=400))
                self.assertEqual(set(r["counts"]), extremos)
                self.assertEqual(sum(r["counts"].values()), 400)
                self.assertEqual(r["execution_kind"], "ideal-simulation")
                self.assertEqual(set(r["ideal_probabilities"].values()) - {0.0}, {0.5})

    def test_reproducible_y_la_semilla_se_respeta(self):
        puertas = [{"gate": "h", "qubits": [0]}]
        a = self._correr_circuito(self._peticion(1, puertas, shots=500, seed=11))
        b = self._correr_circuito(self._peticion(1, puertas, shots=500, seed=11))
        self.assertEqual(a["counts"], b["counts"])
        self.assertEqual(a["input_sha256"], b["input_sha256"])

    def test_control_negativo_circuito_alterado_cambia_el_resultado(self):
        # Si el worker ignorara las puertas, X en q0 y X en q1 darian lo mismo.
        a = self._correr_circuito(self._peticion(2, [{"gate": "x", "qubits": [0]}]))
        b = self._correr_circuito(self._peticion(2, [{"gate": "x", "qubits": [1]}]))
        self.assertEqual((list(a["counts"]), list(b["counts"])), (["01"], ["10"]))

    def test_rechazos_sin_escritura(self):
        base = self._peticion(2, [{"gate": "h", "qubits": [0]}])
        malas = {"JSON corrupto": b"{no es json",
                 "puerta desconocida": json.dumps({**base, "gates": [{"gate": "foo", "qubits": [0]}]}).encode(),
                 "qubit fuera de rango": json.dumps({**base, "gates": [{"gate": "x", "qubits": [5]}]}).encode(),
                 "cero disparos": json.dumps({**base, "shots": 0}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("circuit_simulate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerCirqSimulateTests(unittest.TestCase):
    """cirq_simulate en proceso por worker.main (cirq-core 1.6.1 real, simulacion ideal local).
    Oraculo escrito a mano con el qubit 0 como bit mas a la derecha: X en q0 de 3 qubits da '001';
    X en q2 da '100'; H en q0 con X en q2 da {'100','101'} a 0.5. sys.addaudithook se sustituye
    para no dejar el candado de red instalado en el proceso de pruebas."""

    def setUp(self):
        try:
            from quantum_mcp import cirq_engine
            cirq_engine.require_sdk()
        except (ImportError, RuntimeError):
            self.skipTest("cirq-core==1.6.1 ausente")

    @staticmethod
    def _peticion(qubits, gates, shots=200, seed=7, readout=0.0):
        return {"schema_version": 1, "qubits": qubits, "shots": shots, "seed": seed,
                "readout_error": readout, "gates": gates}

    def _correr_cirq(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("cirq_simulate", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_x_determinista_con_qubit_cero_a_la_derecha(self):
        for qubit, esperado in ((0, "001"), (2, "100")):
            with self.subTest(x_en=qubit):
                r = self._correr_cirq(self._peticion(3, [{"gate": "x", "qubits": [qubit]}]))
                self.assertEqual(r["counts"], {esperado: 200})
                self.assertEqual(r["ideal_probabilities"][esperado], 1.0)
                self.assertEqual(r["backend"], "cirq.Simulator")
                self.assertEqual(r["execution_kind"], "ideal-simulation")

    def test_h_con_x_en_q2_da_dos_resultados_a_medias(self):
        r = self._correr_cirq(self._peticion(
            3, [{"gate": "h", "qubits": [0]}, {"gate": "x", "qubits": [2]}], shots=400))
        self.assertEqual(set(r["counts"]), {"100", "101"})
        self.assertEqual(sum(r["counts"].values()), 400)
        self.assertEqual({k for k, v in r["ideal_probabilities"].items() if v > 1e-12}, {"100", "101"})
        for clave in ("100", "101"):
            self.assertAlmostEqual(r["ideal_probabilities"][clave], 0.5, places=12)
        self.assertAlmostEqual(sum(r["ideal_probabilities"].values()), 1.0, places=12)

    def test_coincide_con_el_motor_qiskit_del_worker(self):
        # Segundo motor independiente (circuit_simulate): mismas probabilidades ideales.
        peticion = self._peticion(3, [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 2]},
                                      {"gate": "x", "qubits": [1]}], shots=100)
        try:
            import qiskit_aer  # noqa: F401
        except ImportError:
            self.skipTest("qiskit/aer ausentes")
        otro = json.loads(_correr("circuit_simulate", json.dumps(peticion).encode()))
        r = self._correr_cirq(peticion)
        # q0 = q2 tras H y CX, q1 = 1 por X: solo '010' y '111'.
        self.assertEqual({k for k, v in r["ideal_probabilities"].items() if v > 1e-9}, {"010", "111"})
        for clave, valor in r["ideal_probabilities"].items():
            self.assertAlmostEqual(valor, otro["ideal_probabilities"][clave], places=9)

    def test_control_negativo_circuito_alterado_cambia_el_resultado(self):
        a = self._correr_cirq(self._peticion(2, [{"gate": "x", "qubits": [0]}]))
        b = self._correr_cirq(self._peticion(2, [{"gate": "x", "qubits": [1]}]))
        self.assertEqual((list(a["counts"]), list(b["counts"])), (["01"], ["10"]))

    def test_reproducible_con_semilla(self):
        peticion = self._peticion(1, [{"gate": "h", "qubits": [0]}], shots=500, seed=11)
        self.assertEqual(self._correr_cirq(peticion)["counts"], self._correr_cirq(peticion)["counts"])

    def test_rechazos_sin_escritura(self):
        base = self._peticion(2, [{"gate": "h", "qubits": [0]}])
        malas = {"JSON corrupto": b"{no es json",
                 "puerta desconocida": json.dumps({**base, "gates": [{"gate": "foo", "qubits": [0]}]}).encode(),
                 "qubit fuera de rango": json.dumps({**base, "gates": [{"gate": "x", "qubits": [5]}]}).encode(),
                 "cero disparos": json.dumps({**base, "shots": 0}).encode(),
                 "ruido de lectura (solo ideal)": json.dumps({**base, "readout_error": 0.1}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("cirq_simulate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerQsimProfileTests(unittest.TestCase):
    """qsim_profile en proceso por worker.main (qsimcirq 0.22.1 + cirq-core 1.6.1 reales, CPU de un hilo,
    simulacion ideal local). Oraculo escrito a mano con el qubit 0 como bit mas a la derecha."""

    def setUp(self):
        try:
            from quantum_mcp import qsim_engine
            qsim_engine.require_sdk()
        except (ImportError, RuntimeError):
            self.skipTest("qsimcirq==0.22.1 o cirq-core ausentes")

    @staticmethod
    def _peticion(qubits, gates, shots=200, seed=7):
        return {"schema_version": 1, "qubits": qubits, "shots": shots, "seed": seed,
                "readout_error": 0.0, "gates": gates}

    def _correr_qsim(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("qsim_profile", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_x_determinista_y_metadatos_de_cpu(self):
        for qubit, esperado in ((0, "001"), (2, "100")):
            with self.subTest(x_en=qubit):
                r = self._correr_qsim(self._peticion(3, [{"gate": "x", "qubits": [qubit]}]))
                self.assertEqual(r["counts"], {esperado: 200})
                self.assertAlmostEqual(r["ideal_probabilities"][esperado], 1.0, places=6)
                self.assertEqual(r["execution_kind"], "ideal-simulation")
                self.assertEqual(r["backend"], "qsimcirq.QSimSimulator")
                self.assertIs(r["use_gpu"], False)
                self.assertEqual(r["max_parallel_threads"], 1)
                self.assertEqual(r["versions"]["qsimcirq"], "0.22.1")
                self.assertIn("profile", r)

    def test_bell_en_q0_q2_solo_000_y_101_a_medias(self):
        r = self._correr_qsim(self._peticion(
            3, [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 2]}], shots=400))
        self.assertEqual(set(r["counts"]), {"000", "101"})
        self.assertEqual(sum(r["counts"].values()), 400)
        self.assertEqual({k for k, v in r["ideal_probabilities"].items() if v > 1e-6}, {"000", "101"})
        for clave in ("000", "101"):
            self.assertAlmostEqual(r["ideal_probabilities"][clave], 0.5, places=6)
        self.assertAlmostEqual(sum(r["ideal_probabilities"].values()), 1.0, places=9)

    def test_circuito_vacio_deja_todo_en_cero(self):
        r = self._correr_qsim(self._peticion(2, [], shots=50))
        self.assertEqual(r["counts"], {"00": 50})

    def test_control_negativo_circuito_alterado_cambia_el_resultado(self):
        a = self._correr_qsim(self._peticion(2, [{"gate": "x", "qubits": [0]}]))
        b = self._correr_qsim(self._peticion(2, [{"gate": "x", "qubits": [1]}]))
        self.assertEqual((list(a["counts"]), list(b["counts"])), (["01"], ["10"]))

    def test_reproducible_con_semilla(self):
        peticion = self._peticion(1, [{"gate": "h", "qubits": [0]}], shots=500, seed=11)
        self.assertEqual(self._correr_qsim(peticion)["counts"], self._correr_qsim(peticion)["counts"])

    def test_rechazos_sin_escritura(self):
        base = self._peticion(2, [{"gate": "h", "qubits": [0]}])
        malas = {"JSON corrupto": b"{no es json",
                 "puerta desconocida": json.dumps({**base, "gates": [{"gate": "foo", "qubits": [0]}]}).encode(),
                 "qubit fuera de rango": json.dumps({**base, "gates": [{"gate": "x", "qubits": [5]}]}).encode(),
                 "cero disparos": json.dumps({**base, "shots": 0}).encode(),
                 "ruido de lectura (solo ideal)": json.dumps({**base, "readout_error": 0.1}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises(ValueError):
                        worker.main("qsim_profile")
                self.assertEqual(salida.getvalue(), b"")


class WorkerDimodTests(unittest.TestCase):
    """dimod_solve en proceso por worker.main (dimod 0.12.24 real, enumeracion exacta local). Las
    tablas [mascara, energia, fallos, valido] de TRIPLE/BLOCKED estan enumeradas a mano en
    test_runtime_dimod (energia = -origenes alcanzados; bit 0 de fallos = 'two', bit 1 = conflicto)."""

    def setUp(self):
        try:
            from quantum_mcp import dimod_api
            if dimod_api._installed() != dimod_api.SDK:
                raise RuntimeError("version distinta")
        except (ImportError, RuntimeError):
            self.skipTest("dimod==0.12.24 ausente")

    def _correr_dimod(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("dimod_solve", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_estados_reales_igualan_la_tabla_escrita_a_mano(self):
        from test_runtime_dimod import BLOCKED, BLOCKED_STATES, TRIPLE, TRIPLE_STATES
        for etiqueta, peticion, tabla in (("triple con conflicto", TRIPLE, TRIPLE_STATES),
                                          ("par bloqueado", BLOCKED, BLOCKED_STATES)):
            with self.subTest(caso=etiqueta):
                r = self._correr_dimod(peticion)
                self.assertEqual(r["states"], tabla)
                self.assertEqual(r["execution_kind"], "local-dimod-cqm")
                self.assertEqual(r["versions"], {"dimod": "0.12.24"})
                self.assertEqual(r["request"], peticion)
                self.assertIs(r["physical_device"], False)
                self.assertIs(r["sampling"], False)

    def test_sin_conflicto_el_par_prohibido_pasa_a_ser_valido(self):
        from test_runtime_dimod import TRIPLE, TRIPLE_STATES
        libre = {**TRIPLE, "conflicts": []}
        esperado = [[m, e, f & 1, not f & 1] for m, e, f, _ in TRIPLE_STATES]
        self.assertEqual(self._correr_dimod(libre)["states"], esperado)

    def test_control_negativo_conflicto_distinto_cambia_los_estados(self):
        from test_runtime_dimod import TRIPLE, TRIPLE_STATES
        otro = self._correr_dimod({**TRIPLE, "conflicts": [["A", "B"]]})["states"]
        self.assertNotEqual(otro, TRIPLE_STATES)
        # {A,B} (mascara 3) es ahora el par prohibido: energia -2 con fallo en el bit 1.
        self.assertEqual(otro[3], [3, -2, 2, False])
        self.assertEqual(otro[5], [5, -3, 0, True])

    def test_rechazos_sin_escritura(self):
        from test_runtime_dimod import TRIPLE
        malas = {"JSON corrupto": b"{no es json",
                 "sin conflictos": json.dumps({k: v for k, v in TRIPLE.items() if k != "conflicts"}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((ValueError, KeyError)):
                        worker.main("dimod_solve")
                self.assertEqual(salida.getvalue(), b"")


class WorkerHighsTests(unittest.TestCase):
    """highs_solve en proceso por worker.main (highspy real, MIP exacto local). Oraculo escrito a mano:
    en UNIQUE S1 cubre los origenes 1-2, S3 cubre 4-5; el par {S1,S3} cubre 4 y es el unico optimo.
    En TIE (A, B, C, un origen cada uno) todo par cubre 2."""

    UNIQUE = {"schema_version": 1, "sites": ["S1", "S2", "S3", "S4"],
              "origins": [["S1"], ["S1"], ["S2"], ["S3"], ["S3", "S4"]]}
    TIE = {"schema_version": 1, "sites": ["A", "B", "C"], "origins": [["A"], ["B"], ["C"]]}

    def setUp(self):
        try:
            from quantum_mcp import highs_api
            if highs_api._installed() != highs_api.SDK:
                raise RuntimeError("version distinta")
        except (ImportError, RuntimeError):
            self.skipTest("highspy==1.13.1 ausente")

    def _correr_highs(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("highs_solve", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_optimo_unico_igual_al_conteo_a_mano(self):
        r = self._correr_highs(self.UNIQUE)
        self.assertEqual(r["selected"], ["S1", "S3"])
        self.assertEqual(r["coverage"], 4)
        self.assertEqual([round(v) for v in r["origin_values"]], [1, 1, 0, 1, 1])
        self.assertEqual([round(v) for v in r["site_values"]], [1, 0, 1, 0])
        self.assertEqual(r["status"], "OPTIMAL")
        self.assertEqual(r["execution_kind"], "local-highs-mip")
        self.assertEqual(r["versions"], {"highspy": "1.13.1"})
        self.assertEqual(r["request"], self.UNIQUE)
        self.assertIs(r["physical_device"], False)
        self.assertIs(r["sampling"], False)
        self.assertEqual(r["relative_gap"], 0.0)

    def test_empate_triple_cubre_dos_con_un_par_valido(self):
        r = self._correr_highs(self.TIE)
        self.assertEqual(r["coverage"], 2)
        self.assertEqual(len(r["selected"]), 2)
        self.assertTrue(set(r["selected"]) <= {"A", "B", "C"})
        self.assertEqual(sum(round(v) for v in r["origin_values"]), 2)

    def test_control_negativo_tabla_alterada_cambia_el_optimo(self):
        otra = {**self.UNIQUE, "origins": [["S2"], ["S2"], ["S2"], ["S3"], ["S3", "S4"]]}
        r = self._correr_highs(otra)
        # Ahora S2 cubre 3 origenes y S3 cubre 2: {S2,S3} = 5.
        self.assertEqual((r["selected"], r["coverage"]), (["S2", "S3"], 5))
        self.assertNotEqual(r["selected"], ["S1", "S3"])

    def test_rechazos_sin_escritura(self):
        malas = {"JSON corrupto": b"{no es json",
                 "sin origenes": json.dumps({k: v for k, v in self.UNIQUE.items() if k != "origins"}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((ValueError, KeyError)):
                        worker.main("highs_solve")
                self.assertEqual(salida.getvalue(), b"")


class WorkerCpsatTests(unittest.TestCase):
    """cpsat_solve en proceso por worker.main (ortools real, CP-SAT local de un hilo). Oraculo escrito a mano:
    elegir exactamente 2 sitios. En UNIQUE el par {S1,S3} cubre 4 origenes y es el unico optimo (S4 solo suma 1).
    En TIE (A, B, C, un origen cada uno) todo par cubre 2."""

    UNIQUE = {"mode": "prove", "sites": ["S1", "S2", "S3", "S4"],
              "origins": [["S1"], ["S1"], ["S2"], ["S3"], ["S3", "S4"]]}
    TIE = {"mode": "prove", "sites": ["A", "B", "C"], "origins": [["A"], ["B"], ["C"]]}

    def setUp(self):
        try:
            from quantum_mcp import cpsat_api
            if cpsat_api._installed() != cpsat_api.SDK:
                raise RuntimeError("version distinta")
        except (ImportError, RuntimeError):
            self.skipTest("ortools==9.15.6755 ausente")

    def _correr_cpsat(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("cpsat_solve", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_optimo_unico_igual_al_conteo_a_mano(self):
        r = self._correr_cpsat(self.UNIQUE)
        self.assertEqual(r["selected"], ["S1", "S3"])
        self.assertEqual((r["coverage"], r["upper_bound"], r["gap"]), (4, 4, 0))
        self.assertEqual(r["status"], "OPTIMAL")
        self.assertIs(r["proven_optimal"], True)
        self.assertEqual(r["execution_kind"], "local-cp-sat")
        self.assertEqual(r["versions"], {"ortools": "9.15.6755"})
        self.assertEqual((r["workers"], r["seed"]), (1, 8142))
        self.assertEqual(r["request"], self.UNIQUE)
        self.assertIs(r["physical_device"], False)
        self.assertIs(r["sampling"], False)

    def test_empate_triple_cubre_dos_con_un_par_valido(self):
        r = self._correr_cpsat(self.TIE)
        self.assertEqual(r["coverage"], 2)
        self.assertEqual(len(r["selected"]), 2)
        self.assertTrue(set(r["selected"]) <= {"A", "B", "C"})

    def test_control_negativo_tabla_alterada_cambia_el_optimo(self):
        otra = {**self.UNIQUE, "origins": [["S2"], ["S2"], ["S2"], ["S3"], ["S3", "S4"]]}
        r = self._correr_cpsat(otra)
        # Ahora S2 cubre 3 origenes y S3 cubre 2: {S2,S3} = 5.
        self.assertEqual((r["selected"], r["coverage"]), (["S2", "S3"], 5))
        self.assertNotEqual(r["selected"], ["S1", "S3"])

    def test_rechazos_sin_escritura(self):
        malas = {"JSON corrupto": b"{no es json",
                 "sin origenes": json.dumps({k: v for k, v in self.UNIQUE.items() if k != "origins"}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((ValueError, KeyError)):
                        worker.main("cpsat_solve")
                self.assertEqual(salida.getvalue(), b"")


class WorkerBraketTests(unittest.TestCase):
    """braket_simulate en proceso por worker.main (simulador de vector de estado local de Braket, sin
    servicio remoto). Oraculo escrito a mano sobre el vector NATIVO (q0 = bit menos
    significativo; la etiqueta "q0 primero" la aplica otra capa): H(q0)+CNOT(0,1) -> indices 0 y 3 con 1/2;
    X(q0) -> indice 1 con 1; H(q0), H(q1) -> 1/4 en cada indice."""

    @staticmethod
    def _peticion(qubits, *gates):
        return {"schema_version": 1, "qubits": qubits, "gates": list(gates), "shots": 0}

    H0 = {"type": "h", "target": 0}
    H1 = {"type": "h", "target": 1}
    X0 = {"type": "x", "target": 0}
    CNOT = {"type": "cnot", "control": 0, "target": 1}

    def setUp(self):
        try:
            import braket.default_simulator  # noqa: F401
            from quantum_mcp import braket_api
            braket_api.SDK  # noqa: B018
        except ImportError:
            self.skipTest("amazon-braket-default-simulator ausente")

    def _correr_braket(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("braket_simulate", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    @staticmethod
    def _probabilidades(r):
        return r["native"]["resultTypes"][0]["value"] if "resultTypes" in r["native"] else r["native"][0]["value"]

    def test_bell_igual_al_oraculo_a_mano(self):
        peticion = self._peticion(2, self.H0, self.CNOT)
        r = self._correr_braket(peticion)
        for obtenido, esperado in zip(self._probabilidades(r), [.5, 0, 0, .5]):
            self.assertAlmostEqual(obtenido, esperado, places=12)
        self.assertEqual(r["execution_kind"], "local-braket-sv")
        self.assertEqual(r["request"], peticion)
        self.assertIs(r["physical_device"], False)
        self.assertIs(r["sampling"], False)
        self.assertEqual(r["versions"]["amazon-braket-default-simulator"], "1.43.2")

    def test_x_en_q0_y_dos_hadamards(self):
        # Vector nativo de Braket: q0 es el bit menos significativo, X(q0) -> indice 1.
        casos = {"x en q0": (self._peticion(2, self.X0), [0, 1, 0, 0]),
                 "dos hadamards": (self._peticion(2, self.H0, self.H1), [.25] * 4)}
        for etiqueta, (peticion, esperado) in casos.items():
            with self.subTest(caso=etiqueta):
                valores = self._probabilidades(self._correr_braket(peticion))
                for obtenido, previsto in zip(valores, esperado):
                    self.assertAlmostEqual(obtenido, previsto, places=12)

    def test_control_negativo_puerta_alterada_cambia_el_resultado(self):
        r = self._correr_braket(self._peticion(2, self.H0, self.H1))
        self.assertNotAlmostEqual(self._probabilidades(r)[0], .5, places=6)

    def test_rechazos_sin_escritura(self):
        sin_puertas = {k: v for k, v in self._peticion(2, self.H0).items() if k != "gates"}
        malas = {"JSON corrupto": b"{no es json", "sin puertas": json.dumps(sin_puertas).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((ValueError, KeyError)):
                        worker.main("braket_simulate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerPulserTests(unittest.TestCase):
    """pulser_emulate en proceso por worker.main (Pulser 1.10.2 + QuTiP 5.3.0 reales, local).

    Oraculo fisico escrito a mano: dos pulsos pi resonantes sucesivos, a y luego b. Lejos (20 um,
    desplazamiento 0.085 rad/us frente a Omega ~ pi rad/us) no hay bloqueo y |rr> se llena:
    P_rr final > 0.99. Cerca (6.5 um, desplazamiento ~72 rad/us) hay bloqueo de Rydberg y
    P_rr final < 0.01. Durante el primer pulso solo se excita un atomo: P_rr ~ 0. Ademas se
    contrasta con la propagacion independiente de pulser_api.reference."""

    @staticmethod
    def _peticion(separacion, duracion=1000):
        mitad = separacion / 2
        return {"schema_version": 1, "coordinates_um": [[-mitad, 0], [mitad, 0]], "duration_ns": duracion}

    def setUp(self):
        from quantum_mcp import pulser_api
        if pulser_api._installed() != pulser_api.SDK:
            self.skipTest("extra pulser-local fijado ausente")
        self.api = pulser_api

    def _correr_pulser(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("pulser_emulate", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def test_sin_bloqueo_lejos_y_con_bloqueo_cerca(self):
        for etiqueta, separacion, comprueba in (
                ("lejos", 20.0, lambda p: self.assertGreater(p, 0.99)),
                ("cerca", 6.5, lambda p: self.assertLess(p, 0.01))):
            with self.subTest(caso=etiqueta):
                peticion = self._peticion(separacion)
                r = self._correr_pulser(peticion)
                valores = r["rr_probability"]
                self.assertEqual(len(valores), 21)  # 0..2000 ns cada 100 ns
                comprueba(valores[-1])
                for v in valores[:9]:  # solo un atomo se excita durante el primer pulso
                    self.assertLess(v, 0.01)
                esperado = self.api.reference(1000, self.api.C6 / separacion ** 6)
                for obtenido, previsto in zip(valores, esperado):
                    self.assertAlmostEqual(obtenido, previsto, delta=self.api.TOLERANCE)
                self.assertEqual(r["request"], peticion)
                self.assertEqual(r["execution_kind"], "local-pulser-emulation")
                self.assertIs(r["physical_device"], False)
                self.assertIs(r["sampling"], False)

    def test_control_negativo_el_bloqueo_distingue_las_distancias(self):
        lejos = self._correr_pulser(self._peticion(20.0))["rr_probability"][-1]
        cerca = self._correr_pulser(self._peticion(6.5))["rr_probability"][-1]
        self.assertGreater(lejos - cerca, 0.9)

    def test_rechazos_sin_escritura(self):
        malas = {"JSON corrupto": b"{no es json", "sin coordenadas": json.dumps({"schema_version": 1}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((ValueError, KeyError)):
                        worker.main("pulser_emulate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerAhsTests(unittest.TestCase):
    """ahs_emulate en proceso por worker.main (simulador AHS local de Braket real, sin AWS).

    Oraculo escrito a mano con Omega = 2 pi rad/us constante y detuning cero. Dos atomos a 40 um
    (interaccion C6/40^6 ~ 0.001 rad/us, despreciable) evolucionan independientes:
    P_r(t) = sin^2(pi t[us]). A 250 ns cada uno vale 1/2 y cada palabra 1/4; a 500 ns todo es
    'rr'; a 1000 ns todo vuelve a 'gg'. A 6.5 um (V ~ 72 rad/us) hay bloqueo: 'rr' casi
    desaparece y el par oscila colectivamente con sqrt(2) Omega, P_gg = cos^2(sqrt(2) pi t):
    a 250 ns P_gg ~ 0.20 y P_gr = P_rg ~ 0.40."""

    @staticmethod
    def _peticion(separacion, duracion, seed=812):
        return {"schema_version": 1, "coordinates_um": [[0, 0], [separacion, 0]],
                "duration_ns": duracion, "seed": seed, "shots": 4096}

    def setUp(self):
        from quantum_mcp import ahs_api
        if ahs_api._installed() != ahs_api.SDK:
            self.skipTest("extra ahs-local fijado ausente")
        self.api = ahs_api

    def _correr_ahs(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("ahs_emulate", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def _frecuencias(self, r):
        self.assertEqual(sum(r["counts"].values()), 4096)
        return {k: v / 4096 for k, v in r["counts"].items()}

    def test_atomos_independientes_igualan_el_oraculo_a_mano(self):
        for etiqueta, duracion, esperado in (
                ("250ns", 250, {"gg": .25, "gr": .25, "rg": .25, "rr": .25}),
                ("500ns", 500, {"gg": 0, "gr": 0, "rg": 0, "rr": 1}),
                ("1000ns", 1000, {"gg": 1, "gr": 0, "rg": 0, "rr": 0})):
            with self.subTest(caso=etiqueta):
                peticion = self._peticion(40, duracion)
                r = self._correr_ahs(peticion)
                f = self._frecuencias(r)
                for palabra, p in esperado.items():
                    self.assertAlmostEqual(f[palabra], p, delta=self.api.TOLERANCE)
                self.assertEqual(r["device_id"], "rydbergLocalSimulator")
                self.assertEqual(r["shots"], 4096)
                self.assertEqual(r["versions"], self.api.SDK)

    def test_bloqueo_cerca_suprime_rr_y_oscila_colectivo(self):
        f = self._frecuencias(self._correr_ahs(self._peticion(6.5, 250)))
        self.assertLess(f["rr"], 0.01)
        self.assertAlmostEqual(f["gg"], 0.20, delta=self.api.TOLERANCE)
        self.assertAlmostEqual(f["gr"], 0.40, delta=self.api.TOLERANCE)
        self.assertAlmostEqual(f["rg"], 0.40, delta=self.api.TOLERANCE)

    def test_contraste_con_la_referencia_independiente(self):
        peticion = self._peticion(6.5, 500)
        f = self._frecuencias(self._correr_ahs(peticion))
        for palabra, p in self.api.reference(peticion).items():
            self.assertAlmostEqual(f[palabra], p, delta=self.api.TOLERANCE)

    def test_control_negativo_la_distancia_cambia_el_resultado(self):
        lejos = self._frecuencias(self._correr_ahs(self._peticion(40, 500)))["rr"]
        cerca = self._frecuencias(self._correr_ahs(self._peticion(6.5, 500)))["rr"]
        self.assertGreater(lejos - cerca, 0.9)

    def test_reproducible_con_semilla(self):
        a = self._correr_ahs(self._peticion(40, 250, seed=7))["counts"]
        b = self._correr_ahs(self._peticion(40, 250, seed=7))["counts"]
        self.assertEqual(a, b)

    def test_rechazos_sin_escritura(self):
        malas = {"JSON corrupto": b"{no es json", "sin coordenadas": json.dumps({"schema_version": 1}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((ValueError, KeyError)):
                        worker.main("ahs_emulate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerIonqTests(unittest.TestCase):
    """ionq_simulate en proceso por worker.main con qiskit-ionq 1.2.0 real (sin red ni cuenta IonQ).

    Oraculo escrito a mano, angulos y fases en vueltas (turns), q0 a la derecha:
      gpi(fase 0): |0> -> |1>;  gpi(fase .25): amplitud de |1> = +i.
      gpi2(fase 0): |0> -> (|0> - i|1>)/sqrt2.
      ms(angulo .25, fases 0,0): |00> -> (|00> - i|11>)/sqrt2.
      zz(angulo .25) sobre |00> da la fase exp(-i pi/4); el control negativo cambia la fase de MS."""

    TOL = 1e-9
    H = math.sqrt(0.5)

    @staticmethod
    def _peticion(qubits, *gates):
        return {"schema_version": 1, "qubits": qubits, "gates": list(gates)}

    def setUp(self):
        from quantum_mcp import ionq_api
        if ionq_api._installed() != ionq_api.SDK:
            self.skipTest("extra ionq-local fijado ausente")
        self.api = ionq_api

    def _correr_ionq(self, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr("ionq_simulate", json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    def _amplitudes(self, peticion):
        r = self._correr_ionq(peticion)
        return r, {k: complex(*v) for k, v in r["amplitudes"].items()}

    def _igual(self, obtenido, esperado):
        for etiqueta in obtenido:
            self.assertAlmostEqual(abs(obtenido[etiqueta] - esperado.get(etiqueta, 0)), 0, delta=self.TOL)

    def test_puertas_nativas_igualan_el_oraculo_a_mano(self):
        g, h = self._peticion, self.H
        casos = (
            ("gpi", g(1, {"gate": "gpi", "target": 0, "phase": 0}), {"1": 1}),
            ("gpi fase .25", g(1, {"gate": "gpi", "target": 0, "phase": 0.25}), {"1": 1j}),
            ("gpi2", g(1, {"gate": "gpi2", "target": 0, "phase": 0}), {"0": h, "1": -1j * h}),
            ("ms", g(2, {"gate": "ms", "targets": [0, 1], "phases": [0, 0], "angle": 0.25}),
             {"00": h, "11": -1j * h}),
            ("zz", g(2, {"gate": "zz", "targets": [0, 1], "angle": 0.25}),
             {"00": complex(h, -h)}))
        for etiqueta, peticion, esperado in casos:
            with self.subTest(caso=etiqueta):
                r, amp = self._amplitudes(peticion)
                self._igual(amp, esperado)
                self.assertEqual(r["execution_kind"], "local-ionq-native")
                self.assertIs(r["physical_device"], False)
                self.assertIs(r["sampling"], False)
                self.assertEqual(r["versions"], self.api.SDK)
                self.assertAlmostEqual(sum(r["probabilities"].values()), 1, delta=self.TOL)

    def test_control_negativo_la_fase_de_ms_cambia_la_amplitud(self):
        ms = {"gate": "ms", "targets": [0, 1], "angle": 0.25}
        _, base = self._amplitudes(self._peticion(2, dict(ms, phases=[0, 0])))
        _, otra = self._amplitudes(self._peticion(2, dict(ms, phases=[0.25, 0])))
        self.assertAlmostEqual(abs(otra["11"] - self.H), 0, delta=self.TOL)  # +1/sqrt2
        self.assertAlmostEqual(abs(base["11"] - otra["11"]), 1.0, delta=self.TOL)  # |-i h - h| = 1
        self.assertGreater(abs(base["11"] - otra["11"]), 0.9)

    def test_contraste_con_la_referencia_independiente(self):
        peticion = self._peticion(2, {"gate": "gpi2", "target": 1, "phase": 0.1},
                                  {"gate": "ms", "targets": [0, 1], "phases": [0.1, 0.2], "angle": 0.125})
        r, amp = self._amplitudes(peticion)
        for etiqueta, a in self.api.reference(peticion).items():
            self.assertAlmostEqual(abs(amp[etiqueta] - a), 0, delta=self.TOL)
            self.assertAlmostEqual(r["probabilities"][etiqueta], abs(a) ** 2, delta=self.TOL)

    def test_rechazos_sin_escritura(self):
        malas = {"JSON corrupto": b"{no es json", "sin puertas": json.dumps({"schema_version": 1, "qubits": 1}).encode()}
        for etiqueta, entrada in malas.items():
            with self.subTest(caso=etiqueta):
                salida = io.BytesIO()
                with mock.patch("sys.addaudithook"), \
                        mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                        mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                    with self.assertRaises((ValueError, KeyError)):
                        worker.main("ionq_simulate")
                self.assertEqual(salida.getvalue(), b"")


class WorkerQuantinuumTests(unittest.TestCase):
    """quantinuum_compile/emulate en proceso por worker.main con pytket-quantinuum real (perfil H2 sin conexion).

    Oraculo a mano (q0 a la izquierda): H,CNOT -> 1/2 en 00 y 11; X,CNOT -> todo en 11; X en 1 qubit -> 1."""

    TOL = 1e-9

    @staticmethod
    def _peticion(qubits, *gates, level=0):
        return {"schema_version": 1, "qubits": qubits, "gates": list(gates), "level": level}

    def setUp(self):
        from quantum_mcp import quantinuum_api
        if quantinuum_api._installed() != quantinuum_api.SDK:
            self.skipTest("extra quantinuum-local fijado ausente")
        self.api = quantinuum_api

    def _correr_q(self, operacion, peticion):
        with mock.patch("sys.addaudithook") as gancho:
            crudo = _correr(operacion, json.dumps(peticion).encode())
        gancho.assert_called_once_with(runtime.worker_offline)
        return json.loads(crudo)

    BELL = ({"type": "h", "target": 0}, {"type": "cnot", "control": 0, "target": 1})

    def test_compile_iguala_el_oraculo_a_mano_y_el_verificador_independiente(self):
        casos = (("bell", self._peticion(2, *self.BELL), {"00": .5, "11": .5}),
                 ("x en 1 qubit", self._peticion(1, {"type": "x", "target": 0}), {"1": 1.0}),
                 ("x y cnot", self._peticion(2, {"type": "x", "target": 0},
                                             {"type": "cnot", "control": 0, "target": 1}), {"11": 1.0}))
        for etiqueta, peticion, esperado in casos:
            with self.subTest(caso=etiqueta):
                r = self._correr_q("quantinuum_compile", peticion)
                self.assertEqual(r["execution_kind"], "local-quantinuum-h2")
                self.assertIs(r["physical_device"], False)
                self.assertIs(r["valid"], True)
                for k in r["probabilities"]:
                    self.assertAlmostEqual(r["probabilities"][k], esperado.get(k, 0), delta=1e-7)
                meta = self.api._validate(peticion)
                verificado = self.api.check_result(meta, {k: r[k] for k in (
                    "execution_kind", "versions", "physical_device", "sampling", "valid",
                    "compiled", "unitary_error", "probabilities", "input_sha256", "request")})
                self.assertLessEqual(verificado["independent_error"], self.api.TOLERANCE)

    def test_qubit_ocioso_lo_rechaza_la_validacion_del_producto_con_mensaje_claro(self):
        """El hallazgo de quantum-145 (error opaco 'Invalid offline H2 compilation') no es alcanzable por la
        ruta del producto: _validate rechaza antes cualquier registro con qubits sin puertas con un mensaje
        claro. El worker, aun recibiendola sin validar, ya no falla de forma opaca (quantum-147). Control: el mismo circuito con todos los qubits usados valida y compila."""
        x = lambda t: {"type": "x", "target": t}  # noqa: E731
        casos = (("x en q0 de 2", self._peticion(2, x(0))), ("x en q1 de 3", self._peticion(3, x(1))),
                 ("x en q0 y q2 de 3", self._peticion(3, x(0), x(2), level=2)))
        for etiqueta, peticion in casos:
            with self.subTest(caso=etiqueta):
                with self.assertRaisesRegex(ValueError, "Use every declared qubit"):
                    self.api._validate(peticion)
                # Desde quantum-147 el worker restaura los qubits que el optimizador elimina: sin validar
                # ya no falla de forma opaca y devuelve el registro completo (X en q0, resto en 0).
                r = self._correr_q("quantinuum_compile", peticion)
                usados = {g["target"] for g in peticion["gates"]}
                esperado = "".join("1" if q in usados else "0" for q in range(peticion["qubits"]))
                self.assertAlmostEqual(r["probabilities"][esperado], 1.0, delta=1e-7)
        completo = self._peticion(2, x(0), x(1))
        self.api._validate(completo)
        r = self._correr_q("quantinuum_compile", completo)
        self.assertAlmostEqual(r["probabilities"]["11"], 1.0, delta=1e-7)

    def test_compile_conserva_el_registro_si_las_puertas_de_un_qubit_se_cancelan(self):
        """quantum-146/SC-27-QUA-H2: X(0),X(1),X(1) usa ambos qubits y pasa _validate, pero el optimizador
        elimina el qubit cancelado y renumera los restantes: antes daba 'Invalid offline H2 compilation'.
        Oraculo independiente: la paridad de X por qubit da el bit (q0 a la izquierda)."""
        x = lambda t: {"type": "x", "target": t}  # noqa: E731
        casos = ((2, (0, 1, 1)), (2, (0, 0, 1)), (3, (0, 0, 2, 1, 1)), (3, (1, 1, 0, 2, 2)), (2, (0, 0, 1, 1)))
        for n, objetivos in casos:
            for nivel in (0, 1, 2):
                with self.subTest(qubits=n, puertas=objetivos, nivel=nivel):
                    peticion = self._peticion(n, *(x(t) for t in objetivos), level=nivel)
                    self.api._validate(peticion)  # la validacion del producto lo acepta
                    esperado = "".join(str(objetivos.count(q) % 2) for q in range(n))
                    r = self._correr_q("quantinuum_compile", peticion)
                    self.assertAlmostEqual(r["probabilities"][esperado], 1.0, delta=1e-7)
                    self.assertLessEqual(r["unitary_error"], self.api.TOLERANCE)
                    self.assertEqual(len(r["probabilities"]), 1 << n)

    def test_control_negativo_el_verificador_rechaza_probabilidades_alteradas(self):
        peticion = self._peticion(2, *self.BELL)
        r = self._correr_q("quantinuum_compile", peticion)
        campos = ("execution_kind", "versions", "physical_device", "sampling", "valid",
                  "compiled", "unitary_error", "probabilities", "input_sha256", "request")
        alterado = {k: r[k] for k in campos}
        alterado["probabilities"] = {"00": 1.0, "01": 0.0, "10": 0.0, "11": 0.0}
        with self.assertRaises(RuntimeError):
            self.api.check_result(self.api._validate(peticion), alterado)

    def test_emulate_pecos_con_semilla_y_oraculo(self):
        r = self._correr_q("quantinuum_emulate", self._peticion(2, *self.BELL))
        self.assertEqual((r["engine"], r["shots"], r["seed"]), ("PECOS", self.api.SHOTS, self.api.SEED))
        self.assertEqual(sum(r["counts"].values()), self.api.SHOTS)
        self.assertEqual(r["counts"]["01"] + r["counts"]["10"], 0)
        self.assertLessEqual(abs(r["counts"]["00"] / self.api.SHOTS - .5), self.api.SAMPLE_LIMIT)
        x = self._correr_q("quantinuum_emulate", self._peticion(
            2, {"type": "x", "target": 0}, {"type": "cnot", "control": 0, "target": 1}))
        self.assertEqual(x["counts"]["11"], self.api.SHOTS)

    def test_rechazos_sin_escritura(self):
        for operacion in ("quantinuum_compile", "quantinuum_emulate"):
            for etiqueta, entrada in {"JSON corrupto": b"{no es json",
                                      "sin puertas": json.dumps({"schema_version": 1, "qubits": 1}).encode()}.items():
                with self.subTest(operacion=operacion, caso=etiqueta):
                    salida = io.BytesIO()
                    with mock.patch("sys.addaudithook"), \
                            mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(entrada))), \
                            mock.patch("sys.stdout", SimpleNamespace(buffer=salida)):
                        with self.assertRaises((ValueError, KeyError)):
                            worker.main(operacion)
                    self.assertEqual(salida.getvalue(), b"")


if __name__ == "__main__":
    unittest.main()
