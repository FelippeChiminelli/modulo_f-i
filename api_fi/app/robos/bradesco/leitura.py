"""Converte a etapa 3 do Bradesco (parcelas e custos detalhados) em ResultadoSimulacao."""

import re
from decimal import Decimal

from app.robos.bradesco.seletores import INICIO_CUSTOS
from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Seguro, Tarifa
from app.robos.valores import ler_percentual, ler_reais

_REAIS = r"R\$\s*[\d.]+,\d{2}"
_PARCELA = re.compile(r"(\d+)x de R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_RECUSA = re.compile(
    r"recusad|reprovad|n[ãa]o aprovad|n[ãa]o foi poss[íi]vel aprovar|cr[ée]dito negado|n[ãa]o eleg[íi]vel",
    re.IGNORECASE,
)
_SEGURO = "Seguro Proteção Financeira"
_TARIFAS = (
    "Tarifa de cadastro",
    "Tarifa de avaliação do bem",
    "Registro de contrato",
    "IOF do veículo",
    "IOF dos itens adicionais",
)


def ler_ofertas(texto: str) -> ResultadoSimulacao:
    plano = " ".join(texto.split())
    corte = plano.find(INICIO_CUSTOS)
    principal, custos = (plano[:corte], plano[corte:]) if corte >= 0 else (plano, "")
    parcelas = _parcelas(principal)
    if not parcelas:
        if _RECUSA.search(plano):
            return ResultadoSimulacao(status="reprovado", mensagem=plano[:500])
        raise PortalIndisponivel("O Bradesco não mostrou as parcelas")
    prazo = _prazo(custos) or parcelas[0].prazo
    parcelas.sort(key=lambda parcela: parcela.prazo != prazo)
    seguros = _seguros(principal, custos)
    # O card compara com os outros bancos: financiado é o crédito do veículo, sem seguro, tarifa e IOF.
    solicitado = _reais(custos, "Valor solicitado do veículo")

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=f"Parcelas com {_SEGURO} incluído." if seguros else None,
        veiculo=_veiculo(principal),
        valor_veiculo=_valor_do_veiculo(principal),
        entrada=_reais(custos, "Valor da entrada"),
        entrada_minima=_reais(principal, "Entrada mínima"),
        entrada_maxima=_reais(principal, "Entrada máxima"),
        valor_liberado=solicitado,
        valor_financiado=solicitado,
        prazo_selecionado=prazo,
        parcelas=parcelas,
        taxa_mensal=_percentual(custos, r"Taxa de juros do veículo"),
        taxa_anual=_percentual(custos, r"Taxa de juros do veículo [\d,]+% a\.m\."),
        cet_mensal=_percentual(custos, r"Custo efetivo total - CET"),
        cet_anual=_percentual(custos, r"Custo efetivo total - CET [\d,]+% a\.m\."),
        seguros=seguros,
        tarifas=_tarifas(custos),
        primeiro_vencimento=_achar(plano, r"Vencimento:\s*(\d{2}/\d{2}/\d{4})"),
        retorno=_achar(plano, r"Retorno:\s*(\d+(?:[.,]\d+)?%)"),
    )


def _parcelas(texto: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PARCELA.finditer(texto):
        valor = ler_reais(achado.group(2))
        if valor is not None:
            prazo = int(achado.group(1))
            vistas.setdefault(prazo, OpcaoParcela(prazo=prazo, valor=valor, situacao="avaliar"))
    return list(vistas.values())


def _prazo(custos: str) -> int | None:
    achado = re.search(r"Parcelamento (\d+)x de", custos)
    return int(achado.group(1)) if achado else None


# O menu de etapas também tem "Simulação"; vale a última antes do "| R$".
_TITULO = rf"Simulação\s+((?:(?!Simulação)[^|])+?)\s*\|\s*({_REAIS})"


def _veiculo(texto: str) -> str | None:
    achado = re.search(_TITULO, texto)
    return achado.group(1).strip() if achado else None


def _valor_do_veiculo(texto: str) -> Decimal | None:
    achado = re.search(_TITULO, texto)
    return ler_reais(achado.group(2)) if achado else None


def _seguros(principal: str, custos: str) -> list[Seguro]:
    parcela = _achar(principal, rf"{_SEGURO}:\s*({_REAIS}) na parcela")
    total = _reais(custos, _SEGURO)
    if parcela is None or total is None:
        return []
    return [Seguro(nome=_SEGURO, parcela_mensal=ler_reais(parcela), total=total)]


def _tarifas(custos: str) -> list[Tarifa]:
    tarifas = []
    for nome in _TARIFAS:
        valor = _reais(custos, nome)
        if valor:
            tarifas.append(Tarifa(nome=nome, valor=valor))
    return tarifas


def _achar(texto: str, padrao: str) -> str | None:
    achado = re.search(padrao, texto, re.IGNORECASE)
    return achado.group(1).strip() if achado else None


def _reais(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{re.escape(rotulo)}\s+{_REAIS}", texto, re.IGNORECASE)
    return ler_reais(achado.group(0)) if achado else None


def _percentual(texto: str, rotulo: str) -> Decimal | None:
    """O rótulo pode trazer o valor mensal antes; vale o percentual logo depois dele."""
    achado = re.search(rf"{rotulo}\s+([\d.,]+\s*%)", texto, re.IGNORECASE)
    return ler_percentual(achado.group(1)) if achado else None
