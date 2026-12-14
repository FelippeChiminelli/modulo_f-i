"""Modelo do veículo na Creditas: a placa preenche a marca e os anos; o modelo vem sozinho
só quando há uma opção. Com várias, o vendedor escolhe a versão."""

import time

from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos.creditas import seletores as s
from app.robos.modelos import ErroRobo, VersaoAmbigua
from app.robos.versoes import indice_da_versao

ESPERA_PLACA_S = 15
ESPERA_LISTA_S = 6


def escolher_modelo(pagina: Page, versao: str | None) -> str:
    """Devolve o modelo preenchido; levanta VersaoAmbigua quando a lista tem várias versões."""
    campo = pagina.locator(s.MODELO)
    marca = pagina.locator(s.MARCA)
    limite = time.monotonic() + ESPERA_PLACA_S
    while time.monotonic() < limite:
        if _preenchido(campo) or _preenchido(marca):
            break
        pagina.wait_for_timeout(400)
    else:
        raise ErroRobo(o.placa_nao_encontrada("A Creditas"))

    if _preenchido(campo):
        return campo.input_value().strip()

    opcoes = _ler_opcoes(pagina)
    if not opcoes:
        raise ErroRobo(o.placa_nao_encontrada("A Creditas"))
    indice = indice_da_versao(opcoes, versao)
    if indice is None:
        raise VersaoAmbigua(opcoes)
    pagina.locator(s.OPCAO).nth(indice).click()
    pagina.wait_for_timeout(500)
    return opcoes[indice]


def _ler_opcoes(pagina: Page) -> list[str]:
    pagina.locator(s.MODELO).click()
    limite = time.monotonic() + ESPERA_LISTA_S
    while time.monotonic() < limite:
        opcoes = [texto.strip() for texto in pagina.locator(s.OPCAO).all_inner_texts() if texto.strip()]
        if opcoes:
            return opcoes
        pagina.wait_for_timeout(300)
    return []


def _preenchido(campo) -> bool:
    return len((campo.input_value() or "").strip()) > 2
