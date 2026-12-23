"""Preenchimento do simulador do Carbank: cliente, placa, versão, valores e "Calcular"."""

import re
import time
import unicodedata
from typing import Any

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, Response

from app.robos import orientacao as o
from app.robos.carbank import seletores as s
from app.robos.carbank.veiculo import buscar_placa, escolher_versao
from app.robos.datas import digitos_nascimento
from app.robos.json_portal import json_da_resposta as _json
from app.robos.json_portal import mensagem_da_api as _mensagem_api
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.teclado import digitar_moeda, digitar_texto, limpar_campo, pressionar_tecla
from app.robos.valores import celular_nacional

ESPERA_CALCULO_MS = 90_000
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validar(pedido: PedidoSimulacao) -> None:
    if len((pedido.nome or "").split()) < 2:
        raise ErroRobo(o.falta_do_cliente("O Carbank", "o nome completo (com sobrenome)"))
    if not _EMAIL.match(pedido.email or ""):
        raise ErroRobo(o.falta_do_cliente("O Carbank", "o e-mail"))
    if not pedido.data_nascimento:
        raise ErroRobo(o.falta_do_cliente("O Carbank", "a data de nascimento"))
    if len(celular_nacional(pedido.telefone or "")) != 11:
        raise ErroRobo(o.falta_do_cliente("O Carbank", "o celular com DDD"))
    if not pedido.quilometragem:
        raise ErroRobo(f"O Carbank exige a quilometragem do veículo. {o.NA_SIMULACAO}")
    if pedido.entrada is not None and pedido.entrada >= pedido.valor_veiculo:
        raise ErroRobo(o.ENTRADA_MAIOR_QUE_VALOR)


def preencher_e_calcular(pagina: Page, pedido: PedidoSimulacao) -> dict[str, Any]:
    """Devolve o JSON da simulação criada pelo "Calcular" (com a pré-análise do Aprova+)."""
    _ligar_pre_analise(pagina)
    _preencher_cliente(pagina, pedido)
    descricoes = buscar_placa(pagina, pedido.placa)
    digitar_texto(_campo(pagina, s.QUILOMETRAGEM), str(pedido.quilometragem), "Quilometragem")
    escolher_versao(pagina, pedido.versao, descricoes)
    digitar_moeda(_campo(pagina, s.VALOR_VEICULO), pedido.valor_veiculo, "Valor do veículo")
    if pedido.entrada is not None:
        digitar_moeda(_campo(pagina, s.VALOR_ENTRADA), pedido.entrada, "Entrada")
    _conferir_erros(pagina)
    return _calcular(pagina)


def _ligar_pre_analise(pagina: Page) -> None:
    """O input do interruptor fica escondido; o que aparece é o texto Pré-análise.
    Ligar de novo desliga, então só clica se nenhuma cópia estiver marcada."""
    rotulo = pagina.get_by_text(re.compile(r"Pr[eé]-an[aá]lise"))
    rotulo.first.wait_for(state="visible", timeout=20_000)
    caixas = pagina.locator(s.PRE_ANALISE)
    if not any(caixas.nth(i).is_checked() for i in range(caixas.count())):
        rotulo.first.click()
        pagina.wait_for_timeout(500)
    _campo(pagina, s.NOME)


def _preencher_cliente(pagina: Page, pedido: PedidoSimulacao) -> None:
    _digitar_livre(_campo(pagina, s.NOME), _sem_acento(pedido.nome or ""), "Nome")
    _digitar_livre(_campo(pagina, s.EMAIL), pedido.email or "", "E-mail")
    digitar_texto(_campo(pagina, s.CPF), pedido.cpf, "CPF")
    digitar_texto(_campo(pagina, s.NASCIMENTO), digitos_nascimento(pedido.data_nascimento or ""), "Data de nascimento")
    digitar_texto(_campo(pagina, s.CELULAR), celular_nacional(pedido.telefone or ""), "Celular")


