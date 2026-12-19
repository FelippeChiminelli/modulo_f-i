"""Robô do Bradesco Turbo.

Login por CPF e senha, etapas de cliente e veículo, e leitura da etapa 3 (Simulação).
Não clica em Próximo, que segue para os dados adicionais e a proposta.
"""

import re
import time
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos.bradesco import seletores as s
from app.robos.bradesco.formulario import preencher_e_simular
from app.robos.bradesco.leitura import ler_ofertas
from app.robos.modelos import (
    CadastroLoja,
    CredencialInvalida,
    ErroRobo,
    PedidoSimulacao,
    PortalIndisponivel,
    ResultadoSimulacao,
)
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, salvar_captura
from app.simulacoes.mensagens import limpar_aviso

ESPERA_MS = 30_000
ESPERA_ABERTURA_MS = 120_000
ESPERA_LOGIN_S = 40
ESPERA_ENTRAR_MS = 10_000
VIEWPORT = {"width": 1440, "height": 1400}
_AVISOS = (s.DIALOGO, s.ERRO_LOGIN)
_SENHA_RECUSADA = re.compile(r"senha|usu[áa]rio|cpf|inv[áa]lid|incorret|bloquead", re.IGNORECASE)


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    # O login passa por reCAPTCHA; sem bloquear nada, o navegador parece um navegador comum.
    # O token fica na memória da página, então não há sessão para reaproveitar entre simulações.
    cpf_do_parceiro(usuario)
    with abrir_pagina(
        proxy_socks, visivel, canal, espera_ms=ESPERA_MS, viewport=VIEWPORT, bloquear_recursos=False
    ) as pagina:
        try:
            aviso_senha = _entrar(pagina, usuario, senha)
            return com_aviso_de_senha(ler_ofertas(preencher_e_simular(pagina, pedido)), aviso_senha)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "bradesco")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal do Bradesco não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, _AVISOS)
            salvar_captura(pagina, pasta_capturas, "bradesco")
            raise falha from erro


def com_aviso_de_senha(resultado: ResultadoSimulacao, aviso: str | None) -> ResultadoSimulacao:
    if not aviso:
        return resultado
    # A recusa vem com botões da tela no fim ("Ir pra home"); limpa antes de o aviso tirá-los do fim.
    recusa = limpar_aviso(resultado.mensagem) if resultado.status == "reprovado" else resultado.mensagem
    mensagem = " ".join(p for p in (recusa, aviso) if p)
    return resultado.model_copy(update={"mensagem": mensagem})


def nota_senha_expirando(texto: str) -> str | None:
    dias = s.SENHA_EXPIRANDO.search(texto)
    if not dias:
        return None
    return (
        f"A senha do Bradesco desta loja expira em {dias.group(1)} dias. "
        "Troque no portal do Bradesco e atualize em F&I › Credenciais dos bancos."
    )


def _adiar_troca_de_senha(pagina: Page) -> str | None:
    adiar = pagina.get_by_text(s.TROCAR_SENHA_DEPOIS).first
    if not adiar.is_visible():
        return None
    nota = nota_senha_expirando(pagina.evaluate("document.body.innerText"))
    adiar.click()
    return nota or "O Bradesco pediu a troca da senha desta loja. Troque no portal e atualize em F&I › Credenciais dos bancos."


def cpf_do_parceiro(usuario: str) -> str:
    """O login Parceiro aceita só CPF. Letra no usuário vira cadastro, não instabilidade."""
    texto = (usuario or "").strip()
    if any(c.isalpha() for c in texto):
        raise CadastroLoja(f"O login do Bradesco Parceiro pede o CPF. O usuário cadastrado não é um CPF. {o.NA_CREDENCIAL}")
    digitos = "".join(c for c in texto if c.isdigit())
    if len(digitos) == 10:
        digitos = digitos.zfill(11)
    if len(digitos) != 11:
        raise CadastroLoja(f"O login do Bradesco Parceiro pede o CPF com 11 dígitos. {o.NA_CREDENCIAL}")
    return digitos


def _clicar_entrar(pagina: Page, espera_ms: int = ESPERA_ENTRAR_MS) -> None:
    """O Entrar nasce cinza e só libera com CPF e senha válidos na tela."""
    entrar = pagina.get_by_role("button", name=s.BOTAO_ENTRAR)
    try:
        expect(entrar).to_be_enabled(timeout=espera_ms)
    except (TempoEsgotado, AssertionError) as erro:
        raise PortalIndisponivel("O Bradesco não liberou o botão Entrar depois do CPF e da senha.") from erro
    entrar.click()


def _entrar(pagina: Page, usuario: str, senha: str) -> str | None:
    """Devolve o aviso de senha para vencer, quando o Bradesco mostra."""
    cpf = cpf_do_parceiro(usuario)
    try:
        pagina.goto(s.URL_LOGIN, wait_until="commit", timeout=ESPERA_ABERTURA_MS)
        pagina.get_by_role("button", name=s.BOTAO_ENTRAR).wait_for(timeout=ESPERA_ABERTURA_MS)
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal do Bradesco não abriu: {erro.message.splitlines()[0]}") from erro
    # Digitado tecla a tecla: o reCAPTCHA pontua o comportamento na página.
    pagina.wait_for_timeout(2_000)
    for seletor, texto in ((s.USUARIO, cpf), (s.SENHA, senha)):
        campo = pagina.locator(seletor)
        campo.click()
        campo.press_sequentially(texto, delay=60)
    _clicar_entrar(pagina)
    limite = time.monotonic() + ESPERA_LOGIN_S
    aviso_senha = None
    while time.monotonic() < limite:
        if "shopkeeper-panel" in pagina.url:
            return aviso_senha
        aviso_senha = _adiar_troca_de_senha(pagina) or aviso_senha
        aviso = aviso_visivel(pagina, (s.ERRO_LOGIN,))
        if aviso:
            falha = (
                CredencialInvalida("Usuário ou senha recusados pelo Bradesco")
                if _SENHA_RECUSADA.search(aviso)
                else PortalIndisponivel("O Bradesco recusou o login.")
            )
            falha.mensagem_banco = aviso
            raise falha
        pagina.wait_for_timeout(500)
    raise PortalIndisponivel("O Bradesco não abriu o painel depois do login (provável bloqueio do reCAPTCHA).")
