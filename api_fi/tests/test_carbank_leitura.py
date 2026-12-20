from decimal import Decimal

import pytest

from app.robos.carbank.formulario import validar
from app.robos.carbank.leitura import ler_simulacao
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel

SIMULACAO = {
    "FlagPreAprovado": False,
    "MensagemErroPreAprovado": None,
    "Regua": {"ValorBaixaProbabilidade": 50, "ValorSujeitoAprovacao": 50, "ValorCreditoPreAprovado": 0},
    "ValorPrincipal": 110000,
    "ValorEntrada": 33000,
    "QuantidadeParcelas": 48,
    "ValorParcela": 2644.69,
    "TaxaClienteMes": 1.96,
    "TaxaClienteAno": 26.23,
    "PercentualCET": 30.59,
    "ValorTAC": 1199,
    "ValorTarifaAvaliacao": 699,
    "ValorSircof": 304.91,
    "NomePacote": "OFERTA - 66896",
    "Agregados": [
        {"Nome": "Prestamista", "Itens": [{"NomeAgregadoItem": "SPF Plus", "Valor": 4647.53, "ValorParcela": 155.19}]},
        {"Nome": "Auto", "Itens": [{"NomeAgregadoItem": "Protege Plus 12 meses", "Valor": 789, "ValorParcela": 26.35}]},
    ],
    "NomeVeiculo": " VOLKSWAGEN GOL 1.0 ",
    "CodigoTabela": "6160305",
    "NomeTabela": "CB SEMI 2 PREMIUM",
}
MODAL = """Outras opções de parcelamento
Plano: 6160305 - CB Semi 2 Premium
PARCELAS TAXA A.M.
× PARCELAS\tTAXA A.M.\tSELECIONAR
24X R$ 4.380,10\t2,06%\tEU QUERO ESSE
36X R$ 3.302,55\t1,93%\tEU QUERO ESSE
48X R$ 2.826,23\t1,96%\tEU QUERO ESSE
60X R$ 2.547,80\t2,00%\tEU QUERO ESSE"""
TELA = "Convencional 48x R$ 2.826,23 Vencimento da 1ª parcela em 11/01/2027 Eu quero esse"


SUJEITO = {**SIMULACAO, "ValorEntrada": 66000}


def test_le_simulacao_em_analise_com_prazos_do_modal():
    resultado = ler_simulacao(SUJEITO, MODAL, TELA)
    assert resultado.status == "aprovado"
    assert resultado.mensagem.startswith("Sujeito à análise")
    assert "Troca Sempre" in resultado.mensagem
    assert [p.prazo for p in resultado.parcelas] == [48, 24, 36, 60]
    assert resultado.parcelas[0].valor == Decimal("2826.23")
    assert {p.situacao for p in resultado.parcelas} == {"avaliar"}
    assert resultado.valor_financiado == Decimal("44000")
    assert resultado.cet_anual == Decimal("30.59")
    assert [s.nome for s in resultado.seguros] == ["Prestamista (SPF Plus)", "Auto (Protege Plus 12 meses)"]
    assert [t.valor for t in resultado.tarifas] == [Decimal("1199"), Decimal("699"), Decimal("304.91")]
    assert resultado.primeiro_vencimento == "11/01/2027"
    assert resultado.tabela_comercial == "6160305 - CB SEMI 2 PREMIUM"
    assert resultado.veiculo == "VOLKSWAGEN GOL 1.0"


def test_regua_cinza_nao_marca_reprovado():
    resultado = ler_simulacao(SIMULACAO, MODAL, TELA)
    assert resultado.status == "aprovado"
    assert resultado.parcelas
    assert {p.situacao for p in resultado.parcelas} == {"avaliar"}


def test_regua_na_faixa_pre_aprovada_aprova():
    dados = {
        **SIMULACAO,
        "ValorEntrada": 66000,
        "Regua": {"ValorBaixaProbabilidade": 20, "ValorSujeitoAprovacao": 30, "ValorCreditoPreAprovado": 50},
    }
    resultado = ler_simulacao(dados, MODAL)
    assert resultado.status == "aprovado"
    assert resultado.mensagem.startswith("Crédito pré-aprovado")
    assert {p.situacao for p in resultado.parcelas} == {"aprovado"}
    assert resultado.entrada_minima == Decimal("55000")


