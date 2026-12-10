"""Converte o texto das condições do Credline Itaú em ResultadoSimulacao."""

import re

from app.robos.modelos import OpcaoParcela, ResultadoSimulacao
from app.robos.valores import ler_percentual, ler_reais

_PARCELA = re.compile(
    r"(\d+)\s*×\s*R\$\s*([\d.]+,\d{2})(?:\s*([\d.,]+)\s*%)?",
    re.IGNORECASE,
)
_VEICULO = re.compile(r"Veículo\s+(.+?)\s+Valor do veículo", re.IGNORECASE)
_CONDICOES = "condições de financiamento"
# Ponto entre dígitos é milhar ("R$ 11.000,00"), não fim da frase.
_MENSAGEM = re.compile(r"((?:Alta chance|Com essa entrada)(?:[^.]|\.(?=\d)){0,160}\.?)", re.IGNORECASE)
# O Itaú não tem entrada mínima obrigatória; a da alta chance de aprovação faz esse papel no card.
_ENTRADA_SUGERIDA = re.compile(r"a partir de (R\$\s*[\d.]+,\d{2}) de entrada", re.IGNORECASE)
_RECUSA = re.compile(
    r"n[ãa]o foi poss[íi]vel|n[ãa]o aprov|recusad|negad|sem oferta",
    re.IGNORECASE,
)


def ler_condicoes(
    texto: str,
    linhas_parcela: list[str],
    valor_financiado: str | None = None,
) -> ResultadoSimulacao:
    condicoes = _trecho_condicoes(texto)
    parcelas = [parcela for linha in linhas_parcela if (parcela := _ler_parcela(linha, condicoes))]
    destaque = next((linha for linha in linhas_parcela if "melhor" in linha.casefold()), None)
    prazo = _ler_parcela(destaque or (linhas_parcela[0] if linhas_parcela else None), condicoes)
    veiculo = _VEICULO.search(condicoes)
    mensagem = _MENSAGEM.search(condicoes)
    sugerida = _ENTRADA_SUGERIDA.search(condicoes)

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=mensagem.group(1) if mensagem else None,
        veiculo=veiculo.group(1).strip() if veiculo else None,
        entrada_minima=ler_reais(sugerida.group(1)) if sugerida else None,
        valor_financiado=ler_reais(valor_financiado) if valor_financiado else None,
        prazo_selecionado=prazo.prazo if prazo else None,
        parcelas=parcelas,
        taxa_mensal=ler_percentual(destaque) if destaque else (ler_percentual(linhas_parcela[0]) if linhas_parcela else None),
    )


def _trecho_condicoes(texto: str) -> str:
    plano = " ".join(texto.split())
    inicio = plano.casefold().find(_CONDICOES)
    return plano[inicio:] if inicio >= 0 else plano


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
