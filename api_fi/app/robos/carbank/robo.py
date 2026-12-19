"""Robô do Carbank (Banco VW).

Login por usuário e senha, simulação com a pré-análise do Aprova+ e leitura do Financiamento
Convencional com os prazos do "+ prazos". Não clica no "Eu quero esse", que segue para a proposta.
"""

from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos.carbank import seletores as s
from app.robos.carbank.ajuste import ajustar_para_laranja
from app.robos.carbank.formulario import preencher_e_calcular, validar
from app.robos.carbank.leitura import ler_simulacao
from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, salvar_captura

ESPERA_MS = 30_000
ESPERA_ABERTURA_MS = 60_000
ESPERA_PRAZOS_MS = 15_000
VIEWPORT = {"width": 1440, "height": 1300}


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    validar(pedido)
    with abrir_pagina(
        proxy_socks, visivel, canal, espera_ms=ESPERA_MS, viewport=VIEWPORT,
        bloquear_recursos=False, cache_estaticos=False,
    ) as pagina:
        try:
            _entrar(pagina, usuario, senha)
            dados = preencher_e_calcular(pagina, pedido)
            dados = ajustar_para_laranja(pagina, dados)
            texto_prazos, texto_tela = _ler_prazos(pagina)
            return ler_simulacao(dados, texto_prazos, texto_tela, entrada_pedida=pedido.entrada)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, s.AVISOS)
            salvar_captura(pagina, pasta_capturas, "carbank")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal do Carbank não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, s.AVISOS)
            salvar_captura(pagina, pasta_capturas, "carbank")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="load", timeout=ESPERA_ABERTURA_MS)
        pagina.get_by_placeholder(s.USUARIO).wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do Carbank não abriu: {erro.message.splitlines()[0]}") from erro
    pagina.get_by_placeholder(s.USUARIO).fill(usuario.strip())
    pagina.get_by_placeholder(s.SENHA).fill(senha)
    with pagina.expect_response(lambda r: s.API_LOGIN in r.url and r.request.method == "POST") as resposta:
        pagina.get_by_role("button", name=s.BOTAO_ENTRAR).click()
    if resposta.value.status in (400, 401, 403):
        falha = CredencialInvalida("Usuário ou senha recusados pelo Carbank")
        falha.mensagem_banco = _mensagem_login(resposta.value) or aviso_visivel(pagina, s.AVISOS)
        raise falha
    pagina.wait_for_url(s.URL_SIMULADOR, timeout=ESPERA_ABERTURA_MS)
    # O portal tem duas cópias do campo de CPF; só a visível importa.
    pagina.locator(f"{s.CPF} >> visible=true").first.wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)


def _ler_prazos(pagina: Page) -> tuple[str, str]:
    """Texto do modal "+ prazos" do Convencional (primeiro cartão) e da página do resultado."""
    botao = pagina.get_by_text(s.BOTAO_PRAZOS, exact=True).first
    botao.wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)
    texto_tela = pagina.locator("body").inner_text()
    try:
        botao.click()
        modal = pagina.locator(s.MODAL).first
        modal.wait_for(state="visible", timeout=ESPERA_PRAZOS_MS)
        modal.get_by_text(s.PRAZO_NO_MODAL).first.wait_for(timeout=ESPERA_PRAZOS_MS)
        texto_prazos = modal.inner_text()
        pagina.locator(s.FECHAR_MODAL).first.click()
    except ErroPlaywright:
        # Sem o modal, fica só o prazo calculado; a simulação em si já veio no JSON.
        texto_prazos = ""
    return texto_prazos, texto_tela


def _mensagem_login(resposta) -> str | None:
    try:
        corpo = resposta.json()
    except Exception:
        return None
    if not isinstance(corpo, dict):
        return None
    mensagem = corpo.get("error_description") or corpo.get("Message") or corpo.get("message")
    return mensagem if isinstance(mensagem, str) and mensagem else None
