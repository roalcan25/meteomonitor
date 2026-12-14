"""Bloqueo de red para las pruebas: solo se permite hablar con 127.0.0.1.

Se parchean ``socket.socket.connect``, ``connect_ex`` y ``socket.getaddrinfo``
(``socket.create_connection``, ``requests`` y ``urllib3`` pasan por ellos).
Cada intento prohibido lanza ``NetworkBlockedError`` **y además se anota**: la
fixture autouse de ``conftest.py`` hace fallar la prueba si queda alguno anotado,
así que el fallo no se puede esconder con un ``except`` demasiado amplio.
"""

from __future__ import annotations

import socket

LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


class NetworkBlockedError(RuntimeError):
    """Una prueba ha intentado salir de 127.0.0.1.

    No hereda de ``OSError`` a propósito: así ``requests`` y ``urllib3`` no la
    convierten en un simple «sin conexión» que la app tratase como normal.
    """


class NetworkGuard:
    """Registra y bloquea los accesos a la red que no sean al propio equipo."""

    def __init__(self) -> None:
        self.attempts: list[str] = []

    def check(self, action: str, host: object) -> None:
        if host is None:
            return
        if isinstance(host, bytes):
            host = host.decode("ascii", "replace")
        if host in LOCAL_HOSTS:
            return
        message = (
            f"Acceso a la red bloqueado en las pruebas: {action} {host!r}. "
            "Solo se permite 127.0.0.1."
        )
        self.attempts.append(message)
        raise NetworkBlockedError(message)

    def install(self, monkeypatch) -> None:
        guard = self
        real_connect = socket.socket.connect
        real_connect_ex = socket.socket.connect_ex
        real_getaddrinfo = socket.getaddrinfo

        def connect(sock, address):
            if isinstance(address, tuple):  # AF_UNIX usa una ruta (str), no una tupla
                guard.check("conectar a", address[0])
            return real_connect(sock, address)

        def connect_ex(sock, address):
            if isinstance(address, tuple):
                guard.check("conectar a", address[0])
            return real_connect_ex(sock, address)

        def getaddrinfo(host, *args, **kwargs):
            guard.check("resolver el nombre", host)
            return real_getaddrinfo(host, *args, **kwargs)

        monkeypatch.setattr(socket.socket, "connect", connect)
        monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
        monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
