"""Converte o texto da tela de resultado do portal BV em ResultadoSimulacao."""

import re

from app.robos.modelos import (
    CredencialInvalida,
    ErroRobo,
    ForaDoHorario,
    OpcaoParcela,
    PortalIndisponivel,
    ResultadoSimulacao,
    Seguro,
    Tarifa,
)
from app.robos.valores import ler_percentual, ler_reais

_FORA_DO_HORARIO = re.compile(r"hor[áa]rio", re.IGNORECASE)
_RECAPTCHA = re.compile(r"recaptcha|validar o acesso", re.IGNORECASE)
_FALHA_TEMPORARIA = re.compile(r"tente de novo mais tarde|tente novamente mais tarde", re.IGNORECASE)
_PARCELA = re.compile(r"(\d+)\s*x\s*de\s*(?:R\$\s*)?([\d.]+,\d{2})\s*(.*)", re.IGNORECASE)
_ENTRADA_LIMITES = re.compile(r"Mínimo:\s*(R\$\s*[\d.,]+)\s*/\s*Máximo:\s*(R\$\s*[\d.,]+)")
_VENCIMENTO = re.compile(r"\d{2}/\d{2}/\d{4}")


def ler_resultado_aprovado(texto: str, opcoes_parcela: list[str]) -> ResultadoSimulacao:
    linhas = _linhas(texto)
    prazo = _ler_parcela(_valor_apos(linhas, "Parcela"))
    limites = _ENTRADA_LIMITES.search(texto)
    vencimento = _VENCIMENTO.search(_valor_apos(linhas, "Vencimento da parcela") or "")

    return ResultadoSimulacao(
        status="aprovado",
        veiculo=_valor_apos(linhas, "Resumo"),
        valor_veiculo=_reais_apos(linhas, "Valor do veículo"),
        entrada=_reais_apos(linhas, "Entrada:"),
        entrada_minima=ler_reais(limites.group(1)) if limites else None,
        entrada_maxima=ler_reais(limites.group(2)) if limites else None,
        valor_liberado=_reais_apos(linhas, "Valor Liberado"),
        valor_financiado=_reais_apos(linhas, "Valor financiado"),
        prazo_selecionado=prazo.prazo if prazo else None,
        parcelas=[p for p in map(_ler_parcela, opcoes_parcela) if p],
        taxa_mensal=_percentual_apos(linhas, "Taxa de juros mensal"),
        taxa_anual=_percentual_apos(linhas, "Taxa de juros anual"),
        cet_mensal=_percentual_apos(linhas, "CET mensal"),
        cet_anual=_percentual_apos(linhas, "CET anual"),
        seguros=_ler_seguros(_secao(linhas, "Produtos selecionados", "Taxas e impostos")),
        tarifas=_ler_tarifas(_secao(linhas, "Taxas e impostos", "Carência")),
        primeiro_vencimento=vencimento.group() if vencimento else None,
        tabela_comercial=_valor_apos(linhas, "Tabela comercial"),
        retorno=_valor_apos(linhas, "Retorno"),
    )


def ler_resultado_reprovado(texto: str) -> ResultadoSimulacao:
    return ResultadoSimulacao(status="reprovado", mensagem=" ".join(_linhas(texto))[:500])


def com_aviso_do_portal(erro: ErroRobo, aviso: str | None) -> ErroRobo:
    """"Não foi possível mostrar as informações agora" é queda do BV, não dado errado:
    vira PortalIndisponivel para a simulação ganhar nova tentativa."""
    if type(erro) is ErroRobo and aviso and _FALHA_TEMPORARIA.search(aviso):
        erro = PortalIndisponivel(f"O BV ficou instável no meio da simulação. {erro}")
    erro.mensagem_banco = aviso
    return erro


def ler_recusa_login(texto: str) -> ErroRobo:
    """O alerta 'Atenção' do login diz se a senha foi recusada ou se está fora do horário."""
    linhas = _linhas(texto)
    if "Atenção" not in linhas:
        return PortalIndisponivel("Login no BV não respondeu (provável bloqueio do reCAPTCHA)")
    inicio = linhas.index("Atenção") + 1
    motivo = " ".join(linhas[inicio : inicio + 2])
    if _FORA_DO_HORARIO.search(motivo):
        return ForaDoHorario(motivo)
    if _RECAPTCHA.search(motivo):
        return PortalIndisponivel(motivo)
    return CredencialInvalida(motivo)


def _linhas(texto: str) -> list[str]:
    return [linha.strip() for linha in texto.splitlines() if linha.strip()]


def _valor_apos(linhas: list[str], rotulo: str) -> str | None:
    for indice, linha in enumerate(linhas[:-1]):
        if linha == rotulo:
            return linhas[indice + 1]
    return None


def _reais_apos(linhas: list[str], rotulo: str):
    valor = _valor_apos(linhas, rotulo)
    return ler_reais(valor) if valor else None


def _percentual_apos(linhas: list[str], rotulo: str):
    valor = _valor_apos(linhas, rotulo)
    return ler_percentual(valor) if valor else None


def _secao(linhas: list[str], inicio: str, fim: str) -> list[str]:
    if inicio not in linhas:
        return []
    trecho = linhas[linhas.index(inicio) + 1 :]
    return trecho[: trecho.index(fim)] if fim in trecho else trecho


def _ler_parcela(texto: str | None) -> OpcaoParcela | None:
    achado = _PARCELA.search(texto or "")
    if not achado:
        return None
    sufixo = achado.group(3).casefold()
    situacao = "aprovado" if "aprovado" in sufixo else "avaliar" if "avaliar" in sufixo else "desconhecida"
    return OpcaoParcela(
        prazo=int(achado.group(1)),
        valor=ler_reais(achado.group(2)),
        situacao=situacao,
    )


def _ler_seguros(linhas: list[str]) -> list[Seguro]:
    seguros = []
    for indice, linha in enumerate(linhas[:-2]):
        if not linha.endswith(":"):
            continue
        parcela = _ler_parcela(linhas[indice + 1])
        total = ler_reais(linhas[indice + 2])
        if parcela and total is not None:
            seguros.append(Seguro(nome=linha.rstrip(":"), parcela_mensal=parcela.valor, total=total))
    return seguros


def _ler_tarifas(linhas: list[str]) -> list[Tarifa]:
    tarifas = []
    for nome, valor in zip(linhas, linhas[1:]):
        if not nome.startswith("R$") and valor.startswith("R$"):
            tarifas.append(Tarifa(nome=nome, valor=ler_reais(valor)))
    return tarifas
