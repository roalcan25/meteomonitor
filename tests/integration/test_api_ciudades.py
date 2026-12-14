"""Pruebas de integración de la API JSON: búsqueda y favoritas (cliente de pruebas de Flask).

Casos del plan: RF01-01, RF01-03, RF01-04, RF01-06 a RF01-09, RF02-01 a RF02-06,
RF03-01 a RF03-03, RF06-01/04 (vía API), RF11-01 a RF11-03 y RNF11-01 (vía API).
Resultado esperado: criterios de aceptación de RF-01, RF-02, RF-03, RF-11 y §5.3 de
docs/01-definicion.md, con las decisiones P-04 y P-05 anotadas en A-2 y A-3 del plan.
"""

import json
from datetime import timedelta

import pytest

from meteomonitor.providers.open_meteo import OpenMeteoClient
from tests.asserts import assert_error_en_espanol
from tests.fakes import FakeResponse, make_city, make_reading

CAMPOS_BUSQUEDA = {"name", "admin1", "country", "latitude", "longitude", "timezone"}


def cuerpo_ciudad(**cambios) -> dict:
    ciudad = {
        "name": "Valencia", "admin1": "Comunidad Valenciana", "country": "España",
        "latitude": 39.4699, "longitude": -0.3763, "timezone": "Europe/Madrid",
    }
    ciudad.update(cambios)
    return ciudad


def buscar(client, q=None):
    return client.get("/api/cities/search", query_string={} if q is None else {"q": q})


def lecturas_de(repository, ciudad_id, fake_clock):
    return repository.get_readings_since(ciudad_id, fake_clock.now() - timedelta(days=30))


# --- RF-01: búsqueda ------------------------------------------------------------------------------

def test_rf01_01_la_busqueda_devuelve_las_ciudades_con_los_campos_del_requisito(client, fake_provider):
    """RF01-01: 200 y, por ciudad, nombre, región, país, latitud, longitud y zona horaria."""
    fake_provider.cities = [
        make_city(name="Valencia"),
        make_city(name="Valencia", country="Venezuela", admin1="Carabobo", latitude=10.18, longitude=-68.0,
                  timezone="America/Caracas"),
        make_city(name="Valencia de Don Juan", latitude=42.3, longitude=-5.5),
    ]

    respuesta = buscar(client, "Valencia")

    assert respuesta.status_code == 200
    ciudades = respuesta.get_json()
    assert len(ciudades) == 3
    for ciudad in ciudades:
        assert CAMPOS_BUSQUEDA <= set(ciudad)
    assert ciudades[0] == {
        "name": "Valencia", "admin1": "Comunidad Valenciana", "country": "España",
        "latitude": 39.4699, "longitude": -0.3763, "timezone": "Europe/Madrid",
    }


def test_rf01_03_la_busqueda_pide_como_maximo_10_resultados_al_proveedor(client, fake_provider):
    """RF01-03 / A-5: ``limit=10``, y aunque el proveedor tuviera más, la API entrega 10."""
    fake_provider.cities = [make_city(name=f"Ciudad {i}", latitude=i, longitude=i) for i in range(12)]

    respuesta = buscar(client, "Ciudad")

    assert fake_provider.search_calls == [("Ciudad", 10)]
    assert len(respuesta.get_json()) == 10


def test_rf01_04_sin_coincidencias_la_respuesta_es_200_con_lista_vacia(client, fake_provider):
    """RF01-04: «si no hay coincidencias, una lista vacía»."""
    respuesta = buscar(client, "xqzvkwjj")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == []


@pytest.mark.parametrize(
    "q",
    [None, "", "   ", "a", " a ", "\t"],
    ids=["q-ausente", "q-vacio", "q-solo-espacios", "1-caracter", "1-caracter-con-espacios", "solo-tabulador"],
)
def test_rf01_06_q_ausente_vacia_o_de_menos_de_2_caracteres_da_400(client, fake_provider, q):
    """RF01-06 / A-4: 400 con ``{"error": ...}`` en español, sin consultar al proveedor."""
    assert_error_en_espanol(buscar(client, q), 400)
    assert fake_provider.search_calls == []


