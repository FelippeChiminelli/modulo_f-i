"""Escolhe a loja quando o mesmo login do C6 atende mais de uma."""

from playwright.sync_api import Page, expect

from app.robos.c6 import seletores as s
from app.robos.santander.loja import escolher_loja


def visivel(pagina: Page) -> bool:
    return pagina.get_by_text(s.PERGUNTA_LOJA).first.is_visible()


def escolher(pagina: Page, empresa: str) -> None:
    radios = pagina.get_by_role("radio")
    radios.first.wait_for(state="visible", timeout=10_000)
    opcoes = [" ".join(texto.split()) for texto in radios.all_inner_texts() if texto.strip()]
    escolha = escolher_loja(opcoes, empresa, "C6")
    pagina.get_by_text(escolha, exact=True).click()
    avancar = pagina.get_by_role("button", name=s.BOTAO_AVANCAR_LOJA)
    expect(avancar).to_be_enabled(timeout=5_000)
    avancar.click()
