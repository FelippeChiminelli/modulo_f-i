"""Robô do Portal Auto Santander.

Simula o financiamento até as parcelas do plano Padrão.
Confirmar o licenciamento cria um rascunho. Nunca aciona o Continuar dessa tela,
que seguiria para a contratação.
"""

import re
import time
from pathlib import Path

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos import sessoes
from app.robos.modelos import CadastroLoja, CredencialInvalida, ErroRobo, PedidoSimulacao, PortalIndisponivel, ResultadoSimulacao
from app.robos.santander import seletores as s
from app.robos.santander.formulario import fechar_localizacao, preencher_ate_ofertas, preencher_entrada
from app.robos.santander.leitura import ler_ofertas, nota_da_entrada
from app.robos.santander.loja import escolher_loja
from app.robos.navegador import abrir_pagina
from app.robos.tela import aviso_visivel, ja_logado, salvar_captura
from app.robos.valores import ler_reais

ESPERA_LOGIN_MS = 40_000
VIEWPORT = {"width": 1440, "height": 1200}
ESPERA_PARCELAS_MS = 30_000
_DEPOIS_DO_LOGIN = re.compile(r"select-store|showcase")


def simular(
    pedido: PedidoSimulacao,
    usuario: str,
    senha: str,
    proxy_socks: str | None = None,
    visivel: bool = False,
    pasta_capturas: Path | None = None,
    canal: str | None = None,
) -> ResultadoSimulacao:
    if not pedido.data_nascimento:
        raise ErroRobo(o.falta_do_cliente("O Santander", "a data de nascimento"))
    if not (pedido.empresa or "").strip():
        raise CadastroLoja(f"A empresa desta loja não está definida no CRM. {o.SUPORTE}")
    sessao = sessoes.chave("santander", usuario, proxy_socks)
    with abrir_pagina(proxy_socks, visivel, canal, espera_ms=ESPERA_LOGIN_MS, viewport=VIEWPORT, sessao=sessao) as pagina:
        try:
            _entrar(pagina, usuario, senha)
            aviso_senha = _escolher_loja(pagina, pedido.empresa or "")
            _abrir_financiamento(pagina)
            veiculo = preencher_ate_ofertas(pagina, pedido)
            return _com_aviso(_ler_tela_de_ofertas(pagina, pedido, veiculo), aviso_senha)
        except ErroRobo as erro:
            erro.mensagem_banco = erro.mensagem_banco or aviso_visivel(pagina, ("[role='alert']", "mat-error"))
            salvar_captura(pagina, pasta_capturas, "santander")
            raise
        except ErroPlaywright as erro:
            motivo = erro.message.splitlines()[0][:180]
            falha = PortalIndisponivel(f"O portal do Santander não respondeu como esperado. {motivo}")
            falha.mensagem_banco = aviso_visivel(pagina, ("[role='alert']", "mat-error"))
            salvar_captura(pagina, pasta_capturas, "santander")
            raise falha from erro


def _entrar(pagina: Page, usuario: str, senha: str) -> None:
    try:
        pagina.goto(s.URL_LOGIN, wait_until="domcontentloaded")
    except ErroPlaywright as erro:
        raise PortalIndisponivel(f"Portal Santander não abriu: {erro.message.splitlines()[0]}") from erro
    documento = pagina.locator(s.CPF)
    if ja_logado(pagina, documento, _DEPOIS_DO_LOGIN):
        return
    documento.click()
    documento.press_sequentially(re.sub(r"\D", "", usuario), delay=30)
    pagina.locator(s.SENHA).fill(senha)
    entrar = pagina.get_by_role("button", name=s.BOTAO_ENTRAR)
    expect(entrar).to_be_enabled(timeout=10_000)
    entrar.click()
    try:
        pagina.wait_for_url(_DEPOIS_DO_LOGIN, timeout=ESPERA_LOGIN_MS)
    except TempoEsgotado as erro:
        raise _recusa_login(pagina) from erro


def nota_senha_expirando(texto: str) -> str | None:
    dias = s.SENHA_EXPIRANDO.search(texto)
    if not dias:
        return None
    return (
        f"A senha do Santander desta loja expira em {dias.group(1)} dias. "
        "Troque no portal do Santander e atualize em F&I › Credenciais dos bancos."
    )


