"""Converte a tela de condições da Creditas em ResultadoSimulacao."""

import re
from decimal import Decimal

from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Tarifa
from app.robos.valores import formatar_reais, ler_percentual, ler_reais

_PARCELA = re.compile(r"(\d+)\s*x\s*de\s*R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_RECUSA = re.compile(r"fora da pol[íi]tica|reprovad|negad|sem oferta|n[ãa]o alcan[çc]ou os requisitos", re.IGNORECASE)
_TARIFAS = (
    ("Tarifa de cadastro", r"Tarifa de cadastro\s+R\$\s*[\d.]+,\d{2}"),
    ("Despesas de registro", r"Despesas de registro\s+R\$\s*[\d.]+,\d{2}"),
    ("Tarifa de avaliação", r"Tarifa de Avalia[çc][ãa]o de Garantia\s+R\$\s*[\d.]+,\d{2}"),
    ("IOF", r"IOF\s+R\$\s*[\d.]+,\d{2}"),
    ("Seguro prestamista", r"Valor total do seguro\s+R\$\s*[\d.]+,\d{2}"),
)


def ler_ofertas(texto: str) -> ResultadoSimulacao:
    plano = " ".join(texto.split())
    if not _PARCELA.search(plano) and _RECUSA.search(plano):
        return ResultadoSimulacao(status="reprovado", mensagem=plano[:500], veiculo=_veiculo(plano))

    parcelas = _parcelas(plano)
    if not parcelas:
        raise PortalIndisponivel("A Creditas não mostrou as parcelas")
    prazo = _prazo(plano) or parcelas[0].prazo
    parcelas.sort(key=lambda parcela: parcela.prazo != prazo)
    entrada = _reais(plano, "Entrada:")

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=_aviso_entrada(_reais(plano, "Entrada pedida:"), entrada),
        veiculo=_veiculo(plano),
        valor_veiculo=_reais(plano, "Valor de venda"),
        entrada=entrada,
        entrada_minima=minimo_da_entrada(plano),
        valor_liberado=_reais(plano, "Valor solicitado"),
        valor_financiado=_reais(plano, "Valor total do financiamento"),
        prazo_selecionado=prazo,
        parcelas=parcelas,
        taxa_mensal=_percentual(plano, r"Taxa mensal"),
        cet_mensal=_percentual(plano, r"Custo Efetivo Total \(CET\)"),
        tarifas=_tarifas(plano),
        primeiro_vencimento=_vencimento(plano),
    )


def _parcelas(texto: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PARCELA.finditer(texto):
        prazo = int(achado.group(1))
        valor = ler_reais(achado.group(2))
        if valor is None:
            continue
        vistas.setdefault(prazo, OpcaoParcela(prazo=prazo, valor=valor, situacao="aprovado"))
    return list(vistas.values())


def _prazo(texto: str) -> int | None:
    achado = re.search(r"Prazo\s+(\d+)\s+meses", texto, re.IGNORECASE)
    return int(achado.group(1)) if achado else None


def _aviso_entrada(pedida: Decimal | None, usada: Decimal | None) -> str | None:
    if pedida is None or usada is None or pedida == usada:
        return None
    return f"A entrada de {formatar_reais(pedida)} está abaixo do mínimo da Creditas; a simulação usou {formatar_reais(usada)}."


def _veiculo(texto: str) -> str | None:
    achado = re.search(r"Veículo:\s*(.+?)\s+Entrada:", texto)
    return achado.group(1).strip() if achado else None


def _vencimento(texto: str) -> str | None:
    achado = re.search(r"Vencimento:\s*(\d{2}/\d{2}/\d{4})", texto)
    return achado.group(1) if achado else None


def _reais(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{rotulo}\s+R\$\s*[\d.]+,\d{{2}}", texto, re.IGNORECASE)
    return ler_reais(achado.group(0)) if achado else None


def _percentual(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{rotulo}\s+[\d.,]+\s*%", texto, re.IGNORECASE)
    return ler_percentual(achado.group(0)) if achado else None


def minimo_da_entrada(texto: str) -> Decimal | None:
    achado = re.search(r"Valor mínimo de R\$\s*([\d.]+(?:,\d{2})?)", texto, re.IGNORECASE)
    if not achado:
        return None
    bruto = achado.group(1)
    if "," in bruto:
        valor = ler_reais(f"R$ {bruto}")
        return valor.quantize(Decimal("0.01")) if valor is not None else None
    return Decimal(bruto.replace(".", "")).quantize(Decimal("0.01"))


def _tarifas(texto: str) -> list[Tarifa]:
    tarifas = []
    for nome, padrao in _TARIFAS:
        achado = re.search(padrao, texto, re.IGNORECASE)
        valor = ler_reais(achado.group(0)) if achado else None
        if valor is not None:
            tarifas.append(Tarifa(nome=nome, valor=valor))
    return tarifas
