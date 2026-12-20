"""Converte a simulação do Carbank (JSON do POST /api/v1/simulacao) em ResultadoSimulacao."""

import re
from decimal import Decimal
from typing import Any

from app.robos.carbank.regua import entrada_minima_da_regua, faixa_da_regua, inicio_da_faixa
from app.robos.json_portal import decimal_ou_none as _decimal
from app.robos.json_portal import inteiro_ou_none as _inteiro
from app.robos.json_portal import texto_ou_none as _texto
from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Seguro, Tarifa
from app.robos.valores import anual_composta, formatar_reais, ler_reais

_PRAZO_MODAL = re.compile(r"(\d{1,3})\s*X\s*R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_TAXA_DO_PRAZO = re.compile(r"(\d{1,3})\s*X\s*R\$\s*[\d.]+,\d{2}\s+(\d+(?:[.,]\d+)?)\s*%", re.IGNORECASE)
_VENCIMENTO = re.compile(r"Vencimento da 1ª parcela em\s*(\d{2}/\d{2}/\d{4})", re.IGNORECASE)
_PRE_APROVADO = "Crédito pré-aprovado pelo Aprova+ do Carbank."
_EM_ANALISE = "Sujeito à análise de crédito no Aprova+ do Carbank: as parcelas não são uma aprovação."
_BAIXA = "A régua do Aprova+ do Carbank indica baixa probabilidade de aprovação com esta entrada."
_TROCA_SEMPRE = "O Carbank também oferece o Troca Sempre (parcelas menores com residual), que não foi simulado."
_COR_DA_FAIXA = {"baixa": "cinza", "sujeito": "laranja", "pre_aprovado": "azul"}
_TARIFAS = (
    ("Tarifa de cadastro", "ValorTAC"),
    ("Tarifa de avaliação do bem", "ValorTarifaAvaliacao"),
    ("Registro de contrato", "ValorSircof"),
)


def ler_simulacao(
    dados: dict[str, Any],
    texto_prazos: str = "",
    texto_tela: str = "",
    entrada_pedida: Decimal | None = None,
) -> ResultadoSimulacao:
    """`texto_prazos`: modal "+ prazos" do Convencional. `texto_tela`: página do resultado."""
    prazo = _inteiro(dados.get("QuantidadeParcelas"))
    valor_pmt = _decimal(dados.get("ValorParcela"))
    if not prazo or valor_pmt is None:
        raise PortalIndisponivel("O Carbank não devolveu a parcela da simulação")
    seguros = _seguros(dados)
    faixa = faixa_da_regua(dados) or ("pre_aprovado" if dados.get("FlagPreAprovado") else "sujeito")
    situacao = "aprovado" if faixa == "pre_aprovado" else "avaliar"
    # A parcela da tela soma a do financiamento às dos seguros do pacote da loja.
    parcela = valor_pmt + sum((s.parcela_mensal for s in seguros), Decimal(0))
    codigo_tabela = _texto(dados.get("CodigoTabela"))
    # O modal só vale se for do plano calculado: outro cartão (Troca Sempre) teria outros valores.
    if codigo_tabela and codigo_tabela not in texto_prazos:
        texto_prazos = ""
    parcelas = _parcelas_do_modal(texto_prazos, situacao) or [OpcaoParcela(prazo=prazo, valor=parcela, situacao=situacao)]
    parcelas.sort(key=lambda p: p.prazo != prazo)
    valor_veiculo = _decimal(dados.get("ValorPrincipal"))
    entrada = _decimal(dados.get("ValorEntrada"))
    taxa_mensal, taxa_anual = _taxas(dados, texto_prazos, prazo)

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=_mensagem(dados, faixa, entrada_pedida, entrada),
        veiculo=_texto(dados.get("NomeVeiculo")),
        valor_veiculo=valor_veiculo,
        entrada=entrada,
        entrada_minima=entrada_minima_da_regua(dados),
        valor_financiado=valor_veiculo - entrada if valor_veiculo is not None and entrada is not None else None,
        prazo_selecionado=prazo,
        parcelas=parcelas,
        taxa_mensal=taxa_mensal,
        taxa_anual=taxa_anual,
        cet_anual=_decimal(dados.get("PercentualCET")),
        seguros=seguros,
        tarifas=_tarifas(dados),
        primeiro_vencimento=_vencimento(texto_tela),
        tabela_comercial=_tabela(dados),
    )


