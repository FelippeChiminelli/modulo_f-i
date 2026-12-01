"""Escolhe por onde o robô sai para a internet: o túnel do computador da loja do vendedor."""

from datetime import datetime, timedelta, timezone

from app.core.config import ConfigWorker
from app.simulacoes import repositorio

# Mesmo limite do CRM: o agente manda sinal a cada minuto.
LIMITE_SEM_SINAL = timedelta(minutes=3)

SEM_COMPUTADOR = "Nenhum computador da loja conectado ao Aucta"
COMPUTADOR_DESLIGADO = "O computador da loja está desligado ou sem internet"


class SemComputador(Exception):
    pass


def proxy_do_vendedor(profile_id: str, config: ConfigWorker) -> str | None:
    """Endereço SOCKS do túnel do vendedor; None quando o túnel não é exigido (dev)."""
    if not config.WORKER_EXIGIR_TUNEL:
        return None

    dispositivo = repositorio.obter_dispositivo_ativo(profile_id)
    if not dispositivo:
        raise SemComputador(SEM_COMPUTADOR)

    sinal = dispositivo["ultimo_sinal_em"]
    if not sinal or datetime.now(timezone.utc) - datetime.fromisoformat(sinal) > LIMITE_SEM_SINAL:
        raise SemComputador(COMPUTADOR_DESLIGADO)

    return f"{config.WORKER_HOST_TUNEL}:{dispositivo['porta_tunel']}"
