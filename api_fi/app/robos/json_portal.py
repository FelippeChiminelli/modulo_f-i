"""Leitura tolerante das respostas JSON dos portais: campo ausente ou fora do formato vira None."""

from decimal import Decimal
from typing import Any


def json_da_resposta(resposta) -> dict[str, Any]:
    try:
        corpo = resposta.json()
    except Exception:
        return {}
    return corpo if isinstance(corpo, dict) else {}


def decimal_ou_none(valor: Any) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        return Decimal(str(valor))
    except ArithmeticError:
        return None


def inteiro_ou_none(valor: Any) -> int | None:
    numero = decimal_ou_none(valor)
    return int(numero) if numero is not None else None


def texto_ou_none(valor: Any) -> str | None:
    texto = " ".join(str(valor).split()) if valor is not None else ""
    return texto or None


def mensagem_da_api(corpo: dict[str, Any]) -> str | None:
    for chave in ("Mensagem", "Message", "mensagem", "message", "error_description", "detail", "title"):
        valor = corpo.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()[:500]
    return None
