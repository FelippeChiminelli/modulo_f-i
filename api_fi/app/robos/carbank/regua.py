"""Régua do Aprova+ do Carbank: faixas de entrada e o resultado que o portal pinta nela.

Os três valores da Regua são a largura de cada faixa, em pontos percentuais da entrada.
Cinza: baixa probabilidade. Laranja: sujeito à análise. Azul: crédito pré-aprovado.
"""

from decimal import Decimal
from typing import Any, Literal

from app.robos.json_portal import decimal_ou_none as _decimal

FaixaRegua = Literal["baixa", "sujeito", "pre_aprovado"]


def faixa_da_regua(dados: dict[str, Any]) -> FaixaRegua | None:
    """Faixa em que a entrada simulada cai. Sem régua, devolve None."""
    if dados.get("FlagPreAprovado"):
        return "pre_aprovado"
    limites = _limites(dados)
    percentual = _percentual(dados)
    if limites is None or percentual is None:
        return None
    baixa, sujeito, _pre = limites
    if percentual <= baixa:
        return "baixa"
    if percentual <= baixa + sujeito:
        return "sujeito"
    return "pre_aprovado"


def percentual_da_faixa_laranja(dados: dict[str, Any]) -> Decimal | None:
    """Primeiro ponto inteiro acima do cinza. None quando a régua já está no laranja ou no azul."""
    if faixa_da_regua(dados) != "baixa":
        return None
    limites = _limites(dados)
    if limites is None:
        return None
    baixa, sujeito, _pre = limites
    alvo = (baixa + 1).to_integral_value()
    teto = baixa + sujeito if sujeito else Decimal(100)
    if alvo > teto:
        alvo = teto
    if alvo <= baixa or alvo > 100:
        return None
    return alvo


def entrada_da_faixa_laranja(dados: dict[str, Any]) -> Decimal | None:
    percentual = percentual_da_faixa_laranja(dados)
    valor = _decimal(dados.get("ValorPrincipal"))
    if percentual is None or valor is None or valor <= 0:
        return None
    return (valor * percentual / Decimal(100)).quantize(Decimal("0.01"))


def entrada_minima_da_regua(dados: dict[str, Any]) -> Decimal | None:
    """Entrada em reais para sair da faixa cinza ou, se houver, para o crédito pré-aprovado."""
    limites = _limites(dados)
    valor = _decimal(dados.get("ValorPrincipal"))
    if limites is None or valor is None or valor <= 0:
        return None
    baixa, sujeito, pre = limites
    percentual = baixa + sujeito if pre else baixa
    if percentual <= 0:
        return None
    return (valor * percentual / Decimal(100)).quantize(Decimal("0.01"))


def inicio_da_faixa(dados: dict[str, Any], faixa: FaixaRegua) -> Decimal | None:
    limites = _limites(dados)
    if limites is None:
        return None
    baixa, sujeito, _pre = limites
    if faixa == "sujeito":
        return baixa
    if faixa == "pre_aprovado":
        return baixa + sujeito
    return Decimal(0)


def _limites(dados: dict[str, Any]) -> tuple[Decimal, Decimal, Decimal] | None:
    regua = dados.get("Regua") or {}
    baixa = _decimal(regua.get("ValorBaixaProbabilidade"))
    sujeito = _decimal(regua.get("ValorSujeitoAprovacao"))
    pre = _decimal(regua.get("ValorCreditoPreAprovado"))
    if baixa is None and sujeito is None and pre is None:
        return None
    return baixa or Decimal(0), sujeito or Decimal(0), pre or Decimal(0)


def _percentual(dados: dict[str, Any]) -> Decimal | None:
    informado = _decimal(dados.get("PercentualEntrada"))
    if informado is not None:
        return informado
    entrada = _decimal(dados.get("ValorEntrada"))
    valor = _decimal(dados.get("ValorPrincipal"))
    if entrada is None or valor is None or valor <= 0:
        return None
    return (entrada / valor * Decimal(100)).quantize(Decimal("0.01"))
