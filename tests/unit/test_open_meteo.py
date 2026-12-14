"""Pruebas unitarias de ``OpenMeteoClient`` con respuestas HTTP simuladas (sin red).

Casos del plan: RF01-02, RF01-04, RF01-05, RF06-05, RF10-07 y RF10-08. Resultado
esperado: RF-01, RF-06, RF-10, RNF-06 y §5.5 (uso de Open-Meteo) de
docs/01-definicion.md, con las interpretaciones A-5 y A-6 del plan.
"""

import copy
from datetime import datetime, timedelta, timezone

import pytest
import requests

from meteomonitor.providers.open_meteo import OpenMeteoClient
from tests.fakes import FakeResponse, make_city

GEOCODING_URL = "http://127.0.0.1:9/geocoding"
FORECAST_URL = "http://127.0.0.1:9/forecast"

# «Ahora» de la previsión simulada y medianoche de ayer (Open-Meteo con past_days=1
# devuelve ayer y hoy completos: 48 horas, incluidas las futuras).
AHORA = datetime(2026, 12, 14, 12, 15, tzinfo=timezone.utc)
AYER_00 = datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc)
# Con ahora = 12:15, las horas de las últimas 24 h son las del índice 13 (ayer 13:00) al 36 (hoy 12:00).
INDICES_ULTIMAS_24H = range(13, 37)
CAMPOS_HORARIOS = (
    "temperature_2m", "apparent_temperature", "relative_humidity_2m", "wind_speed_10m", "weather_code",
)


def crear_cliente(sesion, **opciones) -> OpenMeteoClient:
    return OpenMeteoClient(GEOCODING_URL, FORECAST_URL, session=sesion, **opciones)


def unix(instante: datetime) -> int:
    return int(instante.timestamp())


def ciudad_geocoding(i: int = 0, **cambios) -> dict:
    item = {
        "id": 1000 + i, "name": f"Ciudad {i}", "latitude": 39.0 + i / 100, "longitude": -0.37,
        "country": "España", "admin1": "Comunidad Valenciana", "timezone": "Europe/Madrid",
    }
    item.update(cambios)
    return item


def prevision() -> dict:
    """Respuesta de forecast con las 48 horas de ayer y hoy; cada hora tiene valores distintos."""
    return {
        "current": {
            "time": unix(AHORA), "interval": 900, "temperature_2m": 21.5, "apparent_temperature": 19.8,
            "relative_humidity_2m": 63, "wind_speed_10m": 14.2, "weather_code": 61,
        },
        "hourly": {
            "time": [unix(AYER_00 + timedelta(hours=i)) for i in range(48)],
            "temperature_2m": [10.0 + i for i in range(48)],
            "apparent_temperature": [5.0 + i for i in range(48)],
            "relative_humidity_2m": [30 + i for i in range(48)],
            "wind_speed_10m": [3.0 + i for i in range(48)],
            "weather_code": [i % 4 for i in range(48)],
        },
    }


# --- RF-01: búsqueda de ciudades -----------------------------------------------------------

def test_rf01_02_devuelve_como_maximo_10_resultados_aunque_la_api_envie_mas(fake_session):
    """RF01-02 / A-5: si geocoding devuelve 12, el cliente entrega 10."""
    fake_session.respond_json({"results": [ciudad_geocoding(i) for i in range(12)]})

    ciudades = crear_cliente(fake_session).search_cities("Valencia")

    assert len(ciudades) == 10


def test_rf01_02_la_peticion_pide_10_resultados_en_espanol(fake_session):
    """RF01-02: §5.5, GET {GEOCODING_URL}?name=<q>&count=10&language=es&format=json."""
    fake_session.respond_json({"results": []})

    crear_cliente(fake_session).search_cities("Valencia")

    [llamada] = fake_session.calls
    assert llamada["url"] == GEOCODING_URL
    assert llamada["params"] == {"name": "Valencia", "count": 10, "language": "es", "format": "json"}


