"""Escolhe, na lista do portal, a opção que descreve o carro do estoque."""

import re
import unicodedata

from app.robos.modelos import ErroRobo


def escolher(opcoes: list[str], descricao: str, nome: str) -> str:
    limpas = [opcao.strip() for opcao in opcoes if opcao.strip()]
    if not limpas:
        raise ErroRobo(f"O Daycoval não listou {nome}.")
    if len(limpas) == 1:
        return limpas[0]

    alvo = _normalizar(descricao)
    if not alvo:
        raise _ambiguo(nome, limpas)

    contidas = [opcao for opcao in limpas if _normalizar(opcao) and _normalizar(opcao) in alvo]
    if not contidas:
        contidas = [opcao for opcao in limpas if alvo in _normalizar(opcao)]
    if len(contidas) == 1:
        return contidas[0]
    if len(contidas) > 1:
        contidas.sort(key=lambda opcao: len(_normalizar(opcao)), reverse=True)
        if len(_normalizar(contidas[0])) > len(_normalizar(contidas[1])):
            return contidas[0]
    raise _ambiguo(nome, limpas)


def _ambiguo(nome: str, opcoes: list[str]) -> ErroRobo:
    lista = "; ".join(opcoes[:12])
    return ErroRobo(f"O Daycoval listou mais de uma opção de {nome}: {lista}")


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(caractere for caractere in base if not unicodedata.combining(caractere))
    return re.sub(r"[^A-Z0-9]", "", sem_acento.upper())
