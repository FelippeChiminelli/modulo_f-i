from decimal import Decimal

import pytest

from app.robos.modelos import ErroRobo, PedidoSimulacao
from app.robos.omni.formulario import _placa_recusada, segue_no_valor, simulacao_ja_pronta
from app.robos.omni.leitura import ler_simulacao
from app.robos.omni.respostas import api_escutada, eh_analise_pendente

PEDIDO = PedidoSimulacao(cpf="00000000000", placa="ABC1D23", valor_veiculo=Decimal("102900"), entrada=Decimal("30000"))


def _prazo(periodo, parcela, iof):
    return {"period": periodo, "amount": parcela, "interest": 3.05, "interestYearly": 43.41,
            "monthlyCet": 4.09, "yearlyCet": 61.85, "iof": iof, "allowed": False}


SIMULACAO = {
    "message": {"type": "HIGH_APPROVAL_CHANCE", "description": "Essa proposta tem alta chance de aprovação."},
    "paymentDetails": {
        "downPayment": 30000.0, "net": 71656.0, "minDownPaymentAmount": 0.0, "maxDownPaymentAmount": 99656.0,
        "returnFee": 0,
        "additionalValues": {"register": 308.41, "taxes": {"tc": 2700.0, "ta": 653.0, "tac": 0.0, "inspectionExpense": 963.0}},
        "termsOfPayment": [_prazo(60, 3141.84, 2444.16), _prazo(48, 3435.29, 2399.31), _prazo(12, 8703.18, 1500.0)],
    },
}
VEICULO = {"quotation": 101656, "modelYear": 2024, "versionDescription": "200 1.0 TSI AT6 E",
           "brand": {"description": "VOLKSWAGEN"}, "model": {"description": "T-CROSS"}}
DADOS = {"simulacao": SIMULACAO, "veiculo": VEICULO, "prazo": 48, "vencimento": 1799550000000}


def test_le_simulacao_do_prazo_selecionado():
    resultado = ler_simulacao(DADOS, PEDIDO)

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "VOLKSWAGEN T-CROSS 200 1.0 TSI AT6 E 2024"
    assert resultado.valor_veiculo == Decimal("101656.00")
    assert resultado.entrada == Decimal("30000.00")
    assert resultado.entrada_maxima == Decimal("99656.00")
    assert resultado.valor_financiado == Decimal("71656.00")
    assert resultado.prazo_selecionado == 48
    assert [p.prazo for p in resultado.parcelas] == [48, 60, 12]
    assert resultado.cet_anual == Decimal("61.85")
    assert resultado.primeiro_vencimento == "10/01/2027"
    assert resultado.retorno == "R0"
    tarifas = {t.nome: t.valor for t in resultado.tarifas}
    assert tarifas["Tarifa de cadastro"] == Decimal("2700.00")
    assert tarifas["IOF"] == Decimal("2399.31")
    assert "tac" not in str(tarifas).lower()


def test_avisa_valor_de_cotacao_e_entrada_fora_da_faixa():
    pedido = PEDIDO.model_copy(update={"entrada": Decimal("120000")})
    dados = {**DADOS, "simulacao": {**SIMULACAO, "paymentDetails": {**SIMULACAO["paymentDetails"], "downPayment": 99656.0}}}

    mensagem = ler_simulacao(dados, pedido).mensagem

    assert "valor de cotação da placa (R$ 101.656,00)" in mensagem
    assert "a simulação usou R$ 99.656,00" in mensagem


def test_prazo_desconhecido_usa_o_primeiro():
    assert ler_simulacao({**DADOS, "prazo": None}, PEDIDO).prazo_selecionado == 60


def test_recusa_na_analise_vira_reprovado():
    resultado = ler_simulacao({"recusa": "Cliente não aprovado."}, PEDIDO)

    assert resultado.status == "reprovado"
    assert resultado.mensagem == "Cliente não aprovado."


def test_sem_parcelas_gera_erro():
    dados = {**DADOS, "simulacao": {"paymentDetails": {"termsOfPayment": []}}}
    with pytest.raises(ErroRobo, match="parcelas"):
        ler_simulacao(dados, PEDIDO)


def test_post_de_simulacao_entra_mesmo_fora_de_details():
    assert api_escutada("https://omni/api/simulation/calculate", "POST") == "/simulation/details"
    assert api_escutada("https://omni/api/simulation/details", "POST") == "/simulation/details"
    assert api_escutada("https://omni/api/simulations", "POST") == "/simulation/details"
    assert api_escutada("https://omni/api/simulation/details", "OPTIONS") is None
    assert api_escutada("https://omni/api/vehicle/plate-decoding", "GET") == "/vehicle/plate-decoding"


def test_analise_pendente_nao_e_queda_do_portal():
    texto = (
        "Análise pendente A análise do cliente ainda não foi concluída. "
        "Por favor, tente novamente. Tentar novamente Cancelar"
    )

    assert eh_analise_pendente(texto) is True
    assert eh_analise_pendente("O Omni não passou da consulta do CPF.") is False


def test_proposta_com_simulacao_nao_recebe_outro_continuar():
    assert segue_no_valor("https://omni/valor-veiculo", False) is True
    assert segue_no_valor("https://omni/valor-veiculo", True) is False
    assert segue_no_valor("https://omni/proposta", False) is False
    assert segue_no_valor("https://omni/outra", False, True) is True
    assert segue_no_valor("https://omni/valor-veiculo", True, True) is False
    assert simulacao_ja_pronta(True, False, False) is True
    assert simulacao_ja_pronta(True, True, True) is True
    assert simulacao_ja_pronta(True, False, True) is False
    assert simulacao_ja_pronta(False, True, False) is False


def test_utilitario_de_carga_explica_o_tipo_de_produto():
    falha = _placa_recusada({"validationStatus": "PRODUCT_MISMATCH", "messages": ["Garantia principal não pertence"]})

    assert "outro tipo de produto" in falha.mensagem_banco
