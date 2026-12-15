"""Veículo no simulador do Carbank: placa, modelo e versão."""

import re

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos.carbank import seletores as s
from app.robos.json_portal import json_da_resposta as _json
from app.robos.json_portal import mensagem_da_api as _mensagem_api
from app.robos.modelos import ErroRobo, VersaoAmbigua
from app.robos.teclado import digitar_texto
from app.robos.versoes import indice_da_versao

ESPERA_VERSOES_MS = 15_000


def buscar_placa(pagina: Page, placa: str) -> list[str]:
    """Devolve as descrições Molicar da placa, que apontam as versões possíveis do veículo."""
    with pagina.expect_response(lambda r: s.API_PLACA in r.url) as resposta:
        digitar_texto(pagina.locator(f"{s.PLACA} >> visible=true").first, placa, "Placa")
    corpo = _json(resposta.value)
    descricoes = [d for d in corpo.get("ListaDescricaoMolicar") or [] if d]
    if resposta.value.status >= 400 or not descricoes:
        falha = ErroRobo(o.placa_nao_encontrada("O Carbank"))
        falha.mensagem_banco = _mensagem_api(corpo)
        raise falha
    _garantir_modelo(pagina, descricoes[0])
    return descricoes


def escolher_versao(pagina: Page, versao: str | None, descricoes: list[str]) -> None:
    pagina.locator(f"{s.VERSAO_ABRIR} >> visible=true").first.click()
    opcoes = pagina.locator(s.VERSAO_OPCAO)
    opcoes.first.wait_for(state="visible", timeout=ESPERA_VERSOES_MS)
    textos = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
    indices = versoes_da_placa(textos, descricoes)
    alvo = indice_da_versao([textos[i] for i in indices], versao)
    if alvo is None:
        raise VersaoAmbigua(list(dict.fromkeys(textos[i] for i in indices if textos[i])))
    opcoes.nth(indices[alvo]).click()


def versoes_da_placa(textos: list[str], descricoes: list[str]) -> list[int]:
    """Índices das versões que batem com a placa; sem nenhuma, todas.

    Com o modelo escolhido à mão a lista traz todas as versões dele (dezenas de Fox, por exemplo).
    """
    da_placa = {_normalizar(d) for d in descricoes}
    indices = [i for i, texto in enumerate(textos) if _normalizar(texto) in da_placa]
    return indices or list(range(len(textos)))


def modelo_da_descricao(modelos: list[str], descricao: str) -> int | None:
    """O modelo é o início da descrição: em "FOX ROCK IN RIO G2..." vale FOX, não CROSSFOX nem SPACEFOX."""
    texto = " ".join(descricao.split()).casefold() + " "
    candidatos = [(len(m), i) for i, m in enumerate(modelos) if m and texto.startswith(m.casefold() + " ")]
    return max(candidatos)[1] if candidatos else None


def _garantir_modelo(pagina: Page, descricao: str) -> None:
    """Em algumas placas o Carbank preenche marca e ano, mas deixa o modelo em branco."""
    try:
        pagina.locator(s.MODELO_VAZIO).wait_for(state="hidden", timeout=3_000)
        return
    except ErroPlaywright:
        pass
    pagina.locator(f"{s.MODELO_ABRIR} >> visible=true").first.click()
    opcoes = pagina.locator(s.MODELO_OPCAO)
    opcoes.first.wait_for(state="visible", timeout=ESPERA_VERSOES_MS)
    alvo = modelo_da_descricao([" ".join(t.split()) for t in opcoes.all_inner_texts()], descricao)
    if alvo is None:
        raise ErroRobo(f"O Carbank não tem o modelo deste veículo no catálogo dele ({descricao}). {o.OUTROS_BANCOS}")
    opcoes.nth(alvo).click()


def _normalizar(texto: str) -> str:
    """O Molicar escreve "FOX ROCK IN RIO G2 ... Basico"; a lista, "FOX (Rock in Rio) G2 ... (Basico)"."""
    return " ".join(re.sub(r"[()]", " ", texto).split()).casefold()
