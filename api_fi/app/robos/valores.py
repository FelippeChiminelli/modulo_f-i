import re
from decimal import Decimal

_NUMERO_BRL = re.compile(r"\d{1,3}(?:\.\d{3})*,\d{2}")
_PERCENTUAL = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")


def ler_reais(texto: str) -> Decimal | None:
    """'R$ 1.765,35 (2.2%)' -> Decimal('1765.35')."""
    achado = _NUMERO_BRL.search(texto)
    if not achado:
        return None
    return Decimal(achado.group().replace(".", "").replace(",", "."))


def ler_percentual(texto: str) -> Decimal | None:
    """'2.15%' ou '2,15%' -> Decimal('2.15')."""
    achado = _PERCENTUAL.search(texto)
    if not achado:
        return None
    return Decimal(achado.group(1).replace(",", "."))


def anual_composta(mensal: Decimal) -> Decimal:
    """1,99% a.m. -> 26,68% a.a.: (1 + i)^12 - 1, a conta do Banco Central para o CET anual.
    O portal arredonda a mensal; a anual calculada pode diferir uns centésimos da do banco."""
    return (((1 + mensal / 100) ** 12 - 1) * 100).quantize(Decimal("0.01"))


def formatar_reais(valor: Decimal) -> str:
    """Decimal('75900') -> 'R$ 75.900,00', igual à máscara dos portais."""
    texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {texto}"


def digitos_centavos(valor: Decimal) -> str:
    """Máscaras de moeda leem dígitos como centavos: 75900 -> '7590000'."""
    return str(int((valor * 100).quantize(Decimal(1))))


def zeros_faltantes(atual: Decimal | None, esperado: Decimal) -> int:
    """Zeros que a máscara deixou de aplicar no fim. 400 diante de 40.000 devolve 2."""
    if atual is None or atual <= 0 or atual >= esperado:
        return 0
    valor = atual
    zeros = 0
    while zeros < 4 and valor < esperado and esperado % valor == 0 and (esperado / valor) % 10 == 0:
        valor *= 10
        zeros += 1
    return zeros if valor == esperado else 0


def celular_nacional(telefone: str) -> str:
    """'+55 (47) 99999-8888' -> '47999998888': só dígitos, sem o 55 do país."""
    digitos = "".join(c for c in telefone if c.isdigit())
    return digitos[2:] if len(digitos) > 11 and digitos.startswith("55") else digitos


def interpretar_valor_digitado(texto: str) -> Decimal:
    """Aceita '75900', '75.900', '75.900,00' ou '75900.50'."""
    limpo = texto.replace("R$", "").strip()
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif limpo.count(".") == 1 and len(limpo.split(".")[1]) == 3:
        limpo = limpo.replace(".", "")
    return Decimal(limpo)
