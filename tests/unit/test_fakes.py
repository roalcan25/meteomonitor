"""Comprobaciones de los dobles de prueba (RNF-05: dependencias inyectables y sustituibles)."""

from datetime import timedelta

import pytest
import requests

from meteomonitor.providers.base import WeatherProvider
from tests.fakes import START, FakeClock, FakeResponse, FakeSession, FakeWeatherProvider, make_city


def test_reloj_falso_avanza_y_exige_zona_horaria():
    clock = FakeClock()

    assert clock() == START
    assert clock.advance(minutes=10) == START + timedelta(minutes=10)
    assert clock.now() == START + timedelta(minutes=10)
    with pytest.raises(ValueError):
        clock.set(START.replace(tzinfo=None))


def test_proveedor_falso_cumple_la_interfaz_y_cuenta_las_llamadas(fake_provider):
    city = make_city()

    current, history = fake_provider.get_weather(city)
    fake_provider.get_weather(city)

    assert isinstance(fake_provider, WeatherProvider)
    assert fake_provider.weather_call_count == 2
    assert len(history) == 24
    assert all(r.observed_at < current.observed_at for r in history)
    assert history == sorted(history, key=lambda r: r.observed_at)


def test_proveedor_falso_respeta_limit_y_registra_la_busqueda():
    provider = FakeWeatherProvider(cities=[make_city(name=f"Ciudad {i}", latitude=i) for i in range(15)])

    assert len(provider.search_cities("ciudad", 10)) == 10
    assert provider.search_calls == [("ciudad", 10)]


def test_proveedor_falso_falla_y_se_recupera(fake_provider):
    fake_provider.fail("sin red")
    with pytest.raises(ConnectionError, match="sin red"):
        fake_provider.get_weather(make_city())
    with pytest.raises(ConnectionError):
        fake_provider.search_cities("va")

    fake_provider.recover()

    assert fake_provider.get_weather(make_city())


def test_sesion_falsa_devuelve_lo_programado_en_orden_y_registra_los_parametros():
    session = FakeSession()
    session.respond_json({"a": 1})
    session.queue(requests.Timeout("lento"), FakeResponse(429), FakeResponse(body="{no es json"))

    assert session.get("http://x/1", params={"q": "v"}, timeout=5).json() == {"a": 1}
    with pytest.raises(requests.Timeout):
        session.get("http://x/2")
    with pytest.raises(requests.HTTPError) as excinfo:
        session.get("http://x/3").raise_for_status()
    assert excinfo.value.response.status_code == 429
    with pytest.raises(ValueError):
        session.get("http://x/4").json()
    assert session.calls[0] == {"url": "http://x/1", "params": {"q": "v"}, "timeout": 5}
    with pytest.raises(AssertionError):
        session.get("http://x/5")
