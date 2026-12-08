from decimal import Decimal

import pytest

from app.robos.daycoval.leitura import ler_ofertas
from app.robos.modelos import ErroRobo

TELA = """
Ajuda
Versão: 4.8.1logout
08 de Dezembro de 2026
Nova Simulação
Dados do Veículo
Ano Modelo
Marca
Modelo
Versão
Tabela
Valor Veículo
Valor Entrada
24 x de R$ 4.006,76
Renda mínima: R$ 13.355,87
36 x de R$ 3.029,87
42 x de R$ 2.866,42
48 x de R$ 2.719,51
60 x de R$ 2.554,78
Resumo da Operação
Veículo
Categoria:
Leves
Ano Modelo:
2024
Marca:
Nissan
Modelo:
KICKS
Versão:
SV 1.6 16V FlexStar 5p Aut.
Proposta
Tipo de Operação:
Financiamento
Prazo e Parcela:
60 x de R$ 2.554,78
Percentual de Entrada:
20,00%
Sair
Cadastrar Proposta
Vencimento: 07/01/2027
Valor Financiado R$ 61.494,40
Valor Veículo R$ 76.868,00
Valor Entrada R$ 15.373,60
Tabela: TABELA NORMAL LEVES
"""


def test_le_parcelas_veiculo_e_prazo_marcado():
    resultado = ler_ofertas(TELA)

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "Nissan KICKS SV 1.6 16V FlexStar 5p Aut."
    assert resultado.valor_veiculo == Decimal("76868.00")
    assert resultado.entrada == Decimal("15373.60")
    assert resultado.valor_financiado == Decimal("61494.40")
    assert resultado.prazo_selecionado == 60
    assert [parcela.prazo for parcela in resultado.parcelas] == [60, 24, 36, 42, 48]
    assert resultado.parcelas[0].valor == Decimal("2554.78")
    assert resultado.primeiro_vencimento == "07/01/2027"
    assert resultado.tabela_comercial == "TABELA NORMAL LEVES"
    assert resultado.mensagem and "não são uma aprovação" in resultado.mensagem


def test_recusa_sem_parcela_fica_reprovada():
    resultado = ler_ofertas("Proposta reprovada pelo Daycoval")
    assert resultado.status == "reprovado"
    assert resultado.parcelas == []


def test_tela_vazia_explica_o_que_faltou():
    with pytest.raises(ErroRobo, match="não mostrou as parcelas"):
        ler_ofertas("Nova Simulação")
