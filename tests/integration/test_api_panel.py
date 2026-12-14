"""Pruebas de integración de la API JSON: estado, panel e histórico.

Casos del plan: RF04-01, RF05-04 (vía API), RF05-07, RF05-08, RF07-01 a RF07-05,
RF09-06 (JSON), RF10-02/03 (JSON) y RF10-06. Resultado esperado: criterios de
aceptación de RF-04, RF-05, RF-07, RF-09 y RF-10, §5.3 (contrato de la API) y las
interpretaciones A-1 y A-6 del plan.
"""

from datetime import timedelta

import pytest

from meteomonitor.providers.open_meteo import OpenMeteoClient
from tests.asserts import assert_error_en_espanol
from tests.fakes import FakeResponse, make_city, make_history, make_reading

SEVILLA = {"name": "Sevilla", "latitude": 37.3891, "longitude": -5.9845}
CAMPOS_LECTURA = {"observed_at", "temperature", "apparent_temperature", "humidity", "wind_speed",
                  "weather_code", "weather_text"}


def guardar_ciudad(repository, fake_clock, **datos):
    ciudad, _ = repository.add_city(make_city(**datos), fake_clock.now())
    return ciudad


# --- RF-05: estado y panel -------------------------------------------------------------------------

def test_rf05_07_status_da_el_intervalo_de_refresco_por_defecto(client):
    """RF05-07: ``refresh_seconds`` es 300 por defecto y ``demo`` es falso."""
    respuesta = client.get("/api/status")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"demo": False, "refresh_seconds": 300}


def test_rf05_07_status_da_el_intervalo_configurado(make_app, make_config):
    """RF05-07: con METEOMONITOR_REFRESH_SECONDS=60 el navegador recibe 60."""
    client = make_app(config=make_config(REFRESH_SECONDS=60)).test_client()

    assert client.get("/api/status").get_json()["refresh_seconds"] == 60


def test_rf05_08_el_panel_sin_favoritas_da_200_con_lista_vacia(client, fake_provider):
    """RF05-08 / CU-03 2a: ``GET /api/dashboard`` sin favoritas → ``[]`` y ninguna llamada a la API."""
    respuesta = client.get("/api/dashboard")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == []
    assert fake_provider.weather_call_count == 0


def test_rf05_04_dos_peticiones_seguidas_al_panel_hacen_una_sola_llamada_externa(
    client, fake_provider, repository, fake_clock
):
    """RF05-04 / RNF-07: la primera respuesta es ``api`` y la segunda ``cache``."""
    guardar_ciudad(repository, fake_clock)

    primera = client.get("/api/dashboard").get_json()
    segunda = client.get("/api/dashboard").get_json()

    assert [primera[0]["source"], segunda[0]["source"]] == ["api", "cache"]
    assert fake_provider.weather_call_count == 1


# --- RF-04: contenido de la tarjeta ------------------------------------------------------------------

def test_rf04_01_el_panel_trae_los_5_datos_y_el_estado_del_cielo_en_espanol(client, fake_provider, fake_clock):
    """RF04-01: temperatura, sensación, humedad, viento, código y texto WMO (61 → «Lluvia ligera»)."""
    ahora = fake_clock.now()
    fake_provider.set_weather(
        make_city(),
        make_reading(ahora, temperature=23.4, apparent_temperature=24.1, humidity=61, wind_speed=17.5, weather_code=61),
        make_history(ahora),
    )
    client.post("/api/cities", json={"name": "Valencia", "country": "España", "latitude": 39.4699,
                                     "longitude": -0.3763, "timezone": "Europe/Madrid"})

    [elemento] = client.get("/api/dashboard").get_json()

    lectura = elemento["reading"]
    assert CAMPOS_LECTURA <= set(lectura)
    assert (lectura["temperature"], lectura["apparent_temperature"]) == (23.4, 24.1)
    assert (lectura["humidity"], lectura["wind_speed"]) == (61, 17.5)
    assert lectura["weather_text"] == "Lluvia ligera"
    assert lectura["observed_at"] == int(ahora.timestamp())
    assert elemento["city"]["name"] == "Valencia"
    assert (elemento["source"], elemento["offline"], elemento["triggered_alerts"]) == ("cache", False, [])