def _campo(pagina: Page, seletor: str):
    """A cópia oculta do mesmo id não recebe o clique. Se o input visível não aparecer,
    o rótulo ao lado é o que a tela mostra."""
    visivel = pagina.locator(f"{seletor} >> visible=true")
    try:
        visivel.first.wait_for(state="visible", timeout=8_000)
        return visivel.first
    except ErroPlaywright:
        ident = seletor.removeprefix("#")
        rotulo = pagina.locator(f"label[for='{ident}']")
        if rotulo.count() == 0:
            raise PortalIndisponivel(f"O Carbank não mostrou o campo {ident}.")
        rotulo.first.click()
        campo = pagina.locator(seletor).first
        campo.wait_for(state="attached", timeout=5_000)
        return campo


def _sem_acento(texto: str) -> str:
    """O Carbank descarta ç, ã e outras letras acentuadas; a letra base permanece."""
    base = unicodedata.normalize("NFKD", texto or "")
    return "".join(caractere for caractere in base if not unicodedata.combining(caractere))


def _digitar_livre(campo, texto: str, nome: str) -> None:
    """Cada tecla espera o campo mudar; senão o servidor perde uma. O nome já vai sem acento."""
    esperado = " ".join(texto.split())
    for _ in range(2):
        limpar_campo(campo, forcar_clique=True)
        for caractere in esperado:
            pressionar_tecla(campo, caractere)
        if campo.input_value().strip().casefold() == esperado.casefold():
            campo.press("Tab")
            return
    limpar_campo(campo, forcar_clique=True)
    campo.fill(esperado)
    if campo.input_value().strip().casefold() == esperado.casefold():
        campo.press("Tab")
        return
    raise PortalIndisponivel(f"{nome} ficou com {len(campo.input_value())} caracteres, esperado {len(esperado)}")


def _conferir_erros(pagina: Page) -> None:
    erros = [" ".join(t.split()) for t in pagina.locator(s.ERRO_CAMPO).all_inner_texts()]
    erros = [e for e in dict.fromkeys(erros) if e]
    if erros:
        raise ErroRobo(o.dados_recusados("O Carbank", "; ".join(erros)))


def _calcular(pagina: Page) -> dict[str, Any]:
    respostas: list[Response] = []

    def _ao_responder(resposta: Response) -> None:
        if s.API_SIMULACAO in resposta.url and resposta.request.method == "POST":
            respostas.append(resposta)

    pagina.on("response", _ao_responder)
    try:
        pagina.get_by_role("button", name=s.BOTAO_CALCULAR, exact=True).click()
        resposta = _esperar_calculo(pagina, respostas)
    finally:
        pagina.remove_listener("response", _ao_responder)
    corpo = _json(resposta)
    if resposta.status >= 500:
        raise PortalIndisponivel(f"O Carbank falhou ao calcular (HTTP {resposta.status})")
    if resposta.status >= 400:
        falha = ErroRobo("O Carbank recusou a simulação. Veja o motivo do banco e, se for algum dado, corrija e simule de novo.")
        falha.mensagem_banco = _mensagem_api(corpo)
        raise falha
    return corpo


def _esperar_calculo(pagina: Page, respostas: list[Response]) -> Response:
    """Sem oferta no Convencional (ex.: carro antigo), o Carbank só mostra o aviso no cartão
    e não cria a simulação: esperar a resposta iria até o fim do prazo."""
    recusa = pagina.locator(s.CARTAO_OFERTA).first.locator(s.AVISO_CARTAO)
    limite = time.monotonic() + ESPERA_CALCULO_MS / 1000
    while time.monotonic() < limite:
        if respostas:
            return respostas[0]
        if recusa.is_visible():
            falha = ErroRobo(f"O Carbank não tem oferta de Financiamento Convencional para este veículo. {o.OUTROS_BANCOS}")
            falha.mensagem_banco = " ".join(recusa.inner_text().split())
            raise falha
        pagina.wait_for_timeout(500)
    raise PortalIndisponivel("O Carbank não respondeu ao Calcular.")