@pytest.mark.parametrize("q", ["ab", "a" * 100, "São Paulo"], ids=["2-caracteres", "100-caracteres", "con-tilde-y-espacio"])
def test_rf01_07_a_08_longitudes_validas_de_2_a_100_caracteres_dan_200(client, fake_provider, q):
    """RF01-07/08: 2 caracteres y 100 caracteres (decisión P-04, A-3) son válidos."""
    respuesta = buscar(client, q)

    assert respuesta.status_code == 200
    assert fake_provider.search_calls == [(q, 10)]


def test_rf01_09_una_busqueda_de_101_caracteres_da_400(client, fake_provider):
    """RF01-09 (decisión P-04, A-3): 101 caracteres → 400 con error en español."""
    assert_error_en_espanol(buscar(client, "a" * 101), 400)
    assert fake_provider.search_calls == []


# --- RF-11: búsqueda sin conexión -----------------------------------------------------------------------

def test_rf11_01_si_el_proveedor_no_responde_la_busqueda_da_503_con_el_texto_del_requisito(client, fake_provider):
    """RF11-01: 503 y «No se puede buscar ahora: sin conexión con el servicio»."""
    fake_provider.fail()

    respuesta = buscar(client, "Valencia")

    mensaje = assert_error_en_espanol(respuesta, 503)
    assert "No se puede buscar ahora: sin conexión con el servicio" in mensaje


def test_rf11_02_tras_un_503_el_resto_de_la_app_sigue_funcionando(client, fake_provider):
    """RF11-02: «el resto de la app sigue funcionando»."""
    fake_provider.fail()
    buscar(client, "Valencia")

    assert client.get("/health").status_code == 200
    assert client.get("/api/cities").get_json() == []
    assert client.get("/api/dashboard").get_json() == []
    assert client.get("/api/alerts").get_json() == []


@pytest.mark.parametrize(
    "fallo",
    [
        pytest.param(lambda: FakeResponse(429), id="http-429"),
        pytest.param(lambda: FakeResponse(500), id="http-500"),
        pytest.param(lambda: FakeResponse(200, body="<html>caído</html>"), id="json-roto"),
        pytest.param(lambda: FakeResponse(200, payload={"results": "texto"}), id="results-que-no-es-lista"),
    ],
)
def test_rf11_03_con_el_cliente_real_y_una_sesion_falsa_la_busqueda_da_503_y_nunca_500(
    make_app, make_client_produccion, fake_session, fallo
):
    """RF11-03 / RNF-06: OpenMeteoClient con respuesta 429, 500 o rota → 503 de la API."""
    fake_session.queue(fallo())
    cliente_real = OpenMeteoClient("http://127.0.0.1:9/g", "http://127.0.0.1:9/f", session=fake_session)
    client = make_client_produccion(make_app(provider=cliente_real))

    respuesta = buscar(client, "Valencia")

    assert_error_en_espanol(respuesta, 503)
    assert client.get("/health").status_code == 200


# --- RF-02: añadir favorita ------------------------------------------------------------------------------

def test_rf02_01_una_ciudad_anadida_aparece_en_la_lista_y_en_el_panel(client, fake_provider):
    """RF02-01: 201 con ``id``; después está en ``GET /api/cities`` y en ``/api/dashboard``."""
    respuesta = client.post("/api/cities", json=cuerpo_ciudad())

    assert respuesta.status_code == 201
    creada = respuesta.get_json()
    assert isinstance(creada["id"], int)
    assert creada["name"] == "Valencia"
    assert [c["id"] for c in client.get("/api/cities").get_json()] == [creada["id"]]
    assert [e["city"]["id"] for e in client.get("/api/dashboard").get_json()] == [creada["id"]]


