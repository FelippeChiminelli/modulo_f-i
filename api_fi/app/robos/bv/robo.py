"""Robô do portal parceiro BV.

Para na tela de condições: nunca aciona "Seguir com a simulação", que leva à proposta.
"""

import re
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Locator, Page
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.datas import digitos_nascimento
from app.robos.bv import seletores as s
from app.robos.bv.leitura import (
    com_aviso_do_portal,
    ler_recusa_login,
    ler_resultado_aprovado,
    ler_resultado_reprovado,
)
from app.robos.modelos import (
    ErroRobo,
    PedidoSimulacao,
    PortalIndisponivel,
    ResultadoSimulacao,
    VersaoAmbigua,
)
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, ja_logado, salvar_captura
from app.robos.valores import digitos_centavos, formatar_reais

ESPERA_PADRAO_MS = 30_000
ESPERA_RESULTADO_MS = 90_000
ESPERA_COOKIES_MS = 10_000
ESPERA_PAINEL_MS = 15_000
ATRASO_DIGITACAO_MS = 60
_RESULTADO_REPROVADO = re.compile(r"reprovad|recusad|não aprovad|não autorizad|sem oferta", re.IGNORECASE)
_AREA_LOGADA = re.compile(r"ng-ppar-base-dashboard|ng15-ppar-base-portal")


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    """pasta_capturas guarda um print da tela quando o robô falha; contém dados do cliente.

    canal="chrome" usa o Google Chrome instalado em vez do Chromium do Playwright.
    """
    sessao = sessoes.chave("bv", usuario, proxy_socks)
    # A proteção anti-robô do BV recusa a simulação quando os scripts vêm do cache ou de outro IP.
    with abrir_pagina(
        proxy_socks, visivel, canal, espera_ms=ESPERA_PADRAO_MS,
        bloquear_recursos=False, cache_estaticos=False, sessao=sessao,
    ) as pagina:
        try:
            _entrar(pagina, usuario, senha)
            _preencher_cliente(pagina, pedido)
            _preencher_veiculo(pagina, pedido)
            return _simular_e_ler(pagina)
        except VersaoAmbigua:
            raise
        except ErroRobo as erro:
            falha = com_aviso_do_portal(erro, aviso_visivel(pagina, s.AVISOS))
            salvar_captura(pagina, pasta_capturas, "bv")
            if falha is erro:
                raise
            raise falha from erro
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal do BV não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, s.AVISOS)
            salvar_captura(pagina, pasta_capturas, "bv")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal BV não abriu: {erro.message.splitlines()[0]}") from erro

    if ja_logado(pagina, pagina.get_by_role("textbox", name="Usuário"), _AREA_LOGADA):
        _esperar_painel(pagina)
        return
    _aceitar_cookies(pagina)
    for nome, valor in (("Usuário", usuario), ("Senha", senha)):
        campo = pagina.get_by_role("textbox", name=nome)
        campo.click()
        campo.press_sequentially(valor, delay=ATRASO_DIGITACAO_MS)
    pagina.get_by_role("button", name="Entrar").click()
    try:
        pagina.wait_for_url(s.URL_DASHBOARD)
    except TempoEsgotado as erro:
        raise ler_recusa_login(pagina.locator("body").inner_text()) from erro
    _esperar_painel(pagina)


def _esperar_painel(pagina: Page) -> None:
    """Abrir a simulação antes de o painel terminar de carregar faz o BV mostrar
    "Não foi possível mostrar as informações agora"."""
    try:
        pagina.wait_for_load_state("networkidle", timeout=ESPERA_PAINEL_MS)
    except TempoEsgotado:
        pass


def _aceitar_cookies(pagina: Page) -> None:
    try:
        pagina.locator(s.BOTAO_ACEITAR_COOKIES).click(timeout=ESPERA_COOKIES_MS)
    except TempoEsgotado:
        pass


def _preencher_cliente(pagina: Page, pedido: PedidoSimulacao) -> None:
    pagina.goto(s.URL_SIMULACAO)
    campo = pagina.locator(s.CPF)
    with pagina.expect_response(lambda r: s.API_PRE_SIMULACAO in r.url):
        _digitar_e_sair(campo, re.sub(r"\D", "", pedido.cpf))
    _informar_nascimento(pagina, pedido.data_nascimento)
    _esperar_habilitado(pagina.locator(s.PLACA), "O BV não liberou o veículo após a pré-análise", erro=PortalIndisponivel)
    _fechar_historico(pagina)


def _informar_nascimento(pagina: Page, data: str | None) -> None:
    """Sem a data, a placa fica bloqueada e o robô esperava a pré-análise do veículo."""
    campo = pagina.get_by_placeholder("DD/MM/AAAA")
    if campo.count() == 0:
        campo = pagina.get_by_role("textbox", name=re.compile(r"data de nascimento", re.IGNORECASE))
    if campo.count() == 0 or not campo.first.is_visible():
        return
    if not data:
        raise ErroRobo(o.falta_do_cliente("O BV", "a data de nascimento"))
    digitos = digitos_nascimento(data)
    if re.sub(r"\D", "", campo.first.input_value() or "") == digitos:
        return
    _digitar_e_sair(campo.first, digitos)


