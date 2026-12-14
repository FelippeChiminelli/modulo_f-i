"""Robô do Credline Itaú.

Simula pessoa física até as condições de prazo e parcela.
Nunca aciona "Enviar proposta".
"""

import logging
import re
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.itau import seletores as s
from app.robos.itau.leitura import ler_condicoes, ler_recusa, recusa_do_cliente
from app.robos.itau.login import AVISOS_LOGIN, ESPERA_LOGIN_MS, entrar
from app.robos.itau.veiculo import diagnostico_da_tela, preencher_veiculo
from app.robos.modelos import ErroRobo, PedirCodigo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, salvar_captura

log = logging.getLogger(__name__)

ESPERA_RESULTADO_MS = 45_000


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
    pedir_codigo: PedirCodigo | None = None,
) -> ResultadoSimulacao:
    """pedir_codigo atende as contas com código de uso único; com a sessão guardada, o próximo
    login do mesmo vendedor em até 15 minutos não pede o código de novo."""
    sessao = sessoes.chave("itau", usuario, proxy_socks)
    with abrir_pagina(proxy_socks, visivel, canal, espera_ms=ESPERA_LOGIN_MS, sessao=sessao) as pagina:
        try:
            entrar(pagina, usuario, senha, pedir_codigo)
            _abrir_simulador(pagina)
            _preencher_cpf(pagina, pedido.cpf)
            recusa = _continuar(pagina)
            if recusa:
                return recusa
            preencher_veiculo(pagina, pedido)
            return _simular_e_ler(pagina)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, AVISOS_LOGIN)
            salvar_captura(pagina, pasta_capturas, "itau")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:220]
            falha = PortalIndisponivel(f"O portal do Itaú não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, AVISOS_LOGIN)
            salvar_captura(pagina, pasta_capturas, "itau")
            raise falha from erro


def _abrir_simulador(pagina: Page) -> None:
    if "/new-simulator" in pagina.url:
        return
    pagina.get_by_role("button", name=s.BOTAO_SIMULADOR).click()
    pagina.wait_for_url(s.URL_SIMULADOR)


def _preencher_cpf(pagina: Page, cpf: str) -> None:
    campo = pagina.locator(s.CPF)
    campo.click()
    campo.fill("")
    campo.press_sequentially(cpf, delay=40)


def _continuar(pagina: Page) -> ResultadoSimulacao | None:
    """None quando a etapa do veículo abriu. A recusa do cliente vem antes, com o Continuar desligado."""
    botao = pagina.get_by_role("button", name=s.BOTAO_CONTINUAR, exact=True)
    try:
        expect(botao).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        recusa = _recusa_na_tela(pagina)
        if recusa:
            return recusa
        raise ErroRobo("O Itaú não aceitou o CPF do cliente. Confira o CPF no lead; se estiver certo, o Itaú não atende este cliente.") from erro
    botao.click()
    aba = pagina.get_by_role("tab", name=s.ABA_PLACA)
    aviso = pagina.get_by_text(re.compile(r"condi[çc][õo]es aprov[áa]veis", re.IGNORECASE))
    try:
        aba.or_(aviso).first.wait_for(timeout=20_000)
    except TempoEsgotado as erro:
        raise PortalIndisponivel("O Itaú não abriu o veículo depois do CPF") from erro
    if aba.is_visible():
        return None
    return _recusa_na_tela(pagina)


def _recusa_na_tela(pagina: Page) -> ResultadoSimulacao | None:
    try:
        frase = recusa_do_cliente(pagina.locator("body").inner_text(timeout=2_000))
    except ErroPlaywright:
        return None
    if not frase:
        return None
    return ResultadoSimulacao(status="reprovado", mensagem=frase)


def _simular_e_ler(pagina: Page) -> ResultadoSimulacao:
    botao = pagina.locator(s.BOTAO_SIMULAR)
    try:
        expect(botao).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        diagnostico = diagnostico_da_tela(pagina)
        log.warning("Itaú não liberou o Simular; tela: %s", diagnostico)
        falha = ErroRobo(f"O Itaú não aceitou os valores da simulação. Confira o valor do veículo e a entrada. {o.NA_SIMULACAO}")
        falha.mensagem_banco = "; ".join(diagnostico.get("mensagens", [])[:3]) or None
        raise falha from erro
    botao.click()

    prazos = pagina.get_by_role("heading", name=s.TITULO_PRAZOS)
    try:
        prazos.wait_for(timeout=ESPERA_RESULTADO_MS)
    except TempoEsgotado as erro:
        recusa = ler_recusa(pagina.locator("body").inner_text())
        if recusa:
            return recusa
        raise PortalIndisponivel("O Itaú não devolveu as condições do financiamento") from erro

    _expandir_prazos(pagina)
    texto = pagina.locator("body").inner_text()
    linhas = _linhas_parcela(pagina)
    texto_cet = _ler_modal(pagina, s.MODAL_CET, s.TITULO_CET)
    texto_retorno = _ler_modal(pagina, s.MODAL_RETORNO, s.TITULO_RETORNO)
    return ler_condicoes(texto, linhas, texto_cet, texto_retorno)


def _ler_modal(pagina: Page, botao: str, titulo: str) -> str:
    """Abre o modal só para ler e fecha com Escape; nunca aciona "Alterar retorno"."""
    try:
        pagina.locator(botao).first.click()
        modal = pagina.locator(s.MODAL).filter(has_text=titulo).last
        return modal.inner_text(timeout=5_000)
    except ErroPlaywright:
        log.warning("Itaú: modal %r não abriu; o resultado segue sem ele", titulo)
        return ""
    finally:
        pagina.keyboard.press("Escape")
        pagina.wait_for_timeout(500)


def _expandir_prazos(pagina: Page) -> None:
    mais = pagina.get_by_role("button", name=re.compile(s.BOTAO_MAIS_PRAZOS, re.IGNORECASE))
    if mais.count() == 0:
        return
    mais.first.click()
    try:
        pagina.get_by_role("button", name=re.compile("Mostrar menos", re.IGNORECASE)).wait_for(timeout=5_000)
    except TempoEsgotado:
        pass


def _linhas_parcela(pagina: Page) -> list[str]:
    return pagina.locator(s.PARCELA).evaluate_all(
        """els => els.filter(p => (p.className || '').toString().includes('text-terms-and-in')).map(p => {
            let el = p.parentElement;
            for (let i = 0; i < 4 && el; i++) {
                const texto = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                if (texto.includes('%') && texto.length < 160) {
                    let card = el;
                    for (let j = 0; j < 6 && card; j++) {
                        const amplo = (card.innerText || '').replace(/\\s+/g, ' ').trim();
                        const prazos = (amplo.match(/\\d+×/g) || []).length;
                        if (prazos === 1 && amplo.toLowerCase().includes('melhor')) return texto + ' melhor';
                        if (prazos > 1) break;
                        card = card.parentElement;
                    }
                    return texto;
                }
                el = el.parentElement;
            }
            return '';
        }).filter(Boolean)"""
    )
