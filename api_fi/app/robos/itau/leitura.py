"""Converte o texto das condições do Credline Itaú em ResultadoSimulacao."""

import re
from decimal import Decimal

from app.robos.itau.custos import ler_cet, ler_retorno, reais_apos
from app.robos.modelos import OpcaoParcela, ResultadoSimulacao
from app.robos.valores import ler_percentual, ler_reais

_PARCELA = re.compile(
    r"(\d+)\s*×\s*R\$\s*([\d.]+,\d{2})(?:\s*([\d.,]+)\s*%)?",
    re.IGNORECASE,
)
_VEICULO = re.compile(r"Veículo\s+(.+?)\s+Valor do veículo", re.IGNORECASE)
_CONDICOES = "condições de financiamento"
_REAIS = r"R\$\s*[\d.]+,\d{2}"
# Ponto entre dígitos é milhar ("R$ 11.000,00"), não fim da frase; o rótulo do campo seguinte encerra a frase.
_MENSAGEM = re.compile(
    r"((?:Não aprovamos abaixo de|Alta chance|Com essa entrada)(?:[^.]|\.(?=\d)){0,160}?)"
    r"(?=\s*(?:Valor de entrada|Alta chance)|\.(?!\d)|$)",
    re.IGNORECASE,
)
# Abaixo da mínima o Itaú sobe a entrada sozinho; sem mínima, a da alta chance de aprovação faz esse papel no card.
_ENTRADA_MINIMA = re.compile(rf"Não aprovamos abaixo de ({_REAIS})", re.IGNORECASE)
_ENTRADA_SUGERIDA = re.compile(rf"a partir de ({_REAIS})", re.IGNORECASE)
_FAIXA_ENTRADA = re.compile(rf"Valor de entrada ({_REAIS})\s*\|\s*({_REAIS})", re.IGNORECASE)
_RECUSA = re.compile(
    r"n[ãa]o foi poss[íi]vel|n[ãa]o aprov|recusad|negad|sem oferta|n[ãa]o temos ofertas|condi[çc][õo]es aprov[áa]veis",
    re.IGNORECASE,
)
# Na identificação do cliente o Itaú mostra isso e deixa o Continuar desligado. Não é tela travada.
_RECUSA_DO_CLIENTE = re.compile(
    r"N[ãa]o temos condi[çc][õo]es aprov[áa]veis para este cliente\.?",
    re.IGNORECASE,
)


def ler_condicoes(
    texto: str,
    linhas_parcela: list[str],
    texto_cet: str = "",
    texto_retorno: str = "",
) -> ResultadoSimulacao:
    condicoes = _trecho_condicoes(texto)
    parcelas = [parcela for linha in linhas_parcela if (parcela := _ler_parcela(linha, condicoes))]
    destaque = next((linha for linha in linhas_parcela if "melhor" in linha.casefold()), None)
    prazo = _ler_parcela(destaque or (linhas_parcela[0] if linhas_parcela else None), condicoes)
    veiculo = _VEICULO.search(condicoes)
    faixa = _FAIXA_ENTRADA.search(condicoes)
    linha_taxa = destaque or (linhas_parcela[0] if linhas_parcela else None)

    lidos = {
        "mensagem": ". ".join(frase.group(1).strip() for frase in _MENSAGEM.finditer(condicoes)) or None,
        "veiculo": veiculo.group(1).strip() if veiculo else None,
        "entrada_minima": _entrada_minima(condicoes),
        "entrada_maxima": ler_reais(faixa.group(2)) if faixa else None,
        "valor_financiado": reais_apos(condicoes, "Valor à financiar"),
        "prazo_selecionado": prazo.prazo if prazo else None,
        "taxa_mensal": ler_percentual(linha_taxa) if linha_taxa else None,
        "retorno": ler_retorno(texto_retorno),
    }
    campos = {**ler_cet(texto_cet), **{campo: valor for campo, valor in lidos.items() if valor is not None}}
    return ResultadoSimulacao(status="aprovado", parcelas=parcelas, **campos)


def _entrada_minima(condicoes: str) -> Decimal | None:
    achado = _ENTRADA_MINIMA.search(condicoes) or _ENTRADA_SUGERIDA.search(condicoes)
    return ler_reais(achado.group(1)) if achado else None


def _trecho_condicoes(texto: str) -> str:
    plano = " ".join(texto.split())
    inicio = plano.casefold().find(_CONDICOES)
    return plano[inicio:] if inicio >= 0 else plano


def recusa_do_cliente(texto: str) -> str | None:
    """A frase curta da tela de CPF, quando o Itaú não segue para o veículo."""
    achado = _RECUSA_DO_CLIENTE.search(" ".join(texto.split()))
    return achado.group(0).rstrip(".") + "." if achado else None


def ler_recusa(texto: str) -> ResultadoSimulacao | None:
    if not _RECUSA.search(texto):
        return None
    frase = " ".join(texto.split())
    return ResultadoSimulacao(status="reprovado", mensagem=frase[:500])


def _ler_parcela(linha: str | None, texto: str) -> OpcaoParcela | None:
    achado = _PARCELA.search(linha or "")
    if not achado:
        return None
    situacao = "avaliar" if "chance" in texto.casefold() else "aprovado"
    return OpcaoParcela(prazo=int(achado.group(1)), valor=ler_reais(achado.group(2)), situacao=situacao)
