"""Escolhe a loja quando o mesmo login do C6 atende mais de uma.

A bolinha do rádio não tem texto: o nome fica na linha ao lado, como "12561 - AUTOMADRID ...".
A loja marcada é a da empresa no CRM, não um nome fixo.
"""

import re
import time

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect

from app.robos.c6 import seletores as s
from app.robos.modelos import PortalIndisponivel
from app.robos.santander.loja import escolher_loja

_TRACO = r"\-–—―−‐‑‒·•∙"
_ITEM = re.compile(rf"\d{{3,}}\s*[{_TRACO}]\s*[^\n]+?(?=\s+\d{{3,}}\s*[{_TRACO}]|\n|$)")
_QUEBRA = re.compile(rf"(\d{{3,}}\s*[{_TRACO}]?)\s*\n\s*")
_CODIGO = re.compile(r"\d{3,}")


def visivel(pagina: Page) -> bool:
    pergunta = pagina.get_by_text(s.PERGUNTA_LOJA)
    try:
        total = pergunta.count()
    except ErroPlaywright:
        return False
    for indice in range(total):
        try:
            if pergunta.nth(indice).is_visible():
                return True
        except ErroPlaywright:
            continue
    return False


def linhas_de_loja(texto: str) -> list[str]:
    junto = _QUEBRA.sub(r"\1 ", texto)
    vistas: list[str] = []
    for achado in _ITEM.finditer(junto):
        limpa = " ".join(achado.group(0).split())
        if limpa not in vistas:
            vistas.append(limpa)
    return vistas


def escolher(pagina: Page, empresa: str) -> None:
    _esperar_linhas(pagina)
    escolha = escolher_loja(linhas_de_loja(pagina.locator("body").inner_text()), empresa, "C6")
    codigo = _CODIGO.search(escolha)
    if codigo is None:
        raise PortalIndisponivel("O C6 mostrou a loja sem o código para marcar.")
    _marcar(pagina, codigo.group(0))
    avancar = pagina.get_by_role("button", name=s.BOTAO_AVANCAR_LOJA)
    expect(avancar).to_be_enabled(timeout=5_000)
    avancar.click()


def _esperar_linhas(pagina: Page) -> None:
    limite = time.monotonic() + 10
    while time.monotonic() < limite:
        if linhas_de_loja(pagina.locator("body").inner_text()):
            return
        pagina.wait_for_timeout(200)
    raise PortalIndisponivel("O C6 mostrou a escolha de loja e não listou as lojas.")


def _marcar(pagina: Page, codigo: str) -> None:
    radios = pagina.locator(f"input[type='radio'][value='{codigo}']")
    for indice in range(radios.count()):
        radio = radios.nth(indice)
        label = radio.locator("xpath=ancestor::label[1]")
        try:
            if label.count() and label.first.is_visible():
                radio.check(force=True)
                return
        except ErroPlaywright:
            continue
    marca = re.compile(rf"{codigo}\s*[{_TRACO}]")
    candidatos = pagina.locator("label, li, mat-radio-button, div").filter(has_text=marca)
    escolhido = None
    menor = None
    for indice in range(candidatos.count()):
        item = candidatos.nth(indice)
        try:
            if not item.is_visible():
                continue
            texto = " ".join(item.inner_text().split())
        except ErroPlaywright:
            continue
        if len(_CODIGO.findall(texto)) != 1 or codigo not in texto:
            continue
        if menor is None or len(texto) < menor:
            menor = len(texto)
            escolhido = item
    if escolhido is None:
        raise PortalIndisponivel("O C6 não deixou marcar a loja desta empresa.")
    radio = escolhido.get_by_role("radio")
    if radio.count():
        radio.first.check(force=True)
    else:
        escolhido.click()