def test_rf01_02_cada_ciudad_trae_nombre_region_pais_latitud_longitud_y_zona_horaria(fake_session):
    """RF01-02: campos que exige RF-01 en cada resultado."""
    fake_session.respond_json({"results": [{
        "id": 2509954, "name": "Valencia", "latitude": 39.46975, "longitude": -0.37739,
        "country": "España", "admin1": "Comunidad Valenciana", "timezone": "Europe/Madrid",
    }]})

    [ciudad] = crear_cliente(fake_session).search_cities("Valencia")

    assert (ciudad.name, ciudad.admin1, ciudad.country) == ("Valencia", "Comunidad Valenciana", "España")
    assert (ciudad.latitude, ciudad.longitude) == (39.46975, -0.37739)
    assert ciudad.timezone == "Europe/Madrid"


@pytest.mark.parametrize(
    "respuesta",
    [{"generationtime_ms": 0.4}, {"results": []}],
    ids=["sin-clave-results", "results-vacio"],
)
def test_rf01_04_sin_coincidencias_devuelve_una_lista_vacia(fake_session, respuesta):
    """RF01-04: Open-Meteo omite «results» cuando no hay coincidencias; el requisito exige una lista vacía."""
    fake_session.respond_json(respuesta)

    assert crear_cliente(fake_session).search_cities("xqzvkwjj") == []


@pytest.mark.parametrize(
    "incompleto",
    [
        pytest.param(lambda: ciudad_geocoding(1, name=None), id="nombre-nulo"),
        pytest.param(lambda: {k: v for k, v in ciudad_geocoding(1).items() if k != "name"}, id="sin-nombre"),
        pytest.param(lambda: ciudad_geocoding(1, latitude=None), id="latitud-nula"),
        pytest.param(lambda: {k: v for k, v in ciudad_geocoding(1).items() if k != "latitude"}, id="sin-latitud"),
        pytest.param(lambda: ciudad_geocoding(1, longitude=None), id="longitud-nula"),
        pytest.param(lambda: {k: v for k, v in ciudad_geocoding(1).items() if k != "longitude"}, id="sin-longitud"),
    ],
)
def test_rf01_05_un_resultado_sin_nombre_o_sin_coordenadas_no_aparece(fake_session, incompleto):
    """RF01-05: un resultado al que le falta el nombre o una coordenada se descarta; los demás se conservan."""
    fake_session.respond_json({"results": [ciudad_geocoding(0), incompleto(), ciudad_geocoding(2)]})

    ciudades = crear_cliente(fake_session).search_cities("ciudad")

    assert [c.name for c in ciudades] == ["Ciudad 0", "Ciudad 2"]


# --- RF-06 / RF-04: lectura actual e histórico de 24 h --------------------------------------------

def test_rf06_05_la_peticion_pide_actual_y_horas_de_ayer_y_hoy_en_unixtime_y_kmh(fake_session):
    """RF06-05: §5.5, current + hourly con las 5 variables, past_days=1, unixtime y km/h."""
    fake_session.respond_json(prevision())
    ciudad = make_city(latitude=39.4699, longitude=-0.3763)

    crear_cliente(fake_session).get_weather(ciudad)

    [llamada] = fake_session.calls
    parametros = llamada["params"]
    assert llamada["url"] == FORECAST_URL
    assert (parametros["latitude"], parametros["longitude"]) == (39.4699, -0.3763)
    assert parametros["past_days"] == 1
    assert parametros["timeformat"] == "unixtime"
    assert parametros["wind_speed_unit"] == "kmh"
    for bloque in ("current", "hourly"):
        assert set(parametros[bloque].split(",")) == set(CAMPOS_HORARIOS)


def test_rf06_05_lectura_actual_con_los_5_datos(fake_session):
    """RF06-05 / RF-04: temperatura, sensación, humedad, viento y código WMO de la lectura actual."""
    fake_session.respond_json(prevision())

    actual, _ = crear_cliente(fake_session).get_weather(make_city())

    assert actual.observed_at == AHORA
    assert actual.observed_at.utcoffset() == timedelta(0)
    assert (actual.temperature, actual.apparent_temperature) == (21.5, 19.8)
    assert (actual.humidity, actual.wind_speed, actual.weather_code) == (63, 14.2, 61)
    assert actual.source == "current"


