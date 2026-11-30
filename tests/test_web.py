"""Web: API y página, con el cliente de pruebas de Flask (sin arrancar el servidor)."""

import queue

import pytest

import config
from datos.db import BaseDatos
from estado import Estado
from web.app import crear_app


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RUTA_IMAGEN", str(tmp_path / "mandelbrot.png"))
    db = BaseDatos(tmp_path / "web.db")
    db.inicializar()
    estado = Estado()  # sus Value son los mismos objetos que recibe la web de verdad
    eventos = queue.Queue()
    app = crear_app(db, eventos, estado.en_curso_compartido, estado.n_procesos_compartido)
    return app.test_client(), db, estado, eventos


def ejecucion(id_benchmark, version, n, tiempo, speedup, temp_max=60.0, throttling=False):
    return {"id_benchmark": id_benchmark, "fecha": "2026-11-24T10:00:00", "version": version,
            "n_trabajadores": n, "tiempo_s": tiempo, "speedup": speedup,
            "temp_cpu_inicio": 50.0, "temp_cpu_max": temp_max, "throttling": throttling}


def test_pagina_principal(entorno):
    cliente, *_ = entorno
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    html = respuesta.get_data(as_text=True)
    assert "PiBench" in html and "Lanzar benchmark" in html


def test_estado_vacio(entorno):
    cliente, *_ = entorno
    datos = cliente.get("/api/estado").get_json()
    assert datos["benchmark_en_curso"] is False
    assert datos["n_procesos"] == config.N_PROCESOS_INICIAL
    assert datos["lectura"] is None
    assert datos["ultimo_benchmark"] is None


def test_estado_refleja_memoria_compartida_y_lecturas(entorno):
    cliente, db, estado, _ = entorno
    estado.benchmark_en_curso = True
    estado.n_procesos = 2
    db.guardar_lectura(61.5, [100.0, 99.0, 98.0, 97.0])
    db.guardar_ejecucion(ejecucion(3, "secuencial", 1, 7.5, 1.0))

    datos = cliente.get("/api/estado").get_json()
    assert datos["benchmark_en_curso"] is True
    assert datos["n_procesos"] == 2
    assert datos["lectura"]["temp_cpu"] == 61.5
    assert datos["lectura"]["uso_cpu"] == [100.0, 99.0, 98.0, 97.0]
    assert datos["ultimo_benchmark"] == 3


def test_lanzar_manda_evento(entorno):
    cliente, _, _, eventos = entorno
    respuesta = cliente.post("/api/lanzar")
    assert respuesta.status_code == 202
    assert respuesta.get_json()["ok"]
    assert eventos.get_nowait() == {"accion": "lanzar", "origen": "web"}


@pytest.mark.parametrize("ruta, accion", [("/api/barrido", "barrido"), ("/api/procesos", "procesos")])
def test_otras_ordenes(entorno, ruta, accion):
    cliente, _, _, eventos = entorno
    assert cliente.post(ruta).status_code == 202
    assert eventos.get_nowait()["accion"] == accion


def test_no_se_lanza_si_hay_benchmark_en_curso(entorno):
    cliente, _, estado, eventos = entorno
    estado.benchmark_en_curso = True
    respuesta = cliente.post("/api/lanzar")
    assert respuesta.status_code == 409
    assert not respuesta.get_json()["ok"]
    assert eventos.empty()


def test_lanzar_solo_por_post(entorno):
    cliente, *_ = entorno
    assert cliente.get("/api/lanzar").status_code == 405


def test_ejecuciones(entorno):
    cliente, db, *_ = entorno
    db.guardar_ejecucion(ejecucion(1, "secuencial", 1, 7.5, 1.0))
    db.guardar_ejecucion(ejecucion(1, "procesos", 4, 1.97, 3.81))
    datos = cliente.get("/api/ejecuciones?limite=1").get_json()
    assert len(datos) == 1
    assert datos[0]["version"] == "procesos"  # la más reciente primero


def test_lecturas(entorno):
    cliente, db, *_ = entorno
    db.guardar_lectura(50.0, [1.0])
    db.guardar_lectura(51.0, [2.0])
    datos = cliente.get("/api/lecturas?minutos=5").get_json()
    assert [l["temp_cpu"] for l in datos] == [50.0, 51.0]


