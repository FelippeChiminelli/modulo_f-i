"""Bloco do veículo depois da placa: estado Usado e modelo.

O valor do veículo fica desabilitado até os dois estarem escolhidos.
"""

import re

from playwright.sync_api import Page

from app.robos.modelos import VersaoAmbigua
from app.robos.santander import seletores as s


def confirmar_veiculo(pagina: Page, versao: str | None) -> None:
    pagina.locator(s.ESTADO_VEICULO).get_by_text("Usado", exact=True).click()
    if pagina.get_by_text(s.VARIOS_MODELOS).count() == 0:
        return
    pagina.locator(s.MODELO).first.click()
    opcoes = pagina.locator("mat-option")
    opcoes.first.wait_for(timeout=10_000)
    textos = [" ".join(texto.split()) for texto in opcoes.all_inner_texts()]
    indice = escolher_modelo(textos, versao)
    if indice is None:
        pagina.keyboard.press("Escape")
        raise VersaoAmbigua([texto for texto in textos if texto])
    opcoes.nth(indice).click()


def escolher_modelo(opcoes: list[str], versao: str | None) -> int | None:
    validas = [indice for indice, texto in enumerate(opcoes) if texto.strip()]
    if len(validas) == 1:
        return validas[0]
    if not versao:
        return None
    alvo = _normalizar(versao)
    exatas = [indice for indice in validas if _normalizar(opcoes[indice]) == alvo]
    if len(exatas) == 1:
        return exatas[0]
    contidas = [indice for indice in validas if alvo and alvo in _normalizar(opcoes[indice])]
    return contidas[0] if len(contidas) == 1 else None


def _normalizar(texto: str) -> str:
    return re.sub(r"[^0-9a-z]", "", (texto or "").casefold())
