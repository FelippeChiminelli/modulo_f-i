from decimal import Decimal

import pytest

from app.robos.c6.formulario import decisao_da_placa
from app.robos.c6.leitura import frase_celular_em_uso, limites_da_entrada, ler_ofertas, nota_entrada_ajustada
from app.robos.modelos import ErroRobo

TELA = """
Simulação e Proposta 2 de 3 SIMULAÇÃO DE FINANCIAMENTO
VEÍCULOS LEVES | HONDA HR-V EXL 1.8 FLEXONE 16V 5P AUT. - 2020 • R$ 107.900,00 error
Altas chances de aprovação! Feche este contrato e ganhe 3x mais Pontos Átomos no C6 Recompensas.
Entrada Financiamento R$ 57.900,00 Padrão Balão Pula Mês
60x de R$ 1.711,00 48x de R$ 1.936,00 36x de R$ 2.336,00 24x de R$ 3.168,00 12x de R$ 5.785,00 6x de R$ 10.969,00
Personalizar parcelamento Valores com Seguro Proteção Financeira e Seguro Proteção Premiada incluídos.
Configurações adicionais de simulação Seguro Proteção Financeira Proteção básica Por apenas R$ 78,30 incluído em cada parcela
Seguro Proteção Premiada Garanta proteção em caso de acidentes e concorra a prêmios mensais Por apenas R$ 14,82 incluído em cada parcela
Assistência Veicular Resolva os imprevistos do dia a dia Por apenas R$ 21,79 incluído em cada parcela Incluir Assistência
Tarifas keyboard_arrow_right Configurações do lojista keyboard_arrow_right Custos detalhados keyboard_arrow_right
Entrada de R$ 50.000,00 48 parcelas de R$ 1.936,00 (Com seguros) CONTINUAR
Vencimento: 06/01/2027
Custos detalhados close Valor liberado R$ 57.900,00 Seguro proteção financeira R$ 2.511,44
Seguro proteção premiada R$ 475,39 Tarifa de avaliação do bem R$ 910,00 Tarifa de cadastro R$ 0,00
Registro contrato R$ 304,91 Imposto (IOF) R$ 2.000,02 Valor financiado R$ 64.101,76
Taxa % a.m 1,61% Taxa % a.a 21,12% CET % a.m 2,09% CET % a.a 28,13% Parcelas 48x de R$ 1.936,00
Valor de entrada R$ 50.000,00 Total a pagar R$ 92.928,00 FECHAR
Retorno: 0%
"""

RECUSA = """
Simulação e Proposta 1 de 3 Dados do cliente e veículo Valor do Veículo * Valor de entrada SIMULAR
Proposta não atende requisitos Fora da Politica (Consulte seu Gerente de Negócios C6 Bank) AJUSTAR PROPOSTA VOLTAR PARA O INÍCIO
"""


def test_aviso_de_entrada_minima_explica_o_valor_usado():
    aviso = (
        "Valor de entrada abaixo do mínimo O valor foi alterado automaticamente. "
        "Entrada De R$ 6.990,00 Para R$ 33.195,00 ENTENDI"
    )

    assert nota_entrada_ajustada(aviso) == (
        "A entrada de R$ 6.990,00 ficou abaixo do mínimo do C6; a simulação usou R$ 33.195,00."
    )
    assert nota_entrada_ajustada("Altas chances de aprovação") is None
    assert "simulação usou R$ 33.195,00" in (ler_ofertas(aviso + " " + TELA).mensagem or "")


def test_le_parcelas_custos_e_veiculo():
    resultado = ler_ofertas(TELA)

    assert resultado.status == "aprovado"
    assert resultado.veiculo == "HONDA HR-V EXL 1.8 FLEXONE 16V 5P AUT. - 2020"
    assert resultado.valor_veiculo == Decimal("107900.00")
    assert resultado.entrada == Decimal("50000.00")
    assert resultado.valor_liberado == Decimal("57900.00")
    assert resultado.valor_financiado == Decimal("57900.00")
    assert resultado.prazo_selecionado == 48
    assert [p.prazo for p in resultado.parcelas] == [48, 60, 36, 24, 12, 6]
    assert resultado.parcelas[0].valor == Decimal("1936.00")
    assert {p.situacao for p in resultado.parcelas} == {"aprovado"}
    assert (resultado.taxa_mensal, resultado.taxa_anual) == (Decimal("1.61"), Decimal("21.12"))
    assert (resultado.cet_mensal, resultado.cet_anual) == (Decimal("2.09"), Decimal("28.13"))
    assert resultado.primeiro_vencimento == "06/01/2027"
    assert resultado.retorno == "0%"
    assert resultado.mensagem.startswith("Altas chances de aprovação.")


