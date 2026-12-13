"""Robô do portal Daycoval.

Simula até os cards de parcela. Não clica em Cadastrar Proposta.
"""

from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.daycoval import seletores as s
from app.robos.daycoval.formulario import preencher_e_simular
from app.robos.daycoval.leitura import ler_ofertas
from app.robos.modelos import CadastroLoja, CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, salvar_captura

ESPERA_LOGIN_MS = 40_000
VIEWPORT = {"width": 1440, "height": 1600}
_AVISOS = ("[role='alert']", "[class*='error']")
_CODIGOS = (
    ("codigo_promotora", "código da promotora"),
    ("codigo_loja", "código da loja"),
    ("codigo_vendedor", "código do vendedor"),
    ("codigo_operador", "código do operador"),
)


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
    campos_extras: dict[str, str] | None = None,
) -> ResultadoSimulacao:
    codigos = _codigos(campos_extras or {})
    _exigir_pedido(pedido)
    sessao = sessoes.chave("daycoval", usuario, proxy_socks)
    # O login só aparece depois que a imagem de capa carrega; bloquear imagens deixa a tela em branco.
    with abrir_pagina(
        proxy_socks, visivel, canal, espera_ms=ESPERA_LOGIN_MS, viewport=VIEWPORT, bloquear_recursos=False, sessao=sessao
    ) as pagina:
        # Cada chamada do banner traz as imagens embutidas em base64: cerca de 8 MB pelo túnel, à toa.
        pagina.route(s.ROTA_BANNER, lambda rota: rota.fulfill(json=s.BANNER_VAZIO))
        try:
            _entrar(pagina, usuario, senha)
            return ler_ofertas(preencher_e_simular(pagina, pedido, codigos))
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "daycoval")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal do Daycoval não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "daycoval")
            raise falha from erro


def _codigos(extras: dict[str, str]) -> dict[str, str]:
    faltas = [rotulo for chave, rotulo in _CODIGOS if not str(extras.get(chave) or "").strip()]
    if faltas:
        raise CadastroLoja("Cadastre na credencial do Daycoval (F&I › Credenciais dos bancos): " + ", ".join(faltas) + ".")
    return {chave: str(extras[chave]) for chave, _ in _CODIGOS}


def _exigir_pedido(pedido: PedidoSimulacao) -> None:
    if not pedido.data_nascimento:
        raise ErroRobo(o.falta_do_cliente("O Daycoval", "a data de nascimento"))
    if not pedido.uf_licenciamento:
        raise ErroRobo(o.SEM_UF)
    if not (pedido.ano_modelo and pedido.marca and pedido.modelo):
        raise ErroRobo(
            "O Daycoval não consulta a placa, e este veículo não está no estoque da loja. "
            "Cadastre o veículo no estoque (ano, marca e modelo) e simule de novo."
        )


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="domcontentloaded")
    except ErroPlaywright as erro:
        falha = PortalIndisponivel(f"Portal do Daycoval não abriu: {erro.message.splitlines()[0]}")
        # Sem isto, o aviso visível seria a página de erro do Chrome, em inglês.
        falha.mensagem_banco = "O portal do Daycoval está fora do ar e não respondeu. Tente de novo mais tarde."
        raise falha from erro
    nova = pagina.get_by_role("link", name=s.LINK_NOVA)
    pagina.locator(s.EMAIL).or_(nova).first.wait_for(state="visible")
    if nova.is_visible():
        return
    _digitar(pagina.locator(s.EMAIL), usuario)
    _digitar(pagina.locator(s.SENHA), senha)
    pagina.get_by_role("button", name=s.BOTAO_ENTRAR).click()
    try:
        pagina.get_by_role("link", name=s.LINK_NOVA).wait_for(state="visible", timeout=25_000)
    except ErroPlaywright as erro:
        raise _recusa_login(pagina) from erro


def _digitar(campo, texto: str) -> None:
    campo.click()
    campo.press("ControlOrMeta+A")
    campo.press("Backspace")
    campo.press_sequentially(texto, delay=30)


def _recusa_login(pagina: Page) -> Exception:
    try:
        texto = " ".join(pagina.locator("body").inner_text(timeout=2_000).split())
    except ErroPlaywright:
        texto = ""
    if any(trecho in texto.casefold() for trecho in ("inválid", "invalida", "incorret", "preencha")):
        return CredencialInvalida("Usuário ou senha recusados pelo Daycoval")
    return PortalIndisponivel("O portal do Daycoval não abriu depois do login.")
