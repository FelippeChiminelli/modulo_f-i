from decimal import Decimal

from app.robos.itau.leitura import ler_condicoes, ler_recusa, recusa_do_cliente
from app.robos.itau.login import bloqueio_de_cadastro, codigo_foi_recusado, decisao_apos_codigo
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
    resultado = ler_condicoes(texto, LINHAS)
    assert resultado.mensagem == "Alta chance de aprovação a partir de R$ 11.000,00 de entrada"
    assert resultado.entrada_minima == Decimal("11000.00")


def test_le_condicoes_com_chance_de_aprovacao():
    resultado = ler_condicoes(TEXTO, LINHAS)

    assert resultado.status == "aprovado"
    assert resultado.mensagem == "Alta chance de aprovação com essa entrada"
    assert resultado.retorno is None
    assert resultado.entrada_minima is None
    assert resultado.veiculo == "NISSAN KICKS SV NAC 1.6 16V CVT 4P"
    assert resultado.valor_financiado == Decimal("60000.00")
    assert resultado.prazo_selecionado == 48
    assert resultado.taxa_mensal == Decimal("1.98")
    assert resultado.taxa_anual == Decimal("26.53")
    assert [p.prazo for p in resultado.parcelas] == [60, 48, 12]
    assert resultado.parcelas[0].situacao == "avaliar"
    assert resultado.parcelas[0].valor == Decimal("2014.50")


# Tela de 12/2026: entrada abaixo da mínima; o Itaú sobe a entrada sozinho e o campo do
# vehicle-value-description que vem primeiro é o valor do veículo, não o financiado.
TEXTO_MINIMA = (
    "Valor do veículo R$ Referência de mercado: R$ 143.048,00 Valor de entrada R$ Simular financiamento "
    "Condições de financiamento carteirada Margem de negociação de entrada R$ 0,00 "
    "Valor de entrada R$ 66.450,00 | R$ 119.610,00 Não aprovamos abaixo de R$ 66.450,00 "
    "Alta chance de aprovação a partir de R$ 66.450,00 Valor de entrada R$ Essa é a nossa sugestão de entrada. "
    "Valor do veículo R$ 132.900,00 Valor à financiar R$ 66.450,00 Prazos e parcelas"
)
CET = (
    "Custo Efetivo Total (CET) fechar Valor do veículo R$ 132.900,00 Valor da entrada R$ 66.450,00 "
    "Valor financiado do veículo R$ 66.450,00 Seguro Proteção Financeira (SPF) Valor sem a taxa de juros "
    "do financiamento R$ 4.488,28 IOF (Imposto sobre Operações Financeiras) R$ 2.395,64 Tarifa de cadastro "
    "Clientes Itaú não pagam R$ 1.149,00 Tarifa de avaliação dos bens Apenas para veículos usados R$ 709,00 "
    "Registro de contrato (Detran) Valor pode mudar conforme a alteração da UF. R$ 304,91 Total a financiar "
    "Incluso taxas, tarifas e impostos R$ 75.496,83 Taxa de juros 2,41% ao mês 33,08% ao ano "
    "Custo Efetivo Total (CET) 3,08% ao mês 44,66% ao ano Quantidade de parcelas 48× "
    "Valor da parcela do financiamento R$ 2.523,76 Valor da parcela de proteção R$ 165,09"
)
RETORNO = (
    "Alterar o retorno da loja fechar Plano de pagamento Normal seta_baixo Valor do retorno 4 seta_baixo "
    "Retorno adicional 0 /> Retorno total aplicado + adicional 4 Alterar retorno"
)


