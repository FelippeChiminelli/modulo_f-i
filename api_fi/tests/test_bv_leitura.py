from decimal import Decimal

from app.robos.bv.entrada import entrada_alvo
from app.robos.bv.leitura import com_aviso_do_portal, ler_recusa_login, ler_resultado_aprovado
from app.robos.modelos import CredencialInvalida, ErroRobo, ForaDoHorario, PortalIndisponivel
from app.robos.valores import digitos_centavos, formatar_reais, interpretar_valor_digitado

TELA_APROVADO = """Aprovado 🎉
Valor Liberado
R$ 68.310,00
Valor do veículo
R$ 75.900,00
Vencimento da parcela
30/12/2026 (30 dias)
Entrada:
R$ 7.590,00
R$ 7.590,00
A avaliar
Aprovado
Entrada
10%
 Mínimo: R$ 7.590,00 / Máximo: R$ 72.900,00
Parcela
60x de R$ 2.412,00

Adicionar parcela
Seguro Proteção Financeira Total
R$ 146,70 /mês
Duração: Todo o contrato
Area do lojista
Retorno
T00
Tabela comercial
FEIRAOBV
Resumo
KICKS SV NAC 1.6 16V CVT 4P (AG) Completo 2018
R$ 75.900,00
Entrada
R$ 7.590,00
Valor liberado
R$ 68.310,00
Total a financiar
60x de 2.412,00
R$ 144.720,00
Produtos selecionados
Seguro Auto Casco:
60x de R$ 54,80 (2.2%)
R$ 1.765,35
Seguro Acidentes Pessoais Premiado:
60x de R$ 22,40 (0.9%)
R$ 721,65
Seguro Proteção Financeira Total:
60x de R$ 146,70 (5.89%)
R$ 4.726,30

Seguros incluídos são opcionais. A contratação é feita em termo separado do financiamento.

Taxas e impostos
Tarifa de cadastro
R$ 1.399,00 (1.74%)
Registro de contrato
R$ 304,91 (0.38%)
Tarifa de avaliação do bem
R$ 479,00 (0.6%)
IOF
R$ 2.594,32 (3.23%)
Carência
30 dias
Taxa de juros mensal
2.15%
Taxa de juros anual
29.09%
CET mensal
2.85%
CET anual
40.83%
Valor financiado
R$ 80.300,53 (100%)
"""

OPCOES_PARCELA = [
    "12x de R$ 7.249,00 Avaliar",
    "24x de R$ 4.084,00 Aprovado",
    "36x de R$ 3.039,00 Aprovado",
    "48x de R$ 2.604,00 Aprovado",
    "60x de R$ 2.412,00 Aprovado",
]


def test_le_valores_principais():
    resultado = ler_resultado_aprovado(TELA_APROVADO, OPCOES_PARCELA)

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "KICKS SV NAC 1.6 16V CVT 4P (AG) Completo 2018"
    assert resultado.valor_veiculo == Decimal("75900.00")
    assert resultado.entrada == Decimal("7590.00")
    assert resultado.entrada_minima == Decimal("7590.00")
    assert resultado.entrada_maxima == Decimal("72900.00")
    assert resultado.valor_liberado == Decimal("68310.00")
    assert resultado.valor_financiado == Decimal("80300.53")
    assert resultado.primeiro_vencimento == "30/12/2026"
    assert resultado.tabela_comercial == "FEIRAOBV"
    assert resultado.retorno == "T00"


def test_le_taxas_e_cet():
    resultado = ler_resultado_aprovado(TELA_APROVADO, OPCOES_PARCELA)

    assert resultado.taxa_mensal == Decimal("2.15")
    assert resultado.taxa_anual == Decimal("29.09")
    assert resultado.cet_mensal == Decimal("2.85")
    assert resultado.cet_anual == Decimal("40.83")


def test_le_prazos_com_situacao():
    resultado = ler_resultado_aprovado(TELA_APROVADO, OPCOES_PARCELA)

    assert resultado.prazo_selecionado == 60
    assert [(p.prazo, p.valor, p.situacao) for p in resultado.parcelas] == [
        (12, Decimal("7249.00"), "avaliar"),
        (24, Decimal("4084.00"), "aprovado"),
        (36, Decimal("3039.00"), "aprovado"),
        (48, Decimal("2604.00"), "aprovado"),
        (60, Decimal("2412.00"), "aprovado"),
    ]


