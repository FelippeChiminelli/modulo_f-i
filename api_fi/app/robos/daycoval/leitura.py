"""Converte a tela de parcelas do Daycoval em ResultadoSimulacao.

As parcelas são a simulação. Não são uma aprovação de crédito.
"""

import re
from decimal import Decimal

from app.robos.modelos import OpcaoParcela, PortalIndisponivel, ResultadoSimulacao
from app.robos.valores import ler_reais

_PARCELA = re.compile(r"(\d+)\s*x\s*de\s*R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_RECUSA = re.compile(r"reprovad|negad|sem oferta", re.IGNORECASE)
_MENSAGEM = "Simulação sujeita a análise. As parcelas não são uma aprovação."
_RESUMO = "Resumo da Operação"


def ler_ofertas(texto: str) -> ResultadoSimulacao:
    plano = " ".join(texto.split())
    # Acima do resumo há o formulário e o menu ("Versão: 4.8.1" do portal), com os mesmos rótulos.
    resumo = plano[max(plano.rfind(_RESUMO), 0) :]
    if not _PARCELA.search(plano) and _RECUSA.search(plano):
        return ResultadoSimulacao(status="reprovado", mensagem=plano[:500], veiculo=_veiculo(resumo))

    parcelas = _parcelas(plano)
    if not parcelas:
        raise PortalIndisponivel("O Daycoval não mostrou as parcelas")
    prazo = _prazo(plano) or parcelas[-1].prazo
    parcelas.sort(key=lambda parcela: parcela.prazo != prazo)

    return ResultadoSimulacao(
        status="aprovado",
        mensagem=_MENSAGEM,
        veiculo=_veiculo(resumo),
        valor_veiculo=_rotulo(plano, "Valor Veículo"),
        entrada=_rotulo(plano, "Valor Entrada"),
        valor_financiado=_rotulo(plano, "Valor Financiado"),
        prazo_selecionado=prazo,
        parcelas=parcelas,
        primeiro_vencimento=_vencimento(plano),
        tabela_comercial=_linha(resumo, "Tabela"),
    )


def _parcelas(texto: str) -> list[OpcaoParcela]:
    vistas: dict[int, OpcaoParcela] = {}
    for achado in _PARCELA.finditer(texto):
        prazo = int(achado.group(1))
        valor = ler_reais(achado.group(2))
        if valor is None:
            continue
        vistas.setdefault(prazo, OpcaoParcela(prazo=prazo, valor=valor, situacao="aprovado"))
    return list(vistas.values())


def _prazo(texto: str) -> int | None:
    achado = re.search(r"Prazo e Parcela:\s*(\d+)\s*x", texto, re.IGNORECASE)
    return int(achado.group(1)) if achado else None


def _veiculo(texto: str) -> str | None:
    marca = _linha(texto, "Marca")
    modelo = _linha(texto, "Modelo")
    versao = _linha(texto, "Versão")
    partes = [parte for parte in (marca, modelo, versao) if parte]
    return " ".join(partes) or None


_ROTULOS = (
    "Categoria",
    "Ano Modelo",
    "Marca",
    "Modelo",
    "Versão",
    "Proposta",
    "Tipo de Operação",
    "Tipo Cliente",
    "Uf",
    "Prazo e Parcela",
    "Percentual de Entrada",
    "Tabela",
)


def _linha(texto: str, rotulo: str) -> str | None:
    # "Ano Modelo:" contém "Modelo:".
    inicio = re.search(rf"(?<!Ano ){re.escape(rotulo)}:\s*", texto, re.IGNORECASE)
    if not inicio:
        return None
    resto = texto[inicio.end() :]
    fim = len(resto)
    for outro in _ROTULOS:
        if outro.casefold() == rotulo.casefold():
            continue
        for padrao in (rf"\s{re.escape(outro)}:", rf"\s{re.escape(outro)}\s"):
            achado = re.search(padrao, resto, re.IGNORECASE)
            if achado:
                fim = min(fim, achado.start())
    return resto[:fim].strip() or None


def _rotulo(texto: str, rotulo: str) -> Decimal | None:
    achado = re.search(rf"{rotulo}\s+R\$\s*[\d.]+,\d{{2}}", texto, re.IGNORECASE)
    return ler_reais(achado.group(0)) if achado else None


def _vencimento(texto: str) -> str | None:
    achado = re.search(r"Vencimento:\s*(\d{2}/\d{2}/\d{4})", texto)
    return achado.group(1) if achado else None
