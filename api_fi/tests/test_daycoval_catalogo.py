import pytest

from app.robos.daycoval.catalogo import escolher, texto_combustivel
from app.robos.modelos import ErroRobo

MODELOS = ["Frontier", "KICKS", "MARCH", "Sentra", "VERSA"]
VERSOES = [
    "S 1.6 16V Flex 5p Aut.",
    "SL 1.6 16V FlexStar 5p Aut.",
    "SV 1.6 16V FlexStar 5p Aut.",
]


def test_escolhe_o_modelo_citado_na_descricao_do_estoque():
    assert escolher(MODELOS, "Kicks Sense 1.6 16V Flex Aut.", "modelo") == "KICKS"


def test_escolhe_a_versao_quando_o_texto_aparece_inteiro():
    descricao = "Nissan KICKS SV 1.6 16V FlexStar 5p Aut."
    assert escolher(VERSOES, descricao, "versão") == "SV 1.6 16V FlexStar 5p Aut."


def test_lista_as_versoes_quando_o_estoque_nao_decide():
    with pytest.raises(ErroRobo, match="SV 1.6"):
        escolher(VERSOES, "Kicks Sense 1.6 16V Flex Aut.", "versão")


def test_escolhe_o_hatch_manual_quando_o_estoque_diz_mec():
    opcoes = [
        "HB Sport LT 1.8 16V FlexP. 5p Aut",
        "HB Sport LT 1.8 16V FlexP. 5p Mec",
        "LT 1.8 16V FlexPower 4p Mec.",
        "LTZ 1.8 16V FlexPower 4p Aut.",
    ]
    estoque = "CRUZE 1.8 HB SPORT LT FLEXP. MEC 16V"
    assert escolher(opcoes, estoque, "versão") == "HB Sport LT 1.8 16V FlexP. 5p Mec"


def test_gasolina_e_alcool_do_estoque_e_flex_no_portal():
    assert texto_combustivel("Gasolina e Álcool") == "Flex"
    assert texto_combustivel("Álcool/Gasolina") == "Flex"
    assert texto_combustivel("Bi-Combustível") == "Flex"
    assert texto_combustivel("Gasolina") == "Gasolina"
    opcoes = ["Álcool", "Diesel", "Flex", "Gasolina"]
    assert escolher(opcoes, texto_combustivel("Gasolina e Álcool"), "combustível") == "Flex"


def test_opcao_unica_dispensa_descricao():
    assert escolher(["Flex"], "", "combustível") == "Flex"
