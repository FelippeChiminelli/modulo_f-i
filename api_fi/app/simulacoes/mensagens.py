"""Texto gravado em fi_simulacoes.erro e na mensagem de reprovação.

Os avisos dos portais vêm com rótulos de botões e títulos repetidos; aqui eles saem.
No CRM, portal, credencial e computador mostram o título fixo e, quando existe, o aviso do
banco. A frase técnica do robô fica só na depuração.
"""

import re

_RUIDO_INICIO = re.compile(r"^(?:aten[çc][ãa]o|cancel|close|fechar|error|warning)\b[\s:.!-]*", re.IGNORECASE)
_RUIDO_FIM = re.compile(
    r"\s*\b(?:ok,? entendi|ok|fechar|close|cancel|cancelar|voltar|ir pra home|ir para a p[áa]gina inicial|tentar com outro cpf|tentar novamente|alterar n[uú]mero|continuar)$",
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

# O CRM reconhece esta frase para mostrar "Internet da loja" em vez de instabilidade do banco.
FALHA_INTERNET_LOJA = (
    "A internet do computador da loja falhou ao abrir o site do banco (a conexão caiu ou foi desviada "
    "pela rede da loja). Confira a internet da loja e simule de novo."
)
# Pelo túnel, só a rede da loja produz estes erros: o SOCKS do Aucta Agente não conectou, o DNS
# não resolveu, o site não respondeu a tempo ou o certificado não é o do banco (antivírus,
# firewall ou DNS desviando o acesso).
_FALHA_DE_REDE = re.compile(
    r"net::ERR_(?:SOCKS_\w+|PROXY_\w+|TUNNEL_\w+|NAME_NOT_RESOLVED|INTERNET_DISCONNECTED|NETWORK_CHANGED"
    r"|ADDRESS_UNREACHABLE|CERT_COMMON_NAME_INVALID|CERT_AUTHORITY_INVALID|TIMED_OUT)\b"
)
# O Playwright às vezes estoura o tempo do goto sem gravar o net::ERR_TIMED_OUT da tela.
_GOTO_SEM_RESPOSTA = re.compile(r"Page\.goto: Timeout \d+ms exceeded")


def falha_na_internet_da_loja(tecnica: str, pelo_tunel: bool) -> bool:
    return pelo_tunel and bool(_FALHA_DE_REDE.search(tecnica) or _GOTO_SEM_RESPOSTA.search(tecnica))


def mensagem_do_erro(tecnica: str, aviso_banco: str | None) -> str:
    """Nossa orientação primeiro e o aviso do banco depois; o CRM separa os dois pelo SEPARADOR_AVISO."""
    aviso = limpar_aviso(aviso_banco)
    if aviso and aviso not in tecnica:
        return f"{tecnica}{SEPARADOR_AVISO}{aviso}"
    return tecnica
