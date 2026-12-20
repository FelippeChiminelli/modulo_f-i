from decimal import Decimal

from app.robos.safra.regua import cor_da_regua, entrada_da_regua_verde

CONDICOES_60 = [
    {"farol": 1, "entradaMinima": 13690.0, "entradaMaxima": 42387.34},
    {"farol": 3, "entradaMinima": 42387.35, "entradaMaxima": 89643.67},
    {"farol": 4, "entradaMinima": 89643.68, "entradaMaxima": 131900.0},
]
SO_CINZA = [{"farol": 1, "entradaMinima": 9790.0, "entradaMaxima": 92900.0}]


def _farol(entrada: float, condicoes: list[dict], prazo: int = 60) -> dict:
    return {
        "condicoesFarol": [
            {
                "prazo": prazo,
                "condicoes": condicoes,
                "entradaMinimaSlider": 13690.0,
                "entradaMaximaSlider": 131900.0,
            }
        ],
        "executarCalculoPricingResponse": [{"prazo": prazo, "fluxo": [{"valor": 1000}]}],
        "simulacaoFinanciamento": {"detalhes": {"valores": {"valorEntrada": entrada}}},
    }


def test_regua_cinza_pede_o_inicio_da_verde():
    dados = _farol(15000, CONDICOES_60)
    assert cor_da_regua(dados) == "cinza"
    assert entrada_da_regua_verde(dados) == Decimal("42387.35")


def test_regua_verde_ou_azul_nao_pede_ajuste():
    assert cor_da_regua(_farol(50000, CONDICOES_60)) == "verde"
    assert entrada_da_regua_verde(_farol(50000, CONDICOES_60)) is None
    assert cor_da_regua(_farol(90000, CONDICOES_60)) == "azul"
    assert entrada_da_regua_verde(_farol(90000, CONDICOES_60)) is None


def test_sem_faixa_verde_ou_azul_nao_sobe_a_entrada():
    dados = _farol(15000, SO_CINZA)
    assert cor_da_regua(dados) == "cinza"
    assert entrada_da_regua_verde(dados) is None
