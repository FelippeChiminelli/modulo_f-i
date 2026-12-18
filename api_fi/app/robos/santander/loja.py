"""Escolhe, entre as lojas do Santander, a que está vinculada à empresa no CRM."""

import re

from app.robos import orientacao as o
from app.robos.modelos import CadastroLoja


def escolher_loja(opcoes: list[str], nome_empresa: str, banco: str = "Santander") -> str:
    alvo = _normalizar(nome_empresa)
    nomes = [_nome(opcao) for opcao in opcoes]
    exatas = [opcao for opcao, nome in zip(opcoes, nomes) if nome == alvo]
    parciais = [opcao for opcao, nome in zip(opcoes, nomes) if alvo and (alvo in nome or nome in alvo)]
    candidatas = exatas or parciais
    if len(candidatas) == 1:
        return candidatas[0]
    if not candidatas:
        raise CadastroLoja(
            f"A loja {nome_empresa.strip()} não aparece no portal do {banco} com este login. "
            f"Confira se o login da credencial é da loja certa. {o.NA_CREDENCIAL}"
        )
    raise CadastroLoja(f"O login do {banco} tem mais de uma loja parecida com a do CRM e o robô não sabe qual usar. {o.SUPORTE}")


def _nome(opcao: str) -> str:
    texto = opcao.split("-", 1)[1] if "-" in opcao else opcao
    return _normalizar(texto)


def _normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().casefold()