def _com_aviso(resultado: ResultadoSimulacao, aviso: str | None) -> ResultadoSimulacao:
    if not aviso:
        return resultado
    mensagem = " ".join(parte for parte in (resultado.mensagem, aviso) if parte)
    return resultado.model_copy(update={"mensagem": mensagem})


def _adiar_troca_de_senha(pagina: Page) -> str | None:
    """O aviso cobre a escolha da loja. Lembrar depois não troca a senha."""
    botao = _botao_lembrar(pagina)
    if botao is None:
        return None
    nota = nota_senha_expirando(_texto_dos_quadros(pagina))
    botao.click(force=True, timeout=5_000)
    _esperar_aviso_sumir(pagina)
    return nota or "O Santander pediu a troca da senha desta loja. Troque no portal e atualize em F&I › Credenciais dos bancos."


def _botao_lembrar(pagina: Page):
    """O texto exato do botão, no quadro em que o aviso estiver. Não casa com o diálogo inteiro."""
    exato = re.compile(r"^\s*lembrar\s+depois\s*$", re.IGNORECASE)
    for frame in pagina.frames:
        for busca in (
            frame.get_by_role("button", name=s.LEMBRAR_DEPOIS),
            frame.locator("button, a, [role='button']").filter(has_text=exato),
            frame.get_by_text(exato),
        ):
            visivel = _primeiro_visivel(busca)
            if visivel is not None:
                return visivel
    return None


def _primeiro_visivel(alvo):
    try:
        total = min(alvo.count(), 8)
    except ErroPlaywright:
        return None
    for indice in range(total):
        item = alvo.nth(indice)
        try:
            if item.is_visible():
                return item
        except ErroPlaywright:
            continue
    return None


def _esperar_aviso_sumir(pagina: Page) -> None:
    limite = time.monotonic() + 10
    while time.monotonic() < limite:
        if all(_primeiro_visivel(frame.get_by_text(s.SENHA_EXPIRANDO)) is None for frame in pagina.frames):
            return
        pagina.wait_for_timeout(250)
    raise PortalIndisponivel("O Santander manteve o aviso de senha depois de Lembrar depois.")


def _texto_dos_quadros(pagina: Page) -> str:
    partes = []
    for frame in pagina.frames:
        try:
            partes.append(frame.locator("body").inner_text(timeout=2_000))
        except ErroPlaywright:
            continue
    return " ".join(partes)


def _modal_tipo_visivel(pagina: Page) -> bool:
    modal = pagina.locator(s.MODAL_TIPO)
    try:
        return modal.count() > 0 and modal.first.is_visible()
    except ErroPlaywright:
        return False


def _saiu_da_loja(pagina: Page) -> bool:
    return "select-store" not in pagina.url or _modal_tipo_visivel(pagina)


def _escolher_loja(pagina: Page, empresa: str) -> str | None:
    if "select-store" not in pagina.url:
        return None
    aviso = _adiar_troca_de_senha(pagina)
    loja = pagina.locator(s.LOJA)
    loja.wait_for(timeout=ESPERA_LOGIN_MS)
    # Vendedor de uma loja só: o portal preenche a loja e segue sozinho para o início.
    if loja.input_value().strip():
        try:
            pagina.wait_for_url(s.URL_INICIO, timeout=10_000)
            return aviso
        except TempoEsgotado:
            pass
    aviso = _adiar_troca_de_senha(pagina) or aviso
    # Fechar o aviso libera a loja já preenchida. O portal segue sozinho e abre o tipo de simulação.
    if _saiu_da_loja(pagina):
        return aviso
    if loja.input_value().strip():
        try:
            pagina.wait_for_url(s.URL_INICIO, timeout=15_000)
            return aviso
        except TempoEsgotado:
            if _saiu_da_loja(pagina) or not loja.is_visible():
                return aviso
    if _saiu_da_loja(pagina) or not loja.is_visible():
        return aviso
    loja.click()
    pagina.locator("mat-option").first.wait_for()
    opcoes = [" ".join(texto.split()) for texto in pagina.locator("mat-option").all_inner_texts()]
    escolha = escolher_loja(opcoes, empresa)
    pagina.locator("mat-option").filter(has_text=escolha).click()
    pagina.get_by_role("button", name=s.BOTAO_CONTINUAR).click()
    pagina.wait_for_url(s.URL_INICIO, timeout=ESPERA_LOGIN_MS)
    return aviso


