from decimal import Decimal

import pytest
from playwright.sync_api import Error as ErroPlaywright

from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.safra.formulario import indice_do_agente, validar
from app.robos.safra.leitura import farol_da_entrada, ler_simulacao
from app.robos.safra.robo import _falha_do_portal, frase_login_recusado
from app.robos.safra.versao import (
    indice_escolhido,
    indice_mais_proximo,
    indice_na_lista,
    opcoes_reais,
    sem_espacos,
    resolver_versao_em_branco,
    versao_para_escolher,
)

CONDICOES_60 = [
    {"farol": 1, "entradaMinima": 0.0, "entradaMaxima": 53159.99},
    {"farol": 3, "entradaMinima": 53160.0, "entradaMaxima": 86037.47},
    {"farol": 4, "entradaMinima": 86037.48, "entradaMaxima": 127900.0},
]
CONDICOES_36 = [
    {"farol": 3, "entradaMinima": 0.0, "entradaMaxima": 99983.78},
    {"farol": 4, "entradaMinima": 99983.79, "entradaMaxima": 127900.0},
]


def _calculo(prazo: int, parcela: float) -> dict:
    return {
        "prazo": prazo,
        "fluxo": [{"numero": 1, "dataVencimento": "2027-01-11T00:00:00", "valor": parcela}],
        "segurosIndividualizados": [{"id": 52, "valor": 5166.4567386081}],
        "taxaEfetiva": 2.049841,
        "taxaNetAno": 27.5698335109487,
        "taxaCetMes": 2.502145,
        "taxaCetAno": 34.522658208695,
        "valorFinanciado": 92266.25665,
        "valorIof": 2191.720301,
        "valorIofAdicional": 323.16961,
        "valorRegistro": 304.91,
        "valorTA": 400.0,
        "valorTC": 980.0,
    }


FAROL = {
    "condicoesFarol": [{"prazo": 36, "condicoes": CONDICOES_36}, {"prazo": 60, "condicoes": CONDICOES_60}],
    "executarCalculoPricingResponse": [_calculo(60, 2705.871271), _calculo(36, 3665.0612)],
    "segurosPrestamista": [{"idSeguro": 52, "descricao": "SAFRA SEGURADORA - (SAFRA 6- 5,60) VIDA + INV.PERM + DESEMP."}],
    "simulacaoFinanciamento": {"detalhes": {"tabela": {"idTabela": 505175, "descricao": "LOJA ESP 05 00 0000"}}},
}
VEICULO = {"marca": "PEUGEOT", "modelo": "EXPERT", "descricao": "CARGO 1.5 HDI TB    4P BAS D", "anoModelo": 2024}
TELA = "CONDIÇÕES DE FINANCIAMENTO\n60 PARCELAS DE:\nR$ 2.705,87\nSFR\nR3\nEMPRESA"


def test_agente_ignora_o_selecione_e_pega_o_primeiro_nome():
    assert indice_do_agente(["Selecione...", "Loja Centro"]) == 1
    assert indice_do_agente(["Selecione..."]) is None
    assert indice_do_agente(["No items found"]) is None
    assert indice_do_agente(["Ana", "Bruno"]) == 0


def test_le_todos_os_prazos_com_o_maior_primeiro():
    resultado = ler_simulacao(FAROL, VEICULO, Decimal("132900"), Decimal("50000"), TELA)
    assert resultado.status == "aprovado"
    assert [p.prazo for p in resultado.parcelas] == [60, 36]
    assert resultado.prazo_selecionado == 60
    assert resultado.parcelas[0].valor == Decimal("2705.87")
    assert resultado.parcelas[1].valor == Decimal("3665.06")


def test_farol_cinza_fica_sujeito_a_analise_com_entrada_sugerida():
    resultado = ler_simulacao(FAROL, VEICULO, Decimal("132900"), Decimal("50000"), TELA)
    assert {p.prazo: p.situacao for p in resultado.parcelas} == {60: "avaliar", 36: "aprovado"}
    assert resultado.mensagem.startswith("Pré-analisado pelo Safra com menor chance")
    assert "R$ 53.160,00 (60x)" in resultado.mensagem
    assert "Valores com SAFRA SEGURADORA - (SAFRA 6- 5,60) VIDA + INV.PERM + DESEMP. incluído." in resultado.mensagem
    assert "A entrada apresentada no card está na régua cinza." in resultado.mensagem


