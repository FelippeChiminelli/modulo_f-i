"""Escolhe, na lista do portal, a opção que descreve o carro do estoque."""

import re
import unicodedata

from app.robos import orientacao as o
from app.robos.modelos import ErroRobo, VersaoAmbigua


def texto_combustivel(estoque: str) -> str:
    """O estoque diz 'Gasolina e Álcool'. No Daycoval essa combinação é Flex."""
    palavras = _palavras(estoque)
    if "FLEX" in palavras or "COMBUSTIVEL" in palavras or {"GASOLINA", "ALCOOL"} <= palavras or {"GASOLINA", "ETANOL"} <= palavras:
        return "Flex"
    if "DIESEL" in palavras:
        return "Diesel"
    if "GASOLINA" in palavras:
        return "Gasolina"
    if "ALCOOL" in palavras or "ETANOL" in palavras:
        return "Álcool"
    return (estoque or "").strip()


def escolher(opcoes: list[str], descricao: str, nome: str) -> str:
    # O catálogo do Daycoval repete versões com o mesmo nome; para o vendedor elas são uma só.
    limpas = list(dict.fromkeys(" ".join(opcao.split()) for opcao in opcoes if opcao.strip()))
    if not limpas:
        raise ErroRobo(f"O catálogo do Daycoval não tem {nome} para este veículo. {o.OUTROS_BANCOS}")
    if len(limpas) == 1:
        return limpas[0]

    alvo = _normalizar(descricao)
    if not alvo:
        raise _ambiguo(nome, limpas, descricao)

    contidas = [opcao for opcao in limpas if _normalizar(opcao) and _normalizar(opcao) in alvo]
    if not contidas:
        contidas = [opcao for opcao in limpas if alvo in _normalizar(opcao)]
    if len(contidas) == 1:
        return contidas[0]
    if len(contidas) > 1:
        contidas.sort(key=lambda opcao: len(_normalizar(opcao)), reverse=True)
        if len(_normalizar(contidas[0])) > len(_normalizar(contidas[1])):
            return contidas[0]
    por_palavras = _por_palavras(limpas, descricao)
    if por_palavras:
        return por_palavras
    raise _ambiguo(nome, limpas, descricao)


def _por_palavras(opcoes: list[str], descricao: str) -> str | None:
    """Casa a versão quando o estoque omite portas, mas traz câmbio e acabamento."""
    presentes = _palavras(descricao)
    candidatos = []
    for opcao in opcoes:
        palavras = {palavra for palavra in _palavras(opcao) if not re.fullmatch(r"\d+P", palavra)}
        if palavras and palavras <= presentes:
            candidatos.append((opcao, palavras))
    if not candidatos:
        return None
    candidatos.sort(key=lambda item: len(item[1]), reverse=True)
    if len(candidatos) == 1 or len(candidatos[0][1]) > len(candidatos[1][1]):
        return candidatos[0][0]
    return None


def _palavras(texto: str) -> set[str]:
    base = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(caractere for caractere in base if not unicodedata.combining(caractere))
    return set(re.findall(r"[A-Z0-9]+", sem_acento.upper()))


def _ambiguo(nome: str, opcoes: list[str], descricao: str) -> ErroRobo:
    if nome == "versão":
        # Aut. e Mec. costumam ter o mesmo nome no estoque: só o vendedor sabe qual é.
        return VersaoAmbigua(_parecidas(opcoes, descricao))
    lista = "; ".join(opcoes[:12])
    return ErroRobo(f"O Daycoval listou mais de uma opção de {nome}: {lista}")


def _parecidas(opcoes: list[str], descricao: str) -> list[str]:
    """As opções que mais compartilham palavras com o estoque; sem nenhuma em comum, todas."""
    presentes = _palavras(descricao)
    pontos = {opcao: len(_palavras(opcao) & presentes) for opcao in opcoes}
    melhor = max(pontos.values(), default=0)
    return [opcao for opcao in opcoes if pontos[opcao] == melhor] if melhor else opcoes


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(caractere for caractere in base if not unicodedata.combining(caractere))
    return re.sub(r"[^A-Z0-9]", "", sem_acento.upper())
