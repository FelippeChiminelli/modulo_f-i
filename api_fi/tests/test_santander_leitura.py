from decimal import Decimal

import pytest

from app.robos.modelos import ErroRobo
from app.robos.datas import digitos_nascimento
from app.robos.santander.leitura import (
    abaixo_do_minimo,
    entrada_na_faixa,
    ler_ofertas,
    minimo_no_texto,
    nome_do_veiculo,
    nota_da_entrada,
)
from app.robos.valores import zeros_faltantes

VEICULO = (
    "Marca Nissan Estado do veículo Usado Modelo "
    "KICKS SV 1.6 16V FLEXSTAR 5P AUT. Diferencial Blindado"
)
OFERTAS = (
    "Entrada R$ 0,00 Valor financiado R$ 70.000,00 Frota R3 "
    "Tarifa de cadastro R$ 0,00 Registro de contrato R$ 304,91 "
    "Tarifa de avaliação do bem R$ 849,00 IOF R$ 2.631,81 "
    "Taxa de juros mensais 2,53% Taxa de juros anual 35,01% "
    "CET mensal 3,20% CET anual 46,73% "
    "Total 60x de R$ 2.662,81 "
    "60x de R$ 2.662,81 48x de R$ 2.786,43 36x de R$ 3.325,97 "
    "24x de R$ 4.460,79 12x de R$ 7.878,32"
)


def test_le_parcelas_taxas_e_tarifas():
    resultado = ler_ofertas(OFERTAS, "Nissan KICKS", "01/01/2027")

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "Nissan KICKS"
    assert resultado.entrada == Decimal("0.00")
    assert resultado.valor_financiado == Decimal("70000.00")
    assert resultado.prazo_selecionado == 60
    assert resultado.taxa_mensal == Decimal("2.53")
    assert resultado.taxa_anual == Decimal("35.01")
    assert resultado.cet_mensal == Decimal("3.20")
    assert resultado.cet_anual == Decimal("46.73")
    assert resultado.primeiro_vencimento == "01/01/2027"
    assert resultado.tabela_comercial == "Frota R3"
    assert [p.prazo for p in resultado.parcelas] == [60, 48, 36, 24, 12]
    assert resultado.parcelas[0].valor == Decimal("2662.81")
    assert resultado.entrada_minima is None


def test_le_a_entrada_minima_do_slider():
    texto = f"Padrão Flex Entrada R$ 20.000,00 Valor mínimo: R$ 9.990,00 Entrada recomendada: R$ 19.980,00 {OFERTAS}"

    resultado = ler_ofertas(texto)

    assert resultado.entrada == Decimal("20000.00")
    assert resultado.entrada_minima == Decimal("9990.00")
    assert resultado.entrada_maxima is None
    assert {t.nome: t.valor for t in resultado.tarifas}["IOF"] == Decimal("2631.81")


def test_nome_do_veiculo_junta_marca_e_modelo():
    assert nome_do_veiculo(VEICULO) == "Nissan KICKS SV 1.6 16V FLEXSTAR 5P AUT."


def test_nascimento_iso_vira_digitos_da_mascara():
    assert digitos_nascimento("1997-02-11") == "11021997"


def test_nascimento_invalido():
    with pytest.raises(ErroRobo):
        digitos_nascimento("1997")


def test_zeros_que_a_mascara_engoliu():
    assert zeros_faltantes(Decimal("400.00"), Decimal("40000")) == 2
    assert zeros_faltantes(Decimal("70000"), Decimal("70000")) == 0
    assert zeros_faltantes(Decimal("450"), Decimal("40000")) == 0


def test_sem_parcela_avisa():
    with pytest.raises(ErroRobo):
        ler_ofertas("Simulação sem números")


def test_entrada_abaixo_do_minimo_abre_no_minimo():
    texto = "Valor mínimo: R$ 9.897,00 Entrada R$ 0,01"

    assert minimo_no_texto(texto) == Decimal("9897.00")
    assert entrada_na_faixa(Decimal("1000"), Decimal("9897")) == Decimal("9897")
    assert entrada_na_faixa(Decimal("10000"), Decimal("9897")) == Decimal("10000")
    assert abaixo_do_minimo("Valor menor que a entrada mínima permitida") is True
    assert abaixo_do_minimo("Valor acima do permitido") is False
    assert nota_da_entrada(Decimal("1000"), Decimal("9897")) == (
        "A entrada de R$ 1.000,00 ficou abaixo do mínimo do Santander; a simulação usou R$ 9.897,00."
    )
    assert nota_da_entrada(Decimal("10000"), Decimal("9897")) == "O Santander manteve a entrada em R$ 9.897,00."
    assert nota_da_entrada(Decimal("10000"), Decimal("10000")) is None


def test_sem_oferta_e_recusa():
    resultado = ler_ofertas("Simulação Não encontramos ofertas Saiba mais")

    assert resultado.status == "reprovado"
    assert "Não encontramos ofertas" in (resultado.mensagem or "")
