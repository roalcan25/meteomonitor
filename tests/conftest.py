"""Fixtures comunes de las pruebas de MeteoMonitor.

- Bloqueo de red (autouse): solo se permite 127.0.0.1.
- Guarda de ``instance/`` (autouse, de sesión): las pruebas no pueden tocar la BD real.
- Dobles: reloj, proveedor y sesión HTTP falsos (``tests/fakes.py``).
- App Flask con BD temporal y su cliente de pruebas.
- Los marcadores unit / integration / e2e se asignan según la carpeta.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from flask import Flask

from meteomonitor import create_app
from meteomonitor.config import APP_ROOT, Config
from meteomonitor.providers.base import WeatherProvider
from meteomonitor.repository import ReadingRepository
from tests.fakes import FakeClock, FakeSession, FakeWeatherProvider
from tests.network_guard import NetworkGuard

TESTS_DIR = Path(__file__).resolve().parent
KINDS = ("unit", "integration", "e2e")


def pytest_collection_modifyitems(items):
    """Marca cada prueba como unit, integration o e2e según su carpeta."""
    for item in items:
        parts = Path(str(item.path)).resolve().relative_to(TESTS_DIR).parts
        if parts and parts[0] in KINDS:
            item.add_marker(getattr(pytest.mark, parts[0]))


# --- Protecciones (autouse) ------------------------------------------------------

@pytest.fixture(autouse=True)
def network_guard(monkeypatch) -> NetworkGuard:
    """Bloquea todo acceso a la red salvo 127.0.0.1 y hace fallar la prueba si hubo algún intento."""
    guard = NetworkGuard()
    guard.install(monkeypatch)
    yield guard
    assert not guard.attempts, "La prueba intentó usar la red:\n" + "\n".join(guard.attempts)


def _snapshot_instance() -> dict[str, tuple[int, int]] | None:
    instance_dir = APP_ROOT / "instance"
    if not instance_dir.exists():
        return None
    return {
        str(path.relative_to(instance_dir)): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in sorted(instance_dir.rglob("*"))
        if path.is_file()
    }


@pytest.fixture(scope="session", autouse=True)
def instance_dir_untouched():
    """Falla si, al terminar la sesión, ``instance/`` ha cambiado (archivos nuevos, borrados o modificados)."""
    before = _snapshot_instance()
    yield
    after = _snapshot_instance()
    assert after == before, f"Las pruebas han modificado instance/:\nantes:   {before}\ndespués: {after}"


# --- Dobles ---------------------------------------------------------------------------

@pytest.fixture
def fake_clock() -> FakeClock:
    """Reloj fijo (2026-12-14 12:00 UTC) que la prueba puede avanzar con ``advance(...)``."""
    return FakeClock()


@pytest.fixture
def fake_provider(fake_clock) -> FakeWeatherProvider:
    """Proveedor falso que implementa WeatherProvider, devuelve datos controlados y cuenta las llamadas."""
    return FakeWeatherProvider(now=fake_clock.now)


@pytest.fixture
def fake_session() -> FakeSession:
    """Sesión HTTP falsa para construir un OpenMeteoClient sin red."""
    return FakeSession()


# --- Configuración, repositorio y app --------------------------------------------------

@pytest.fixture(name="make_config")
def _make_config(tmp_path) -> Callable[..., Config]:
    """Fábrica de ``Config`` sin leer ``os.environ``: ``make_config(CACHE_TTL_SECONDS="60", DEMO="1")``."""

    def factory(**overrides: str) -> Config:
        env = {
            "METEOMONITOR_DB_PATH": str(tmp_path / "meteomonitor.db"),
            "METEOMONITOR_DEMO_DB_PATH": str(tmp_path / "demo.db"),
            "METEOMONITOR_CACHE_TTL_SECONDS": "600",
            "METEOMONITOR_RETENTION_DAYS": "7",
            # Por si algo se escapara: puerto 9 del propio equipo, nunca internet.
            "METEOMONITOR_GEOCODING_URL": "http://127.0.0.1:9/geocoding",
            "METEOMONITOR_FORECAST_URL": "http://127.0.0.1:9/forecast",
        }
        env.update({f"METEOMONITOR_{key}": str(value) for key, value in overrides.items()})
        return Config.from_env(env)

    return factory


@pytest.fixture(name="test_config")
def _test_config(make_config) -> Config:
    """Configuración de pruebas: BD en ``tmp_path``, TTL 600 s y retención de 7 días."""
    return make_config()


@pytest.fixture
def repository(test_config) -> ReadingRepository:
    """Repositorio sobre una BD SQLite temporal con el esquema ya creado."""
    repo = ReadingRepository(test_config.active_db_path)
    repo.init_schema()
    return repo


@pytest.fixture(name="make_app")
def _make_app(fake_clock, fake_provider, repository, test_config) -> Callable[..., Flask]:
    """Fábrica de apps: por defecto usa la config, el proveedor, el repositorio y el reloj falsos."""

    def factory(
        config: Config | None = None,
        provider: WeatherProvider | None = None,
        repo: ReadingRepository | None = None,
    ) -> Flask:
        app = create_app(
            config or test_config,
            provider=provider or fake_provider,
            repository=repo or repository,
            now=fake_clock.now,
        )
        app.config["TESTING"] = True
        return app

    return factory


@pytest.fixture
def app(make_app) -> Flask:
    """App Flask con BD temporal, proveedor falso y reloj falso."""
    return make_app()


@pytest.fixture
def client(app):
    """Cliente de pruebas de Flask."""
    return app.test_client()
