"""Escolhe por onde o robô sai para a internet: o túnel do computador da loja do vendedor
quando ele está aberto; a internet do servidor quando não está."""

import logging
import socket

from app.core.config import ConfigWorker
from app.simulacoes import repositorio

log = logging.getLogger(__name__)

TEMPO_TESTE_PORTA = 2.0

SEM_COMPUTADOR = "nenhum computador conectado"
TUNEL_FECHADO = "túnel fechado"


def proxy_do_vendedor(profile_id: str, config: ConfigWorker) -> str | None:
    """Endereço SOCKS do túnel aberto do vendedor; None = sair pelo servidor."""
    dispositivo = repositorio.obter_dispositivo_ativo(profile_id)
    if not dispositivo:
        return _pelo_servidor(profile_id, SEM_COMPUTADOR)

    host, porta = config.WORKER_HOST_TUNEL, dispositivo["porta_tunel"]
    if not porta_aberta(host, porta):
        return _pelo_servidor(profile_id, TUNEL_FECHADO)

    return f"{host}:{porta}"


def porta_aberta(host: str, porta: int) -> bool:
    """O gateway só escuta a porta do dispositivo enquanto o túnel dele está ativo."""
    try:
        with socket.create_connection((host, porta), timeout=TEMPO_TESTE_PORTA):
            return True
    except OSError:
        return False


def _pelo_servidor(profile_id: str, motivo: str) -> None:
    log.info("Vendedor %s sem túnel (%s); simulando pela internet do servidor", profile_id, motivo)
    return None
