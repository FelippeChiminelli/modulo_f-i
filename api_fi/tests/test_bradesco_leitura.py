from decimal import Decimal

import pytest

from app.robos.bradesco.leitura import ler_ofertas
from app.robos.bradesco.robo import com_aviso_de_senha, nota_senha_expirando
from app.robos.modelos import PortalIndisponivel, ResultadoSimulacao

# Texto da etapa 3 como o formulário monta: tela, vencimento, painel de custos e retorno.
TELA = """
Menu Resumo Dados do cliente Dados do veículo 3 Simulação 4 Dados adicionais
Simulação JEEP - COMPASS LIMITED 4X2 1.3 T270 TB AT6 A/G. 4P - 2023 | R$ 102.900,00
Valor de entrada - + 29 %
Entrada mínima R$ 10.290,00 Entrada sugerida R$ 30.870,00 Entrada máxima R$ 92.610,00
Valor solicitado R$ 72.900,00
Seguro Proteção Financeira R$ 5.095,71
Modelo de precificação: regular
Recomendado 48x de R$ 2.589,88
Plano de parcelamento: regular
60x de
R$ 2.310,15
48x de
R$ 2.589,88
36x de
R$ 3.051,40
12x de
R$ 7.820,33
Spf básico R$ 98,10 por parcela Spf completo R$ 177,46 por parcela Nenhum seguro
Vencimento da 1ª parcela Forma de pagamento Carnê
Tarifas keyboard_arrow_right Retorno do lojista keyboard_arrow_right Custos detalhados keyboard_arrow_right
Próximo
Seguro Proteção Financeira: R$ 177,46 na parcela | Entrada: R$ 30.000,00
Total a financiar: R$ 82.797,77 48x de R$ 2.589,88
Vencimento: 07/01/2027
Condições do financiamento Valor do veículo R$ 102.900,00 Valor da entrada R$ 30.000,00
Parcelamento 48x de R$ 2.589,88 Total das parcelas R$ 124.314,24
Taxa de juros do veículo 1,75% a.m. 23,50% a.a.
Taxa de juros dos itens adicionais 2,14% a.m. 29,38% a.a.
Taxa de juros efetiva 1,77% a.m. 23,87% a.a.
Custo efetivo total - CET 2,40% a.m. 33,45% a.a.
Detalhamento dos valores Valor solicitado do veículo R$ 72.900,00
Seguro Proteção Financeira R$ 5.095,71 Tarifa de cadastro R$ 1.150,00
Tarifa de avaliação do bem R$ 750,00 Registro de contrato R$ 304,91
IOF do veículo R$ 2.431,11 IOF dos itens adicionais R$ 166,04
Total a financiar R$ 82.797,77 Detalhamento das parcelas
Retorno: 0,0%
"""


def test_le_parcelas_custos_e_taxas():
    resultado = ler_ofertas(TELA)

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "JEEP - COMPASS LIMITED 4X2 1.3 T270 TB AT6 A/G. 4P - 2023"
    assert resultado.valor_veiculo == Decimal("102900.00")
    assert resultado.entrada == Decimal("30000.00")
    assert resultado.entrada_minima == Decimal("10290.00")
    assert resultado.entrada_maxima == Decimal("92610.00")
    assert resultado.valor_liberado == Decimal("72900.00")
    assert resultado.valor_financiado == Decimal("72900.00")
    assert resultado.prazo_selecionado == 48
    assert [p.prazo for p in resultado.parcelas] == [48, 60, 36, 12]
    assert resultado.parcelas[0].valor == Decimal("2589.88")
    assert (resultado.taxa_mensal, resultado.taxa_anual) == (Decimal("1.75"), Decimal("23.50"))
    assert (resultado.cet_mensal, resultado.cet_anual) == (Decimal("2.40"), Decimal("33.45"))
    assert resultado.primeiro_vencimento == "07/01/2027"
    assert resultado.retorno == "0,0%"


def test_seguro_e_tarifas_vem_do_painel_de_custos():
    resultado = ler_ofertas(TELA)

    assert len(resultado.seguros) == 1
    assert resultado.seguros[0].parcela_mensal == Decimal("177.46")
    assert resultado.seguros[0].total == Decimal("5095.71")
    assert {t.nome: t.valor for t in resultado.tarifas} == {
        "Tarifa de cadastro": Decimal("1150.00"),
        "Tarifa de avaliação do bem": Decimal("750.00"),
        "Registro de contrato": Decimal("304.91"),
        "IOF do veículo": Decimal("2431.11"),
        "IOF dos itens adicionais": Decimal("166.04"),
    }


def test_aviso_de_recusa_sem_parcelas_reprova():
    resultado = ler_ofertas("Crédito não aprovado para este cliente. Voltar")

    assert resultado.status == "reprovado"
    assert "não aprovado" in resultado.mensagem


def test_cliente_nao_elegivel_reprova():
    resultado = ler_ofertas("Cliente não elegível Cliente não elegível para simulação de crédito. Ir pra home")

    assert resultado.status == "reprovado"


def test_tela_sem_parcelas_e_sem_recusa_e_falha_do_portal():
    with pytest.raises(PortalIndisponivel):
        ler_ofertas("Recalculando valores...... Custos detalhados Próximo")


def test_senha_para_vencer_vira_aviso_no_card():
    nota = nota_senha_expirando("Sua senha expira em 10 dias\nEvite perder o acesso à plataforma. Troque sua senha.")

    assert nota.startswith("A senha do Bradesco desta loja expira em 10 dias.")
    assert nota_senha_expirando("Bem-vindo ao painel") is None


def test_aviso_de_senha_vai_depois_da_mensagem_do_resultado():
    resultado = ResultadoSimulacao(status="aprovado", mensagem="Parcelas com seguro incluído.")

    assert com_aviso_de_senha(resultado, "Senha vence.").mensagem == "Parcelas com seguro incluído. Senha vence."
    assert com_aviso_de_senha(resultado, None) is resultado


def test_recusa_sai_sem_botoes_da_tela_antes_do_aviso_de_senha():
    recusa = ResultadoSimulacao(
        status="reprovado", mensagem="Cliente não elegível Cliente não elegível para simulação de crédito. Ir pra home"
    )

    assert com_aviso_de_senha(recusa, "Senha vence.").mensagem == (
        "Cliente não elegível para simulação de crédito. Senha vence."
    )
