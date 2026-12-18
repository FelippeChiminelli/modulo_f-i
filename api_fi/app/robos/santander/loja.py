"""Escolhe, entre as lojas do portal, a que está vinculada à empresa no CRM."""

import re
import unicodedata

from app.robos import orientacao as o
from app.robos.modelos import CadastroLoja

_TRACO = re.compile(r"\s*[-–—―−‐‑‒·•∙]\s*")


def escolher_loja(opcoes: list[str], nome_empresa: str, banco: str = "Santander") -> str:
    alvo = _normalizar(nome_empresa)
    nomes = [_nome(opcao) for opcao in opcoes]
    exatas = [opcao for opcao, nome in zip(opcoes, nomes) if nome == alvo]
    parciais = [opcao for opcao, nome in zip(opcoes, nomes) if _parece(alvo, nome)]
    candidatas = exatas or parciais
    if len(candidatas) == 1:
        return candidatas[0]
    if not candidatas:
        raise CadastroLoja(
            f"A loja {nome_empresa.strip()} não aparece no portal do {banco} com este login. "
            f"Confira se o login da credencial é da loja certa. {o.NA_CREDENCIAL}"
        )
    raise CadastroLoja(f"O login do {banco} tem mais de uma loja parecida com a do CRM e o robô não sabe qual usar. {o.SUPORTE}")


def _parece(alvo: str, nome: str) -> bool:
    if not alvo or not nome:
        return False
    if alvo in nome:
        return True
    # O portal corta o nome longo com reticências; o trecho visível ainda precisa ser o começo do nome do CRM.
    return len(nome) >= 8 and alvo.startswith(nome)


def _nome(opcao: str) -> str:
    partes = _TRACO.split(opcao, maxsplit=1)
    texto = partes[1] if len(partes) == 2 else opcao
    return _normalizar(texto)


def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        letra for letra in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(letra)
    )
    limpo = sem_acento.replace("…", " ").replace("...", " ")
    return re.sub(r"\s+", " ", limpo).strip().casefold()