def test_rf02_02_repetir_la_misma_ciudad_da_409_y_no_se_duplica(client):
    """RF02-02: 409 con error en español; sigue habiendo una sola ciudad."""
    client.post("/api/cities", json=cuerpo_ciudad())

    respuesta = client.post("/api/cities", json=cuerpo_ciudad())

    assert_error_en_espanol(respuesta, 409)
    assert len(client.get("/api/cities").get_json()) == 1


@pytest.mark.parametrize(
    "latitud, longitud",
    [(39.46994, -0.3763), (39.4699, -0.37634), (39.46986, -0.37626), (39.46994, -0.37634)],
    ids=["latitud-5-decimales", "longitud-5-decimales", "ambas-por-debajo-y-por-encima", "ambas-5-decimales"],
)
def test_rf02_03_coordenadas_iguales_al_redondear_a_4_decimales_dan_409(client, latitud, longitud):
    """RF02-03 / A-2 (decisión P-05): 39.4699, -0.3763 y variaciones del 5.º decimal son la misma ciudad."""
    client.post("/api/cities", json=cuerpo_ciudad())

    respuesta = client.post("/api/cities", json=cuerpo_ciudad(latitude=latitud, longitude=longitud))

    assert_error_en_espanol(respuesta, 409)
    assert len(client.get("/api/cities").get_json()) == 1


@pytest.mark.parametrize(
    "latitud, longitud",
    [(39.4700, -0.3763), (39.4698, -0.3763), (39.4699, -0.3764)],
    ids=["latitud-4.º-decimal", "latitud-4.º-decimal-menos", "longitud-4.º-decimal"],
)
def test_rf02_04_coordenadas_que_difieren_en_el_4_decimal_son_otra_ciudad(client, latitud, longitud):
    """RF02-04 / A-2 (decisión P-05): 201 y dos ciudades."""
    client.post("/api/cities", json=cuerpo_ciudad())

    respuesta = client.post("/api/cities", json=cuerpo_ciudad(name="Otra", latitude=latitud, longitude=longitud))

    assert respuesta.status_code == 201
    assert len(client.get("/api/cities").get_json()) == 2


@pytest.mark.parametrize(
    "cuerpo",
    [
        pytest.param("esto no es json", id="no-es-json"),
        pytest.param("[1, 2]", id="lista"),
        pytest.param(json.dumps({k: v for k, v in cuerpo_ciudad().items() if k != "name"}), id="sin-name"),
        pytest.param(json.dumps({k: v for k, v in cuerpo_ciudad().items() if k != "timezone"}), id="sin-timezone"),
        pytest.param(json.dumps(cuerpo_ciudad(latitude=91)), id="latitud-91"),
        pytest.param(json.dumps(cuerpo_ciudad(longitude=-181)), id="longitud-menos-181"),
        pytest.param(json.dumps(cuerpo_ciudad(latitude="a")), id="latitud-texto"),
        pytest.param(json.dumps(cuerpo_ciudad(latitude=True)), id="latitud-booleana"),
    ],
)
def test_rf02_05_cuerpos_no_validos_dan_400_y_no_guardan_nada(client, repository, cuerpo):
    """RF02-05 / RNF-11: 400 con error en español y ninguna fila nueva."""
    respuesta = client.post("/api/cities", data=cuerpo, content_type="application/json")

    assert_error_en_espanol(respuesta, 400)
    assert repository.list_cities() == []


@pytest.mark.parametrize(
    "latitud, longitud",
    [(90, 10), (-90, 20), (10, 180), (20, -180)],
    ids=["latitud-90", "latitud-menos-90", "longitud-180", "longitud-menos-180"],
)
def test_rf02_06_coordenadas_en_el_limite_del_rango_son_validas(client, latitud, longitud):
    """RF02-06: latitud ±90 y longitud ±180 → 201."""
    respuesta = client.post("/api/cities", json=cuerpo_ciudad(latitude=latitud, longitude=longitud))

    assert respuesta.status_code == 201


