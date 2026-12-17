"""Converte o retorno do Farol Turbo do Safra (POST /simulacao/ProcessamentoFarolTurbo) em ResultadoSimulacao.

Cada prazo vem calculado em `executarCalculoPricingResponse` e classificado por faixa de entrada
em `condicoesFarol`: farol 1 é "menor chance", 3 "boa chance" e 4 "maior chance de aprovação".
"""

import re
from decimal import Decimal
from typing import Any

from app.robos.json_portal import decimal_ou_none, inteiro_ou_none, texto_ou_none
from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Seguro, Tarifa
from app.robos.orientacao import seguros_incluidos
from app.robos.valores import formatar_reais

FAROL_BOA_CHANCE = 3
_SFR = re.compile(r"\bSFR\s+(R\d+)\b")
_TARIFAS = (
    ("Tarifa de cadastro", "valorTC"),
    ("Tarifa de avaliação do bem", "valorTA"),
    ("Registro de contrato", "valorRegistro"),
)


def ler_simulacao(
    dados: dict[str, Any], veiculo: dict[str, Any], valor_veiculo: Decimal, entrada: Decimal | None, texto_tela: str = ""
) -> ResultadoSimulacao:
    """`veiculo`: item escolhido de /Veiculo/ObterDadosVeiculo. `texto_tela`: página do resultado."""
    calculos = sorted(
        (c for c in dados.get("executarCalculoPricingResponse") or [] if _parcela(c) is not None),
        key=lambda c: inteiro_ou_none(c.get("prazo")) or 0,
    )
    if not calculos:
        raise PortalIndisponivel("O Safra não devolveu as parcelas da simulação")
    pedida = entrada or Decimal(0)
    entrada = _entrada_usada(dados) or pedida
    farois = {inteiro_ou_none(f.get("prazo")): f.get("condicoes") or [] for f in dados.get("condicoesFarol") or []}
    escolhido = calculos[-1]
    prazo = inteiro_ou_none(escolhido.get("prazo"))
    minima, maxima = _faixa_da_entrada(dados, prazo)
    parcelas = [
        OpcaoParcela(prazo=inteiro_ou_none(c.get("prazo")), valor=_parcela(c), situacao=_situacao(farois, c, entrada))
        for c in calculos
    ]
    parcelas.sort(key=lambda p: p.prazo != prazo)
    seguros = _seguros(dados, escolhido)
    financiado = decimal_ou_none(escolhido.get("valorFinanciado"))
    mensagem = _mensagem(parcelas[0].situacao, farois.get(prazo, []), prazo, seguros)

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=" ".join(p for p in (_nota_entrada(pedida, entrada, minima, maxima), mensagem) if p),
        veiculo=_veiculo(veiculo),
        valor_veiculo=valor_veiculo,
        entrada=entrada,
        entrada_minima=minima,
        entrada_maxima=maxima,
        valor_liberado=valor_veiculo - entrada,
        valor_financiado=financiado.quantize(Decimal("0.01")) if financiado else valor_veiculo - entrada,
        prazo_selecionado=prazo,
        parcelas=parcelas,
        taxa_mensal=decimal_ou_none(escolhido.get("taxaEfetiva")),
        taxa_anual=decimal_ou_none(escolhido.get("taxaNetAno")),
        cet_mensal=decimal_ou_none(escolhido.get("taxaCetMes")),
        cet_anual=decimal_ou_none(escolhido.get("taxaCetAno")),
        seguros=seguros,
        tarifas=_tarifas(escolhido),
        primeiro_vencimento=_vencimento(escolhido),
        tabela_comercial=_tabela(dados),
        retorno=_retorno(texto_tela),
    )


def farol_da_entrada(condicoes: list[dict[str, Any]], entrada: Decimal) -> int | None:
    for condicao in condicoes:
        minima = decimal_ou_none(condicao.get("entradaMinima")) or Decimal(0)
        maxima = decimal_ou_none(condicao.get("entradaMaxima"))
        if entrada >= minima and (maxima is None or entrada <= maxima):
            return inteiro_ou_none(condicao.get("farol"))
    return None


def _situacao(farois: dict, calculo: dict[str, Any], entrada: Decimal) -> str:
    farol = farol_da_entrada(farois.get(inteiro_ou_none(calculo.get("prazo")), []), entrada)
    if farol is None:
        return "desconhecida"
    return "aprovado" if farol >= FAROL_BOA_CHANCE else "avaliar"


def _entrada_usada(dados: dict[str, Any]) -> Decimal | None:
    """Fora da faixa, o Safra troca a entrada pedida (valorEntradaDesejado) pela que ele sugere."""
    valores = ((dados.get("simulacaoFinanciamento") or {}).get("detalhes") or {}).get("valores") or {}
    usada = decimal_ou_none(valores.get("valorEntrada"))
    return usada.quantize(Decimal("0.01")) if usada else None


