"""Prueba de humo del entorno (T-02): la app de la fixture arranca y responde."""


def test_health_devuelve_200_con_la_app_de_la_fixture(client):
    """§5.3: GET /health → 200 con {"status": "ok"}."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_la_app_de_la_fixture_crea_su_bd_en_el_directorio_temporal(app, test_config, tmp_path):
    """RNF-04: la BD se crea sola al arrancar; aquí, en tmp_path y no en instance/."""
    db_path = test_config.active_db_path

    assert db_path.is_relative_to(tmp_path)
    assert db_path.exists()
