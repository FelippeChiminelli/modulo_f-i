"""Robô da Safra Financeira (portal Turbo).

Login por usuário e senha, simulação PF de usado pela placa com a pré-análise do Farol Turbo e
leitura de todos os prazos. Mantém tabela, retorno e seguro padrão da loja. Não clica no "AVANÇAR".
"""

import re
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos.modelos import CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao, VersaoAmbigua
from app.robos.navegador import abrir_pagina
from app.robos.safra import seletores as s
from app.robos.safra.ajuste import ajustar_para_verde
from app.robos.safra.formulario import preencher_e_simular, validar
from app.robos.safra.leitura import ler_simulacao
from app.robos.tela import aviso_visivel, salvar_captura

ESPERA_MS = 30_000
ESPERA_ABERTURA_MS = 60_000
ESPERA_RESULTADO_MS = 30_000
VIEWPORT = {"width": 1440, "height": 1100}
# "Esqueci minha senha" fica sempre na tela; só a frase de recusa conta.
_RECUSA_LOGIN = re.compile(
    r"usu[aá]rio e/?ou senha inv[aá]lid|usu[aá]rio ou senha inv[aá]lid",
    re.IGNORECASE,
)
_CREDENCIAL_EXPIRADA = re.compile(r"credenciais encontram-se expiradas", re.IGNORECASE)
_FRASE_LOGIN_RECUSADO = "Usuário e/ou senha inválido(s)."
_FRASE_CREDENCIAL_EXPIRADA = "Suas credenciais encontram-se expiradas."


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
            _abrir_simulador(pagina)
            dados, veiculo = preencher_e_simular(pagina, pedido)
            dados = ajustar_para_verde(pagina, dados)
            texto_tela = _texto_do_resultado(pagina)
            return ler_simulacao(dados, veiculo, pedido.valor_veiculo, pedido.entrada, texto_tela)
        except VersaoAmbigua:
            raise
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, s.AVISOS)
            salvar_captura(pagina, pasta_capturas, "safra")
            raise
        except ErroPlaywright as erro:
            falha = _falha_do_portal(erro, aviso_visivel(pagina, s.AVISOS))
            salvar_captura(pagina, pasta_capturas, "safra")
            raise falha from erro


def _falha_do_portal(erro: ErroPlaywright, aviso: str | None) -> ErroRobo:
    """O aviso de tabelas que não contemplam o ano modelo trava a tela; é recusa do veículo, não queda."""
    if aviso and s.SEM_TABELA.search(aviso):
        falha = ErroRobo(f"O Safra não financia o ano modelo deste veículo. {o.OUTROS_BANCOS}")
        falha.mensagem_banco = "Nenhuma tabela do Safra contempla o ano modelo deste veículo."
        return falha
    motivo = erro.message.splitlines()[0][:220]
    falha = PortalIndisponivel(f"O portal do Safra não respondeu como esperado. {motivo}")
    falha.mensagem_banco = aviso
    return falha


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_HOME, wait_until="load", timeout=ESPERA_ABERTURA_MS)
        pagina.locator(s.USUARIO).wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do Safra não abriu: {erro.message.splitlines()[0]}") from erro
    # Digitação tecla a tecla: o antirrobô (Akamai) do portal recusa campos preenchidos de uma vez.
    pagina.locator(s.USUARIO).press_sequentially(usuario.strip(), delay=60)
    pagina.locator(s.SENHA).press_sequentially(senha, delay=60)
    pagina.locator(s.BOTAO_ENTRAR).click()
    try:
        pagina.wait_for_url(s.URL_LOGADO, timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        recusa = frase_login_recusado(aviso_visivel(pagina, s.AVISOS), _texto_da_recusa(pagina))
        if recusa:
            falha = CredencialInvalida(recusa)
            falha.mensagem_banco = recusa
            raise falha from erro
        raise PortalIndisponivel("O Safra não entrou na área logada") from erro


def frase_login_recusado(*textos: str | None) -> str | None:
    """A frase vermelha do Turbo não usa os seletores de alerta; o texto da tela também vale.
    A frase fixa não leva o e-mail nem o celular que o banco mostra no aviso de senha vencida."""
    juntos = " ".join(texto for texto in textos if texto)
    if _CREDENCIAL_EXPIRADA.search(juntos):
        return _FRASE_CREDENCIAL_EXPIRADA
    if _RECUSA_LOGIN.search(juntos):
        return _FRASE_LOGIN_RECUSADO
    return None


def _texto_da_recusa(pagina: Page) -> str | None:
    for padrao in (_CREDENCIAL_EXPIRADA, _RECUSA_LOGIN):
        try:
            alvo = pagina.get_by_text(padrao).first
            if not alvo.is_visible():
                continue
            return " ".join(alvo.inner_text(timeout=2_000).split())
        except ErroPlaywright:
            continue
    return None


def _abrir_simulador(pagina: Page) -> None:
    # Os menus existem em dobro (versão escondida para celular): só o visível aceita o clique.
    pagina.locator(s.CARTAO_PESSOA_FISICA).locator("visible=true").first.click()
    pagina.locator(s.BOTAO_FINANCIAMENTOS).locator("visible=true").first.click()
    pagina.wait_for_url(s.URL_SIMULADOR, timeout=ESPERA_ABERTURA_MS)
    pagina.locator(s.CPF).wait_for(state="visible", timeout=ESPERA_ABERTURA_MS)


def _texto_do_resultado(pagina: Page) -> str:
    """Página do resultado, só para ler o retorno (SFR); as parcelas já vieram no JSON."""
    try:
        pagina.wait_for_function(
            "(marca) => document.body.innerText.includes(marca)", arg=s.MARCA_RESULTADO, timeout=ESPERA_RESULTADO_MS
        )
        return pagina.evaluate("document.body.innerText")
    except ErroPlaywright:
        return ""