def test_seguros_com_parcela_e_total():
    seguros = {s.nome: (s.parcela_mensal, s.total) for s in ler_ofertas(TELA).seguros}

    assert seguros == {
        "Seguro proteção financeira": (Decimal("78.30"), Decimal("2511.44")),
        "Seguro proteção premiada": (Decimal("14.82"), Decimal("475.39")),
    }


def test_assistencia_nao_vira_seguro_quando_os_seguros_ainda_nao_apareceram():
    inicio = TELA.index("Configurações adicionais de simulação Seguro")
    fim = TELA.index("Assistência Veicular")
    tela = TELA[:inicio] + "Configurações adicionais de simulação " + TELA[fim:]

    assert ler_ofertas(tela).seguros == []


def test_tarifas_sem_as_zeradas():
    tarifas = {t.nome: t.valor for t in ler_ofertas(TELA).tarifas}

    assert tarifas == {
        "Tarifa de avaliação do bem": Decimal("910.00"),
        "Registro do contrato": Decimal("304.91"),
        "IOF": Decimal("2000.02"),
    }


def test_sem_altas_chances_as_parcelas_ficam_para_avaliar():
    tela = TELA.replace("Altas chances", "Médias chances")

    assert {p.situacao for p in ler_ofertas(tela).parcelas} == {"avaliar"}


def test_recusa_fora_da_politica():
    resultado = ler_ofertas(RECUSA)

    assert resultado.status == "reprovado"
    assert resultado.mensagem == (
        "Proposta não atende requisitos. Fora da Politica (Consulte seu Gerente de Negócios C6 Bank)"
    )


MARCADORES = "Marcadores: min=32 recommended=48 max=303.984 current=160.16"


def test_entrada_minima_e_maxima_pelos_marcadores_do_circulo():
    limites = limites_da_entrada(MARCADORES, Decimal("99900"), Decimal("50000"))

    assert limites["min"] == Decimal("9990.00")
    assert limites["max"] == Decimal("94900.00")
    assert limites["recommended"] == Decimal("14985.00")


def test_marcador_atual_fora_da_escala_descarta_os_limites():
    assert limites_da_entrada(MARCADORES, Decimal("99900"), Decimal("30000")) == {}
    assert limites_da_entrada("sem marcadores", Decimal("99900"), Decimal("50000")) == {}


def test_tela_completa_preenche_a_entrada_minima():
    graus = Decimal(50000) / Decimal(107900) * 320
    resultado = ler_ofertas(f"{TELA}\nMarcadores: min=32 max=300 current={graus:.3f}")

    assert resultado.entrada_minima == Decimal("10790.00")
    assert resultado.entrada_maxima == Decimal("101156.00")


def test_celular_em_uso_nao_e_queda_do_portal():
    texto = (
        "Número de celular em uso O número de celular inserido já foi utilizado por outro CPF. "
        "Utilizando um número novo, você aumenta as chances de aprovação do financiamento. "
        "Tem certeza que quer continuar? ALTERAR NÚMERO CONTINUAR"
    )

    assert "outro CPF" in frase_celular_em_uso(texto)
    assert frase_celular_em_uso("Sistema indisponível") is None


def test_sem_parcelas_e_sem_recusa_e_erro():
    with pytest.raises(ErroRobo):
        ler_ofertas("Simulação e Proposta 2 de 3 CONTINUAR")


def test_marca_aparecendo_ainda_espera_o_modelo():
    assert decisao_da_placa("TIIDA", "NISSAN", None) == "pronto"
    assert decisao_da_placa("", "NISSAN", None) == "esperar"
    assert decisao_da_placa("", "NISSAN", "Placa não encontrada") == "esperar"
    assert decisao_da_placa("", "", "Placa não encontrada") == "recusada"
