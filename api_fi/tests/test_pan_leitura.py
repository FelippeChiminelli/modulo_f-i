from decimal import Decimal

import pytest

from app.robos.modelos import ErroRobo
from app.robos.datas import digitos_nascimento
from app.robos.pan.leitura import digitos_telefone, ler_ofertas, nome_do_veiculo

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


def test_nascimento_e_telefone():
    assert digitos_nascimento("1997-02-11") == "11021997"
    assert digitos_telefone("(47) 99787-0898") == "47997870898"
    assert digitos_telefone("5547997870898") == "47997870898"
    with pytest.raises(ErroRobo):
        digitos_telefone("1234")