def test_rf06_05_historico_solo_de_las_ultimas_24h_sin_prevision_futura(fake_session):
    """RF06-05: se descartan las horas posteriores a la lectura actual y las de hace más de 24 h."""
    fake_session.respond_json(prevision())

    actual, historico = crear_cliente(fake_session).get_weather(make_city())

    esperadas = [AYER_00 + timedelta(hours=i) for i in INDICES_ULTIMAS_24H]
    assert [lectura.observed_at for lectura in historico] == esperadas
    assert all(lectura.observed_at <= actual.observed_at for lectura in historico)
    assert all(lectura.observed_at > actual.observed_at - timedelta(hours=24) for lectura in historico)
    assert len(historico) == 24


def test_rf06_05_cada_hora_conserva_sus_propios_valores(fake_session):
    """RF06-05: los valores de cada lectura horaria son los de su hora (no se mezclan variables ni horas)."""
    fake_session.respond_json(prevision())

    _, historico = crear_cliente(fake_session).get_weather(make_city())

    for lectura, i in zip(historico, INDICES_ULTIMAS_24H):
        assert lectura.temperature == 10.0 + i
        assert lectura.apparent_temperature == 5.0 + i
        assert lectura.humidity == 30 + i
        assert lectura.wind_speed == 3.0 + i
        assert lectura.weather_code == i % 4
        assert lectura.source == "hourly"


@pytest.mark.parametrize("campo", CAMPOS_HORARIOS)
def test_rf06_05_una_hora_con_un_valor_nulo_se_omite(fake_session, campo):
    """RF06-05: las horas con algún valor nulo no se guardan (23 lecturas en lugar de 24)."""
    datos = prevision()
    datos["hourly"][campo][20] = None
    fake_session.respond_json(datos)

    _, historico = crear_cliente(fake_session).get_weather(make_city())

    assert len(historico) == 23
    assert AYER_00 + timedelta(hours=20) not in [lectura.observed_at for lectura in historico]


def test_rf06_05_el_historico_va_ordenado_de_mas_antiguo_a_mas_reciente(fake_session):
    """RF06-05 / §6: orden ascendente, también si la API enviara las horas al revés."""
    datos = prevision()
    datos["hourly"] = {clave: list(reversed(valores)) for clave, valores in datos["hourly"].items()}
    fake_session.respond_json(datos)

    _, historico = crear_cliente(fake_session).get_weather(make_city())

    instantes = [lectura.observed_at for lectura in historico]
    assert instantes == sorted(instantes)
    assert len(instantes) == 24


# --- RF-10 / RNF-06: cualquier fallo se convierte en ConnectionError ----------------------------------

FALLOS_DE_RED_Y_HTTP = [
    pytest.param(lambda: requests.exceptions.Timeout("tiempo agotado"), id="timeout"),
    pytest.param(lambda: requests.exceptions.ConnectTimeout("no conecta a tiempo"), id="timeout-al-conectar"),
    pytest.param(lambda: requests.exceptions.ConnectionError("sin conexión"), id="sin-conexion"),
    pytest.param(lambda: requests.exceptions.SSLError("certificado"), id="error-ssl"),
    pytest.param(lambda: requests.exceptions.TooManyRedirects("bucle"), id="demasiadas-redirecciones"),
    pytest.param(lambda: FakeResponse(500), id="http-500"),
    pytest.param(lambda: FakeResponse(503), id="http-503"),
    pytest.param(lambda: FakeResponse(429), id="http-429"),
    pytest.param(lambda: FakeResponse(404), id="http-404"),
    pytest.param(lambda: FakeResponse(200, body="<html>mantenimiento</html>"), id="json-no-valido"),
    pytest.param(lambda: FakeResponse(200, body=""), id="cuerpo-vacio"),
    pytest.param(lambda: FakeResponse(200, payload=[1, 2, 3]), id="json-que-es-una-lista"),
    pytest.param(lambda: FakeResponse(200, payload="texto"), id="json-que-es-un-texto"),
    pytest.param(lambda: FakeResponse(200, payload=None), id="json-nulo"),
]

