from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.robos.modelos import ErroRobo
from app.robos.teclado import digitar_moeda, digitar_texto
from app.robos.valores import formatar_reais


class CampoFalso:
    """Input de portal. `perde` são as teclas (por ordem) que o servidor engole."""

    def __init__(self, moeda: bool = False, perde: tuple[int, ...] = (), engole_tudo: bool = False):
        self.moeda = moeda
        self.perde = set(perde)
        self.engole_tudo = engole_tudo
        self.caracteres = ""
        self.teclas = 0
        self.tabs = 0
        self.page = SimpleNamespace(wait_for_timeout=lambda _ms: None)

    def click(self, **_):
        pass

    def input_value(self) -> str:
        if not self.moeda:
            return self.caracteres
        if not self.caracteres:
            return ""
        return formatar_reais(Decimal(int(self.caracteres)) / 100).removeprefix("R$ ")

    def press(self, tecla: str) -> None:
        if tecla == "Backspace":
            self.caracteres = ""
        elif tecla == "Tab":
            self.tabs += 1
        elif tecla != "Control+A":
            self.teclas += 1
            if not self.engole_tudo and self.teclas not in self.perde:
                self.caracteres += tecla


def test_nome_recupera_letra_perdida():
    from app.robos.carbank.formulario import _digitar_livre

    campo = CampoFalso(perde=(2,))

    _digitar_livre(campo, "Ana Luz", "Nome")

    assert campo.input_value() == "Ana Luz"
    assert campo.tabs == 1
    campo = CampoFalso()

    digitar_texto(campo, "QIF2G38", "Placa")

    assert campo.input_value() == "QIF2G38"
    assert campo.tabs == 1


def test_placa_recupera_tecla_perdida():
    campo = CampoFalso(perde=(3, 5))

    digitar_texto(campo, "QIF2G38", "Placa")

    assert campo.input_value() == "QIF2G38"


def test_placa_ignora_mascara_e_caixa():
    campo = CampoFalso()
    digitar_texto(campo, "qif2g38", "Placa")
    assert campo.input_value() == "qif2g38"


def test_placa_que_nunca_confere_gera_erro_claro():
    campo = CampoFalso(engole_tudo=True)

    with pytest.raises(ErroRobo, match="Placa ficou"):
        digitar_texto(campo, "QIF2G38", "Placa")


def test_valor_em_centavos_sem_perder_zeros():
    campo = CampoFalso(moeda=True, perde=(6, 7))

    digitar_moeda(campo, Decimal("80900"), "Valor do veículo")

    assert campo.input_value() == "80.900,00"
    assert campo.tabs >= 1


class MascaraSemSelecionarTudo(CampoFalso):
    """Máscara de moeda (Omni) que ignora selecionar tudo: cada Backspace apaga um dígito."""

    def __init__(self, valor: str):
        super().__init__(moeda=True)
        self.caracteres = valor
        self.preenchido = False

    def press(self, tecla: str) -> None:
        if tecla == "Backspace":
            self.caracteres = self.caracteres[:-1]
        elif tecla not in ("ControlOrMeta+A", "End"):
            super().press(tecla)

    def fill(self, _texto: str) -> None:
        self.preenchido = True


def test_moeda_apaga_digito_a_digito_quando_selecionar_tudo_nao_funciona():
    campo = MascaraSemSelecionarTudo("3049680")

    digitar_moeda(campo, Decimal("30000"), "Entrada")

    assert campo.input_value() == "30.000,00"
    assert not campo.preenchido


def test_valor_que_nunca_confere_gera_erro_claro():
    campo = CampoFalso(moeda=True, engole_tudo=True)

    with pytest.raises(ErroRobo, match="Entrada ficou"):
        digitar_moeda(campo, Decimal("40000"), "Entrada")
