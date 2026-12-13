import re

from app.robos import orientacao as o
from app.robos.modelos import ErroRobo


def digitos_nascimento(valor: str) -> str:
    """AAAA-MM-DD ou DD/MM/AAAA viram os 8 dígitos (DDMMAAAA) das máscaras de data dos portais."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        ano, mes, dia = valor.split("-")
        return f"{dia}{mes}{ano}"
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) != 8:
        raise ErroRobo(o.NASCIMENTO_INVALIDO)
    return digitos