def test_pre_aprovado_marca_parcelas_aprovadas():
    resultado = ler_simulacao({**SUJEITO, "FlagPreAprovado": True}, MODAL)
    assert resultado.mensagem.startswith("Crédito pré-aprovado")
    assert {p.situacao for p in resultado.parcelas} == {"aprovado"}


def test_sem_modal_usa_parcela_com_seguros():
    resultado = ler_simulacao(SUJEITO)
    assert [(p.prazo, p.valor) for p in resultado.parcelas] == [(48, Decimal("2826.23"))]


def test_ignora_modal_de_outro_plano():
    resultado = ler_simulacao(SUJEITO, MODAL.replace("6160305", "7770001"))
    assert [p.prazo for p in resultado.parcelas] == [48]


def test_regua_indica_entrada_para_pre_aprovar():
    dados = {
        **SIMULACAO,
        "ValorEntrada": 33000,
        "Regua": {"ValorBaixaProbabilidade": 20, "ValorSujeitoAprovacao": 40, "ValorCreditoPreAprovado": 40},
    }
    resultado = ler_simulacao(dados)
    assert resultado.status == "aprovado"
    assert "entrada a partir de" in resultado.mensagem
    assert "60%" in resultado.mensagem
    assert resultado.entrada_minima == Decimal("66000")


def test_sem_parcela_e_portal_indisponivel():
    with pytest.raises(PortalIndisponivel):
        ler_simulacao({**SIMULACAO, "ValorParcela": None})


PEDIDO = PedidoSimulacao(
    cpf="00000000000",
    placa="ABC1D23",
    valor_veiculo=Decimal("110000"),
    data_nascimento="1990-01-31",
    telefone="5547999998888",
    nome="Cliente Teste",
    email="cliente@exemplo.com",
    quilometragem=30000,
)


@pytest.mark.parametrize(
    "mudanca",
    [{"nome": None}, {"nome": "Cliente"}, {"email": "sem-arroba"}, {"quilometragem": None}, {"telefone": "4733334444"}],
)
def test_validar_exige_campos_do_carbank(mudanca):
    with pytest.raises(ErroRobo):
        validar(PEDIDO.model_copy(update=mudanca))


def test_validar_aceita_pedido_completo():
    validar(PEDIDO)


def test_avisa_quando_a_simulacao_usou_a_entrada_da_faixa_laranja():
    resultado = ler_simulacao(SUJEITO, MODAL, TELA, entrada_pedida=Decimal("33000"))
    assert resultado.status == "aprovado"
    assert resultado.entrada == Decimal("66000")
    assert "R$ 33.000,00" in resultado.mensagem
    assert "R$ 66.000,00" in resultado.mensagem
    assert "laranja" in resultado.mensagem.casefold()


def test_card_avisa_a_cor_da_regua_da_entrada_mostrada():
    cinza = ler_simulacao(SIMULACAO, MODAL, TELA)
    laranja = ler_simulacao(SUJEITO, MODAL, TELA)
    azul = ler_simulacao(
        {
            **SIMULACAO,
            "ValorEntrada": 66000,
            "Regua": {"ValorBaixaProbabilidade": 20, "ValorSujeitoAprovacao": 30, "ValorCreditoPreAprovado": 50},
        },
        MODAL,
    )
    ajustada = ler_simulacao(SUJEITO, MODAL, TELA, entrada_pedida=Decimal("33000"))

    assert "A entrada apresentada no card está na régua cinza." in cinza.mensagem
    assert "A entrada apresentada no card está na régua laranja." in laranja.mensagem
    assert "A entrada apresentada no card está na régua azul." in azul.mensagem
    assert "A entrada apresentada no card está na régua laranja." in ajustada.mensagem


def test_taxa_do_prazo_vem_do_modal_quando_o_json_ficou_na_entrada_cinza():
    dados = {**SUJEITO, "TaxaClienteMes": 2.10, "TaxaClienteAno": 28.00}
    resultado = ler_simulacao(dados, MODAL, TELA)
    assert resultado.taxa_mensal == Decimal("1.96")
    assert resultado.parcelas[0].prazo == 48