def test_card_avisa_a_cor_da_regua_da_entrada_mostrada():
    cinza = ler_simulacao(FAROL, VEICULO, Decimal("132900"), Decimal("50000"), TELA)
    verde = ler_simulacao(FAROL, VEICULO, Decimal("132900"), Decimal("60000"), TELA)
    azul = ler_simulacao(FAROL, VEICULO, Decimal("132900"), Decimal("90000"), TELA)
    assert "A entrada apresentada no card está na régua cinza." in cinza.mensagem
    assert "A entrada apresentada no card está na régua verde." in verde.mensagem
    assert "A entrada apresentada no card está na régua azul." in azul.mensagem


def test_quando_a_entrada_sobe_da_cinza_o_card_avisa_a_troca():
    detalhes = {**FAROL["simulacaoFinanciamento"]["detalhes"], "valores": {"valorEntrada": 53160.0}}
    dados = {**FAROL, "simulacaoFinanciamento": {"detalhes": detalhes}}

    resultado = ler_simulacao(dados, VEICULO, Decimal("132900"), Decimal("50000"), TELA)

    assert resultado.entrada == Decimal("53160.00")
    assert "A entrada de R$ 50.000,00 ficou na régua cinza do Safra" in resultado.mensagem
    assert "a simulação usou R$ 53.160,00" in resultado.mensagem
    assert "A entrada apresentada no card está na régua verde." in resultado.mensagem


def test_sem_faixa_verde_a_entrada_cinza_permanece_e_o_card_avisa():
    farol = [{"prazo": 60, "condicoes": [{"farol": 1, "entradaMinima": 0.0, "entradaMaxima": 127900.0}]}]
    dados = {**FAROL, "condicoesFarol": farol, "executarCalculoPricingResponse": [_calculo(60, 2705.871271)]}

    resultado = ler_simulacao(dados, VEICULO, Decimal("132900"), Decimal("50000"), TELA)

    assert resultado.entrada == Decimal("50000")
    assert resultado.parcelas[0].situacao == "avaliar"
    assert "A entrada apresentada no card está na régua cinza." in resultado.mensagem
    assert "a simulação usou" not in resultado.mensagem


def test_card_lista_todos_os_seguros_incluidos():
    seguros = [{"id": 52, "valor": 4771.13}, {"id": 7, "valor": 2100.0}, {"id": 8, "valor": 1100.0}]
    nomes = [
        {"idSeguro": 52, "descricao": "SAFRA SEGURADORA - VIDA"},
        {"idSeguro": 7, "descricao": "PARCELA PROTEGIDA"},
        {"idSeguro": 8, "descricao": "BENS PROTEGIDOS AUTO"},
    ]
    calculo = {**_calculo(60, 2303.6), "segurosIndividualizados": seguros}
    dados = {**FAROL, "executarCalculoPricingResponse": [calculo], "segurosPrestamista": nomes}

    resultado = ler_simulacao(dados, VEICULO, Decimal("132900"), Decimal("60000"), TELA)

    assert "Valores com SAFRA SEGURADORA - VIDA, PARCELA PROTEGIDA e BENS PROTEGIDOS AUTO incluídos." in resultado.mensagem
    assert "A entrada apresentada no card está na régua verde." in resultado.mensagem
    assert [s.nome for s in resultado.seguros] == ["SAFRA SEGURADORA - VIDA", "PARCELA PROTEGIDA", "BENS PROTEGIDOS AUTO"]


def test_entrada_na_faixa_boa_aprova():
    resultado = ler_simulacao(FAROL, VEICULO, Decimal("132900"), Decimal("60000"), TELA)
    assert {p.situacao for p in resultado.parcelas} == {"aprovado"}
    assert resultado.mensagem.startswith("Pré-analisado pelo Safra com boa chance")


