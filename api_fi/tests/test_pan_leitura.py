from decimal import Decimal

import pytest

from app.robos.modelos import ErroRobo
from app.robos.datas import digitos_nascimento
from app.robos.pan.leitura import completar_com_detalhes, digitos_telefone, ler_ofertas, nome_do_veiculo

CARTAO = (
    "QIF2G38 #160552581 Prata KICKS KICKS - 4P - Completo - SV(Plus) NAC 1.6 16V CVT "
    "2018 - R$ 81.902 Financiado: R$ 40.900 Aprovado "
    "Entrada: R$ 40.000,00 Venda: R$ 80.900,00 "
    "48x R$ 1.440,27 Aprovado "
    "36x R$ 1.759,59 Aprovado 48x R$ 1.440,27 Aprovado 60x R$ 1.289,41 Aprovado"
)


def test_le_parcelas_entrada_e_veiculo():
    resultado = ler_ofertas(CARTAO)

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "KICKS KICKS - 4P - Completo - SV(Plus) NAC 1.6 16V CVT 2018"
    assert resultado.entrada == Decimal("40000.00")
    assert resultado.valor_veiculo == Decimal("80900.00")
    assert resultado.valor_financiado == Decimal("40900.00")
    assert resultado.prazo_selecionado == 48
    assert [p.prazo for p in resultado.parcelas] == [48, 36, 60]
    assert resultado.parcelas[0].valor == Decimal("1440.27")
    assert resultado.parcelas[0].situacao == "aprovado"


def test_nome_do_veiculo():
    assert nome_do_veiculo(CARTAO) == "KICKS KICKS - 4P - Completo - SV(Plus) NAC 1.6 16V CVT 2018"


def test_recusa_sem_parcela():
    resultado = ler_ofertas("Proposta reprovada sem oferta para o cliente")
    assert resultado.status == "reprovado"


def test_janela_de_proposta_recusada():
    texto = "Proposta recusada. Não conseguimos aprovar o crédito com as condições digitadas."
    resultado = ler_ofertas(texto)
    assert resultado.status == "reprovado"
    assert resultado.mensagem == texto


def test_cliente_nao_elegivel_e_recusa():
    resultado = ler_ofertas("Cliente não elegível")

    assert resultado.status == "reprovado"
    assert resultado.mensagem == "Cliente não elegível"


def test_sem_parcela_e_sem_recusa_falha():
    with pytest.raises(ErroRobo):
        ler_ofertas("Comparador de ofertas ainda vazio")


DETALHES = """
Valor de venda Cotação atual: R$ 44.658,00
Entrada: R$ 14.173,60
Financiado: R$ 35.726,40
Prazo e parcela: 48x de R$ 1.310,10
Vencimento da 1º parcela: 21/01/2027
Despesas e tarifas
Juros a.m. 2,15%
Juros a.a. 29,16%
CET a.m. 2,59%
CET a.a. 35,96%
IOF R$ 1.116,48
Avaliação de bens R$ 700,00
Retorno R$ 1.286,15
Total financiado R$ 38.947,79
Tarifa de cadastro R$ 1.100,00
Registro de contrato R$ 304,91
Retorno PAN
R0
R1
R2
R3
Tabela
Carência
Retorno PAN R3
Tabela LOJAS PREMIUM|PADRAO LEVES
Seguro Financeiro Seguro Indisponível
Seguro Veicular Não elegível Nenhum incluso
"""


def test_completa_taxas_tarifas_retorno_e_vencimento():
    resultado = completar_com_detalhes(ler_ofertas(CARTAO), DETALHES)

    assert resultado.valor_financiado == Decimal("40900.00")
    assert resultado.valor_liberado == Decimal("40900.00")
    assert resultado.taxa_mensal == Decimal("2.15")
    assert resultado.taxa_anual == Decimal("29.16")
    assert resultado.cet_mensal == Decimal("2.59")
    assert resultado.cet_anual == Decimal("35.96")
    assert resultado.primeiro_vencimento == "21/01/2027"
    assert resultado.retorno == "R3 · R$ 1.286,15"
    assert resultado.tabela_comercial == "LOJAS PREMIUM|PADRAO LEVES"
    assert resultado.seguros == []
    assert [(t.nome, t.valor) for t in resultado.tarifas] == [
        ("IOF", Decimal("1116.48")),
        ("Avaliação de bens", Decimal("700.00")),
        ("Tarifa de cadastro", Decimal("1100.00")),
        ("Registro de contrato", Decimal("304.91")),
    ]


def test_total_financiado_da_proposta_nao_substitui_o_credito_do_veiculo():
    resultado = completar_com_detalhes(ler_ofertas(CARTAO), DETALHES)

    assert resultado.valor_financiado == Decimal("40900.00")
    assert resultado.valor_financiado != Decimal("38947.79")


def test_recusa_nao_recebe_detalhes():
    recusa = ler_ofertas("Cliente não elegível")
    resultado = completar_com_detalhes(recusa, DETALHES)

    assert resultado.status == "reprovado"
    assert resultado.taxa_mensal is None
    assert resultado.tarifas == []


def test_nascimento_e_telefone():
    assert digitos_nascimento("1997-02-11") == "11021997"
    assert digitos_telefone("(47) 99787-0898") == "47997870898"
    assert digitos_telefone("5547997870898") == "47997870898"
    with pytest.raises(ErroRobo):
        digitos_telefone("1234")
