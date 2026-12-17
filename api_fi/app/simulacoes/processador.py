"""Roda uma simulação reservada da fila e grava o desfecho em fi_simulacoes."""

import logging
from inspect import signature
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.core.config import ConfigWorker
from app.robos.modelos import (
    CadastroLoja,
    ComputadorDesconectado,
    CredencialInvalida,
    ErroRobo,
    ForaDoHorario,
    PedidoSimulacao,
    PortalIndisponivel,
    VersaoAmbigua,
)
from app.robos.valores import interpretar_valor_digitado
from app.simulacoes import capturas, repositorio
from app.simulacoes.bancos import ROBOS
from app.simulacoes.codigo import pedido_de_codigo
from app.simulacoes.mensagens import (
    FALHA_INTERNET_LOJA,
    falha_na_internet_da_loja,
    limpar_aviso,
    mensagem_do_erro,
)
from app.simulacoes.tunel import proxy_do_vendedor

log = logging.getLogger(__name__)

ERRO_INESPERADO = "Falha inesperada ao simular neste banco. Tente novamente em instantes."
# A escolha de versão devolve a simulação à fila e também conta tentativa; ela não repete.
MAXIMO_TENTATIVAS = 2


def processar(simulacao: dict[str, Any], config: ConfigWorker) -> None:
    simulacao_id, banco, profile_id = simulacao["id"], simulacao["banco"], simulacao["profile_id"]

    def falhar(tipo: str, mensagem: str) -> None:
        repositorio.finalizar_simulacao(simulacao_id, "erro", erro=mensagem, erro_tipo=tipo)

    robo = ROBOS.get(banco)
    if robo is None:
        falhar("portal", "Banco ainda não disponível no Aucta")
        return

    try:
        pedido = montar_pedido(simulacao["entrada"])
    except (ValidationError, ValueError, KeyError):
        falhar("dados", "Dados da simulação incompletos")
        return

    try:
        credencial = repositorio.obter_credencial(profile_id, banco)
        proxy = proxy_do_vendedor(profile_id, config)
        pedido.empresa = repositorio.obter_nome_empresa(simulacao.get("empresa_id"))
    except Exception:
        log.exception("Falha ao preparar a simulação %s no banco %s", simulacao_id, banco)
        falhar("inesperado", ERRO_INESPERADO)
        return
    if credencial is None:
        falhar("credencial", "Credencial do banco não cadastrada")
        return

    if banco == "707":
        try:
            pedido = _completar_veiculo(pedido, simulacao.get("empresa_id"))
        except Exception:
            log.exception("Falha ao buscar o veículo %s no estoque", pedido.placa)
            falhar("inesperado", ERRO_INESPERADO)
            return

    pasta = capturas.pasta_da_simulacao(config.WORKER_PASTA_CAPTURAS, simulacao_id)
    try:
        resultado = _chamar_robo(robo, pedido, credencial, proxy, config, pasta, simulacao_id)
    except VersaoAmbigua as erro:
        capturas.descartar(pasta)
        repositorio.marcar_credencial(profile_id, banco, "valida")
        repositorio.finalizar_simulacao(
            simulacao_id, "aguardando_versao", resultado={"opcoes_versao": erro.opcoes}
        )
        return
    except ErroRobo as erro:
        _guardar_tela(simulacao, pasta)
        if isinstance(erro, CredencialInvalida):
            repositorio.marcar_credencial(profile_id, banco, "invalida")
        if deve_repetir(erro, simulacao.get("tentativas") or 1):
            log.info("Simulação %s no banco %s volta para a fila: %s", simulacao_id, banco, erro)
            repositorio.devolver_para_fila(simulacao_id)
            return
        tipo = tipo_do_erro(erro)
        log.warning("Simulação %s no banco %s terminou em %s: %s | banco: %s", simulacao_id, banco, tipo, erro, erro.mensagem_banco)
        if falha_na_internet_da_loja(str(erro), proxy is not None):
            falhar(tipo, FALHA_INTERNET_LOJA)
        else:
            falhar(tipo, mensagem_do_erro(str(erro), erro.mensagem_banco))
        return
    except Exception:
        _guardar_tela(simulacao, pasta)
        log.exception("Simulação %s falhou no banco %s", simulacao_id, banco)
        falhar("inesperado", ERRO_INESPERADO)
        return

    capturas.descartar(pasta)
    if (simulacao.get("tentativas") or 1) > 1:
        _esquecer_tela(simulacao)
    repositorio.marcar_credencial(profile_id, banco, "valida")
    if resultado.status == "reprovado":
        resultado.mensagem = limpar_aviso(resultado.mensagem)
    repositorio.finalizar_simulacao(simulacao_id, "concluida", resultado=resultado.model_dump(mode="json"))