def test_le_taxas_tarifas_seguro_e_dados_da_tela():
    resultado = ler_simulacao(FAROL, VEICULO, Decimal("132900"), Decimal("50000"), TELA)
    assert resultado.valor_liberado == Decimal("82900")
    assert resultado.valor_financiado == Decimal("92266.26")
    assert resultado.taxa_mensal == Decimal("2.049841")
    assert resultado.cet_anual == Decimal("34.522658208695")
    assert {t.nome: t.valor for t in resultado.tarifas} == {
        "Tarifa de cadastro": Decimal("980.00"),
        "Tarifa de avaliação do bem": Decimal("400.00"),
        "Registro de contrato": Decimal("304.91"),
        "IOF": Decimal("2514.89"),
    }
    seguro = resultado.seguros[0]
    assert seguro.nome.startswith("SAFRA SEGURADORA - (SAFRA 6- 5,60)")
    assert seguro.total == Decimal("5166.46")
    assert seguro.parcela_mensal == Decimal("151.52")
    assert resultado.primeiro_vencimento == "11/01/2027"
    assert resultado.tabela_comercial == "505175 - LOJA ESP 05 00 0000"
    assert resultado.retorno == "R3"
    assert resultado.veiculo == "PEUGEOT EXPERT CARGO 1.5 HDI TB 4P BAS D 2024"


def test_entrada_abaixo_do_minimo_usa_a_do_safra_e_avisa_no_card():
    farol = [{"prazo": 60, "condicoes": CONDICOES_60, "entradaMinimaSlider": 13290.0, "entradaMaximaSlider": 127900.0}]
    detalhes = {**FAROL["simulacaoFinanciamento"]["detalhes"], "valores": {"valorEntrada": 86037.48, "valorEntradaDesejado": 6000.0}}
    dados = {**FAROL, "condicoesFarol": farol, "simulacaoFinanciamento": {"detalhes": detalhes}}

    resultado = ler_simulacao(dados, VEICULO, Decimal("132900"), Decimal("6000"), TELA)

    assert resultado.entrada == Decimal("86037.48")
    assert (resultado.entrada_minima, resultado.entrada_maxima) == (Decimal("13290"), Decimal("127900"))
    assert resultado.valor_liberado == Decimal("46862.52")
    assert resultado.parcelas[0].situacao == "aprovado"
    assert resultado.mensagem.startswith(
        "A entrada de R$ 6.000,00 ficou abaixo do mínimo de R$ 13.290,00 do Safra; a simulação usou R$ 86.037,48."
    )


def test_sem_farol_a_situacao_fica_desconhecida():
    dados = {**FAROL, "condicoesFarol": []}
    resultado = ler_simulacao(dados, VEICULO, Decimal("132900"), None, "")
    assert {p.situacao for p in resultado.parcelas} == {"desconhecida"}
    assert resultado.entrada == Decimal(0)
    assert resultado.retorno is None


def test_sem_calculo_e_falha_do_portal():
    with pytest.raises(PortalIndisponivel):
        ler_simulacao({**FAROL, "executarCalculoPricingResponse": []}, VEICULO, Decimal("132900"), None)


@pytest.mark.parametrize(
    ("entrada", "farol"), [("0", 1), ("53159.99", 1), ("53160", 3), ("90000", 4), ("200000", None)]
)
def test_farol_da_entrada(entrada, farol):
    assert farol_da_entrada(CONDICOES_60, Decimal(entrada)) == farol


def test_validar_exige_celular_e_entrada_menor():
    base = {"cpf": "00000000000", "placa": "ABC1D23", "valor_veiculo": Decimal("50000")}
    with pytest.raises(ErroRobo, match="celular"):
        validar(PedidoSimulacao(**base))
    with pytest.raises(ErroRobo, match="entrada"):
        validar(PedidoSimulacao(**base, telefone="47999999999", entrada=Decimal("50000")))
    validar(PedidoSimulacao(**base, telefone="(47) 99999-9999", entrada=Decimal("10000")))


def test_versao_da_lista_e_da_api_comparam_sem_espacos():
    assert sem_espacos(" CARGO 1.5 HDI TB4P BAS D  ") == sem_espacos("CARGO 1.5 HDI TB    4P BAS D")


