"""Digitação tecla a tecla, conferida contra o que o portal mostra.

Os portais recriam o input a cada tecla (máscaras, Angular). No servidor, uma sequência
digitada de uma vez perde teclas: a placa sai incompleta e o valor perde zeros.
Aqui cada tecla espera o campo mudar antes da próxima, e o texto final é conferido.
"""

import re
from decimal import Decimal

from playwright.sync_api import Error as ErroPlaywright

from app.robos.modelos import PortalIndisponivel
from app.robos.valores import digitos_centavos, formatar_reais, ler_reais, zeros_faltantes

ESPERAS_POR_TECLA = 25
ESPERA_TECLA_MS = 40


def pressionar_tecla(campo, tecla: str) -> None:
    """Uma tecla, esperando o campo reagir. Se nada mudou, repete uma vez."""
    antes = campo.input_value()
    _enviar_tecla(campo, tecla)
    for _ in range(ESPERAS_POR_TECLA):
        if campo.input_value() != antes:
            return
        campo.page.wait_for_timeout(ESPERA_TECLA_MS)
    if campo.input_value() == antes:
        _enviar_tecla(campo, tecla)


def _enviar_tecla(campo, tecla: str) -> None:
    """O press só aceita tecla do teclado; acento e cedilha entram como texto."""
    try:
        campo.press(tecla)
    except ErroPlaywright as erro:
        if "Unknown key" not in erro.message:
            raise
        campo.press_sequentially(tecla)


def limpar_campo(campo, forcar_clique: bool = False) -> None:
    campo.click(force=forcar_clique)
    campo.press("ControlOrMeta+A")
    campo.press("Backspace")
    # Algumas máscaras de moeda (C6, Omni) ignoram selecionar tudo e devolvem o valor inteiro.
    restante = campo.input_value()
    if restante:
        campo.press("End")
        for _ in range(len(restante)):
            campo.press("Backspace")
    if campo.input_value():
        campo.fill("")


def digitar_texto(campo, texto: str, nome: str, forcar_clique: bool = False) -> None:
    """Letras e números (placa). Confere ignorando máscara e caixa; tenta de novo uma vez."""
    for _ in range(2):
        limpar_campo(campo, forcar_clique)
        for caractere in texto:
            pressionar_tecla(campo, caractere)
        if _mesmo_texto(campo.input_value(), texto):
            campo.press("Tab")
            return
    raise PortalIndisponivel(f"{nome} ficou '{campo.input_value()}', esperado '{texto}'")


def digitar_moeda(campo, valor: Decimal, nome: str, forcar_clique: bool = False) -> None:
    """Máscara de centavos: digita 75900 como 7590000, um dígito por vez, e confere o total."""
    for _ in range(2):
        _escrever_moeda(campo, valor, forcar_clique)
        if not moeda_confere(campo.input_value(), valor):
            continue
        campo.press("Tab")
        if moeda_confere(campo.input_value(), valor):
            return
    esperado = formatar_reais(valor).removeprefix("R$ ")
    raise PortalIndisponivel(f"{nome} ficou '{campo.input_value()}', esperado '{esperado}'")


def moeda_confere(texto: str, valor: Decimal) -> bool:
    lido = ler_reais(texto or "")
    return lido is not None and lido == valor.quantize(Decimal("0.01"))


def _escrever_moeda(campo, valor: Decimal, forcar_clique: bool) -> None:
    limpar_campo(campo, forcar_clique)
    for digito in digitos_centavos(valor):
        pressionar_tecla(campo, digito)
    # Última rede de proteção: a máscara às vezes engole os zeros do fim.
    for _ in range(zeros_faltantes(ler_reais(campo.input_value() or ""), valor)):
        pressionar_tecla(campo, "0")


def _mesmo_texto(lido: str, esperado: str) -> bool:
    def normalizar(texto: str) -> str:
        return re.sub(r"[^0-9A-Za-z]", "", texto or "").upper()

    return normalizar(lido) == normalizar(esperado)
