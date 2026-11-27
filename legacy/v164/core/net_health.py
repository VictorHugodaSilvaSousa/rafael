"""Saúde da rede local do Windows: o Rafael precisa do loopback (127.0.0.1) para funcionar.

O ``asyncio`` do Python cria, ao iniciar, um par de sockets conectados por 127.0.0.1. Se o Windows perdeu as rotas do loopback
(erro 10051, "rede inacessível") essa criação TRAVA para sempre: a janela e a ilha abrem, mas o Rafael nunca fica pronto, não ouve,
não fala e a ilha só mostra "…". Aqui o teste é feito antes de iniciar, com tempo limite, e o aviso explica o conserto.
"""
from __future__ import annotations

import socket

SHORT = "Rede local do Windows quebrada (127.0.0.1 inalcançável): o Rafael não consegue iniciar. Veja o conserto no COMECE_AQUI.md."
TOAST = "Abra o PowerShell como administrador, rode: netsh int ip reset  e reinicie o PC. Detalhes no COMECE_AQUI.md."
FIX = (
    "No PowerShell COMO ADMINISTRADOR: 1) tente recriar a rota: New-NetRoute -DestinationPrefix 127.0.0.0/8 -InterfaceIndex 1 "
    "-NextHop 0.0.0.0 ; 2) se não resolver: netsh int ip reset ; netsh winsock reset ; reinicie o PC. Depois abra o Rafael de novo."
)


def loopback_ok(timeout: float = 2.0) -> bool:
    """True se o PC consegue conectar nele mesmo por 127.0.0.1. Nunca trava (tempo limite) e nunca levanta erro."""
    server = client = None
    try:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.settimeout(timeout)
        client.connect(server.getsockname())
        server.settimeout(timeout)
        connection, _ = server.accept()
        connection.close()
        return True
    except OSError:
        return False
    finally:
        for sock in (client, server):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
