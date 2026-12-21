"""Converte o cartão do comparador do Pan em ResultadoSimulacao."""

import re
from decimal import Decimal

from app.robos import orientacao as o
from app.robos.modelos import ErroRobo, OpcaoParcela, PortalIndisponivel, ResultadoSimulacao, Tarifa
from app.robos.valores import ler_percentual

_PARCELA = re.compile(
    r"(\d+)\s*x\s*R\$\s*([\d.]+,\d{2})\s*(Aprovado|Avaliar|Reprovado)?",
    re.IGNORECASE,
)
_REAIS = re.compile(r"R\$\s*([\d.]+)(?:,(\d{1,2}))?")
_MODELO = re.compile(r"([A-Z]{2,}(?:\s+\S+){1,14}?)\s+(20\d{2})\s+-\s+R\$")
_RECUSA = re.compile(
    r"reprovad|recusad|negad|n[ãa]o aprov|n[ãa]o conseguimos aprovar|sem oferta|n[ãa]o eleg[ií]vel",
    re.IGNORECASE,
)
_SITUACAO = {"aprovado": "aprovado", "avaliar": "avaliar", "reprovado": "desconhecida"}
_TARIFAS = ("IOF", "Avaliação de bens", "Tarifa de cadastro", "Registro de contrato")
_VENCIMENTO = re.compile(
    r"(?:Vencimento da 1[ºo°] parcela|1[ºo°] vencimento em):\s*(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)


def digitos_telefone(valor: str) -> str:
    """Celular com DDD. Aceita o 55 na frente, como o CRM grava o telefone do lead."""
    digitos = re.sub(r"\D", "", valor or "")
    if digitos.startswith("55") and len(digitos) in (12, 13):
        digitos = digitos[2:]
    if len(digitos) not in (10, 11):
        raise ErroRobo(o.falta_do_cliente("O Pan", "o celular com DDD"))
    return digitos


def completar_com_detalhes(resultado: ResultadoSimulacao, texto: str) -> ResultadoSimulacao:
    """A proposta traz taxa, CET, tarifas e retorno. O financiado do card continua o crédito do veículo."""
    if resultado.status != "aprovado":
        return resultado
    plano = " ".join(texto.split())
    return resultado.model_copy(
        update={
            "valor_liberado": resultado.valor_financiado,
            "taxa_mensal": _percentual(plano, r"Juros a\.m\."),
            "taxa_anual": _percentual(plano, r"Juros a\.a\."),
            "cet_mensal": _percentual(plano, r"CET a\.m\."),
            "cet_anual": _percentual(plano, r"CET a\.a\."),
            "tarifas": _tarifas(plano),
            "primeiro_vencimento": _vencimento(plano),
            "tabela_comercial": _tabela(plano),
            "retorno": _retorno(plano),
        }
    )


def ler_ofertas(texto: str) -> ResultadoSimulacao:
    plano = " ".join(texto.split())
    parcelas = _parcelas(plano)
    if not parcelas and _RECUSA.search(plano):
        return ResultadoSimulacao(status="reprovado", mensagem=plano[:500], veiculo=nome_do_veiculo(plano))
    if not parcelas:
        raise PortalIndisponivel("O Pan não mostrou as parcelas")

    return ResultadoSimulacao(
        status="reprovado" if _RECUSA.search(plano) else "aprovado",
        veiculo=nome_do_veiculo(plano),
        valor_veiculo=_rotulo(plano, "Venda"),
        entrada=_rotulo(plano, "Entrada"),
        valor_financiado=_rotulo(plano, "Financiado"),
        prazo_selecionado=parcelas[0].prazo,
        parcelas=parcelas,
    )


def nome_do_veiculo(texto: str) -> str | None:
    achados = list(_MODELO.finditer(" ".join(texto.split())))
    if not achados:
        return None
    achado = achados[-1]
    return f"{achado.group(1)} {achado.group(2)}"


def _parcelas(texto: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PARCELA.finditer(texto):
        prazo = int(achado.group(1))
        valor = _reais(f"R$ {achado.group(2)}")
        if valor is None:
            continue
        situacao = _SITUACAO.get((achado.group(3) or "aprovado").casefold(), "aprovado")
        vistas.setdefault(prazo, OpcaoParcela(prazo=prazo, valor=valor, situacao=situacao))
    return list(vistas.values())


def _rotulo(texto: str, nome: str) -> Decimal | None:
    achado = re.search(rf"{nome}:\s*(R\$\s*[\d.]+(?:,\d{{1,2}})?)", texto, re.IGNORECASE)
    return _reais(achado.group(1)) if achado else None


def _percentual(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{rotulo}\s+[\d.,]+\s*%", texto, re.IGNORECASE)
    return ler_percentual(achado.group(0)) if achado else None


def _tarifas(texto: str) -> list[Tarifa]:
    tarifas = []
    for nome in _TARIFAS:
        achado = re.search(rf"{re.escape(nome)}\s+(R\$\s*[\d.]+,\d{{2}})", texto, re.IGNORECASE)
        valor = _reais(achado.group(1)) if achado else None
        if valor:
            tarifas.append(Tarifa(nome=nome, valor=valor))
    return tarifas


def _vencimento(texto: str) -> str | None:
    achado = _VENCIMENTO.search(texto)
    return achado.group(1) if achado else None


def _tabela(texto: str) -> str | None:
    achados = re.findall(
        r"Tabela\s+(.+?)(?=\s+Carência|\s+Seguro|\s+1[ºo°] vencimento|\s+Tabela\s+|$)",
        texto,
        re.IGNORECASE,
    )
    for nome in reversed(achados):
        limpo = nome.strip()
        if limpo and not limpo.casefold().startswith("carência"):
            return limpo
    return None


def _retorno(texto: str) -> str | None:
    niveis = re.findall(r"Retorno PAN\s+(R[0-3])", texto, re.IGNORECASE)
    valor = re.search(r"Retorno\s+(R\$\s*[\d.]+,\d{2})", texto, re.IGNORECASE)
    partes = [p for p in (niveis[-1].upper() if niveis else None, valor.group(1).replace("\xa0", " ") if valor else None) if p]
    return " · ".join(partes) or None


def _reais(texto: str) -> Decimal | None:
    achado = _REAIS.search(texto)
    if not achado:
        return None
    inteiro = achado.group(1).replace(".", "")
    centavos = (achado.group(2) or "00").ljust(2, "0")
    return Decimal(f"{inteiro}.{centavos}")
