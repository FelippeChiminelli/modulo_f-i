from datetime import datetime, timedelta, timezone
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


def obter_veiculo(empresa_id: str | None, placa: str) -> Registro | None:
    """Marca, modelo e ano do estoque da loja, para o portal que não consulta a placa."""
    if not empresa_id or not placa:
        return None
    variantes = _placas(placa)
    resultado = (
        get_supabase()
        .table("vehicles")
        .select("marca_veiculo, modelo_veiculo, ano_veiculo, combustivel_veiculo")
        .eq("empresa_id", empresa_id)
        .in_("plate_veiculo", variantes)
        .limit(1)
        .execute()
    )
    return resultado.data[0] if resultado.data else None


def _placas(placa: str) -> list[str]:
    limpa = placa.replace("-", "").upper()
    opcoes = {limpa, limpa.lower(), placa}
    if len(limpa) == 7:
        opcoes.add(f"{limpa[:3]}-{limpa[3:]}")
    return [opcao for opcao in opcoes if opcao]


def obter_nome_empresa(empresa_id: str | None) -> str | None:
    if not empresa_id:
        return None
    resultado = (
        get_supabase().table("empresas").select("nome").eq("id", empresa_id).limit(1).execute()
    )
    return resultado.data[0]["nome"] if resultado.data else None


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


def definir_captura(simulacao_id: str, caminho: str | None) -> None:
    """Caminho do print no Storage; None apaga o vínculo quando a nova tentativa dá certo."""
    get_supabase().table("fi_simulacoes").update({"captura": caminho}).eq("id", simulacao_id).execute()


def devolver_para_fila(simulacao_id: str) -> None:
    """Volta para pendente; a reserva conta a nova tentativa."""
    (
        get_supabase()
        .table("fi_simulacoes")
        .update({"status": "pendente", "worker_id": None})
        .eq("id", simulacao_id)
        .eq("status", "processando")
        .execute()
    )


def aguardar_codigo(simulacao_id: str, aviso: str | None) -> bool:
    """Pede ao vendedor o código do banco. O relógio zera para a espera não contar como travamento.

    O status volta a aguardando_codigo: é o que o botão Enviar e o cancelar aceitam. A fila
    precisa contar esse status como vaga ocupada, senão outro banco entra no lugar.
    """
    resultado = (
        get_supabase()
        .table("fi_simulacoes")
        .update({"status": "aguardando_codigo", "resultado": {"aviso_codigo": aviso}, "iniciado_em": _agora()})
        .eq("id", simulacao_id)
        .in_("status", ["processando", "aguardando_codigo"])
        .execute()
    )
    return bool(resultado.data)


def consumir_codigo(simulacao_id: str) -> str | None:
    resultado = get_supabase().rpc("fi_consumir_codigo", {"p_simulacao_id": simulacao_id}).execute()
    codigo = resultado.data
    return codigo.strip() if isinstance(codigo, str) and codigo.strip() else None


def retomar_processamento(simulacao_id: str) -> bool:
    """Volta para processando depois da espera; falso se o vendedor cancelou nesse meio-tempo.

    Também aceita a simulação que ficou em processando com o aviso do código: o código
    digitado não pode ser descartado por causa desse estado.
    """
    resultado = (
        get_supabase()
        .table("fi_simulacoes")
        .update({"status": "processando", "resultado": None, "iniciado_em": _agora()})
        .eq("id", simulacao_id)
        .in_("status", ["aguardando_codigo", "processando"])
        .execute()
    )
    return bool(resultado.data)


def expirar_travadas(limite_segundos: int) -> int:
    """Encerra simulações cujo navegador passou do limite e não devolveu resultado.
    Inclui a espera do código: se o worker cair nela, a simulação não fica parada para sempre."""
    limite = (datetime.now(timezone.utc) - timedelta(seconds=limite_segundos)).isoformat()
    resultado = (
        get_supabase()
        .table("fi_simulacoes")
        .update(
            {
                "status": "erro",
                "erro": "O banco não respondeu a tempo.",
                "erro_tipo": "portal",
                "concluido_em": _agora(),
            }
        )
        .in_("status", ["processando", "aguardando_codigo"])
        .lt("iniciado_em", limite)
        .execute()
    )
    return len(resultado.data or [])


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
