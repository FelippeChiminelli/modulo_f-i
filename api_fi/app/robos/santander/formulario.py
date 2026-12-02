"""Preenche o financiamento do Santander até a tela de parcelas.

Confirma o licenciamento, que abre o rascunho. Não avança para a contratação.
"""

from decimal import Decimal

from playwright.sync_api import Page, expect
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos.modelos import ErroRobo, PedidoSimulacao
from app.robos.santander import seletores as s
from app.robos.santander.leitura import digitos_nascimento, nome_do_veiculo
from app.robos.valores import digitos_centavos, formatar_reais, ler_reais, zeros_faltantes

ESPERA_VEICULO_MS = 25_000


def preencher_ate_ofertas(pagina: Page, pedido: PedidoSimulacao) -> str | None:
    _esperar_carga(pagina)
    _digitar_cpf(pagina, pedido.cpf)
    pagina.locator(s.NASCIMENTO).wait_for(state="attached", timeout=20_000)
    _fechar_simulacoes_anteriores(pagina)
    digitos = digitos_nascimento(pedido.data_nascimento or "")
    _digitar_mascara(pagina, pagina.locator(s.NASCIMENTO), digitos)
    esperada = f"{digitos[:2]}/{digitos[2:4]}/{digitos[4:]}"
    if pagina.locator(s.NASCIMENTO).input_value() != esperada:
        raise ErroRobo("O Santander não aceitou a data de nascimento")
    pagina.get_by_text(s.BUSCA_PLACA, exact=True).click(force=True)
    placa = pagina.locator(s.PLACA)
    placa.wait_for()
    placa.click(force=True)
    placa.press_sequentially(pedido.placa, delay=40)
    pagina.keyboard.press("Tab")
    try:
        pagina.get_by_text("Código FIPE").wait_for(timeout=ESPERA_VEICULO_MS)
    except TempoEsgotado as erro:
        raise ErroRobo("O Santander não encontrou o veículo pela placa") from erro
    _esperar_carga(pagina)
    veiculo = nome_do_veiculo(pagina.locator("body").inner_text())
    _digitar_moeda(pagina.locator(s.VALOR_VEICULO), pedido.valor_veiculo, "Valor do veículo")
    botao = pagina.get_by_role("button", name=s.BOTAO_CONCORDAR)
    try:
        expect(botao).to_be_enabled(timeout=10_000)
    except AssertionError as erro:
        raise ErroRobo("O Santander não liberou o avanço dos dados do veículo") from erro
    botao.click()
    _confirmar_licenciamento(pagina)
    pagina.wait_for_url(s.URL_OFERTAS, timeout=40_000)
    return veiculo


def preencher_entrada(pagina: Page, entrada: Decimal) -> None:
    campo = _campo_entrada(pagina)
    _digitar_moeda(campo, entrada, "Entrada")
    pagina.wait_for_timeout(5_000)


def _digitar_cpf(pagina: Page, cpf: str) -> None:
    campo = pagina.locator(s.CPF)
    campo.click(force=True)
    campo.press_sequentially(cpf, delay=40)
    pagina.keyboard.press("Tab")


def _digitar_mascara(pagina: Page, campo, digitos: str) -> None:
    campo.click(force=True)
    pagina.keyboard.press("Control+A")
    pagina.keyboard.type(digitos, delay=60)
    pagina.keyboard.press("Tab")


def _digitar_moeda(campo, valor: Decimal, nome: str) -> None:
    for _ in range(2):
        _escrever_moeda(campo, valor)
        if not _confere_moeda(campo.input_value(), valor):
            continue
        campo.press("Tab")
        if _confere_moeda(campo.input_value(), valor):
            return
    esperado = formatar_reais(valor).removeprefix("R$ ")
    raise ErroRobo(f"{nome} ficou '{campo.input_value()}', esperado '{esperado}'")


def _escrever_moeda(campo, valor: Decimal) -> None:
    """Um dígito por vez. A máscara recria o input e, no servidor, engole o resto da sequência."""
    campo.click(force=True)
    campo.press("Control+A")
    campo.press("Backspace")
    for digito in digitos_centavos(valor):
        _pressionar_digito(campo, digito)
    for _ in range(zeros_faltantes(ler_reais(campo.input_value() or ""), valor)):
        _pressionar_digito(campo, "0")


def _pressionar_digito(campo, digito: str) -> None:
    antes = campo.input_value()
    campo.press(digito)
    for _ in range(25):
        if campo.input_value() != antes:
            return
        campo.page.wait_for_timeout(40)
    if campo.input_value() == antes:
        campo.press(digito)


def _confere_moeda(texto: str, valor: Decimal) -> bool:
    lido = ler_reais(texto or "")
    return lido is not None and lido == valor.quantize(Decimal("0.01"))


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
        raise ErroRobo("O Santander mostrou simulações anteriores e não deu para iniciar uma nova")
    botoes.nth(sorted(vazios)[0][1]).click()
    aviso.wait_for(state="hidden")


def _confirmar_licenciamento(pagina: Page) -> None:
    try:
        pagina.get_by_text("O licenciamento será feito").wait_for(timeout=12_000)
    except TempoEsgotado:
        return
    pagina.locator("mat-dialog-container").get_by_role("button", name=s.BOTAO_CONTINUAR).click()


def _esperar_carga(pagina: Page) -> None:
    aviso = pagina.get_by_text("Por favor, aguarde")
    try:
        aviso.wait_for(state="visible", timeout=3_000)
        aviso.wait_for(state="hidden", timeout=40_000)
    except TempoEsgotado:
        pass