# --- RF-09: alertas en el panel ----------------------------------------------------------------------------

def test_rf09_06_las_alertas_cumplidas_salen_con_id_y_texto_en_el_panel(client, fake_provider, fake_clock):
    """RF09-06: «Temperatura > 30 °C» (ejemplo de RF-09) para la regla cumplida; la que no se cumple no sale."""
    ahora = fake_clock.now()
    fake_provider.set_weather(make_city(), make_reading(ahora, temperature=31.4), make_history(ahora))
    client.post("/api/cities", json={"name": "Valencia", "country": "España", "latitude": 39.4699,
                                     "longitude": -0.3763, "timezone": "Europe/Madrid"})
    cumplida = client.post("/api/alerts", json={"metric": "temperature", "operator": ">", "threshold": 30}).get_json()
    client.post("/api/alerts", json={"metric": "temperature", "operator": ">", "threshold": 35})

    [elemento] = client.get("/api/dashboard").get_json()

    assert elemento["triggered_alerts"] == [{"id": cumplida["id"], "text": "Temperatura > 30 °C"}]


# --- RF-10: resiliencia en el panel (JSON) --------------------------------------------------------------------

def test_rf10_03_con_la_api_caida_el_panel_responde_200_con_datos_guardados_y_sin_datos(
    client, fake_provider, repository, fake_clock
):
    """RF10-03: ciudad con datos → ``stored`` + ``offline``; ciudad sin datos → «Sin datos disponibles»."""
    con_datos = guardar_ciudad(repository, fake_clock)
    guardar_ciudad(repository, fake_clock, **SEVILLA)
    ahora = fake_clock.now()
    repository.save_readings(con_datos.id, [make_reading(ahora - timedelta(hours=1))], ahora - timedelta(hours=1))
    fake_provider.fail()

    respuesta = client.get("/api/dashboard")

    assert respuesta.status_code == 200
    guardada, vacia = respuesta.get_json()
    assert (guardada["source"], guardada["offline"]) == ("stored", True)
    assert guardada["reading"]["observed_at"] == int((ahora - timedelta(hours=1)).timestamp())
    assert (vacia["source"], vacia["offline"], vacia["reading"]) == ("none", True, None)
    assert "Sin datos disponibles" in vacia["error"]
    assert vacia["triggered_alerts"] == []


FALLOS_DE_LA_API_EXTERNA = [
    pytest.param(lambda: FakeResponse(500), id="http-500"),
    pytest.param(lambda: FakeResponse(429), id="http-429"),
    pytest.param(lambda: FakeResponse(200, body="{roto"), id="json-roto"),
    pytest.param(lambda: FakeResponse(200, payload=[1, 2]), id="json-que-no-es-objeto"),
    pytest.param(lambda: FakeResponse(200, payload={"hourly": {}}), id="sin-current"),
]


@pytest.mark.parametrize("fallo", FALLOS_DE_LA_API_EXTERNA)
def test_rf10_06_con_el_cliente_real_y_respuestas_rotas_el_panel_da_200_y_nunca_500(
    make_app, make_client_produccion, fake_session, repository, fake_clock, fallo
):
    """RF10-06 / RNF-06: OpenMeteoClient con HTTP 500, 429, JSON roto o sin ``current`` → datos guardados o ``none``."""
    cliente_real = OpenMeteoClient("http://127.0.0.1:9/g", "http://127.0.0.1:9/f", session=fake_session)
    client = make_client_produccion(make_app(provider=cliente_real))
    ahora = fake_clock.now()
    con_datos = guardar_ciudad(repository, fake_clock)
    guardar_ciudad(repository, fake_clock, **SEVILLA)
    repository.save_readings(con_datos.id, [make_reading(ahora - timedelta(hours=1))], ahora - timedelta(seconds=700))
    fake_session.queue(fallo(), fallo())  # una llamada por ciudad: la de datos caducados y la vacía

    respuesta = client.get("/api/dashboard")

    assert respuesta.status_code == 200
    guardada, vacia = respuesta.get_json()
    assert (guardada["source"], guardada["offline"]) == ("stored", True)
    assert (vacia["source"], vacia["offline"], vacia["reading"]) == ("none", True, None)
    assert len(fake_session.calls) == 2


