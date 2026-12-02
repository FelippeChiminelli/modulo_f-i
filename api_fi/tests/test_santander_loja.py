from app.robos.modelos import ErroRobo
from app.robos.santander.loja import escolher_loja
import pytest

OPCOES = [
    "4844700000 - FR MULTIMARCAS",
    "4818380000 - CARRO FORTE VEI",
    "4541390000 - CARRO FORTE VEI",
    "4976450000 - GOLD MOTORS SEL",
]


def test_escolhe_a_loja_com_o_nome_da_empresa():
    assert escolher_loja(OPCOES, "FR MULTIMARCAS ") == "4844700000 - FR MULTIMARCAS"


def test_reclama_quando_a_empresa_nao_esta_na_lista():
    with pytest.raises(ErroRobo):
        escolher_loja(OPCOES, "Outra Loja")


def test_reclama_quando_o_nome_casa_com_mais_de_uma():
    with pytest.raises(ErroRobo):
        escolher_loja(OPCOES, "CARRO FORTE")
