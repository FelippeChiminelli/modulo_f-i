"""Régua do Farol Turbo do Safra: cor da entrada e o valor que sai do cinza.

Farol 1 é cinza (menor chance), 3 é verde (boa chance) e 4 é azul (maior chance).
"""

from decimal import Decimal
from typing import Any, Literal

from app.robos.json_portal import decimal_ou_none, inteiro_ou_none

CorRegua = Literal["cinza", "verde", "azul"]
FAROL_BOA_CHANCE = 3
_CORES: dict[int, CorRegua] = {1: "cinza", 3: "verde", 4: "azul"}


def farol_da_entrada(condicoes: list[dict[str, Any]], entrada: Decimal) -> int | None:
    for condicao in condicoes:
        minima = decimal_ou_none(condicao.get("entradaMinima")) or Decimal(0)
        maxima = decimal_ou_none(condicao.get("entradaMaxima"))
        if entrada >= minima and (maxima is None or entrada <= maxima):
            return inteiro_ou_none(condicao.get("farol"))
    return None


def cor_da_entrada(condicoes: list[dict[str, Any]], entrada: Decimal) -> CorRegua | None:
    farol = farol_da_entrada(condicoes, entrada)
    return _CORES.get(farol) if farol is not None else None


def cor_da_regua(dados: dict[str, Any]) -> CorRegua | None:
    prazo, condicoes, entrada = _contexto(dados)
    if prazo is None or entrada is None:
        return None
    return cor_da_entrada(condicoes, entrada)


def entrada_da_regua_verde(dados: dict[str, Any]) -> Decimal | None:
    """Início da faixa verde ou azul. None quando a régua já passou do cinza ou não tem essa faixa."""
    if cor_da_regua(dados) != "cinza":
        return None
    _, condicoes, _ = _contexto(dados)
    return entrada_boa_chance(condicoes)


def entrada_boa_chance(condicoes: list[dict[str, Any]]) -> Decimal | None:
    minimas = [
        decimal_ou_none(c.get("entradaMinima"))
        for c in condicoes
        if (inteiro_ou_none(c.get("farol")) or 0) >= FAROL_BOA_CHANCE
    ]
    minimas = [m for m in minimas if m is not None]
    return min(minimas) if minimas else None


def condicoes_do_prazo(dados: dict[str, Any], prazo: int | None) -> list[dict[str, Any]]:
    farol = next((f for f in dados.get("condicoesFarol") or [] if inteiro_ou_none(f.get("prazo")) == prazo), {})
    return farol.get("condicoes") or []


def prazo_escolhido(dados: dict[str, Any]) -> int | None:
    prazos = [inteiro_ou_none(c.get("prazo")) for c in dados.get("executarCalculoPricingResponse") or []]
    validos = [p for p in prazos if p]
    return max(validos) if validos else None


def entrada_usada(dados: dict[str, Any]) -> Decimal | None:
    valores = ((dados.get("simulacaoFinanciamento") or {}).get("detalhes") or {}).get("valores") or {}
    usada = decimal_ou_none(valores.get("valorEntrada"))
    return usada.quantize(Decimal("0.01")) if usada else None


def _contexto(dados: dict[str, Any]) -> tuple[int | None, list[dict[str, Any]], Decimal | None]:
    prazo = prazo_escolhido(dados)
    return prazo, condicoes_do_prazo(dados, prazo), entrada_usada(dados)