def test_rf06_01_al_anadir_una_favorita_por_la_api_se_guardan_sus_ultimas_24_horas(client, repository, fake_clock):
    """RF06-01: justo después del POST la ciudad tiene al menos 20 lecturas."""
    ciudad_id = client.post("/api/cities", json=cuerpo_ciudad()).get_json()["id"]

    assert len(lecturas_de(repository, ciudad_id, fake_clock)) >= 20


def test_rf06_04_si_la_api_externa_falla_al_anadir_la_ciudad_se_guarda_igualmente(
    client, fake_provider, repository, fake_clock
):
    """RF06-04 / CU-01 4b: 201 y la ciudad queda guardada sin lecturas."""
    fake_provider.fail()

    respuesta = client.post("/api/cities", json=cuerpo_ciudad())

    assert respuesta.status_code == 201
    assert lecturas_de(repository, respuesta.get_json()["id"], fake_clock) == []
    assert len(client.get("/api/cities").get_json()) == 1


# --- RF-03: eliminar favorita --------------------------------------------------------------------------------

def test_rf03_01_eliminar_una_ciudad_da_204_y_desaparece_de_la_lista_y_del_panel(client):
    """RF03-01: 204; ya no está en ``/api/cities`` ni en ``/api/dashboard``."""
    ciudad_id = client.post("/api/cities", json=cuerpo_ciudad()).get_json()["id"]

    respuesta = client.delete(f"/api/cities/{ciudad_id}")

    assert respuesta.status_code == 204
    assert client.get("/api/cities").get_json() == []
    assert client.get("/api/dashboard").get_json() == []


def test_rf03_02_eliminar_una_ciudad_borra_sus_lecturas_y_sus_reglas_pero_no_las_globales(
    client, repository, fake_clock
):
    """RF03-02 (vía API): se borran sus lecturas y sus reglas específicas; las globales se conservan."""
    ciudad_id = client.post("/api/cities", json=cuerpo_ciudad()).get_json()["id"]
    client.post("/api/alerts", json={"metric": "temperature", "operator": ">", "threshold": 30, "city_id": ciudad_id})
    regla_global = client.post("/api/alerts", json={"metric": "humidity", "operator": "<", "threshold": 20}).get_json()
    assert lecturas_de(repository, ciudad_id, fake_clock)

    client.delete(f"/api/cities/{ciudad_id}")

    assert lecturas_de(repository, ciudad_id, fake_clock) == []
    assert [r["id"] for r in client.get("/api/alerts").get_json()] == [regla_global["id"]]


@pytest.mark.parametrize("ciudad_id", [999, 0, 12345678])
def test_rf03_03_eliminar_un_id_inexistente_da_404(client, ciudad_id):
    """RF03-03: 404 con ``{"error": ...}`` en español."""
    assert_error_en_espanol(client.delete(f"/api/cities/{ciudad_id}"), 404)


def test_rf03_03_eliminar_dos_veces_la_misma_ciudad_da_404_la_segunda(client):
    """RF03-03: repetir el borrado → 404."""
    ciudad_id = client.post("/api/cities", json=cuerpo_ciudad()).get_json()["id"]
    client.delete(f"/api/cities/{ciudad_id}")

    assert_error_en_espanol(client.delete(f"/api/cities/{ciudad_id}"), 404)


# --- RNF-11: SQL parametrizado (vía API) --------------------------------------------------------------------------

def test_rnf11_01_un_nombre_con_codigo_sql_se_guarda_literal_y_la_app_sigue_funcionando(client):
    """RNF11-01: ``x'); DROP TABLE cities;--`` no se ejecuta; el panel sigue respondiendo."""
    malicioso = "x'); DROP TABLE cities;--"

    respuesta = client.post("/api/cities", json=cuerpo_ciudad(name=malicioso))

    assert respuesta.status_code == 201
    assert [c["name"] for c in client.get("/api/cities").get_json()] == [malicioso]
    assert client.get("/api/dashboard").status_code == 200
    assert client.post("/api/cities", json=cuerpo_ciudad(name="Otra", latitude=1, longitude=1)).status_code == 201
