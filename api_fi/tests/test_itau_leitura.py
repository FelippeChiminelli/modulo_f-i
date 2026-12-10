from decimal import Decimal

from app.robos.itau.leitura import ler_condicoes, ler_recusa
from app.robos.itau.veiculo import aviso_novo

TEXTO = (
    "Dados do veículo Limpar Modelo Placa Valor do veículo R$ 70.000,00 "
    "Condições de financiamento Veículo NISSAN KICKS SV NAC 1.6 16V CVT 4P "
    "Valor do veículo Valor de entrada Alta chance de aprovação com essa entrada. "
    "Valor à financiar R$ 60.000,00"
)
LINHAS = [
    "60× R$ 2.014,50 2,05% ao mês",
    "48× R$ 2.232,52 1,98% ao mês melhor",
    "12× R$ 6.214,33 1,80% ao mês",
]


def test_mensagem_com_valor_em_reais_nao_corta_no_milhar():
    texto = TEXTO.replace(
        "Alta chance de aprovação com essa entrada.",
        "Alta chance de aprovação a partir de R$ 11.000,00 de entrada.",
    )
    resultado = ler_condicoes(texto, LINHAS, "R$ 60.000,00")
    assert resultado.mensagem == "Alta chance de aprovação a partir de R$ 11.000,00 de entrada."
    assert resultado.entrada_minima == Decimal("11000.00")


def test_le_condicoes_com_chance_de_aprovacao():
    resultado = ler_condicoes(TEXTO, LINHAS, "R$ 60.000,00")

    assert resultado.status == "aprovado"
    assert resultado.mensagem == "Alta chance de aprovação com essa entrada."
    assert resultado.entrada_minima is None
    assert resultado.veiculo == "NISSAN KICKS SV NAC 1.6 16V CVT 4P"
    assert resultado.valor_financiado == Decimal("60000.00")
    assert resultado.prazo_selecionado == 48
    assert resultado.taxa_mensal == Decimal("1.98")
    assert resultado.taxa_anual == Decimal("26.53")
    assert [p.prazo for p in resultado.parcelas] == [60, 48, 12]
    assert resultado.parcelas[0].situacao == "avaliar"
    assert resultado.parcelas[0].valor == Decimal("2014.50")


def test_recusa_quando_o_banco_nega():
    resultado = ler_recusa("Não foi possível aprovar o financiamento para este cliente.")

    assert resultado is not None
    assert resultado.status == "reprovado"


def test_ignora_texto_sem_recusa():
    assert ler_recusa("Prazos e parcelas 48× R$ 2.232,52") is None


def test_aviso_vazio_ou_antigo_nao_encerra_a_busca():
    assert aviso_novo(None, None) is None
    assert aviso_novo("", "aviso antigo") is None
    assert aviso_novo("Essa placa é inválida.", "Essa placa é inválida.") is None


def test_aviso_novo_e_a_mensagem_do_banco():
    assert aviso_novo("Veículo não localizado.", None) == "Veículo não localizado."
