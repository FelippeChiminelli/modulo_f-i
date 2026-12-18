"""Escolhe a loja quando o mesmo login do C6 atende mais de uma.

A bolinha do rádio não tem texto: o nome fica na linha ao lado, como "12561 - AUTOMADRID ...".
"""

import re

from playwright.sync_api import Page, expect

from app.robos.c6 import seletores as s
from app.robos.santander.loja import escolher_loja

_LINHA = re.compile(r"\d{3,}\s*[-–—·]\s*\S")


def visivel(pagina: Page) -> bool:
    return pagina.get_by_text(s.PERGUNTA_LOJA).first.is_visible()


def linhas_de_loja(texto: str) -> list[str]:
    vistas: list[str] = []
    for linha in texto.splitlines():
        if not _LINHA.search(linha):
            continue
        limpa = " ".join(linha.split())
        if limpa not in vistas:
            vistas.append(limpa)
    return vistas


def escolher(pagina: Page, empresa: str) -> None:
    pagina.get_by_text(_LINHA).first.wait_for(state="visible", timeout=10_000)
    escolha = escolher_loja(linhas_de_loja(pagina.locator("body").inner_text()), empresa, "C6")
    codigo = re.search(r"\d{3,}", escolha)
    marca = re.compile(rf"{codigo.group(0)}\s*[-–—·]") if codigo else re.compile(re.escape(escolha))
    bloco = pagina.locator("label, li, div").filter(has_text=marca).last
    radio = bloco.get_by_role("radio")
    if radio.count():
        radio.first.check(force=True)
    else:
        bloco.click()
    avancar = pagina.get_by_role("button", name=s.BOTAO_AVANCAR_LOJA)
    expect(avancar).to_be_enabled(timeout=5_000)
    avancar.click()