def _faixa_da_entrada(dados: dict[str, Any], prazo: int | None) -> tuple[Decimal | None, Decimal | None]:
    farol = next((f for f in dados.get("condicoesFarol") or [] if inteiro_ou_none(f.get("prazo")) == prazo), {})
    return decimal_ou_none(farol.get("entradaMinimaSlider")), decimal_ou_none(farol.get("entradaMaximaSlider"))


def _nota_entrada(pedida: Decimal, usada: Decimal, minima: Decimal | None, maxima: Decimal | None) -> str | None:
    if pedida == usada:
        return None
    if minima is not None and pedida < minima:
        motivo = f"abaixo do mínimo de {formatar_reais(minima)}"
    elif maxima is not None and pedida > maxima:
        motivo = f"acima do máximo de {formatar_reais(maxima)}"
    else:
        motivo = "fora da faixa aceita"
    return f"A entrada de {formatar_reais(pedida)} ficou {motivo} do Safra; a simulação usou {formatar_reais(usada)}."


def _mensagem(situacao: str, condicoes: list[dict[str, Any]], prazo: int, seguros: list[Seguro]) -> str:
    if situacao == "aprovado":
        partes = ["Pré-analisado pelo Safra com boa chance de aprovação."]
    else:
        partes = ["Pré-analisado pelo Safra com menor chance de aprovação: as parcelas são sujeitas à análise."]
        minima = _entrada_boa_chance(condicoes)
        if minima:
            partes.append(f"Com entrada a partir de {formatar_reais(minima)} ({prazo}x) a chance fica boa.")
    partes.append(seguros_incluidos([seguro.nome for seguro in seguros]))
    return " ".join(p for p in partes if p)


def _entrada_boa_chance(condicoes: list[dict[str, Any]]) -> Decimal | None:
    minimas = [
        decimal_ou_none(c.get("entradaMinima"))
        for c in condicoes
        if (inteiro_ou_none(c.get("farol")) or 0) >= FAROL_BOA_CHANCE
    ]
    minimas = [m for m in minimas if m is not None]
    return min(minimas) if minimas else None


def _parcela(calculo: dict[str, Any]) -> Decimal | None:
    fluxo = calculo.get("fluxo") or [{}]
    valor = decimal_ou_none(fluxo[0].get("valor"))
    return valor.quantize(Decimal("0.01")) if valor is not None else None


def _seguros(dados: dict[str, Any], calculo: dict[str, Any]) -> list[Seguro]:
    nomes = {s.get("idSeguro"): texto_ou_none(s.get("descricao")) for s in dados.get("segurosPrestamista") or []}
    financiado = decimal_ou_none(calculo.get("valorFinanciado"))
    parcela = _parcela(calculo)
    seguros = []
    for item in calculo.get("segurosIndividualizados") or []:
        total = decimal_ou_none(item.get("valor"))
        if not total or not financiado or parcela is None:
            continue
        # O seguro entra no valor financiado: a parte dele na parcela é proporcional.
        mensal = (parcela * total / financiado).quantize(Decimal("0.01"))
        nome = nomes.get(item.get("id")) or "Seguro prestamista"
        seguros.append(Seguro(nome=nome, parcela_mensal=mensal, total=total.quantize(Decimal("0.01"))))
    return seguros


def _tarifas(calculo: dict[str, Any]) -> list[Tarifa]:
    itens = [(nome, decimal_ou_none(calculo.get(chave))) for nome, chave in _TARIFAS]
    iof = sum((decimal_ou_none(calculo.get(c)) or Decimal(0) for c in ("valorIof", "valorIofAdicional")), Decimal(0))
    itens.append(("IOF", iof))
    return [Tarifa(nome=nome, valor=valor.quantize(Decimal("0.01"))) for nome, valor in itens if valor]


def _veiculo(veiculo: dict[str, Any]) -> str | None:
    partes = [veiculo.get("marca"), veiculo.get("modelo"), veiculo.get("descricao"), veiculo.get("anoModelo")]
    return texto_ou_none(" ".join(str(p) for p in partes if p))


def _vencimento(calculo: dict[str, Any]) -> str | None:
    data = str(((calculo.get("fluxo") or [{}])[0]).get("dataVencimento") or "")[:10]
    return "/".join(reversed(data.split("-"))) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", data) else None


def _tabela(dados: dict[str, Any]) -> str | None:
    tabela = ((dados.get("simulacaoFinanciamento") or {}).get("detalhes") or {}).get("tabela") or {}
    partes = [texto_ou_none(tabela.get("idTabela")), texto_ou_none(tabela.get("descricao"))]
    return " - ".join(p for p in partes if p) or None


def _retorno(texto: str) -> str | None:
    achado = _SFR.search(" ".join(texto.split()))
    return achado.group(1) if achado else None
