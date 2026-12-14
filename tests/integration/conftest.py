"""Fixtures propias de las pruebas de integración."""

from datetime import timedelta

import pytest

from meteomonitor.service import WeatherService


@pytest.fixture
def make_service(fake_provider, repository, fake_clock):
    """Fábrica de ``WeatherService`` con repositorio real, y proveedor y reloj falsos."""

    def factory(cache_ttl_seconds: int = 600, retention_days: int = 7, provider=None) -> WeatherService:
        return WeatherService(
            provider or fake_provider,
            repository,
            fake_clock.now,
            cache_ttl=timedelta(seconds=cache_ttl_seconds),
            retention=timedelta(days=retention_days),
        )

    return factory


@pytest.fixture
def service(make_service) -> WeatherService:
    """Servicio con el TTL (600 s) y la retención (7 días) por defecto."""
    return make_service()


@pytest.fixture
def make_client_produccion():
    """Cliente que se comporta como en producción: una excepción sin controlar da un 500, no se propaga.

    Con ``TESTING=True`` Flask relanza las excepciones y la prueba vería un error de Python en lugar
    del código HTTP que recibiría el usuario.
    """

    def factory(app):
        app.config.update(TESTING=False, PROPAGATE_EXCEPTIONS=False)
        return app.test_client()

    return factory


@pytest.fixture
def client_produccion(app, make_client_produccion):
    return make_client_produccion(app)
