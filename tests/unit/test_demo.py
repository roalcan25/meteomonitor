"""Pruebas unitarias de ``DemoWeatherClient`` (modo demo, sin red).

Casos del plan: RF13-01 a RF13-04. Resultado esperado: RF-13, README (las 10
ciudades del JSON) y las interpretaciones A-7 (calor y viento dependen de la hora)
y P-09 (búsqueda sin tildes ni mayúsculas) del plan.
"""

from datetime import datetime, timedelta, timezone

import pytest

from meteomonitor.providers.demo import DemoWeatherClient
from tests.fakes import FakeClock

# Las 10 ciudades del modo demo, según el README.
CIUDADES_DEMO = [
    "Madrid", "Barcelona", "Valencia", "Sevilla", "Bilbao",
    "Tarifa", "Lisboa", "Buenos Aires", "Ciudad de México", "Dubái",
]
# Media tarde en UTC en cuatro épocas del año (A-7: la alerta de calor depende de la hora).
MEDIA_TARDE = [
    datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc),
    datetime(2026, 6, 21, 15, 0, tzinfo=timezone.utc),
    datetime(2026, 3, 1, 15, 0, tzinfo=timezone.utc),
    datetime(2026, 9, 30, 15, 0, tzinfo=timezone.utc),
]
INSTANTES = [
    datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc),
    datetime(2026, 12, 14, 3, 47, tzinfo=timezone.utc),
    datetime(2026, 12, 14, 12, 15, tzinfo=timezone.utc),
    datetime(2026, 12, 14, 23, 59, tzinfo=timezone.utc),
]


def crear_demo(instante: datetime) -> DemoWeatherClient:
    return DemoWeatherClient(FakeClock(instante).now)


def buscar(cliente: DemoWeatherClient, nombre: str):
    coincidencias = [c for c in cliente.search_cities(nombre, 10) if c.name == nombre]
    assert coincidencias, f"el buscador no encuentra {nombre!r}"
    return coincidencias[0]


# --- RF13-01: datos deterministas -----------------------------------------------------------

@pytest.mark.parametrize("nombre", CIUDADES_DEMO)
def test_rf13_01_misma_ciudad_e_instante_dan_los_mismos_datos(nombre):
    """RF13-01: dos llamadas, y dos clientes distintos, devuelven exactamente lo mismo."""
    instante = INSTANTES[2]
    primero, segundo = crear_demo(instante), crear_demo(instante)
    ciudad = buscar(primero, nombre)

    resultado = primero.get_weather(ciudad)

    assert primero.get_weather(ciudad) == resultado
    assert segundo.get_weather(buscar(segundo, nombre)) == resultado


# --- RF13-02: lectura actual y 24 h de histórico ------------------------------------------------

@pytest.mark.parametrize("instante", INSTANTES, ids=lambda i: i.strftime("%H:%M"))
def test_rf13_02_devuelve_la_lectura_actual_y_24_lecturas_horarias_ordenadas(instante):
    """RF13-02: 24 h de histórico ordenado, con una lectura por hora y ninguna posterior a la actual."""
    cliente = crear_demo(instante)

    actual, historico = cliente.get_weather(buscar(cliente, "Madrid"))

    instantes = [lectura.observed_at for lectura in historico]
    assert len(historico) == 24
    assert instantes == sorted(instantes)
    assert all(b - a == timedelta(hours=1) for a, b in zip(instantes, instantes[1:]))
    assert all(i <= actual.observed_at for i in instantes)
    assert all(i >= actual.observed_at - timedelta(hours=24) for i in instantes)
    assert actual.source == "current"
    assert {lectura.source for lectura in historico} == {"hourly"}


