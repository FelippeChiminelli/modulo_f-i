from decimal import Decimal

import pytest

from app.robos.creditas.leitura import ler_ofertas
from app.robos.modelos import ErroRobo

TELA = """
Valor de venda R$80.900,00
Valor solicitado R$40.900,00
Valor da parcela R$1.715,14
Prazo 48 meses
Custo Efetivo Total (CET) 3,31%
Taxa mensal 2,56%
Valor total do financiamento R$47.046,00
Tarifa de cadastro R$1.599,00
Despesas de registro R$304,91
Tarifa de Avaliação de Garantia R$999,00
IOF R$1.495,84
Valor total do seguro R$1.747,25
Valor mínimo de R$ 19462
60x de R$1.560,12
48x de R$1.715,14 Taxa de 2.56% ao mês
36x de R$2.001,95
24x de R$2.604,24
Veículo: Nissan KICKS SV 1.6 16V FlexStar 5p Aut.
Entrada: R$ 40.000,00
Vencimento: 07/01/2027
"""


def test_le_parcelas_taxas_e_veiculo():
    resultado = ler_ofertas(TELA)

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "Nissan KICKS SV 1.6 16V FlexStar 5p Aut."
    assert resultado.valor_veiculo == Decimal("80900.00")
    assert resultado.entrada == Decimal("40000.00")
    assert resultado.entrada_minima == Decimal("19462")
    assert resultado.valor_liberado == Decimal("40900.00")
    assert resultado.valor_financiado == Decimal("47046.00")
    assert resultado.prazo_selecionado == 48
    assert [parcela.prazo for parcela in resultado.parcelas] == [48, 60, 36, 24]
    assert resultado.parcelas[0].valor == Decimal("1715.14")
    assert resultado.taxa_mensal == Decimal("2.56")
    assert resultado.cet_mensal == Decimal("3.31")
    assert (resultado.taxa_anual, resultado.cet_anual) == (Decimal("35.44"), Decimal("47.81"))
    assert resultado.primeiro_vencimento == "07/01/2027"
    assert [tarifa.nome for tarifa in resultado.tarifas] == [
        "Tarifa de cadastro",
        "Despesas de registro",
        "Tarifa de avaliação",
        "IOF",
        "Seguro prestamista",
    ]
    assert resultado.tarifas[0].valor == Decimal("1599.00")
    assert resultado.mensagem is None


def test_avisa_quando_simulou_com_a_entrada_minima():
    resultado = ler_ofertas(TELA + "Entrada pedida: R$ 7.000,00")

    assert resultado.entrada == Decimal("40000.00")
    assert resultado.mensagem == (
        "A entrada de R$ 7.000,00 está abaixo do mínimo da Creditas; a simulação usou R$ 40.000,00."
    )


def test_sem_aviso_quando_a_entrada_pedida_foi_usada():
    assert ler_ofertas(TELA + "Entrada pedida: R$ 40.000,00").mensagem is None


def test_recusa_sem_parcela():
    resultado = ler_ofertas("Proposta fora da política sem reanálise")
    assert resultado.status == "reprovado"


def test_cpf_recusado_na_primeira_etapa():
    resultado = ler_ofertas("CPF não alcançou os requisitos para o financiamento.")
    assert resultado.status == "reprovado"
    assert resultado.mensagem == "CPF não alcançou os requisitos para o financiamento."


def test_sem_parcela_e_sem_recusa_falha():
    with pytest.raises(ErroRobo):
        ler_ofertas("Simulação de financiamento")
