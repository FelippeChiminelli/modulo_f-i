"""Converte a resposta de /simulation/details do Omni+ em ResultadoSimulacao."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.robos.modelos import OpcaoParcela, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao, Tarifa
from app.robos.valores import formatar_reais

_BRASILIA = timezone(timedelta(hours=-3))
_TARIFAS = (("tc", "Tarifa de cadastro"), ("ta", "Tarifa de avaliação"), ("inspectionExpense", "Vistoria"))


def ler_simulacao(dados: dict[str, Any], pedido: PedidoSimulacao) -> ResultadoSimulacao:
    if "recusa" in dados:
        return ResultadoSimulacao(status="reprovado", mensagem=dados["recusa"][:500])
    detalhes = dados["simulacao"].get("paymentDetails") or {}
    prazos = [t for t in detalhes.get("termsOfPayment") or [] if t.get("period") and t.get("amount")]
    if not prazos:
        raise PortalIndisponivel("O Omni não mostrou as parcelas")
    escolhido = next((t for t in prazos if t["period"] == dados.get("prazo")), prazos[0])
    entrada = _decimal(detalhes.get("downPayment"))
    veiculo = dados.get("veiculo") or {}
    valor_veiculo = _decimal(veiculo.get("quotation") or veiculo.get("value"))

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=_mensagem(dados["simulacao"], pedido, entrada, valor_veiculo),
        veiculo=_veiculo(veiculo),
        valor_veiculo=valor_veiculo,
        entrada=entrada,
        entrada_minima=_decimal(detalhes.get("minDownPaymentAmount")),
        entrada_maxima=_decimal(detalhes.get("maxDownPaymentAmount")),
        valor_financiado=_decimal(detalhes.get("net")),
        prazo_selecionado=escolhido["period"],
        parcelas=[
            OpcaoParcela(prazo=t["period"], valor=_decimal(t["amount"]), situacao="avaliar")
            for t in sorted(prazos, key=lambda t: t["period"] != escolhido["period"])
        ],
        taxa_mensal=_decimal(escolhido.get("interest")),
        taxa_anual=_decimal(escolhido.get("interestYearly")),
        cet_mensal=_decimal(escolhido.get("monthlyCet")),
        cet_anual=_decimal(escolhido.get("yearlyCet")),
        tarifas=_tarifas(detalhes, escolhido),
        primeiro_vencimento=_data(dados.get("vencimento")),
        retorno=f"R{detalhes['returnFee']}" if detalhes.get("returnFee") is not None else None,
    )


def _mensagem(
    simulacao: dict[str, Any], pedido: PedidoSimulacao, entrada: Decimal | None, valor_veiculo: Decimal | None
) -> str | None:
    partes = []
    chance = (simulacao.get("message") or {}).get("description")
    if chance:
        partes.append(chance.strip().rstrip(".") + ".")
    if valor_veiculo is not None and valor_veiculo != pedido.valor_veiculo:
        partes.append(f"O Omni simula pelo valor de cotação da placa ({formatar_reais(valor_veiculo)}).")
    if pedido.entrada is not None and entrada is not None and pedido.entrada != entrada:
        partes.append(
            f"A entrada de {formatar_reais(pedido.entrada)} está fora da faixa do Omni; "
            f"a simulação usou {formatar_reais(entrada)}."
        )
    partes.append("Parcelas com o seguro e as assistências que o Omni inclui por padrão.")
    return " ".join(partes)


def _veiculo(veiculo: dict[str, Any]) -> str | None:
    partes = [
        (veiculo.get("brand") or {}).get("description"),
        (veiculo.get("model") or {}).get("description"),
        veiculo.get("versionDescription"),
        veiculo.get("modelYear"),
    ]
    return " ".join(str(p) for p in partes if p) or None


def _tarifas(detalhes: dict[str, Any], escolhido: dict[str, Any]) -> list[Tarifa]:
    adicionais = detalhes.get("additionalValues") or {}
    impostos = adicionais.get("taxes") or {}
    itens = [(nome, impostos.get(chave)) for chave, nome in _TARIFAS]
    itens += [("Registro de contrato", adicionais.get("register")), ("IOF", escolhido.get("iof"))]
    return [Tarifa(nome=nome, valor=_decimal(valor)) for nome, valor in itens if valor]


def _data(milissegundos: Any) -> str | None:
    if not isinstance(milissegundos, (int, float)):
        return None
    return datetime.fromtimestamp(milissegundos / 1000, _BRASILIA).strftime("%d/%m/%Y")


def _decimal(valor: Any) -> Decimal | None:
    return None if valor is None else Decimal(str(valor)).quantize(Decimal("0.01"))