# --- RF-07: histórico para la gráfica ----------------------------------------------------------------------------

def sembrar_historico(repository, ciudad, fake_clock, horas_atras):
    """Una lectura por cada ``h`` de ``horas_atras``, a ``h`` horas y 30 minutos del instante actual."""
    ahora = fake_clock.now()
    repository.save_readings(
        ciudad.id,
        [make_reading(ahora - timedelta(hours=h, minutes=30), temperature=float(h), source="hourly") for h in horas_atras],
        ahora,
    )


def test_rf07_01_el_historico_de_24_horas_va_ordenado_y_en_tiempo_unix(client, repository, fake_clock):
    """RF07-01: lecturas de 30 h guardadas desordenadas → solo las de las últimas 24 h, de antigua a reciente."""
    ciudad = guardar_ciudad(repository, fake_clock)
    horas = sorted(range(30), key=lambda h: (h * 7) % 30)  # permutación fija: se guardan desordenadas
    assert horas != sorted(horas)
    sembrar_historico(repository, ciudad, fake_clock, horas)

    respuesta = client.get(f"/api/cities/{ciudad.id}/history", query_string={"hours": 24})

    assert respuesta.status_code == 200
    lecturas = respuesta.get_json()
    instantes = [lectura["observed_at"] for lectura in lecturas]
    assert len(lecturas) == 24
    assert instantes == sorted(instantes)
    assert all(isinstance(i, int) for i in instantes)
    assert lecturas[-1]["observed_at"] == int((fake_clock.now() - timedelta(minutes=30)).timestamp())
    assert lecturas[0]["observed_at"] == int((fake_clock.now() - timedelta(hours=23, minutes=30)).timestamp())


def test_rf07_01_sin_el_parametro_hours_se_usan_las_ultimas_24_horas(client, repository, fake_clock):
    """RF07-01 / §5.3: ``?hours=24`` es el valor por defecto."""
    ciudad = guardar_ciudad(repository, fake_clock)
    sembrar_historico(repository, ciudad, fake_clock, range(30))

    assert len(client.get(f"/api/cities/{ciudad.id}/history").get_json()) == 24


@pytest.mark.parametrize("horas", [1, 168])
def test_rf07_02_hours_1_y_168_son_validos(client, repository, fake_clock, horas):
    """RF07-02: el rango de §5.3 es 1–168 h."""
    ciudad = guardar_ciudad(repository, fake_clock)

    assert client.get(f"/api/cities/{ciudad.id}/history", query_string={"hours": horas}).status_code == 200


@pytest.mark.parametrize("horas", ["0", "169", "-1", "abc", "", "1.5", "99999999999999999999"])
def test_rf07_03_hours_fuera_de_rango_o_no_numerico_da_400(client, repository, fake_clock, horas):
    """RF07-03: 400 con error en español."""
    ciudad = guardar_ciudad(repository, fake_clock)

    respuesta = client.get(f"/api/cities/{ciudad.id}/history", query_string={"hours": horas})

    assert_error_en_espanol(respuesta, 400)


def test_rf07_04_el_historico_de_una_ciudad_inexistente_da_404(client):
    """RF07-04: 404 con ``{"error": ...}``."""
    assert_error_en_espanol(client.get("/api/cities/999/history"), 404)


def test_rf07_05_una_ciudad_sin_lecturas_da_200_con_lista_vacia(client, repository, fake_clock):
    """RF07-05: sin lecturas guardadas → ``[]`` (la interfaz mostrará «Histórico insuficiente»)."""
    ciudad = guardar_ciudad(repository, fake_clock)

    respuesta = client.get(f"/api/cities/{ciudad.id}/history")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == []
