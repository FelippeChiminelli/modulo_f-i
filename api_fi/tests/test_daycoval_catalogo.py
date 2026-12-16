import pytest

from app.robos.daycoval.catalogo import escolher, texto_combustivel
from app.robos.daycoval.formulario import valor_ja_escolhido
from app.robos.modelos import ErroRobo, VersaoAmbigua

MODELOS = ["Frontier", "KICKS", "MARCH", "Sentra", "VERSA"]
VERSOES = [
    "S 1.6 16V Flex 5p Aut.",
    "SL 1.6 16V FlexStar 5p Aut.",
    "SV 1.6 16V FlexStar 5p Aut.",
]


def test_origem_ja_preenchida_nao_e_selecione():
    assert valor_ja_escolhido("000759 - ORIGEM DA LOJA") is True
    assert valor_ja_escolhido("Operador") is False
    assert valor_ja_escolhido("Selecione") is False
    assert valor_ja_escolhido("") is False


def test_escolhe_o_modelo_citado_na_descricao_do_estoque():
    assert escolher(MODELOS, "Kicks Sense 1.6 16V Flex Aut.", "modelo") == "KICKS"


def test_escolhe_a_versao_quando_o_texto_aparece_inteiro():
    descricao = "Nissan KICKS SV 1.6 16V FlexStar 5p Aut."
    assert escolher(VERSOES, descricao, "versão") == "SV 1.6 16V FlexStar 5p Aut."


def test_pede_a_versao_ao_vendedor_quando_o_estoque_nao_decide():
    with pytest.raises(VersaoAmbigua) as erro:
        escolher(VERSOES, "Kicks Sense 1.6 16V Flex Aut.", "versão")
    assert erro.value.opcoes == ["S 1.6 16V Flex 5p Aut."]


def test_oferece_so_as_versoes_parecidas_com_o_estoque():
    opcoes = [
        "FREESTYLE 1.5 12V Flex 5p Aut.",
        "SE 1.5 12V Flex 5p Aut.",
        "SE 1.5 12V Flex 5p Mec.",
        "SE 2.0 16V Flex 5p Aut.",
        "TITANIUM 2.0 16V Flex 5p Aut.",
    ]
    with pytest.raises(VersaoAmbigua) as erro:
        escolher(opcoes, "ECOSPORT SE 1.5", "versão")
    assert erro.value.opcoes == ["SE 1.5 12V Flex 5p Aut.", "SE 1.5 12V Flex 5p Mec."]


def test_versoes_repetidas_com_o_mesmo_nome_nao_pedem_escolha():
    opcoes = ["Cargo 1.5 Turbo Diesel", "Cargo 1.5  Turbo Diesel"]

    assert escolher(opcoes, "Cargo 1.5 Turbo Diesel", "versão") == "Cargo 1.5 Turbo Diesel"
    assert escolher(opcoes, "EXPERT", "versão") == "Cargo 1.5 Turbo Diesel"


def test_marca_ambigua_continua_sendo_erro():
    with pytest.raises(ErroRobo, match="mais de uma opção de marca"):
        escolher(["FORD", "FIAT"], "", "marca")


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
