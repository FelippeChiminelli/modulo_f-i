"""Texto gravado em fi_simulacoes.erro e na mensagem de reprovação.

Os avisos dos portais vêm com rótulos de botões e títulos repetidos; aqui eles saem.
Nos tipos em que o CRM mostra só uma frase fixa (somenteTitulo em
crm/src/features/fi/utils/situacao.ts: portal, credencial e computador), o vendedor não vê o
texto gravado; ele fica para a depuração.
"""

import re

_RUIDO_INICIO = re.compile(r"^(?:aten[çc][ãa]o|cancel|close|fechar|error|warning)\b[\s:.!-]*", re.IGNORECASE)
_RUIDO_FIM = re.compile(
    r"\s*\b(?:ok,? entendi|ok|fechar|close|cancel|voltar|ir pra home|ir para a p[áa]gina inicial|tentar com outro cpf)$",
    re.IGNORECASE,
)
_TITULO_REPETIDO = re.compile(r"^(.{8,80}?)\s+\1", re.IGNORECASE)


def limpar_aviso(texto: str | None) -> str | None:
    if not texto:
        return None
    limpo = " ".join(texto.split())
    anterior = None
    while limpo != anterior:
        anterior = limpo
        limpo = _RUIDO_FIM.sub("", _RUIDO_INICIO.sub("", limpo)).strip()
    limpo = _TITULO_REPETIDO.sub(r"\1", limpo)
    return limpo or None


SEPARADOR_AVISO = " | Tela do banco: "


def mensagem_do_erro(tecnica: str, aviso_banco: str | None) -> str:
    """Nossa orientação primeiro e o aviso do banco depois; o CRM separa os dois pelo SEPARADOR_AVISO."""
    aviso = limpar_aviso(aviso_banco)
    if aviso and aviso not in tecnica:
        return f"{tecnica}{SEPARADOR_AVISO}{aviso}"
    return tecnica