def test_versao_da_api_abreviada_acha_a_unica_parecida_na_lista():
    lista = [
        "PREMIER 1.0 TB 12V AT64P BAS AG",
        "PREMIER 1.0 TB 12V AT64P BLI AG",
        "PREMIER 1.0 TB 12V AT64P BLI AG",
        "PREMIER 1.0 TB 12V AT64P COM AG",
    ]

    assert indice_na_lista(lista, "PREMIER 1.0 TB 12V A4P COM AG") == 3
    assert indice_na_lista(lista, "PREMIER 1.0 TB 12V AT64P BAS AG") == 0
    assert indice_na_lista(lista, "LT 1.0 TB 12V A4P COM AG") is None


def test_versao_em_branco_abre_a_escolha_no_crm():
    assert resolver_versao_em_branco(True, ["BAS AG", "COM AG"]) == "perguntar"
    assert resolver_versao_em_branco(True, ["SÓ UMA"]) == "perguntar"
    assert resolver_versao_em_branco(True, []) == "vazia"
    assert resolver_versao_em_branco(False, ["BAS AG"]) == "seguir"


def test_um_veiculo_na_api_ainda_abre_a_lista_com_essa_dica():
    assert versao_para_escolher(None, ["CIVIC LXS 1.8"]) == "CIVIC LXS 1.8"
    assert versao_para_escolher("COM AG", ["CIVIC LXS 1.8"]) == "COM AG"
    assert versao_para_escolher(None, ["BAS", "COM"]) is None


def test_lista_com_uma_versao_e_clicada_mesmo_sem_bater_com_a_dica():
    assert indice_escolhido(["Selecione...", "CIVIC LXS FLEX"], "CIVIC LXS 1.8") == 1
    assert indice_escolhido(["No items found", "CIVIC LXS FLEX", "CIVIC LXS FLEX"], None) == 1


def test_versao_com_grafia_diferente_pede_escolha_e_a_escolhida_entra():
    lista = [
        "No items found",
        "LIMITED 4X2 1.3 T270 TB AT64P BAS AG",
        "LIMITED 4X2 1.3 T270 TB AT64P BLI AG",
        "LIMITED 4X2 1.3 T270 TB AT64P BLI AG",
        "LIMITED 4X2 1.3 T270 TB AT64P COM AG",
    ]

    assert indice_escolhido(lista, "LIMITED 4X2 1.3 T2704P COM AG") is None
    assert opcoes_reais(lista) == [
        "LIMITED 4X2 1.3 T270 TB AT64P BAS AG",
        "LIMITED 4X2 1.3 T270 TB AT64P BLI AG",
        "LIMITED 4X2 1.3 T270 TB AT64P COM AG",
    ]
    escolhida = "LIMITED 4X2 1.3 T270 TB AT64P COM AG"
    assert indice_escolhido(lista, escolhida) == 4
    assert indice_mais_proximo(
        ["LIMITED 4X2 1.3 T2704P BAS AG", "LIMITED 4X2 1.3 T2704P COM AG"], escolhida
    ) == 1


def test_aviso_sem_tabela_vira_recusa_do_veiculo():
    aviso = "TABELAS NÃO CONTEMPLAM VEÍCULO NENHUMA DAS TABELAS CONTEMPLA O ANO MODELO DO VEÍCULO DIGITADO"

    falha = _falha_do_portal(ErroPlaywright("Locator.click: Timeout 30000ms exceeded."), aviso)

    assert type(falha) is ErroRobo
    assert falha.mensagem_banco == "Nenhuma tabela do Safra contempla o ano modelo deste veículo."


def test_outro_aviso_continua_portal_indisponivel():
    falha = _falha_do_portal(ErroPlaywright("Timeout"), "Erro inesperado")

    assert isinstance(falha, PortalIndisponivel)


def test_frase_vermelha_de_senha_invalida_e_recusa_de_login():
    assert frase_login_recusado("Usuário e/ou senha inválido(s)") == "Usuário e/ou senha inválido(s)."
    assert frase_login_recusado("Esqueci minha senha") is None
    assert frase_login_recusado(None, "Bem-vindo ao sistema") is None


def test_credencial_expirada_nao_repete_o_contato_do_aviso():
    aviso = "Suas credenciais encontram-se expiradas. Enviamos um email para a@b.com e um SMS para 11999999999"
    assert frase_login_recusado(aviso) == "Suas credenciais encontram-se expiradas."
