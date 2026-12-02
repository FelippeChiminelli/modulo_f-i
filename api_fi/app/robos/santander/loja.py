"""Escolhe, entre as lojas do Santander, a que está vinculada à empresa no CRM."""

import re

from app.robos.modelos import ErroRobo


def escolher_loja(opcoes: list[str], nome_empresa: str) -> str:
    alvo = _normalizar(nome_empresa)
    nomes = [_nome(opcao) for opcao in opcoes]
    exatas = [opcao for opcao, nome in zip(opcoes, nomes) if nome == alvo]
    parciais = [opcao for opcao, nome in zip(opcoes, nomes) if alvo in nome or nome in alvo]
    candidatas = exatas or parciais
    if len(candidatas) == 1:
        return candidatas[0]
    if not candidatas:
        raise ErroRobo(f"A loja do CRM não aparece no Santander: {nome_empresa.strip()}")
    raise ErroRobo("O Santander tem mais de uma loja parecida com a do CRM")


def _nome(opcao: str) -> str:
    texto = opcao.split("-", 1)[1] if "-" in opcao else opcao
    return _normalizar(texto)


def _normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().casefold()