def test_entrada_abaixo_da_minima_usa_o_financiado_e_a_entrada_do_banco():
    resultado = ler_condicoes(TEXTO_MINIMA, ["48× R$ 2.688,85 2,41% ao mês melhor"], CET, RETORNO)

    assert resultado.valor_financiado == Decimal("66450.00")
    assert resultado.valor_veiculo == Decimal("132900.00")
    assert resultado.entrada == Decimal("66450.00")
    assert resultado.entrada_minima == Decimal("66450.00")
    assert resultado.entrada_maxima == Decimal("119610.00")
    assert resultado.mensagem == (
        "Não aprovamos abaixo de R$ 66.450,00. Alta chance de aprovação a partir de R$ 66.450,00"
    )
    assert resultado.retorno == "R4"


def test_modal_do_cet_traz_taxas_seguro_e_tarifas():
    resultado = ler_condicoes(TEXTO_MINIMA, ["48× R$ 2.688,85 2,41% ao mês melhor"], CET)

    assert (resultado.taxa_mensal, resultado.taxa_anual) == (Decimal("2.41"), Decimal("33.08"))
    assert (resultado.cet_mensal, resultado.cet_anual) == (Decimal("3.08"), Decimal("44.66"))
    assert [(s.parcela_mensal, s.total) for s in resultado.seguros] == [(Decimal("165.09"), Decimal("4488.28"))]
    assert [t.valor for t in resultado.tarifas] == [
        Decimal("2395.64"),
        Decimal("1149.00"),
        Decimal("709.00"),
        Decimal("304.91"),
    ]
    assert resultado.retorno is None


def test_recusa_quando_o_banco_nega():
    resultado = ler_recusa("Não foi possível aprovar o financiamento para este cliente.")

    assert resultado is not None
    assert resultado.status == "reprovado"


def test_sem_ofertas_para_o_veiculo_e_recusa():
    texto = (
        "Identificação do cliente Desculpe, não temos ofertas disponíveis para este veículo. "
        "Altere os dados do veículo e verifique se há ofertas disponíveis."
    )
    resultado = ler_recusa(texto)

    assert resultado is not None
    assert resultado.status == "reprovado"
    assert "não temos ofertas disponíveis para este veículo" in resultado.mensagem.casefold()


def test_recusa_do_cliente_na_tela_do_cpf():
    texto = "Identificação do cliente CPF 000.000.000-00 Não temos condições aprováveis para este cliente. Continuar"
    assert recusa_do_cliente(texto) == "Não temos condições aprováveis para este cliente."


def test_ignora_texto_sem_recusa():
    assert ler_recusa("Prazos e parcelas 48× R$ 2.232,52") is None


def test_aviso_vazio_ou_antigo_nao_encerra_a_busca():
    assert aviso_novo(None, None) is None
    assert aviso_novo("", "aviso antigo") is None
    assert aviso_novo("Essa placa é inválida.", "Essa placa é inválida.") is None


def test_aviso_novo_e_a_mensagem_do_banco():
    assert aviso_novo("Veículo não localizado.", None) == "Veículo não localizado."


def test_tela_branca_depois_do_codigo_pede_reload():
    assert decisao_apos_codigo(False, False, False, 4) == "recarregar"
    assert decisao_apos_codigo(False, False, False, 1) == "esperar"
    assert decisao_apos_codigo(True, False, False, 4) == "aberto"
    assert decisao_apos_codigo(False, True, False, 9) == "esperar"
    assert decisao_apos_codigo(False, False, True, 4) == "recusado"


def test_bloqueio_de_cadastro_nao_repete_o_formulario():
    texto = "Seu acesso foi bloqueado, por favor atualize seus dados para continuar. nome e-mail celular"
    assert bloqueio_de_cadastro(texto) == "Seu acesso foi bloqueado, por favor atualize seus dados para continuar."
    assert bloqueio_de_cadastro("Novo Simulador PF") is None


def test_so_a_frase_de_codigo_invalido_pede_de_novo():
    assert codigo_foi_recusado("Código inválido", True) is True
    assert codigo_foi_recusado("", True) is False
    assert codigo_foi_recusado("Código inválido", False) is False
    assert codigo_foi_recusado("Digite o código de uso único", True) is False
