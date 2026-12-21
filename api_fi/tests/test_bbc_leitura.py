from decimal import Decimal

import pytest

from app.robos.bbc.leitura import ler_simulacao
from app.robos.versoes import indice_da_versao
from app.robos.modelos import ErroRobo


def _simulacao(**extra):
    dados = {
        "dueDate": "08/01/2027",
        "minValue": 13980,
        "maxValue": 62910,
        "sellValue": 69900,
        "downPaymentValue": 20000,
        "financingValue": 49900,
        "installments": [
            {"quantity": 12, "value": 5453.59, "monthlyInterest": 2.06, "selected": False},
            {"quantity": 48, "value": 1884.29, "monthlyInterest": 1.96, "selected": False},
            {"quantity": 60, "value": 1675.18, "monthlyInterest": 1.99, "selected": True},
        ],
        "selectedInsuranceOfferId": "BASIC",
        "insuranceOffers": [
            {"offerId": "ESSENTIAL", "title": "Essencial", "monthlyValue": 104.47, "totalValue": 6268.22, "products": []},
            {
                "offerId": "BASIC",
                "title": "Básico",
                "monthlyValue": 77.7,
                "totalValue": 4661.76,
                "products": [
                    {"title": "Seguro Prestamista", "selected": True},
                    {"title": "Pacote Assistência", "selected": True},
                ],
            },
        ],
        "customizations": [
            {"title": "Pacote assistência - 48 meses", "value": 999, "included": True},
            {"title": "Registro Gravames", "value": 321.63, "included": True},
            {"title": "Seguro - Plus", "value": 3268.45, "included": True},
            {"title": "Tarifa de Avaliação de Bem", "value": 790, "included": True},
            {"title": "Tarifa de Cadastro", "value": 1020, "included": True},
        ],
        "commercialConditions": [
            {"label": "Padrão", "conditions": [{"label": "Frota 0", "selected": True}, {"label": "Frota 1", "selected": False}]},
        ],
        "goods": [{"brand": "FORD", "version": "EcoSport - 0P - SE 1.5 12V Flex 5p Mec.", "modelYear": "2019"}],
    }
    dados.update(extra)
    return dados


def test_le_parcelas_com_o_prazo_escolhido_primeiro():
    resultado = ler_simulacao(_simulacao(), Decimal("20000"))

    assert resultado.status == "aprovado"
    assert [p.prazo for p in resultado.parcelas] == [60, 12, 48]
    assert resultado.parcelas[0].valor == Decimal("1675.18")
    assert resultado.prazo_selecionado == 60
    assert resultado.taxa_mensal == Decimal("1.99")
    assert resultado.taxa_anual == Decimal("26.68")
    assert resultado.cet_mensal is None and resultado.cet_anual is None
    assert resultado.entrada == Decimal("20000.00")
    assert resultado.entrada_minima == Decimal("13980.00")
    assert resultado.entrada_maxima == Decimal("62910.00")
    assert resultado.valor_financiado == Decimal("49900.00")
    assert resultado.primeiro_vencimento == "08/01/2027"
    assert resultado.veiculo == "FORD EcoSport - 0P - SE 1.5 12V Flex 5p Mec. 2019"
    assert resultado.tabela_comercial == "Padrão - Frota 0"


def test_seguro_do_combo_escolhido_e_tarifas_sem_seguro():
    resultado = ler_simulacao(_simulacao(), Decimal("20000"))

    assert len(resultado.seguros) == 1
    seguro = resultado.seguros[0]
    assert seguro.nome == "Combo Básico: Seguro Prestamista + Pacote Assistência"
    assert seguro.parcela_mensal == Decimal("77.70")
    assert seguro.total == Decimal("4661.76")
    assert [t.nome for t in resultado.tarifas] == ["Registro Gravames", "Tarifa de Avaliação de Bem", "Tarifa de Cadastro"]
    assert "Combo Básico" in resultado.mensagem


def test_avisa_quando_a_entrada_ficou_fora_da_faixa():
    resultado = ler_simulacao(_simulacao(downPaymentValue=13980), Decimal("5000"))

    assert "R$ 5.000,00" in resultado.mensagem
    assert "R$ 13.980,00" in resultado.mensagem


def test_sem_parcelas_e_erro():
    with pytest.raises(ErroRobo):
        ler_simulacao(_simulacao(installments=[]))


def test_cliente_negado_na_pre_analise_vira_reprovado():
    resultado = ler_simulacao({"aviso": "Crédito negado para este cliente."})

    assert resultado.status == "reprovado"
    assert "negado" in resultado.mensagem


def test_sem_oferta_para_o_cliente_e_recusa():
    resultado = ler_simulacao({"aviso": "Neste momento, não existem ofertas para este cliente."})

    assert resultado.status == "reprovado"
    assert "não existem ofertas" in resultado.mensagem


def test_sem_condicoes_comerciais_e_recusa():
    resultado = ler_simulacao({"aviso": "Não há condições comerciais para essa proposta"})

    assert resultado.status == "reprovado"
    assert "condições comerciais" in resultado.mensagem


def test_outro_aviso_no_cliente_e_erro_com_a_mensagem_do_banco():
    with pytest.raises(ErroRobo) as erro:
        ler_simulacao({"aviso": "CPF inválido."})

    assert erro.value.mensagem_banco == "CPF inválido."


@pytest.mark.parametrize(
    ("opcoes", "versao", "esperado"),
    [
        (["EcoSport SE 1.5 (2019)"], None, 0),
        (["Onix LT 1.0 (2020)", "Onix LTZ 1.0 (2020)"], None, None),
        (["Onix LT 1.0 (2020)", "Onix LTZ 1.0 (2020)"], "Onix LTZ 1.0 (2020)", 1),
        (["Onix LT 1.0 (2020)", "Onix LTZ 1.0 (2020)"], "ltz", 1),
    ],
)
def test_indice_da_versao(opcoes, versao, esperado):
    assert indice_da_versao(opcoes, versao) == esperado
