"""Converte a resposta de /v1/funding/simulation do BBC em ResultadoSimulacao."""

import re
from decimal import Decimal
from typing import Any

from app.robos import orientacao as o
from app.robos.modelos import ErroRobo, OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Seguro, Tarifa
from app.robos.valores import formatar_reais

_RECUSA = re.compile(
    r"recusad|reprovad|negad|n[ãa]o aprovad|n[ãa]o (?:é|e) poss[íi]vel|restri|n[ãa]o existem ofertas|"
    r"n[ãa]o h[áa] condi[cç][oõ]es comerciais",
    re.IGNORECASE,
)
# Seguro e assistência entram como seguro; o resto das "customizations" são tarifas.
_PRODUTO_DE_SEGURO = re.compile(r"seguro|assist", re.IGNORECASE)


def ler_simulacao(dados: dict[str, Any], entrada_pedida: Decimal | None = None) -> ResultadoSimulacao:
    if "aviso" in dados:
        return _parada_no_cliente(dados["aviso"])
    parcelas = _parcelas(dados.get("installments") or [])
    if not parcelas:
        raise PortalIndisponivel("O BBC não mostrou as parcelas")
    escolhida = next((p for p in dados["installments"] if p.get("selected")), dados["installments"][0])
    entrada = _decimal(dados.get("downPaymentValue"))
    seguros = _seguros(dados)

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=_mensagem(seguros, entrada_pedida, entrada),
        veiculo=_veiculo(dados.get("goods") or []),
        valor_veiculo=_decimal(dados.get("sellValue")),
        entrada=entrada,
        entrada_minima=_decimal(dados.get("minValue")),
        entrada_maxima=_decimal(dados.get("maxValue")),
        valor_financiado=_decimal(dados.get("financingValue")),
        prazo_selecionado=escolhida["quantity"],
        parcelas=sorted(parcelas, key=lambda p: p.prazo != escolhida["quantity"]),
        taxa_mensal=_decimal(escolhida.get("monthlyInterest")),
        seguros=seguros,
        tarifas=_tarifas(dados.get("customizations") or []),
        primeiro_vencimento=dados.get("dueDate"),
        tabela_comercial=_tabela(dados.get("commercialConditions") or []),
    )


def _parada_no_cliente(aviso: str) -> ResultadoSimulacao:
    if _RECUSA.search(aviso):
        return ResultadoSimulacao(status="reprovado", mensagem=aviso[:500])
    falha = ErroRobo(f"O BBC não aceitou os dados do cliente. Confira o motivo do banco. {o.NO_LEAD}")
    falha.mensagem_banco = aviso
    raise falha


def _parcelas(opcoes: list[dict[str, Any]]) -> list[OpcaoParcela]:
    return [
        OpcaoParcela(prazo=o["quantity"], valor=_decimal(o["value"]), situacao="avaliar")
        for o in opcoes
        if o.get("quantity") and o.get("value")
    ]


def _seguros(dados: dict[str, Any]) -> list[Seguro]:
    """O combo escolhido pelo banco (Básico, Essencial...) já vem somado nas parcelas."""
    escolhido = dados.get("selectedInsuranceOfferId")
    for oferta in dados.get("insuranceOffers") or []:
        if oferta.get("offerId") == escolhido and oferta.get("monthlyValue"):
            produtos = [p["title"] for p in oferta.get("products") or [] if p.get("selected") and p.get("title")]
            nome = f"Combo {oferta.get('title', escolhido)}" + (f": {' + '.join(produtos)}" if produtos else "")
            return [Seguro(nome=nome, parcela_mensal=_decimal(oferta["monthlyValue"]), total=_decimal(oferta["totalValue"]))]
    return []


def _tarifas(itens: list[dict[str, Any]]) -> list[Tarifa]:
    return [
        Tarifa(nome=item["title"], valor=_decimal(item["value"]))
        for item in itens
        if item.get("included") and item.get("value") and not _PRODUTO_DE_SEGURO.search(item.get("title", ""))
    ]


def _mensagem(seguros: list[Seguro], pedida: Decimal | None, usada: Decimal | None) -> str | None:
    partes = []
    if seguros:
        partes.append(f"Parcelas com {seguros[0].nome} incluído.")
    if pedida is not None and usada is not None and pedida != usada:
        partes.append(
            f"A entrada de {formatar_reais(pedida)} está fora da faixa do BBC; "
            f"a simulação usou {formatar_reais(usada)}."
        )
    return " ".join(partes) or None


def _veiculo(bens: list[dict[str, Any]]) -> str | None:
    if not bens:
        return None
    bem = bens[0]
    return " ".join(str(p) for p in (bem.get("brand"), bem.get("version"), bem.get("modelYear")) if p) or None


def _tabela(condicoes: list[dict[str, Any]]) -> str | None:
    for grupo in condicoes:
        for condicao in grupo.get("conditions") or []:
            if condicao.get("selected"):
                return f"{grupo.get('label')} - {condicao.get('label')}"
    return None


def _decimal(valor: Any) -> Decimal | None:
    return None if valor is None else Decimal(str(valor)).quantize(Decimal("0.01"))
