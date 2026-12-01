from datetime import datetime, timezone
from typing import Any

from postgrest.exceptions import APIError

from app.core.supabase_client import get_supabase

Registro = dict[str, Any]

ATIVACAO_INVALIDA = "ativacao_invalida"


def ativar_dispositivo(dados: Registro) -> Registro | None:
    """Troca o token pelo dispositivo (função atômica no banco); None se o token não vale."""
    try:
        resultado = get_supabase().rpc("fi_ativar_dispositivo", dados).execute()
    except APIError as erro:
        if ATIVACAO_INVALIDA in (erro.message or ""):
            return None
        raise
    return resultado.data[0] if resultado.data else None


def buscar_dispositivo(dispositivo_id: str) -> Registro | None:
    resultado = (
        get_supabase().table("fi_dispositivos").select("*").eq("id", dispositivo_id).limit(1).execute()
    )
    return resultado.data[0] if resultado.data else None


def buscar_dispositivo_ativo_por_fingerprint(fingerprint: str) -> Registro | None:
    resultado = (
        get_supabase()
        .table("fi_dispositivos")
        .select("id, ssh_public_key, porta_tunel")
        .eq("ssh_fingerprint", fingerprint)
        .eq("status", "ativo")
        .limit(1)
        .execute()
    )
    return resultado.data[0] if resultado.data else None


def registrar_sinal(dispositivo_id: str, versao_agente: str) -> None:
    get_supabase().table("fi_dispositivos").update(
        {
            "ultimo_sinal_em": datetime.now(timezone.utc).isoformat(),
            "versao_agente": versao_agente,
        }
    ).eq("id", dispositivo_id).execute()
