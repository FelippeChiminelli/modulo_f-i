"""Sessões de login dos portais, para a próxima simulação do mesmo login pular o login.

Ficam só na memória do worker: os cookies dão acesso ao portal do banco e nunca vão para disco
nem para o banco de dados. A fila nunca roda duas simulações do mesmo login ao mesmo tempo,
então a sessão não é usada por dois navegadores juntos.
"""

import threading
import time
from typing import Any

# Os portais derrubam a sessão parada em 15 a 30 minutos; acima disso o robô faria login de qualquer jeito.
VALIDADE_SEGUNDOS = 15 * 60

_trava = threading.Lock()
_sessoes: dict[str, tuple[float, dict[str, Any]]] = {}


def chave(banco: str, usuario: str, proxy_socks: str | None) -> str:
    """O proxy entra na chave porque alguns portais amarram a sessão ao IP de onde ela saiu."""
    return f"{banco}|{usuario.strip().casefold()}|{proxy_socks or 'direto'}"


def obter(chave_sessao: str) -> dict[str, Any] | None:
    with _trava:
        item = _sessoes.get(chave_sessao)
        if item is None:
            return None
        guardada_em, estado = item
        if time.monotonic() - guardada_em > VALIDADE_SEGUNDOS:
            del _sessoes[chave_sessao]
            return None
        return estado


def guardar(chave_sessao: str, estado: dict[str, Any]) -> None:
    with _trava:
        _sessoes[chave_sessao] = (time.monotonic(), estado)


def descartar(chave_sessao: str) -> None:
    with _trava:
        _sessoes.pop(chave_sessao, None)
