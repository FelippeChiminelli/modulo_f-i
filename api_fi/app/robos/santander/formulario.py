"""Preenche o financiamento do Santander até a tela de parcelas.

Confirma o licenciamento, que abre o rascunho. Não avança para a contratação.
"""

import re
from decimal import Decimal

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.santander import seletores as s
from app.robos.datas import digitos_nascimento
from app.robos.santander.leitura import (
    abaixo_do_minimo,
    entrada_na_faixa,
    minimo_no_texto,
    nome_do_veiculo,
)
from app.robos.valores import digitos_centavos, formatar_reais, ler_reais
from app.robos.santander.veiculo import confirmar_veiculo
from app.robos.teclado import limpar_campo, moeda_confere, pressionar_tecla

ESPERA_VEICULO_MS = 25_000
ESPERA_ANALISE_MS = 120_000


def preencher_ate_ofertas(pagina: Page, pedido: PedidoSimulacao) -> str | None:
    _esperar_carga(pagina)
    _digitar_cpf(pagina, pedido.cpf)
    pagina.locator(s.NASCIMENTO).wait_for(state="attached", timeout=20_000)
    _fechar_simulacoes_anteriores(pagina)
    digitos = digitos_nascimento(pedido.data_nascimento or "")
    if not _nascimento_ja_conhecido(pagina, digitos):
        _digitar_mascara(pagina, pagina.locator(s.NASCIMENTO), digitos)
        esperada = f"{digitos[:2]}/{digitos[2:4]}/{digitos[4:]}"
        if pagina.locator(s.NASCIMENTO).input_value() != esperada:
            raise ErroRobo(f"O Santander não aceitou a data de nascimento do cliente. Confira a data. {o.NO_LEAD}")
    abrir_busca_placa(pagina)
    placa = pagina.locator(s.PLACA)
    placa.click(force=True)
    placa.press_sequentially(pedido.placa, delay=40)
    pagina.keyboard.press("Tab")
    try:
        pagina.get_by_text("Código FIPE").wait_for(timeout=ESPERA_VEICULO_MS)
    except TempoEsgotado as erro:
        raise ErroRobo(o.placa_nao_encontrada("O Santander")) from erro
    _esperar_carga(pagina)
    confirmar_veiculo(pagina, pedido.versao)
    _esperar_carga(pagina)
    veiculo = nome_do_veiculo(pagina.locator("body").inner_text())
    _digitar_valor_veiculo(pagina, pedido.valor_veiculo)
    botao = pagina.get_by_role("button", name=s.BOTAO_CONCORDAR)
    try:
        expect(botao).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        acima = pagina.get_by_text(s.ACIMA_DA_FIPE)
        if acima.count() and acima.first.is_visible():
            falha = ErroRobo(f"O valor do veículo passou do limite da FIPE aceito pelo Santander. Reduza o valor do veículo. {o.NA_SIMULACAO}")
            falha.mensagem_banco = acima.first.inner_text().strip()
            raise falha from erro
        raise PortalIndisponivel("O Santander não liberou o avanço dos dados do veículo") from erro
    botao.click()
    _confirmar_licenciamento(pagina)
    esperar_analise_do_cliente(pagina)
    pagina.wait_for_url(s.URL_OFERTAS, timeout=40_000)
    return veiculo


def abrir_busca_placa(pagina: Page) -> None:
    """O rádio às vezes não marca. Sem o campo da placa, clica de novo."""
    busca = pagina.get_by_text(s.BUSCA_PLACA, exact=True)
    placa = pagina.locator(s.PLACA)
    for _ in range(2):
        busca.click(force=True)
        try:
            placa.wait_for(timeout=8_000)
            return
        except TempoEsgotado:
            continue
    placa.wait_for()


def _nascimento_ja_conhecido(pagina: Page, digitos: str) -> bool:
    """Cliente que o Santander já conhece vem com a data mascarada, ex.: xx/xx/xx78."""
    pagina.wait_for_timeout(800)
    atual = pagina.locator(s.NASCIMENTO).input_value().strip().casefold()
    return bool(re.fullmatch(r"x{2}/x{2}/x{2}\d{2}", atual)) and atual[-2:] == digitos[-2:]


