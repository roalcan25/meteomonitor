"""Control del bloqueo de red (plan §4 y criterio de salida §8.2).

Estas pruebas provocan a propósito intentos de conexión prohibidos; al terminar
borran el registro del guardián (``attempts.clear()``) para que la fixture
autouse no las dé por fallidas.
"""

import socket

import pytest
import requests

from tests.network_guard import NetworkBlockedError


def test_bloquea_la_conexion_a_una_ip_externa(network_guard):
    with pytest.raises(NetworkBlockedError):
        socket.create_connection(("203.0.113.10", 80), timeout=1)  # IP de documentación (RFC 5737)

    assert len(network_guard.attempts) == 1
    network_guard.attempts.clear()


def test_bloquea_la_resolucion_de_nombres_externos(network_guard):
    with pytest.raises(NetworkBlockedError):
        socket.getaddrinfo("api.open-meteo.com", 443)

    assert len(network_guard.attempts) == 1
    network_guard.attempts.clear()


def test_bloquea_requests_a_la_api_real_antes_de_salir_del_equipo(network_guard):
    """Es la vía que usaría OpenMeteoClient si alguien olvidase inyectar un doble."""
    with pytest.raises(NetworkBlockedError):
        requests.get("https://api.open-meteo.com/v1/forecast", timeout=1)

    assert network_guard.attempts
    network_guard.attempts.clear()


def test_permite_conectar_a_127_0_0_1():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]

        with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
            assert client.getpeername()[0] == "127.0.0.1"