@pytest.mark.parametrize("nombre", CIUDADES_DEMO)
def test_rf13_02_los_datos_sinteticos_son_fisicamente_plausibles(nombre):
    """RF13-02 / RF-04: humedad entre 0 y 100 %, viento no negativo y un código meteorológico entero."""
    cliente = crear_demo(INSTANTES[2])

    actual, historico = cliente.get_weather(buscar(cliente, nombre))

    for lectura in [actual, *historico]:
        assert 0 <= lectura.humidity <= 100
        assert lectura.wind_speed >= 0
        assert isinstance(lectura.weather_code, int)
        assert lectura.weather_text().strip()


# --- RF13-03: búsqueda ------------------------------------------------------------------------------

@pytest.mark.parametrize("nombre", CIUDADES_DEMO)
def test_rf13_03_el_buscador_encuentra_cada_ciudad_del_json_por_su_nombre(nombre):
    """RF13-03 / RF-13 b: las 10 ciudades del README, con los campos que exige RF-01."""
    ciudad = buscar(crear_demo(INSTANTES[0]), nombre)

    assert ciudad.country.strip()
    assert ciudad.timezone.strip()
    assert -90 <= ciudad.latitude <= 90
    assert -180 <= ciudad.longitude <= 180


@pytest.mark.parametrize(
    "consulta, esperada",
    [
        ("sevilla", "Sevilla"), ("SEVILLA", "Sevilla"), ("Sevilla", "Sevilla"),
        ("Dubai", "Dubái"), ("dubai", "Dubái"), ("DUBAI", "Dubái"), ("dubái", "Dubái"),
        ("ciudad de mexico", "Ciudad de México"), ("CIUDAD DE MÉXICO", "Ciudad de México"),
    ],
)
def test_rf13_03_la_busqueda_no_distingue_tildes_ni_mayusculas(consulta, esperada):
    """RF13-03 (decisión P-09): «sevilla», «SEVILLA» y «Dubai» encuentran Sevilla y Dubái."""
    nombres = [c.name for c in crear_demo(INSTANTES[0]).search_cities(consulta, 10)]

    assert esperada in nombres


def test_rf13_03_sin_coincidencias_devuelve_una_lista_vacia():
    """RF13-03 / RF-01: una búsqueda sin resultados da una lista vacía."""
    assert crear_demo(INSTANTES[0]).search_cities("xqzvkwjj", 10) == []


@pytest.mark.parametrize("limite", [1, 3, 10])
def test_rf13_03_la_busqueda_respeta_el_limite_de_resultados(limite):
    """RF13-03 / RF-01: como máximo ``limit`` resultados (la «a» está en casi todos los nombres)."""
    assert 0 < len(crear_demo(INSTANTES[0]).search_cities("a", limite)) <= limite


# --- RF13-04: ciudades pensadas para las alertas -------------------------------------------------------

@pytest.mark.parametrize("nombre", ["Sevilla", "Dubái"])
@pytest.mark.parametrize("instante", MEDIA_TARDE, ids=lambda i: i.strftime("%Y-%m-%d"))
def test_rf13_04_sevilla_y_dubai_superan_30_grados_a_media_tarde(nombre, instante):
    """RF13-04 / A-7: «calor alto», con la alerta temperatura > 30 del criterio de la iteración 6."""
    cliente = crear_demo(instante)

    actual, _ = cliente.get_weather(buscar(cliente, nombre))

    assert actual.temperature > 30


@pytest.mark.parametrize("instante", MEDIA_TARDE + INSTANTES, ids=lambda i: i.strftime("%m-%d %H:%M"))
def test_rf13_04_tarifa_es_la_ciudad_con_mas_viento(instante):
    """RF13-04 / A-7: «viento fuerte» no tiene cifra; solo se exige que Tarifa sea la que más sopla."""
    cliente = crear_demo(instante)
    viento = {nombre: cliente.get_weather(buscar(cliente, nombre))[0].wind_speed for nombre in CIUDADES_DEMO}

    otras = {nombre: valor for nombre, valor in viento.items() if nombre != "Tarifa"}
    assert viento["Tarifa"] > max(otras.values())