def preencher_entrada(pagina: Page, entrada: Decimal) -> Decimal:
    """Digita a entrada no campo em reais, depois que o aviso de localização fecha.

    A barra ao lado tem o valor do veículo como máximo. Os centavos (4000000)
    passam desse máximo e o Santander recusa. O aviso de entrada mínima aparece
    no primeiro dígito; se o valor pedido ficar abaixo, usa o mínimo da tela.
    """
    fechar_localizacao(pagina)
    minima = minimo_no_texto(pagina.locator("body").inner_text())
    alvo = entrada_na_faixa(entrada, minima)
    antes = _parcela_visivel(pagina)
    alvo = _digitar_ate_o_valor(_campo_entrada(pagina), alvo)
    aviso = _aviso_de_entrada(pagina)
    if aviso and abaixo_do_minimo(aviso):
        minima = minimo_no_texto(pagina.locator("body").inner_text()) or minima
        if minima is not None and minima != alvo:
            alvo = minima
            alvo = _digitar_ate_o_valor(_campo_entrada(pagina), alvo)
            aviso = _aviso_de_entrada(pagina)
    if aviso:
        raise ErroRobo(aviso)
    _esperar_recalculo(pagina, antes)
    return alvo


def fechar_localizacao(pagina: Page) -> None:
    """O aviso de localização cobre a entrada em algumas simulações. Fechar não liga o GPS."""
    if not _localizacao_visivel(pagina):
        return
    try:
        pagina.get_by_text(re.compile(r"ok,?\s*entendi", re.I)).last.click(force=True, timeout=2_000)
    except ErroPlaywright:
        pass
    if not _localizacao_visivel(pagina):
        return
    pagina.evaluate(
        """() => {
            document.querySelectorAll('#sf_geoloc_modal').forEach(el => el.remove());
            for (const el of document.querySelectorAll('div, section')) {
                const texto = el.innerText || '';
                if (texto.includes('Habilite a localização') && texto.length < 800) el.remove();
            }
        }"""
    )


def _localizacao_visivel(pagina: Page) -> bool:
    return _visivel(pagina.locator("#sf_geoloc_modal")) or _visivel(pagina.get_by_text("Habilite a localização"))


def _visivel(alvo) -> bool:
    try:
        return alvo.count() > 0 and alvo.first.is_visible()
    except ErroPlaywright:
        return False


def _digitar_ate_o_valor(campo, valor: Decimal) -> Decimal:
    # Primeiro os reais. Se a máscara for de centavos, os dois zeros seguintes completam.
    for _ in range(2):
        fechar_localizacao(campo.page)
        limpar_campo(campo, forcar_clique=True)
        for digito in f"{int(valor.quantize(Decimal('1')))}00":
            pressionar_tecla(campo, digito)
            if moeda_confere(campo.input_value(), valor):
                campo.press("Tab")
                return valor
            aviso = _aviso_de_entrada(campo.page)
            if aviso and not abaixo_do_minimo(aviso):
                raise ErroRobo(aviso)
    lida = ler_reais(campo.input_value() or "")
    if lida is not None and lida > 0:
        campo.press("Tab")
        return lida
    raise PortalIndisponivel(f"Entrada ficou '{campo.input_value()}', esperado '{formatar_reais(valor)}'")


def _parcela_visivel(pagina: Page) -> str:
    texto = pagina.locator("body").inner_text()
    achado = re.search(r"\d+x de R\$\s*[\d.]+,\d{2}", texto, re.IGNORECASE)
    return achado.group(0) if achado else ""


def _esperar_recalculo(pagina: Page, parcela_anterior: str) -> None:
    fechar_localizacao(pagina)
    if not parcela_anterior:
        pagina.wait_for_timeout(5_000)
        return
    try:
        pagina.wait_for_function(
            "(antes) => !document.body.innerText.includes(antes)",
            arg=parcela_anterior,
            timeout=15_000,
        )
    except TempoEsgotado as erro:
        if _parcela_visivel(pagina):
            return
        raise PortalIndisponivel("O Santander não aplicou a entrada informada.") from erro