def test_pagina_resultados(entorno):
    cliente, *_ = entorno
    respuesta = cliente.get("/resultados")
    assert respuesta.status_code == 200
    assert "¿Por qué los hilos no aceleran?" in respuesta.get_data(as_text=True)


def test_resultados_sin_datos(entorno):
    cliente, *_ = entorno
    datos = cliente.get("/api/resultados").get_json()
    assert datos["total_ejecuciones"] == 0
    assert datos["secuencial"] is None and datos["hilos"] is None
    assert datos["faltan_procesos"] == [1, 2, 3, 4]


def test_resultados_medias_y_lo_que_falta(entorno):
    cliente, db, *_ = entorno
    # Dos benchmarks con 4 procesos y uno con 2: faltan 1 y 3.
    for id_b, s4 in ((1, 3.80), (2, 3.90)):
        db.guardar_ejecucion(ejecucion(id_b, "secuencial", 1, 7.6, 1.0))
        db.guardar_ejecucion(ejecucion(id_b, "hilos", 4, 7.6, 1.0))
        db.guardar_ejecucion(ejecucion(id_b, "procesos", 4, 7.6 / s4, s4))
    db.guardar_ejecucion(ejecucion(3, "secuencial", 1, 7.6, 1.0))
    db.guardar_ejecucion(ejecucion(3, "hilos", 4, 7.6, 1.0))
    db.guardar_ejecucion(ejecucion(3, "procesos", 2, 3.8, 2.0))

    datos = cliente.get("/api/resultados").get_json()
    assert datos["procesos"]["4"]["speedup_medio"] == pytest.approx(3.85)
    assert datos["procesos"]["4"]["ejecuciones"] == 2
    assert (datos["procesos"]["4"]["speedup_min"], datos["procesos"]["4"]["speedup_max"]) == (3.8, 3.9)
    assert datos["procesos"]["2"]["speedup_medio"] == 2.0
    assert datos["procesos"]["1"] is None
    assert datos["hilos"]["speedup_medio"] == 1.0
    assert datos["secuencial"]["tiempo_medio"] == pytest.approx(7.6)
    assert datos["faltan_procesos"] == [1, 3]
    assert datos["total_ejecuciones"] == 9
    assert datos["benchmarks"] == 3
    assert datos["ejecuciones_calor"] == []


def test_ejecuciones_con_calor_se_separan_pero_no_se_borran(entorno):
    cliente, db, *_ = entorno
    db.guardar_ejecucion(ejecucion(40, "procesos", 4, 2.0, 3.82, temp_max=78.8))
    db.guardar_ejecucion(ejecucion(41, "procesos", 4, 2.0, 3.80, temp_max=82.9))
    db.guardar_ejecucion(ejecucion(42, "procesos", 4, 2.3, 3.31, temp_max=84.2))          # calor
    db.guardar_ejecucion(ejecucion(43, "procesos", 4, 2.2, 3.50, temp_max=79.0, throttling=True))

    datos = cliente.get("/api/resultados").get_json()
    normal, calor = datos["procesos"]["4"], datos["procesos_calor"]["4"]
    assert normal["ejecuciones"] == 2
    assert normal["speedup_medio"] == pytest.approx(3.81)       # solo 40 y 41
    assert calor["ejecuciones"] == 2
    assert calor["speedup_medio"] == pytest.approx((3.31 + 3.50) / 2)
    assert [e["id_benchmark"] for e in datos["ejecuciones_calor"]] == [43, 42]  # recientes primero
    assert datos["total_ejecuciones"] == 4                       # no se ha borrado ninguna
    assert datos["temp_max"] == 84.2
    assert datos["faltan_procesos"] == [1, 2, 3]


def test_imagen_y_su_paleta(entorno):
    cliente, *_ = entorno
    assert cliente.get("/imagen").status_code == 404
    assert cliente.get("/api/estado").get_json()["imagen"] is None

    from benchmark.mandelbrot import calcular_filas, guardar_png
    guardar_png(calcular_filas(0, 6, 8, 6, 20), 8, 6, 20, config.RUTA_IMAGEN, "Océano", 3)
    respuesta = cliente.get("/imagen")
    assert respuesta.status_code == 200
    assert respuesta.mimetype == "image/png"
    assert cliente.get("/api/estado").get_json()["imagen"] == {"paleta": "Océano", "id_benchmark": 3}