ESTRUCTURAS_INESPERADAS_DE_PREVISION = [
    pytest.param(lambda: {}, id="objeto-vacio"),
    pytest.param(lambda: {"error": True, "reason": "Latitude must be in range of -90 to 90°."}, id="error-de-la-api"),
    pytest.param(lambda: {k: v for k, v in prevision().items() if k != "current"}, id="sin-current"),
    pytest.param(lambda: {k: v for k, v in prevision().items() if k != "hourly"}, id="sin-hourly"),
    pytest.param(lambda: {**prevision(), "current": "hoy"}, id="current-no-es-un-objeto"),
    pytest.param(lambda: {**prevision(), "hourly": "ayer"}, id="hourly-no-es-un-objeto"),
    pytest.param(lambda: {**prevision(), "current": {"time": unix(AHORA)}}, id="current-incompleto"),
    pytest.param(lambda: _con_current(temperature_2m="abc"), id="current-con-texto-en-un-numero"),
    pytest.param(lambda: _con_current(temperature_2m=None), id="current-con-valor-nulo"),
    pytest.param(lambda: _con_hourly(temperature_2m=[1.0, 2.0]), id="hourly-con-listas-de-distinta-longitud"),
    pytest.param(lambda: _sin_hourly("time"), id="hourly-sin-horas"),
]

ESTRUCTURAS_INESPERADAS_DE_BUSQUEDA = [
    pytest.param(lambda: {"results": "texto"}, id="results-es-un-texto"),
    pytest.param(lambda: {"results": 5}, id="results-es-un-numero"),
]


def _con_current(**cambios) -> dict:
    datos = copy.deepcopy(prevision())
    datos["current"].update(cambios)
    return datos


def _con_hourly(**cambios) -> dict:
    datos = copy.deepcopy(prevision())
    datos["hourly"].update(cambios)
    return datos


def _sin_hourly(clave: str) -> dict:
    datos = copy.deepcopy(prevision())
    del datos["hourly"][clave]
    return datos


def llamar(cliente: OpenMeteoClient, metodo: str):
    if metodo == "busqueda":
        return cliente.search_cities("Valencia")
    return cliente.get_weather(make_city())


@pytest.mark.parametrize("metodo", ["busqueda", "prevision"])
@pytest.mark.parametrize("fallo", FALLOS_DE_RED_Y_HTTP)
def test_rf10_07_un_fallo_de_red_http_o_json_se_convierte_en_connectionerror(fake_session, metodo, fallo):
    """RF10-07 / RNF-06: timeout, sin conexión, HTTP 500 y 429, JSON no válido o que no es un objeto."""
    fake_session.queue(fallo())

    with pytest.raises(ConnectionError):
        llamar(crear_cliente(fake_session), metodo)


@pytest.mark.parametrize("respuesta", ESTRUCTURAS_INESPERADAS_DE_PREVISION)
def test_rf10_07_una_prevision_con_estructura_inesperada_es_connectionerror(fake_session, respuesta):
    """RF10-07 / RNF-06: «cualquier fallo de formato» en la previsión."""
    fake_session.respond_json(respuesta())

    with pytest.raises(ConnectionError):
        crear_cliente(fake_session).get_weather(make_city())


@pytest.mark.parametrize("respuesta", ESTRUCTURAS_INESPERADAS_DE_BUSQUEDA)
def test_rf10_07_una_busqueda_con_estructura_inesperada_es_connectionerror(fake_session, respuesta):
    """RF10-07 / RNF-06: «cualquier fallo de formato» en la búsqueda."""
    fake_session.respond_json(respuesta())

    with pytest.raises(ConnectionError):
        crear_cliente(fake_session).search_cities("Valencia")


@pytest.mark.parametrize(
    "opciones, esperado",
    [({}, 5), ({"timeout": 2.5}, 2.5), ({"timeout": 10}, 10)],
    ids=["por-defecto-5-s", "2.5-s", "10-s"],
)
def test_rf10_08_cada_peticion_lleva_el_timeout_del_cliente(fake_session, opciones, esperado):
    """RF10-08 / RNF-06: búsqueda y previsión usan el timeout configurado (5 s por defecto)."""
    fake_session.respond_json({"results": []})
    fake_session.respond_json(prevision())
    cliente = crear_cliente(fake_session, **opciones)

    cliente.search_cities("Valencia")
    cliente.get_weather(make_city())

    assert [llamada["timeout"] for llamada in fake_session.calls] == [esperado, esperado]