def test_le_seguros_e_tarifas():
    resultado = ler_resultado_aprovado(TELA_APROVADO, OPCOES_PARCELA)

    assert [(s.nome, s.parcela_mensal, s.total) for s in resultado.seguros] == [
        ("Seguro Auto Casco", Decimal("54.80"), Decimal("1765.35")),
        ("Seguro Acidentes Pessoais Premiado", Decimal("22.40"), Decimal("721.65")),
        ("Seguro Proteção Financeira Total", Decimal("146.70"), Decimal("4726.30")),
    ]
    assert [(t.nome, t.valor) for t in resultado.tarifas] == [
        ("Tarifa de cadastro", Decimal("1399.00")),
        ("Registro de contrato", Decimal("304.91")),
        ("Tarifa de avaliação do bem", Decimal("479.00")),
        ("IOF", Decimal("2594.32")),
    ]


def test_card_avisa_seguros_incluidos_e_entrada_abaixo_do_minimo():
    resultado = ler_resultado_aprovado(TELA_APROVADO, OPCOES_PARCELA, Decimal("5000"))

    assert resultado.mensagem == (
        "Valores com Seguro Auto Casco, Seguro Acidentes Pessoais Premiado e Seguro Proteção Financeira Total "
        "incluídos. A entrada de R$ 5.000,00 ficou abaixo do mínimo do BV; a simulação usou R$ 7.590,00."
    )


def test_entrada_aplicada_nao_gera_aviso_de_entrada():
    resultado = ler_resultado_aprovado(TELA_APROVADO, OPCOES_PARCELA, Decimal("7590"))

    assert "entrada" not in (resultado.mensagem or "").casefold()


def test_entrada_pedida_fica_dentro_da_faixa_do_bv():
    minimo, maximo = Decimal("5331.40"), Decimal("23000")

    assert entrada_alvo(Decimal("5000"), minimo, maximo) == minimo
    assert entrada_alvo(Decimal("8000"), minimo, maximo) == Decimal("8000")
    assert entrada_alvo(Decimal("25000"), minimo, maximo) == maximo
    assert entrada_alvo(None, minimo, maximo) is None


def test_recusa_login_por_senha():
    erro = ler_recusa_login(
        "Usuário\nSenha\nAtenção\nUsuário ou senha inválidos, tente novamente!\n"
        "Caso ainda não consiga acessar, acione seu Gerente de Relacionamento.\nOk, entendi"
    )
    assert isinstance(erro, CredencialInvalida)
    assert str(erro).startswith("Usuário ou senha inválidos")


def test_recusa_login_fora_do_horario():
    erro = ler_recusa_login("Atenção\nNão é possível logar fora do horário comercial.\nOk, entendi")
    assert isinstance(erro, ForaDoHorario)


def test_recaptcha_no_login_nao_culpa_a_senha():
    erro = ler_recusa_login(
        "Atenção\nNão foi possível validar o acesso (reCAPTCHA). Tente novamente mais tarde.\nOk, entendi"
    )
    assert isinstance(erro, PortalIndisponivel)


def test_login_sem_alerta_nao_culpa_a_senha():
    erro = ler_recusa_login("Parceiro BV\nUsuário\nSenha\nEsqueci a senha\nEntrar")
    assert isinstance(erro, PortalIndisponivel)


def test_valores_em_reais():
    assert formatar_reais(Decimal("75900")) == "R$ 75.900,00"
    assert formatar_reais(Decimal("7590.5")) == "R$ 7.590,50"
    assert digitos_centavos(Decimal("75900")) == "7590000"
    assert interpretar_valor_digitado("75.900,00") == Decimal("75900.00")
    assert interpretar_valor_digitado("75900") == Decimal("75900")
    assert interpretar_valor_digitado("75.900") == Decimal("75900")


def test_tela_de_instabilidade_do_bv_vira_portal_fora_para_repetir():
    aviso = "Não foi possível mostrar as informações agora Por favor, tente de novo mais tarde. Ir para a página inicial"
    erro = com_aviso_do_portal(ErroRobo("O BV não liberou o veículo após a pré-análise"), aviso)
    assert isinstance(erro, PortalIndisponivel)
    assert erro.mensagem_banco == aviso


def test_aviso_de_dado_do_cliente_continua_erro_de_dados():
    original = ErroRobo("O BV não liberou o veículo após a pré-análise")
    erro = com_aviso_do_portal(original, "CPF com restrição para esta operação")
    assert erro is original and erro.mensagem_banco == "CPF com restrição para esta operação"
