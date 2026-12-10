"""Lê os modais de CET e de retorno do Credline Itaú, abertos só para leitura."""

import re
from decimal import Decimal

from app.robos.modelos import Seguro, Tarifa
from app.robos.valores import ler_percentual, ler_reais

_TARIFAS = (
    ("IOF", "IOF (Imposto sobre Operações Financeiras)"),
    ("Tarifa de cadastro", "Tarifa de cadastro"),
    ("Tarifa de avaliação dos bens", "Tarifa de avaliação dos bens"),
    ("Registro de contrato", "Registro de contrato"),
)
_SEGURO = "Seguro Proteção Financeira (SPF)"
_RETORNO = re.compile(r"Retorno total aplicado \+ adicional\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)


def ler_cet(texto: str) -> dict:
    """Campos do ResultadoSimulacao que o modal do CET traz; os ausentes ficam de fora."""
    plano = " ".join(texto.split())
    taxa = _taxas(plano, "Taxa de juros")
    cet = _taxas(plano, "Custo Efetivo Total (CET)")
    campos = {
        "valor_veiculo": reais_apos(plano, "Valor do veículo"),
        "entrada": reais_apos(plano, "Valor da entrada"),
        "valor_financiado": reais_apos(plano, "Valor financiado do veículo"),
        "taxa_mensal": taxa[0],
        "taxa_anual": taxa[1],
        "cet_mensal": cet[0],
        "cet_anual": cet[1],
        "seguros": _seguros(plano),
        "tarifas": [
            Tarifa(nome=nome, valor=valor) for nome, rotulo in _TARIFAS if (valor := reais_apos(plano, rotulo))
        ],
    }
    return {campo: valor for campo, valor in campos.items() if valor not in (None, [])}


def ler_retorno(texto: str) -> str | None:
    achado = _RETORNO.search(" ".join(texto.split()))
    return f"R{achado.group(1)}" if achado else None


def reais_apos(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(re.escape(rotulo) + r".{0,80}?(R\$\s*[\d.]+,\d{2})", texto, re.IGNORECASE)
    return ler_reais(achado.group(1)) if achado else None


def _taxas(texto: str, rotulo: str) -> tuple[Decimal | None, Decimal | None]:
    achado = re.search(re.escape(rotulo) + r"\s*([\d,]+%) ao mês\s*([\d,]+%) ao ano", texto, re.IGNORECASE)
    if not achado:
        return None, None
    return ler_percentual(achado.group(1)), ler_percentual(achado.group(2))


def _seguros(texto: str) -> list[Seguro]:
    total = reais_apos(texto, _SEGURO)
    parcela = reais_apos(texto, "Valor da parcela de proteção")
    if total is None or parcela is None:
        return []
    return [Seguro(nome=_SEGURO, parcela_mensal=parcela, total=total)]
