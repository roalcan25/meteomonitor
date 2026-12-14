"""Pruebas unitarias de ``Config`` (configuración por variables de entorno).

Casos del plan: RNF01-01 a RNF01-04. Resultado esperado: RNF-01 y la tabla de
variables de §5.4 de docs/01-definicion.md. Las pruebas pasan siempre un
diccionario propio a ``Config.from_env`` para no depender del entorno real.
"""

import os
from pathlib import Path

import pytest

from meteomonitor.config import Config

# Carpeta app/: tests/unit/test_config.py → parents[2]. No se toma de la propia app.
APP = Path(__file__).resolve().parents[2]

VALORES_POR_DEFECTO = [
    ("db_path", APP / "instance" / "meteomonitor.db"),
    ("demo", False),
    ("demo_db_path", APP / "instance" / "demo.db"),
    ("refresh_seconds", 300),
    ("cache_ttl_seconds", 600),
    ("retention_days", 7),
    ("http_timeout", 5),
    ("geocoding_url", "https://geocoding-api.open-meteo.com/v1/search"),
    ("forecast_url", "https://api.open-meteo.com/v1/forecast"),
    ("host", "127.0.0.1"),
    ("port", 8000),
    ("debug", False),
]

VALORES_VALIDOS = [
    ("REFRESH_SECONDS", "60", "refresh_seconds", 60),
    ("CACHE_TTL_SECONDS", "60", "cache_ttl_seconds", 60),
    ("CACHE_TTL_SECONDS", "1", "cache_ttl_seconds", 1),
    ("RETENTION_DAYS", "2", "retention_days", 2),
    ("HTTP_TIMEOUT", "2", "http_timeout", 2),
    ("HTTP_TIMEOUT", "10", "http_timeout", 10),
    ("PORT", "9000", "port", 9000),
    ("HOST", "0.0.0.0", "host", "0.0.0.0"),
    ("DEMO", "1", "demo", True),
    ("DEMO", "0", "demo", False),
    ("DEBUG", "1", "debug", True),
    ("DEBUG", "0", "debug", False),
    ("GEOCODING_URL", "http://127.0.0.1:9/x", "geocoding_url", "http://127.0.0.1:9/x"),
    ("FORECAST_URL", "http://127.0.0.1:9/x", "forecast_url", "http://127.0.0.1:9/x"),
]

VALORES_NO_VALIDOS = [
    ("REFRESH_SECONDS", "abc"), ("REFRESH_SECONDS", "-1"),
    ("CACHE_TTL_SECONDS", "abc"), ("CACHE_TTL_SECONDS", "-1"),
    ("RETENTION_DAYS", "abc"), ("RETENTION_DAYS", "-1"),
    ("HTTP_TIMEOUT", "abc"), ("HTTP_TIMEOUT", "-1"),
    ("PORT", "abc"), ("PORT", "-1"), ("PORT", "65536"), ("PORT", "99999"),
    ("DEMO", "quizas"), ("DEBUG", "quizas"),
    ("GEOCODING_URL", "ftp://x"), ("GEOCODING_URL", "abc"),
    ("FORECAST_URL", "ftp://x"), ("FORECAST_URL", "abc"),
]


def env(**variables: str) -> dict[str, str]:
    """Entorno de prueba: las claves se dan sin el prefijo METEOMONITOR_."""
    return {f"METEOMONITOR_{clave}": valor for clave, valor in variables.items()}


# --- RNF01-01: valores por defecto -----------------------------------------------------

@pytest.mark.parametrize("atributo, esperado", VALORES_POR_DEFECTO)
def test_rnf01_01_sin_variables_se_usan_los_valores_por_defecto(atributo, esperado):
    """RNF01-01: con el entorno vacío, cada parámetro toma su valor de §5.4."""
    config = Config.from_env({})

    assert getattr(config, atributo) == esperado


def test_rnf01_01_el_modo_normal_usa_la_bd_normal_y_el_demo_la_de_demo():
    """RNF01-01 / RF-13 c: demo.db es solo otra ruta de BD, separada de la normal."""
    normal = Config.from_env({})
    demo = Config.from_env(env(DEMO="1"))

    assert normal.active_db_path == APP / "instance" / "meteomonitor.db"
    assert demo.active_db_path == APP / "instance" / "demo.db"


# --- RNF01-02: valores válidos --------------------------------------------------------------

@pytest.mark.parametrize("variable, valor, atributo, esperado", VALORES_VALIDOS)
def test_rnf01_02_un_valor_valido_se_aplica(variable, valor, atributo, esperado):
    """RNF01-02: el valor de la variable sustituye al de por defecto."""
    config = Config.from_env(env(**{variable: valor}))

    assert getattr(config, atributo) == esperado


def test_rnf01_02_los_parametros_se_leen_del_entorno_del_proceso(monkeypatch):
    """RNF01-02: «se leen del entorno»; sin pasar un diccionario se usa os.environ."""
    for clave in [k for k in os.environ if k.startswith("METEOMONITOR_")]:
        monkeypatch.delenv(clave)
    monkeypatch.setenv("METEOMONITOR_PORT", "9001")
    monkeypatch.setenv("METEOMONITOR_REFRESH_SECONDS", "60")

    config = Config.from_env()

    assert config.port == 9001
    assert config.refresh_seconds == 60
    assert config.retention_days == 7  # el resto sigue con su valor por defecto


def test_rnf01_02_una_ruta_absoluta_se_respeta(tmp_path):
    """RNF01-02: las rutas absolutas no se modifican."""
    config = Config.from_env(
        env(DB_PATH=str(tmp_path / "a.db"), DEMO_DB_PATH=str(tmp_path / "b.db"))
    )

    assert config.db_path == tmp_path / "a.db"
    assert config.demo_db_path == tmp_path / "b.db"


# --- RNF01-03: valores no válidos ---------------------------------------------------------------

@pytest.mark.parametrize("variable, valor", VALORES_NO_VALIDOS)
def test_rnf01_03_un_valor_no_valido_detiene_el_arranque_con_un_mensaje_claro(variable, valor):
    """RNF01-03: ValueError en español que nombra la variable y el valor rechazado."""
    with pytest.raises(ValueError) as error:
        Config.from_env(env(**{variable: valor}))

    mensaje = str(error.value)
    assert f"METEOMONITOR_{variable}" in mensaje
    assert valor in mensaje
    assert any(palabra in mensaje.lower() for palabra in ("debe", "válid", "no puede"))


# --- RNF01-04: rutas relativas ---------------------------------------------------------------------

def test_rnf01_04_la_ruta_relativa_se_resuelve_respecto_a_la_carpeta_app(tmp_path, monkeypatch):
    """RNF01-04: «respecto a la carpeta app/, no al directorio desde el que se lanza»."""
    monkeypatch.chdir(tmp_path)

    config = Config.from_env(env(DB_PATH="datos/otra.db", DEMO_DB_PATH="datos/otra_demo.db"))

    assert config.db_path == APP / "datos" / "otra.db"
    assert config.demo_db_path == APP / "datos" / "otra_demo.db"


def test_rnf01_04_las_rutas_por_defecto_no_dependen_del_directorio_de_trabajo(tmp_path, monkeypatch):
    """RNF01-04: lanzar desde cualquier carpeta da las mismas rutas por defecto."""
    monkeypatch.chdir(tmp_path)

    config = Config.from_env({})

    assert config.db_path == APP / "instance" / "meteomonitor.db"
    assert config.demo_db_path == APP / "instance" / "demo.db"
