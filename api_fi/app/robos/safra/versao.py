"""Escolha da versão no simulador do Safra (ng-select #versao), quando a placa traz mais de uma."""

import re
import time

from playwright.sync_api import Page

from app.robos.modelos import PortalIndisponivel

ABRIR = "#versao .ng-select-container"
OPCAO = ".ng-dropdown-panel .ng-option"
ESPERA_OPCOES_MS = 30_000
REABRIR_A_CADA_S = 4


def escolher_versao(pagina: Page, versao: str) -> None:
    """A lista é carregada depois da resposta da placa: aberta cedo, vem vazia ("No items found").
    Espera a opção aparecer, reabrindo a lista de tempos em tempos."""
    limite = time.monotonic() + ESPERA_OPCOES_MS / 1000
    vistas: list[str] = []
    while time.monotonic() < limite:
        pagina.locator(ABRIR).click()
        reabrir = time.monotonic() + REABRIR_A_CADA_S
        while time.monotonic() < min(reabrir, limite):
            opcoes = pagina.locator(OPCAO)
            vistas = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
            indice = indice_na_lista(vistas, versao)
            if indice is not None:
                opcoes.nth(indice).click()
                return
            pagina.wait_for_timeout(300)
        pagina.keyboard.press("Escape")
    raise PortalIndisponivel(f"O Safra não mostrou a versão '{versao}' na lista (opções: {'; '.join(vistas)[:200]})")


def indice_na_lista(vistas: list[str], versao: str) -> int | None:
    """Igual sem espaços; senão, a única opção que difere só por um trecho curto inserido.

    A API abrevia diferente da lista: "12V A4P COM AG" na API é "12V AT64P COM AG" na lista.
    """
    alvo = sem_espacos(versao)
    for indice, texto in enumerate(vistas):
        if sem_espacos(texto) == alvo:
            return indice
    parecidas = {sem_espacos(t) for t in vistas if _so_insercao(sem_espacos(t), alvo)}
    if len(parecidas) != 1:
        return None
    unica = parecidas.pop()
    return next(i for i, t in enumerate(vistas) if sem_espacos(t) == unica)


def _so_insercao(a: str, b: str, maximo: int = 4) -> bool:
    curto, longo = sorted((a, b), key=len)
    if not curto or len(longo) - len(curto) > maximo:
        return False
    inicio = 0
    while inicio < len(curto) and curto[inicio] == longo[inicio]:
        inicio += 1
    return longo.endswith(curto[inicio:])


def sem_espacos(texto: str) -> str:
    """A lista e a API escrevem a mesma versão com espaços diferentes ("TB4P" e "TB    4P")."""
    return re.sub(r"\s+", "", texto or "").upper()