def _aviso_de_entrada(pagina: Page) -> str | None:
    for texto in pagina.locator("mat-error").all_inner_texts():
        limpo = " ".join(texto.split())
        if limpo:
            return limpo
    return None


def _digitar_cpf(pagina: Page, cpf: str) -> None:
    campo = pagina.locator(s.CPF)
    campo.click(force=True)
    campo.press_sequentially(cpf, delay=40)
    pagina.keyboard.press("Tab")


def _digitar_valor_veiculo(pagina: Page, valor: Decimal) -> None:
    """O valor só entra pelo teclado do campo focado. Um clique coberto espera 40s e vira erro de portal."""
    fechar_localizacao(pagina)
    campo = pagina.locator(s.VALOR_VEICULO).first
    try:
        expect(campo).to_be_enabled(timeout=15_000)
    except AssertionError as erro:
        raise PortalIndisponivel("O Santander não liberou o valor do veículo.") from erro
    digitos = digitos_centavos(valor)
    for _ in range(2):
        _focar_valor(campo)
        pagina.keyboard.press("ControlOrMeta+A")
        pagina.keyboard.press("Backspace")
        pagina.keyboard.type(digitos, delay=50)
        pagina.keyboard.press("Tab")
        if moeda_confere(campo.input_value(), valor):
            return
    esperado = formatar_reais(valor).removeprefix("R$ ")
    raise PortalIndisponivel(f"Valor do veículo ficou '{campo.input_value()}', esperado '{esperado}'")


def _focar_valor(campo) -> None:
    campo.scroll_into_view_if_needed(timeout=5_000)
    try:
        campo.click(timeout=5_000)
    except TempoEsgotado:
        campo.click(force=True, timeout=5_000)
    campo.focus()


def _digitar_mascara(pagina: Page, campo, digitos: str) -> None:
    campo.click(force=True)
    pagina.keyboard.press("ControlOrMeta+A")
    pagina.keyboard.type(digitos, delay=60)
    pagina.keyboard.press("Tab")


def _campo_entrada(pagina: Page):
    campos = pagina.locator(s.ENTRADA)
    for indice in range(campos.count()):
        campo = campos.nth(indice)
        if campo.is_visible() and "R$" in campo.input_value():
            return campo
    return campos.last


def _fechar_simulacoes_anteriores(pagina: Page) -> None:
    aviso = pagina.get_by_text("O cliente possui simulações em andamento")
    if aviso.count() == 0:
        return
    dialog = pagina.locator("mat-dialog-container")
    botoes = dialog.locator("button")
    vazios = []
    for indice in range(botoes.count()):
        if botoes.nth(indice).inner_text().strip():
            continue
        caixa = botoes.nth(indice).bounding_box() or {"y": 10**9}
        vazios.append((caixa["y"], indice))
    if not vazios:
        raise PortalIndisponivel("O Santander mostrou simulações anteriores e não deu para iniciar uma nova")
    botoes.nth(sorted(vazios)[0][1]).click()
    aviso.wait_for(state="hidden")


def _confirmar_licenciamento(pagina: Page) -> None:
    try:
        pagina.get_by_text("O licenciamento será feito").wait_for(timeout=12_000)
    except TempoEsgotado:
        return
    pagina.locator("mat-dialog-container").get_by_role("button", name=s.BOTAO_CONTINUAR).click()


def esperar_analise_do_cliente(pagina: Page, espera_ms: int = ESPERA_ANALISE_MS) -> None:
    """Depois do Concordar o Santander analisa o cliente em etapas. A tela de ofertas só abre no fim."""
    aviso = pagina.get_by_text("Por favor, aguarde")
    try:
        aviso.first.wait_for(state="visible", timeout=8_000)
    except TempoEsgotado:
        return
    try:
        aviso.first.wait_for(state="hidden", timeout=espera_ms)
    except TempoEsgotado as erro:
        raise PortalIndisponivel("O Santander ainda estava analisando os dados do cliente.") from erro


def _esperar_carga(pagina: Page) -> None:
    aviso = pagina.get_by_text("Por favor, aguarde")
    try:
        aviso.wait_for(state="visible", timeout=3_000)
        aviso.wait_for(state="hidden", timeout=40_000)
    except TempoEsgotado:
        pass