def _preencher_veiculo(pagina: Page, pedido: PedidoSimulacao) -> None:
    if pedido.faixa_km:
        _escolher_opcao(pagina, pagina.locator(s.KM), pedido.faixa_km)
    if pedido.uf_licenciamento:
        _escolher_opcao(pagina, pagina.locator(s.UF), pedido.uf_licenciamento)

    with pagina.expect_response(lambda r: s.API_BUSCA_VEICULO in r.url):
        _digitar_e_sair(pagina.locator(s.PLACA), pedido.placa.upper().replace("-", ""))
    _escolher_versao(pagina, pedido.versao)
    _digitar_valor(pagina.locator(s.VALOR), pedido.valor_veiculo)


def _escolher_versao(pagina: Page, versao_pedida: str | None) -> None:
    seletor = pagina.locator(s.VERSAO)
    _esperar_habilitado(seletor, "A placa não trouxe versões no BV", atributo="aria-disabled")
    seletor.click()
    opcoes = pagina.locator(s.OPCAO)
    opcoes.first.wait_for()
    rotulos = [_rotulo_versao(texto) for texto in opcoes.all_inner_texts()]

    indice = _indice_versao(rotulos, versao_pedida)
    if indice is None:
        pagina.keyboard.press("Escape")
        raise VersaoAmbigua(rotulos)
    opcoes.nth(indice).click()


def _indice_versao(rotulos: list[str], versao_pedida: str | None) -> int | None:
    if versao_pedida is None:
        return 0 if len(rotulos) == 1 else None
    alvo = _normalizar(versao_pedida)
    exatos = [i for i, rotulo in enumerate(rotulos) if _normalizar(rotulo) == alvo]
    parciais = [i for i, rotulo in enumerate(rotulos) if alvo in _normalizar(rotulo)]
    candidatos = exatos or parciais
    return candidatos[0] if len(candidatos) == 1 else None


def _rotulo_versao(texto: str) -> str:
    """'Marca / modelo\\nNISSAN KICKS 2018/2017\\nVersão\\nSV ... Completo' -> 'NISSAN KICKS 2018/2017 SV ... Completo'."""
    partes = [p.strip() for p in texto.splitlines() if p.strip()]
    return " ".join(p for p in partes if p not in ("Marca / modelo", "Versão"))


def _normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().casefold()


def _simular_e_ler(pagina: Page) -> ResultadoSimulacao:
    pagina.get_by_role("button", name="Simular", exact=True).click()
    aprovado = pagina.get_by_role("heading", name=re.compile(rf"^{s.TITULO_APROVADO}"))
    reprovado = pagina.get_by_text(_RESULTADO_REPROVADO).first
    try:
        aprovado.or_(reprovado).first.wait_for(timeout=ESPERA_RESULTADO_MS)
    except TempoEsgotado as erro:
        raise PortalIndisponivel("O BV não devolveu o resultado da simulação") from erro

    texto = _texto_a_partir_de(pagina, s.TITULO_APROVADO)
    if not aprovado.is_visible():
        return ler_resultado_reprovado(_texto_a_partir_de(pagina, reprovado.inner_text().strip() or "Veículo"))
    return ler_resultado_aprovado(texto, _ler_opcoes_parcela(pagina))


def _ler_opcoes_parcela(pagina: Page) -> list[str]:
    pagina.get_by_role("combobox", name=re.compile(r"^Parcela")).click()
    opcoes = pagina.locator(s.OPCAO)
    opcoes.first.wait_for()
    textos = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
    pagina.keyboard.press("Escape")
    return textos


def _texto_a_partir_de(pagina: Page, marcador: str) -> str:
    texto = pagina.locator("body").inner_text()
    inicio = texto.find(marcador)
    return texto[inicio:] if inicio >= 0 else texto


def _digitar_e_sair(campo: Locator, texto: str) -> None:
    campo.click()
    campo.press_sequentially(texto, delay=ATRASO_DIGITACAO_MS)
    campo.press("Tab")


def _digitar_valor(campo: Locator, valor) -> None:
    """A máscara de moeda do BV ignora a digitação até receber uma tecla de edição."""
    esperado = formatar_reais(valor)
    digitos = digitos_centavos(valor)
    campo.focus()
    campo.press_sequentially(digitos, delay=ATRASO_DIGITACAO_MS)
    if campo.input_value() != esperado:
        campo.press("Backspace")
        campo.press(digitos[-1])
    if campo.input_value() != esperado:
        raise PortalIndisponivel(f"Valor do veículo ficou '{campo.input_value()}', esperado '{esperado}'")
    campo.press("Tab")


def _escolher_opcao(pagina: Page, seletor: Locator, texto: str) -> None:
    seletor.click()
    pagina.locator(s.OPCAO).filter(has_text=re.compile(rf"^\s*{re.escape(texto)}\s*$")).click()


def _fechar_historico(pagina: Page) -> None:
    if pagina.get_by_role("heading", name=s.TITULO_HISTORICO).is_visible():
        pagina.keyboard.press("Escape")


def _esperar_habilitado(
    elemento: Locator, mensagem: str, atributo: str = "disabled", erro: type[ErroRobo] = ErroRobo
) -> None:
    try:
        if atributo == "disabled":
            elemento.wait_for(state="visible")
            pagina = elemento.page
            pagina.wait_for_function("el => !el.disabled", arg=elemento.element_handle())
        else:
            elemento.page.wait_for_function(
                f"el => el.getAttribute('{atributo}') !== 'true'", arg=elemento.element_handle()
            )
    except TempoEsgotado as tempo:
        raise erro(mensagem) from tempo