def deve_repetir(erro: ErroRobo, tentativas: int) -> bool:
    """Portal que não carregou costuma ser oscilação da internet da loja; repete uma vez.
    Senha, horário e computador desconectado não mudam numa nova tentativa."""
    return tipo_do_erro(erro) == "portal" and tentativas < MAXIMO_TENTATIVAS


def tipo_do_erro(erro: ErroRobo) -> str:
    if isinstance(erro, CredencialInvalida):
        return "credencial"
    if isinstance(erro, CadastroLoja):
        return "cadastro"
    if isinstance(erro, ForaDoHorario):
        return "fora_do_horario"
    if isinstance(erro, ComputadorDesconectado):
        return "computador"
    if isinstance(erro, PortalIndisponivel):
        return "portal"
    return "dados"


def montar_pedido(entrada: dict[str, Any]) -> PedidoSimulacao:
    negociacao = entrada["negociacao"]
    valor_entrada = negociacao.get("entrada")
    ano = negociacao.get("ano_modelo")
    km = "".join(c for c in str(negociacao.get("quilometragem") or "") if c.isdigit())
    return PedidoSimulacao(
        cpf="".join(c for c in str(negociacao["cpf"]) if c.isdigit()),
        placa=str(negociacao["placa"]).replace("-", "").strip().upper(),
        valor_veiculo=interpretar_valor_digitado(str(negociacao["valor_veiculo"])),
        data_nascimento=negociacao.get("data_nascimento") or None,
        entrada=interpretar_valor_digitado(str(valor_entrada)) if valor_entrada else None,
        uf_licenciamento=negociacao.get("uf_licenciamento") or None,
        telefone=negociacao.get("telefone") or None,
        faixa_km=negociacao.get("faixa_km") or None,
        versao=negociacao.get("versao") or None,
        ano_modelo=int(ano) if ano else None,
        marca=negociacao.get("marca") or None,
        modelo=negociacao.get("modelo") or None,
        combustivel=negociacao.get("combustivel") or None,
        nome=negociacao.get("nome") or None,
        email=negociacao.get("email") or None,
        quilometragem=int(km) if km else None,
    )


def _completar_veiculo(pedido: PedidoSimulacao, empresa_id: str | None) -> PedidoSimulacao:
    if pedido.ano_modelo and pedido.marca and pedido.modelo:
        return pedido
    veiculo = repositorio.obter_veiculo(empresa_id, pedido.placa)
    if not veiculo:
        return pedido
    return pedido.model_copy(
        update={
            "ano_modelo": pedido.ano_modelo or veiculo.get("ano_veiculo"),
            "marca": pedido.marca or veiculo.get("marca_veiculo"),
            "modelo": pedido.modelo or veiculo.get("modelo_veiculo"),
            "combustivel": pedido.combustivel or veiculo.get("combustivel_veiculo"),
        }
    )


def _guardar_tela(simulacao: dict[str, Any], pasta: Path | None) -> None:
    caminho = capturas.publicar(pasta, simulacao.get("empresa_id"), simulacao["id"])
    if not caminho:
        return
    try:
        repositorio.definir_captura(simulacao["id"], caminho)
    except Exception:
        log.exception("Não gravei o print da simulação %s", simulacao["id"])


def _esquecer_tela(simulacao: dict[str, Any]) -> None:
    capturas.apagar_publicada(simulacao.get("empresa_id"), simulacao["id"])
    try:
        repositorio.definir_captura(simulacao["id"], None)
    except Exception:
        log.exception("Não limpei o print da simulação %s", simulacao["id"])


def _chamar_robo(robo, pedido, credencial, proxy, config: ConfigWorker, pasta: Path | None, simulacao_id: str):
    extras = credencial.get("campos_extras") or {}
    if not isinstance(extras, dict):
        extras = {}
    parametros = signature(robo).parameters
    kwargs = {}
    if "campos_extras" in parametros:
        kwargs["campos_extras"] = {chave: str(valor) for chave, valor in extras.items() if valor}
    if "pedir_codigo" in parametros:
        kwargs["pedir_codigo"] = pedido_de_codigo(simulacao_id)
    return robo(
        pedido,
        credencial["usuario"],
        credencial["senha"],
        proxy,
        config.WORKER_NAVEGADOR_VISIVEL,
        pasta,
        config.WORKER_CANAL_NAVEGADOR,
        **kwargs,
    )
