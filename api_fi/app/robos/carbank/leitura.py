"""Converte a simulação do Carbank (JSON do POST /api/v1/simulacao) em ResultadoSimulacao."""

import re
from decimal import Decimal
from typing import Any

from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Seguro, Tarifa
from app.robos.valores import ler_reais

_PRAZO_MODAL = re.compile(r"(\d{1,3})\s*X\s*R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_VENCIMENTO = re.compile(r"Vencimento da 1ª parcela em\s*(\d{2}/\d{2}/\d{4})", re.IGNORECASE)
_PRE_APROVADO = "Crédito pré-aprovado pelo Aprova+ do Carbank."
_EM_ANALISE = "Sujeito à análise de crédito no Aprova+ do Carbank: as parcelas não são uma aprovação."
_TROCA_SEMPRE = "O Carbank também oferece o Troca Sempre (parcelas menores com residual), que não foi simulado."
_TARIFAS = (
    ("Tarifa de cadastro", "ValorTAC"),
    ("Tarifa de avaliação do bem", "ValorTarifaAvaliacao"),
    ("Registro de contrato", "ValorSircof"),
)


def ler_simulacao(dados: dict[str, Any], texto_prazos: str = "", texto_tela: str = "") -> ResultadoSimulacao:
    """`texto_prazos`: modal "+ prazos" do Convencional. `texto_tela`: página do resultado."""
    prazo = _inteiro(dados.get("QuantidadeParcelas"))
    valor_pmt = _decimal(dados.get("ValorParcela"))
    if not prazo or valor_pmt is None:
        raise PortalIndisponivel("O Carbank não devolveu a parcela da simulação")
    seguros = _seguros(dados)
    pre_aprovado = bool(dados.get("FlagPreAprovado"))
    situacao = "aprovado" if pre_aprovado else "avaliar"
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

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=_mensagem(dados, pre_aprovado),
        veiculo=_texto(dados.get("NomeVeiculo")),
        valor_veiculo=valor_veiculo,
        entrada=entrada,
        valor_financiado=valor_veiculo - entrada if valor_veiculo is not None and entrada is not None else None,
        prazo_selecionado=prazo,
        parcelas=parcelas,
        taxa_mensal=_decimal(dados.get("TaxaClienteMes")),
        taxa_anual=_decimal(dados.get("TaxaClienteAno")),
        cet_anual=_decimal(dados.get("PercentualCET")),
        seguros=seguros,
        tarifas=_tarifas(dados),
        primeiro_vencimento=_vencimento(texto_tela),
        tabela_comercial=_tabela(dados),
    )


def _mensagem(dados: dict[str, Any], pre_aprovado: bool) -> str:
    partes = [_PRE_APROVADO if pre_aprovado else _EM_ANALISE]
    regua = dados.get("Regua") or {}
    minima = _decimal(regua.get("ValorCreditoPreAprovado"))
    if not pre_aprovado and minima:
        partes.append(f"Com entrada a partir de {minima:g}% o crédito fica pré-aprovado.")
    motivo = _texto(dados.get("MensagemErroPreAprovado"))
    if motivo:
        partes.append(motivo)
    pacote = _texto(dados.get("NomePacote"))
    if pacote:
        partes.append(f"Parcela com os seguros do pacote {pacote}.")
    partes.append(_TROCA_SEMPRE)
    return " ".join(partes)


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


def _decimal(valor: Any) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        return Decimal(str(valor))
    except ArithmeticError:
        return None


def _inteiro(valor: Any) -> int | None:
    numero = _decimal(valor)
    return int(numero) if numero is not None else None


def _texto(valor: Any) -> str | None:
    texto = " ".join(str(valor).split()) if valor is not None else ""
    return texto or None
