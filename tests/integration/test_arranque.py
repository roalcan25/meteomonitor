"""Pruebas de integración del arranque: ``wsgi.py``, ``create_app`` y el modo demo.

Casos del plan: RNF01-05, RNF04-01 (vía ``create_app``) y RF13-05. Resultado
esperado: RNF-01, RNF-04 y RF-13 de docs/01-definicion.md. Ninguna prueba toca
``instance/`` ni la red: las BD están en ``tmp_path`` y el servidor no se arranca.
"""

import os
import runpy
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest
from flask import Flask

from meteomonitor import create_app
from meteomonitor.repository import ReadingRepository

WSGI = Path(__file__).resolve().parents[2] / "wsgi.py"


@pytest.fixture
def entorno_limpio(monkeypatch):
    """Quita del entorno del proceso cualquier METEOMONITOR_* que tuviera la máquina de quien ejecuta."""
    for clave in [k for k in os.environ if k.startswith("METEOMONITOR_")]:
        monkeypatch.delenv(clave)
    return monkeypatch


@pytest.fixture
def llamadas_a_run(monkeypatch):
    """Sustituye ``Flask.run`` (que arrancaría un servidor) por un registro de sus llamadas."""
    llamadas = []
    monkeypatch.setattr(Flask, "run", lambda self, **kwargs: llamadas.append(kwargs))
    return llamadas


def ejecutar_wsgi_como_script() -> int | None:
    """Equivale a ``python wsgi.py``; devuelve el código de salida."""
    with pytest.raises(SystemExit) as salida:
        runpy.run_path(str(WSGI), run_name="__main__")
    return salida.value.code


# --- RNF-01: configuración al arrancar ------------------------------------------------------------

def test_rnf01_05_una_variable_no_valida_detiene_el_arranque_con_codigo_1_y_sin_servidor(
    entorno_limpio, llamadas_a_run, capsys
):
    """RNF01-05: ``REFRESH_SECONDS=abc`` → mensaje claro y salida 1; el servidor no llega a arrancar."""
    entorno_limpio.setenv("METEOMONITOR_REFRESH_SECONDS", "abc")

    codigo = ejecutar_wsgi_como_script()

    assert codigo == 1
    assert "METEOMONITOR_REFRESH_SECONDS" in capsys.readouterr().err
    assert llamadas_a_run == []


def test_rnf01_05_sin_mas_variables_que_la_ruta_de_la_bd_arranca_en_127_0_0_1_8000(
    entorno_limpio, llamadas_a_run, tmp_path
):
    """RNF-01: host, puerto y debug tienen valor por defecto (solo se redirige la BD fuera de instance/)."""
    entorno_limpio.setenv("METEOMONITOR_DB_PATH", str(tmp_path / "meteo.db"))

    codigo = ejecutar_wsgi_como_script()

    assert codigo == 0
    assert llamadas_a_run == [{"host": "127.0.0.1", "port": 8000, "debug": False}]


def test_rnf01_05_host_puerto_y_debug_se_toman_del_entorno(entorno_limpio, llamadas_a_run, tmp_path):
    """RNF-01: METEOMONITOR_HOST, _PORT y _DEBUG llegan a ``app.run``."""
    entorno_limpio.setenv("METEOMONITOR_DB_PATH", str(tmp_path / "meteo.db"))
    entorno_limpio.setenv("METEOMONITOR_HOST", "0.0.0.0")
    entorno_limpio.setenv("METEOMONITOR_PORT", "9000")
    entorno_limpio.setenv("METEOMONITOR_DEBUG", "1")

    ejecutar_wsgi_como_script()

    assert llamadas_a_run == [{"host": "0.0.0.0", "port": 9000, "debug": True}]


# --- RNF-04: la BD se crea sola -------------------------------------------------------------------------

def tablas(db_path) -> set[str]:
    with closing(sqlite3.connect(db_path)) as conexion:
        return {f[0] for f in conexion.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_rnf04_01_create_app_crea_el_directorio_y_las_tablas_y_se_puede_repetir(
    make_config, fake_provider, fake_clock, tmp_path
):
    """RNF04-01: directorio inexistente → se crea con las 3 tablas; una segunda llamada no falla ni pierde datos."""
    ruta = tmp_path / "no" / "existe" / "meteo.db"
    config = make_config(DB_PATH=str(ruta))
    assert not ruta.parent.exists()

    app = create_app(config, provider=fake_provider, now=fake_clock.now)
    app.config["TESTING"] = True
    app.test_client().post(
        "/api/cities",
        json={"name": "Valencia", "latitude": 39.4699, "longitude": -0.3763, "timezone": "Europe/Madrid"},
    )
    segunda = create_app(config, provider=fake_provider, now=fake_clock.now)

    assert {"cities", "readings", "alert_rules"} <= tablas(ruta)
    assert len(segunda.test_client().get("/api/cities").get_json()) == 1


# --- RF-13: modo demo ---------------------------------------------------------------------------------------

def test_rf13_05_el_modo_demo_funciona_sin_red_y_con_su_propia_bd_vacia(make_config, fake_clock):
    """RF13-05: busca, añade y consulta con el proveedor demo; usa ``demo.db`` (vacía al inicio) y no la BD normal."""
    config = make_config(DEMO="1")
    app = create_app(config, now=fake_clock.now)  # sin proveedor inyectado: elige el demo por la configuración
    app.config["TESTING"] = True
    client = app.test_client()

    assert client.get("/api/status").get_json()["demo"] is True
    assert client.get("/api/cities").get_json() == []
    assert client.get("/api/alerts").get_json() == []

    resultados = client.get("/api/cities/search", query_string={"q": "Sevilla"}).get_json()
    assert "Sevilla" in [c["name"] for c in resultados]
    sevilla = next(c for c in resultados if c["name"] == "Sevilla")
    alta = client.post("/api/cities", json=sevilla)
    assert alta.status_code == 201

    [elemento] = client.get("/api/dashboard").get_json()
    assert elemento["reading"] is not None and elemento["offline"] is False
    lecturas = ReadingRepository(config.demo_db_path).get_readings_since(
        alta.get_json()["id"], fake_clock.now() - timedelta(days=2)
    )
    assert len(lecturas) >= 24  # lectura actual + 24 h de histórico sintético
    assert config.demo_db_path.exists()
    assert not config.db_path.exists()
