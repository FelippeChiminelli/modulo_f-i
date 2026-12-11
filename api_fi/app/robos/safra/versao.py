"""Escolha da versão no simulador do Safra (ng-select #versao), quando a placa traz mais de uma."""

import re

from playwright.sync_api import Page

from app.robos.modelos import PortalIndisponivel

ABRIR = "#versao .ng-select-container"
OPCAO = ".ng-dropdown-panel .ng-option"
ESPERA_OPCOES_MS = 15_000


def escolher_versao(pagina: Page, versao: str) -> None:
    pagina.locator(ABRIR).click()
    opcoes = pagina.locator(OPCAO)
    opcoes.first.wait_for(state="visible", timeout=ESPERA_OPCOES_MS)
    alvo = sem_espacos(versao)
    for indice, texto in enumerate(opcoes.all_inner_texts()):
        if sem_espacos(texto) == alvo:
            opcoes.nth(indice).click()
            return
    raise PortalIndisponivel(f"O Safra não mostrou a versão '{versao}' na lista")


def sem_espacos(texto: str) -> str:
    """A lista e a API escrevem a mesma versão com espaços diferentes ("TB4P" e "TB    4P")."""
    return re.sub(r"\s+", "", texto or "").upper()
