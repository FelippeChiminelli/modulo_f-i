"""Escolha da versão no simulador do Safra (ng-select #versao), quando a placa traz mais de uma."""

import re
import time

from playwright.sync_api import Page

from app.robos.modelos import PortalIndisponivel, VersaoAmbigua

ABRIR = "#versao .ng-select-container"
OPCAO = ".ng-dropdown-panel .ng-option"
ESPERA_OPCOES_MS = 30_000
REABRIR_A_CADA_S = 4


def versao_para_escolher(pedida: str | None, descricoes: list[str]) -> str | None:
    """O que o vendedor já escolheu. Um item só na API vira dica, mas a lista da tela ainda abre:
    devolver um veículo não marca o campo, e o SIMULAR não dispara o Farol."""
    if pedida:
        return pedida
    return descricoes[0] if len(descricoes) == 1 else None


def escolher_versao(pagina: Page, versao: str | None) -> str:
    """A lista é carregada depois da resposta da placa: aberta cedo, vem vazia ("No items found").
    Uma versão só, ou a que o vendedor já escolheu, é clicada. Várias sem escolha única: pergunta."""
    limite = time.monotonic() + ESPERA_OPCOES_MS / 1000
    vistas: list[str] = []
    ja_viu_opcoes = False
    while time.monotonic() < limite:
        pagina.locator(ABRIR).click()
        reabrir = time.monotonic() + REABRIR_A_CADA_S
        while time.monotonic() < min(reabrir, limite):
            opcoes = pagina.locator(OPCAO)
            vistas = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
            indice = indice_escolhido(vistas, versao)
            if indice is not None:
                opcoes.nth(indice).click()
                return vistas[indice]
            pagina.wait_for_timeout(300)
        pagina.keyboard.press("Escape")
        if opcoes_reais(vistas) and ja_viu_opcoes:
            raise VersaoAmbigua(opcoes_reais(vistas))
        ja_viu_opcoes = bool(opcoes_reais(vistas))
    reais = opcoes_reais(vistas)
    if reais:
        raise VersaoAmbigua(reais)
    raise PortalIndisponivel("O Safra não abriu a lista de versões.")


def opcoes_reais(vistas: list[str]) -> list[str]:
    """Tira "Selecione" e "No items found", sem repetir a mesma versão."""
    reais: list[str] = []
    for texto in vistas:
        if _real(texto) and texto not in reais:
            reais.append(texto)
    return reais


def indice_escolhido(vistas: list[str], versao: str | None) -> int | None:
    """A opção da lista que dá para seguir. Várias sem uma escolha única devolve None."""
    reais = [i for i, texto in enumerate(vistas) if _real(texto)]
    if not reais:
        return None
    if versao:
        indice = indice_na_lista(vistas, versao)
        if indice is not None and _real(vistas[indice]):
            return indice
        procurada = " ".join(versao.split()).casefold()
        contidas = [
            i for i in reais
            if procurada in " ".join(vistas[i].split()).casefold()
            or " ".join(vistas[i].split()).casefold() in procurada
        ]
        if len(contidas) == 1:
            return contidas[0]
    distintas = list(dict.fromkeys(vistas[i] for i in reais))
    if len(distintas) == 1:
        return next(i for i in reais if vistas[i] == distintas[0])
    return None


def indice_mais_proximo(descricoes: list[str], escolhida: str) -> int:
    """O item da placa que corresponde ao texto clicado na lista, para o nome do veículo."""
    if not descricoes:
        return 0
    direto = indice_na_lista(descricoes, escolhida)
    if direto is not None:
        return direto

    def sufixo(texto: str) -> int:
        esquerda, direita = sem_espacos(texto), sem_espacos(escolhida)
        tamanho = 0
        while tamanho < len(esquerda) and tamanho < len(direita) and esquerda[-1 - tamanho] == direita[-1 - tamanho]:
            tamanho += 1
        return tamanho

    return max(range(len(descricoes)), key=lambda indice: sufixo(descricoes[indice]))


def _real(texto: str) -> bool:
    baixo = texto.strip().casefold()
    return bool(baixo) and "selecione" not in baixo and "no items" not in baixo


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
