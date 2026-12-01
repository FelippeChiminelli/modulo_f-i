from app.agente import repositorio
from app.agente.schemas import ConfigTunel, DispositivoAtivado, NovaAtivacao
from app.core.config import get_settings
from app.core.seguranca import (
    fingerprint_chave_publica,
    hash_segredo,
    normalizar_chave_publica,
    segredo_confere,
)


class NaoAutorizado(Exception):
    pass


def ativar(pedido: NovaAtivacao) -> DispositivoAtivado:
    chave = normalizar_chave_publica(pedido.ssh_public_key)
    ativado = repositorio.ativar_dispositivo({
        "p_token_hash": hash_segredo(pedido.token),
        "p_nome": pedido.nome_dispositivo.strip(),
        "p_sistema": pedido.sistema,
        "p_ssh_public_key": chave,
        "p_ssh_fingerprint": fingerprint_chave_publica(chave),
        "p_segredo_hash": hash_segredo(pedido.segredo),
    })
    if not ativado:
        raise NaoAutorizado()
    return DispositivoAtivado(
        dispositivo_id=ativado["novo_dispositivo_id"], tunel=_config_tunel(ativado["porta"])
    )


def registrar_sinal(dispositivo_id: str, segredo: str, versao_agente: str) -> ConfigTunel:
    dispositivo = _dispositivo_autenticado(dispositivo_id, segredo)
    repositorio.registrar_sinal(dispositivo_id, versao_agente)
    return _config_tunel(dispositivo["porta_tunel"])


def linha_authorized_keys(fingerprint: str) -> str | None:
    """Linha devolvida ao sshd: só permite abrir a porta remota reservada ao dispositivo."""
    dispositivo = repositorio.buscar_dispositivo_ativo_por_fingerprint(fingerprint)
    if not dispositivo:
        return None
    porta = dispositivo["porta_tunel"]
    return f'restrict,port-forwarding,permitlisten="127.0.0.1:{porta}" {dispositivo["ssh_public_key"]}'


def _dispositivo_autenticado(dispositivo_id: str, segredo: str) -> dict:
    dispositivo = repositorio.buscar_dispositivo(dispositivo_id)
    if (
        not dispositivo
        or dispositivo["status"] != "ativo"
        or not segredo_confere(segredo, dispositivo["segredo_hash"])
    ):
        raise NaoAutorizado()
    return dispositivo


def _config_tunel(porta_remota: int) -> ConfigTunel:
    settings = get_settings()
    return ConfigTunel(
        host=settings.TUNEL_SSH_HOST,
        porta=settings.TUNEL_SSH_PORTA,
        usuario=settings.TUNEL_SSH_USUARIO,
        host_fingerprint=settings.TUNEL_SSH_HOST_FINGERPRINT,
        porta_remota=porta_remota,
    )