def _abrir_financiamento(pagina: Page) -> None:
    if "proposal" in pagina.url:
        return
    modal = pagina.locator(s.MODAL_TIPO).first
    modal.wait_for(state="visible", timeout=ESPERA_LOGIN_MS)
    for card in modal.locator("app-showcase-card").all():
        titulo = card.locator("mat-card-title").inner_text(timeout=2_000)
        if titulo.strip().casefold() == s.TIPO_FINANCIAMENTO.casefold() and card.is_visible():
            card.click(timeout=8_000)
            break
    modal.locator("button.action-button").click(timeout=8_000)
    pagina.wait_for_url(s.URL_FINANCIAMENTO, timeout=ESPERA_LOGIN_MS)


def _ler_tela_de_ofertas(pagina: Page, pedido: PedidoSimulacao, veiculo: str | None) -> ResultadoSimulacao:
    recusa = _esperar_parcelas(pagina)
    if recusa:
        return recusa
    fechar_localizacao(pagina)
    entrada_usada = pedido.entrada
    if pedido.entrada:
        entrada_usada = preencher_entrada(pagina, pedido.entrada)
        fechar_localizacao(pagina)
        pagina.get_by_text(re.compile(r"\d+x de R\$", re.IGNORECASE)).first.wait_for(timeout=ESPERA_PARCELAS_MS)
    _abrir_taxas(pagina)
    fechar_localizacao(pagina)
    resultado = ler_ofertas(pagina.locator("body").inner_text(), veiculo, _vencimento(pagina))
    if pedido.entrada and entrada_usada is not None:
        nota = nota_da_entrada(pedido.entrada, entrada_usada)
        if nota:
            resultado.mensagem = f"{nota} {resultado.mensagem}".strip() if resultado.mensagem else nota
    if resultado.valor_veiculo is None:
        resultado.valor_veiculo = _valor_do_campo(pagina, "purchaseValue")
    return resultado


def _esperar_parcelas(pagina: Page) -> ResultadoSimulacao | None:
    """None quando as parcelas apareceram. Sem oferta é recusa, não portal parado."""
    parcelas = pagina.get_by_text(re.compile(r"\d+x de R\$", re.IGNORECASE))
    sem_oferta = pagina.get_by_text(re.compile(r"n[ãa]o encontramos ofertas", re.IGNORECASE))
    try:
        parcelas.or_(sem_oferta).first.wait_for(timeout=ESPERA_PARCELAS_MS)
    except TempoEsgotado as erro:
        raise PortalIndisponivel("O Santander não mostrou as parcelas") from erro
    if sem_oferta.first.is_visible():
        return ResultadoSimulacao(status="reprovado", mensagem="Não encontramos ofertas.")
    return None


def _abrir_taxas(pagina: Page) -> None:
    taxas = pagina.get_by_text("Taxas e Impostos", exact=True)
    if taxas.count() == 0:
        return
    cabecalho = taxas.first
    fechar_localizacao(pagina)
    cabecalho.click(force=True)
    try:
        pagina.get_by_text("Taxa de juros mensais").wait_for(timeout=5_000)
    except TempoEsgotado:
        fechar_localizacao(pagina)
        cabecalho.click(force=True)
        try:
            pagina.get_by_text("Taxa de juros mensais").wait_for(timeout=5_000)
        except TempoEsgotado:
            return


def _valor_do_campo(pagina: Page, nome: str):
    campo = pagina.locator(f"[formcontrolname='{nome}']")
    if campo.count() == 0:
        return None
    return ler_reais(campo.first.input_value() or "")


def _vencimento(pagina: Page) -> str | None:
    campo = pagina.locator("[formcontrolname='firstExpirationInput']")
    if campo.count() == 0:
        return None
    valor = campo.input_value().strip()
    return valor or None


def _recusa_login(pagina: Page) -> Exception:
    aviso = aviso_visivel(pagina, ("[role='alert']", ".error", "mat-error")) or ""
    texto = f"{aviso} {pagina.locator('body').inner_text(timeout=2_000)}".casefold()
    if any(trecho in texto for trecho in ("inválid", "invalida", "invalid", "incorret")):
        erro = CredencialInvalida(aviso or "CPF ou senha recusados pelo Santander")
        erro.mensagem_banco = aviso or None
        return erro
    return PortalIndisponivel("Login no Santander não respondeu")
