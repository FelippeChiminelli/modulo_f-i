from app.robos.modelos import ErroRobo, ResultadoSimulacao
from app.robos.c6.loja import linhas_de_loja
from app.robos.santander.loja import escolher_loja
from app.robos.santander.robo import _com_aviso, nota_senha_expirando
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


def test_linha_truncada_da_tela_ainda_traz_a_automadrid():
    tela = """
    Qual loja você quer acessar hoje?
    Buscar por nome ou código da loja
    49142 - LA FONTAINE COMERCIO…
    12561 - AUTOMADRID COMERCIO D…
    AVANÇAR
    """

    assert linhas_de_loja(tela) == [
        "49142 - LA FONTAINE COMERCIO…",
        "12561 - AUTOMADRID COMERCIO D…",
    ]
    assert escolher_loja(linhas_de_loja(tela), "AutoMadrid", "C6").startswith("12561")


def test_nome_parcial_escolhe_a_loja_da_empresa_no_c6():
    opcoes = ["49142 - LA FONTAINE COMERCIO", "12561 - AUTOMADRID COMERCIO DE VEICULOS"]

    assert escolher_loja(opcoes, "AutoMadrid", "C6") == "12561 - AUTOMADRID COMERCIO DE VEICULOS"


def test_aviso_de_senha_vai_para_o_card():
    nota = nota_senha_expirando("Sua senha expira em 2 dias Quer cadastrar uma nova senha agora")

    assert nota is not None and nota.startswith("A senha do Santander desta loja expira em 2 dias.")
    resultado = ResultadoSimulacao(status="aprovado", mensagem="Parcelas do plano Padrão.")
    assert _com_aviso(resultado, nota).mensagem == f"Parcelas do plano Padrão. {nota}"
    assert _com_aviso(resultado, None) is resultado


def test_loja_ausente_diz_qual_banco():
    with pytest.raises(ErroRobo, match="portal do C6"):
        escolher_loja(OPCOES, "Outra Loja", "C6")
