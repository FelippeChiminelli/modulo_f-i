from datetime import datetime, timezone
from typing import Any

from app.core.supabase_client import get_supabase

Registro = dict[str, Any]


def reservar_simulacao(worker_id: str) -> Registro | None:
    resultado = get_supabase().rpc("fi_reservar_simulacao", {"p_worker_id": worker_id}).execute()
    return resultado.data[0] if resultado.data else None


def obter_credencial(profile_id: str, banco: str) -> Registro | None:
    resultado = (
        get_supabase()
        .rpc("fi_obter_credencial", {"p_profile_id": profile_id, "p_banco": banco})
        .execute()
    )
    return resultado.data[0] if resultado.data else None


def obter_dispositivo_ativo(profile_id: str) -> Registro | None:
    resultado = (
        get_supabase()
        .table("fi_dispositivos")
        .select("porta_tunel, ultimo_sinal_em")
        .eq("profile_id", profile_id)
        .eq("status", "ativo")
        .limit(1)
        .execute()
    )
    return resultado.data[0] if resultado.data else None


def finalizar_simulacao(
    simulacao_id: str,
    status: str,
    resultado: Registro | None = None,
    erro: str | None = None,
    erro_tipo: str | None = None,
) -> None:
    """Só altera simulações ainda em processamento, para não sobrescrever um cancelamento."""
    dados: Registro = {"status": status, "resultado": resultado, "erro": erro, "erro_tipo": erro_tipo}
    if status in ("concluida", "erro"):
        dados["concluido_em"] = _agora()
    (
        get_supabase()
        .table("fi_simulacoes")
        .update(dados)
        .eq("id", simulacao_id)
        .eq("status", "processando")
        .execute()
    )


def marcar_credencial(profile_id: str, banco: str, status: str) -> None:
    dados: Registro = {"status": status}
    if status == "valida":
        dados["validada_em"] = _agora()
    (
        get_supabase()
        .table("fi_credenciais_bancarias")
        .update(dados)
        .eq("profile_id", profile_id)
        .eq("banco", banco)
        .execute()
    )


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()
