"""Pruebas de integración de la API JSON: reglas de alerta (``/api/alerts``).

Casos del plan: RF08-01, RF08-02 y RF08-03. Resultado esperado: criterio de
aceptación de RF-08 y §5.3 de docs/01-definicion.md (un ``city_id`` inexistente
es un dato inválido → 400).
"""

import pytest

from tests.asserts import assert_error_en_espanol
from tests.fakes import make_city

METRICAS = ["temperature", "apparent_temperature", "humidity", "wind_speed"]
OPERADORES = [">", ">=", "<", "<="]


def crear_regla(client, **cambios):
    regla = {"metric": "temperature", "operator": ">", "threshold": 30}
    regla.update(cambios)
    return client.post("/api/alerts", json=regla)


@pytest.mark.parametrize("de_ciudad", [False, True], ids=["global", "de-una-ciudad"])
@pytest.mark.parametrize("operador", OPERADORES)
@pytest.mark.parametrize("metrica", METRICAS)
def test_rf08_01_se_crea_una_regla_con_cada_metrica_y_operador_y_aparece_en_la_lista(
    client, repository, fake_clock, metrica, operador, de_ciudad
):
    """RF08-01: 201 y la regla (global o de una ciudad) sale en ``GET /api/alerts``."""
    ciudad_id = repository.add_city(make_city(), fake_clock.now())[0].id if de_ciudad else None

    respuesta = crear_regla(client, metric=metrica, operator=operador, threshold=12.5, city_id=ciudad_id)

    assert respuesta.status_code == 201
    creada = respuesta.get_json()
    assert isinstance(creada["id"], int)
    listadas = client.get("/api/alerts").get_json()
    assert [(r["id"], r["metric"], r["operator"], r["threshold"], r["city_id"]) for r in listadas] == [
        (creada["id"], metrica, operador, 12.5, ciudad_id)
    ]


def test_rf08_01_una_regla_sin_city_id_es_global_y_la_lista_vacia_empieza_vacia(client):
    """RF08-01: ``city_id`` es opcional (ausente = global) y sin reglas la lista es ``[]``."""
    assert client.get("/api/alerts").get_json() == []

    cuerpo = {"metric": "wind_speed", "operator": ">", "threshold": 50}
    creada = client.post("/api/alerts", json=cuerpo).get_json()

    assert creada["city_id"] is None


@pytest.mark.parametrize(
    "cambios",
    [
        {"metric": "pressure"}, {"metric": ""}, {"metric": "Temperature"}, {"metric": 5}, {"metric": None},
        {"operator": "=="}, {"operator": "!="}, {"operator": ""}, {"operator": [">"]},
        {"threshold": "30"}, {"threshold": True}, {"threshold": None}, {"threshold": [30]},
        {"city_id": "1"}, {"city_id": True}, {"city_id": 1.5}, {"city_id": 999}, {"city_id": -1},
    ],
    ids=lambda c: "-".join(f"{k}={v!r}" for k, v in c.items()),
)
def test_rf08_02_una_regla_con_algun_valor_no_valido_da_400_y_no_se_guarda(client, cambios):
    """RF08-02: métrica u operador fuera de la lista, umbral no numérico o ``city_id`` no válido o inexistente."""
    respuesta = crear_regla(client, **cambios)

    assert_error_en_espanol(respuesta, 400)
    assert client.get("/api/alerts").get_json() == []


@pytest.mark.parametrize("campo", ["metric", "operator", "threshold"])
def test_rf08_02_una_regla_a_la_que_le_falta_un_campo_obligatorio_da_400(client, campo):
    """RF08-02: métrica, operador y umbral son obligatorios."""
    regla = {"metric": "temperature", "operator": ">", "threshold": 30}
    del regla[campo]

    assert_error_en_espanol(client.post("/api/alerts", json=regla), 400)


@pytest.mark.parametrize("cuerpo", ["esto no es json", "[1]", "null", "{}"], ids=["no-json", "lista", "null", "vacio"])
def test_rf08_02_un_cuerpo_que_no_es_una_regla_da_400(client, cuerpo):
    """RF08-02: el cuerpo tiene que ser un objeto JSON con la regla."""
    respuesta = client.post("/api/alerts", data=cuerpo, content_type="application/json")

    assert_error_en_espanol(respuesta, 400)


def test_rf08_03_eliminar_una_regla_existente_da_204_y_desaparece_de_la_lista(client):
    """RF08-03: 204; la lista ya no la incluye y las demás siguen."""
    borrada = crear_regla(client).get_json()["id"]
    otra = crear_regla(client, operator="<").get_json()["id"]

    respuesta = client.delete(f"/api/alerts/{borrada}")

    assert respuesta.status_code == 204
    assert [r["id"] for r in client.get("/api/alerts").get_json()] == [otra]


@pytest.mark.parametrize("regla_id", [999, 0])
def test_rf08_03_eliminar_una_regla_inexistente_da_404(client, regla_id):
    """RF08-03: 404 con ``{"error": ...}`` en español."""
    assert_error_en_espanol(client.delete(f"/api/alerts/{regla_id}"), 404)


def test_rf08_03_eliminar_dos_veces_la_misma_regla_da_404_la_segunda(client):
    """RF08-03: repetir el borrado → 404."""
    regla_id = crear_regla(client).get_json()["id"]
    client.delete(f"/api/alerts/{regla_id}")

    assert_error_en_espanol(client.delete(f"/api/alerts/{regla_id}"), 404)
