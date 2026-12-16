"""Converte o texto da simulação do Santander em ResultadoSimulacao."""

import re
from decimal import Decimal

from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Tarifa
from app.robos.valores import formatar_reais, ler_percentual, ler_reais

_PARCELA = re.compile(r"(\d+)\s*x\s*de\s*R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_TOTAL = re.compile(r"Total\s+(\d+)\s*x\s*de", re.IGNORECASE)
_MARCA = re.compile(r"Marca\s+([A-Za-zÀ-ú]+)")
_MODELO = re.compile(r"Modelo\s+(.+?)\s+Diferencial", re.IGNORECASE)
_RECUSA = re.compile(
    r"n[ãa]o aprov|recusad|negad|sem oferta|n[ãa]o encontramos ofertas",
    re.IGNORECASE,
)
_ABAIXO_MINIMO = re.compile(r"menor que a entrada m[ií]nima", re.IGNORECASE)
_TARIFAS = (
    ("Tarifa de cadastro", r"Tarifa de cadastro\s+R\$\s*([\d.]+,\d{2})"),
    ("Registro de contrato", r"Registro de contrato\s+R\$\s*([\d.]+,\d{2})"),
    ("Tarifa de avaliação do bem", r"Tarifa de avalia[çc][ãa]o do bem\s+R\$\s*([\d.]+,\d{2})"),
    ("IOF", r"IOF\s+R\$\s*([\d.]+,\d{2})"),
)


def abaixo_do_minimo(aviso: str | None) -> bool:
    """O Santander mostra esse aviso assim que o primeiro dígito entra, antes do valor completo."""
    return bool(aviso and _ABAIXO_MINIMO.search(aviso))


def entrada_na_faixa(pedida: Decimal, minima: Decimal | None) -> Decimal:
    """Abaixo do mínimo do banco, a simulação abre com esse mínimo."""
    if minima is not None and pedida < minima:
        return minima
    return pedida


def nota_da_entrada(pedida: Decimal, usada: Decimal) -> str | None:
    """Avisa quando a entrada da tela não é a pedida. Acima do pedido, foi o mínimo do banco."""
    if usada == pedida:
        return None
    if usada > pedida:
        return (
            f"A entrada de {formatar_reais(pedida)} ficou abaixo do mínimo do Santander; "
            f"a simulação usou {formatar_reais(usada)}."
        )
    return f"O Santander manteve a entrada em {formatar_reais(usada)}."


def minimo_no_texto(texto: str) -> Decimal | None:
    return _primeiro_rotulo(" ".join(texto.split()), "Valor mínimo:")


def nome_do_veiculo(texto: str) -> str | None:
    modelo = _MODELO.search(" ".join(texto.split()))
    if not modelo:
        return None
    marca = _MARCA.search(" ".join(texto.split()))
    nome = modelo.group(1).strip()
    return f"{marca.group(1)} {nome}" if marca else nome


def ler_ofertas(
    texto: str,
    veiculo: str | None = None,
    primeiro_vencimento: str | None = None,
) -> ResultadoSimulacao:
    plano = " ".join(texto.split())
    if not _PARCELA.search(plano) and _RECUSA.search(plano):
        return ResultadoSimulacao(status="reprovado", mensagem=plano[:500])

    parcelas = _parcelas(plano)
    if not parcelas:
        raise PortalIndisponivel("O Santander não mostrou as parcelas")
    destaque = _TOTAL.search(plano)
    prazo = int(destaque.group(1)) if destaque else parcelas[0].prazo
    frota = re.search(r"Frota\s+(R\d+)", plano)

    return ResultadoSimulacao(
        status="aprovado",
        veiculo=veiculo,
        entrada=_primeiro_rotulo(plano, "Entrada"),
        entrada_minima=_primeiro_rotulo(plano, "Valor mínimo:"),
        entrada_maxima=_primeiro_rotulo(plano, "Valor máximo:"),
        valor_financiado=_primeiro_rotulo(plano, "Valor financiado"),
        prazo_selecionado=prazo,
        parcelas=parcelas,
        taxa_mensal=_taxa(plano, "Taxa de juros mensais"),
        taxa_anual=_taxa(plano, "Taxa de juros anual"),
        cet_mensal=_taxa(plano, "CET mensal"),
        cet_anual=_taxa(plano, "CET anual"),
        tarifas=_tarifas(plano),
        primeiro_vencimento=primeiro_vencimento or None,
        tabela_comercial=f"Frota {frota.group(1)}" if frota else None,
    )


def _parcelas(texto: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PARCELA.finditer(texto):
        prazo = int(achado.group(1))
        vistas.setdefault(
            prazo,
            OpcaoParcela(prazo=prazo, valor=ler_reais(achado.group(2)), situacao="aprovado"),
        )
    return list(vistas.values())


def _taxa(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{rotulo}\s+([\d.,]+\s*%)", texto, re.IGNORECASE)
    return ler_percentual(achado.group(1)) if achado else None


def _primeiro_rotulo(texto: str, rotulo: str):
    achado = re.search(rf"{rotulo}\s+R\$\s*[\d.]+,\d{{2}}", texto, re.IGNORECASE)
    return ler_reais(achado.group(0)) if achado else None


def _tarifas(texto: str) -> list[Tarifa]:
    tarifas = []
    for nome, padrao in _TARIFAS:
        achado = re.search(padrao, texto, re.IGNORECASE)
        if achado and (valor := ler_reais(achado.group(1))) is not None:
            tarifas.append(Tarifa(nome=nome, valor=valor))
    return tarifas
