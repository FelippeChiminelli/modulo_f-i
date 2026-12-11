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
    alvo = sem_espacos(versao)
    limite = time.monotonic() + ESPERA_OPCOES_MS / 1000
    vistas: list[str] = []
    while time.monotonic() < limite:
        pagina.locator(ABRIR).click()
        reabrir = time.monotonic() + REABRIR_A_CADA_S
        while time.monotonic() < min(reabrir, limite):
            opcoes = pagina.locator(OPCAO)
            vistas = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
            for indice, texto in enumerate(vistas):
                if sem_espacos(texto) == alvo:
                    opcoes.nth(indice).click()
                    return
            pagina.wait_for_timeout(300)
        pagina.keyboard.press("Escape")
    raise PortalIndisponivel(f"O Safra não mostrou a versão '{versao}' na lista (opções: {'; '.join(vistas)[:200]})")


def sem_espacos(texto: str) -> str:
    """A lista e a API escrevem a mesma versão com espaços diferentes ("TB4P" e "TB    4P")."""
    return re.sub(r"\s+", "", texto or "").upper()