def _mensagem(dados: dict[str, Any], faixa: str, entrada_pedida: Decimal | None, entrada: Decimal | None) -> str:
    partes = [_PRE_APROVADO if faixa == "pre_aprovado" else _BAIXA if faixa == "baixa" else _EM_ANALISE]
    if entrada_pedida is not None and entrada is not None and entrada_pedida != entrada:
        partes.append(
            f"A entrada de {formatar_reais(entrada_pedida)} ficou na faixa cinza da régua do Carbank; "
            f"a simulação usou {formatar_reais(entrada)}, na faixa laranja."
        )
    partes.extend(_avisos_da_regua(dados, faixa))
    motivo = _texto(dados.get("MensagemErroPreAprovado"))
    if motivo:
        partes.append(motivo)
    pacote = _texto(dados.get("NomePacote"))
    if pacote:
        partes.append(f"Parcela com os seguros do pacote {pacote}.")
    partes.append(_TROCA_SEMPRE)
    cor = _COR_DA_FAIXA.get(faixa)
    if cor:
        partes.append(f"A entrada apresentada no card está na régua {cor}.")
    return " ".join(partes)


def _avisos_da_regua(dados: dict[str, Any], faixa: str) -> list[str]:
    if faixa == "pre_aprovado":
        return []
    avisos = []
    valor = _decimal(dados.get("ValorPrincipal"))
    sujeito = inicio_da_faixa(dados, "sujeito")
    pre = inicio_da_faixa(dados, "pre_aprovado")
    if faixa == "baixa" and sujeito and valor:
        avisos.append(f"Com entrada a partir de {sujeito:g}% ({formatar_reais(_reais(valor, sujeito))}) a régua passa para sujeito à análise.")
    if faixa != "pre_aprovado" and pre and pre < 100 and valor:
        avisos.append(f"Com entrada a partir de {pre:g}% ({formatar_reais(_reais(valor, pre))}) o crédito fica pré-aprovado.")
    return avisos


def _reais(valor: Decimal, percentual: Decimal) -> Decimal:
    return (valor * percentual / Decimal(100)).quantize(Decimal("0.01"))


def _taxas(dados: dict[str, Any], texto_prazos: str, prazo: int) -> tuple[Decimal | None, Decimal | None]:
    """A taxa do prazo escolhido vem do modal, que é o recálculo da faixa laranja."""
    do_json = _decimal(dados.get("TaxaClienteMes"))
    anual = _decimal(dados.get("TaxaClienteAno"))
    do_modal = _taxa_do_prazo(texto_prazos, prazo)
    if do_modal is None:
        return do_json, anual
    if do_json is not None and do_modal == do_json:
        return do_json, anual
    return do_modal, anual_composta(do_modal)


def _taxa_do_prazo(texto: str, prazo: int) -> Decimal | None:
    for achado in _TAXA_DO_PRAZO.finditer(" ".join(texto.split())):
        if int(achado.group(1)) == prazo:
            return Decimal(achado.group(2).replace(",", "."))
    return None


def _parcelas_do_modal(texto: str, situacao: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PRAZO_MODAL.finditer(" ".join(texto.split())):
        valor = ler_reais(achado.group(2))
        if valor is not None:
            prazo = int(achado.group(1))
            vistas.setdefault(prazo, OpcaoParcela(prazo=prazo, valor=valor, situacao=situacao))
    return sorted(vistas.values(), key=lambda p: p.prazo)


def _seguros(dados: dict[str, Any]) -> list[Seguro]:
    seguros = []
    for agregado in dados.get("Agregados") or []:
        for item in agregado.get("Itens") or []:
            grupo, plano = _texto(agregado.get("Nome")), _texto(item.get("NomeAgregadoItem"))
            nome = f"{grupo} ({plano})" if grupo and plano else grupo or plano
            parcela, total = _decimal(item.get("ValorParcela")), _decimal(item.get("Valor"))
            if nome and parcela is not None and total is not None:
                seguros.append(Seguro(nome=nome, parcela_mensal=parcela, total=total))
    return seguros


def _tarifas(dados: dict[str, Any]) -> list[Tarifa]:
    tarifas = []
    for nome, chave in _TARIFAS:
        valor = _decimal(dados.get(chave))
        if valor:
            tarifas.append(Tarifa(nome=nome, valor=valor))
    return tarifas


def _tabela(dados: dict[str, Any]) -> str | None:
    partes = [_texto(dados.get("CodigoTabela")), _texto(dados.get("NomeTabela"))]
    return " - ".join(p for p in partes if p) or None


def _vencimento(texto: str) -> str | None:
    achado = _VENCIMENTO.search(" ".join(texto.split()))
    return achado.group(1) if achado else None
