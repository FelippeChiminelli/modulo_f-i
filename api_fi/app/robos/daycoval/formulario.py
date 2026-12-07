"""Preenche a nova simulação do Daycoval até as parcelas aparecerem.

Não clica em Cadastrar Proposta.
"""

from decimal import Decimal

from playwright.sync_api import Page
from playwright.sync_api import Error as ErroPlaywright

from app.robos.daycoval import seletores as s
from app.robos.daycoval.catalogo import escolher, texto_combustivel
from app.robos.modelos import ErroRobo, PedidoSimulacao
from app.robos.teclado import moeda_confere, pressionar_tecla
from app.robos.valores import digitos_centavos, formatar_reais

ESPERA_MS = 25_000


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao, codigos: dict[str, str]) -> str:
    if "simulacao/nova" not in pagina.url:
        pagina.goto(s.URL_NOVA, wait_until="domcontentloaded")
    pagina.locator(f"[formcontrolname='{s.OPERADOR}']").wait_for()
    _origem(pagina, codigos)
    _chips(pagina)
    _veiculo(pagina, pedido)
    _cliente(pagina, pedido)
    _condicoes(pagina, pedido)
    vencimento = pagina.locator(f"[formcontrolname='{s.VENCIMENTO}']").input_value()
    return pagina.locator("body").inner_text() + f"\nVencimento: {vencimento}"


def _origem(pagina: Page, codigos: dict[str, str]) -> None:
    _codigo(pagina, s.PROMOTORA, codigos["codigo_promotora"], "código da promotora")
    _codigo(pagina, s.LOJA, codigos["codigo_loja"], "código da loja")
    _codigo(pagina, s.VENDEDOR, codigos["codigo_vendedor"], "código do vendedor")
    _codigo(pagina, s.OPERADOR, codigos["codigo_operador"], "código do operador")


def _chips(pagina: Page) -> None:
    for texto in (s.TIPO_PESSOA, s.OPERACAO, s.CATEGORIA):
        pagina.locator(".el-chips-item-content", has_text=texto).click()


def _veiculo(pagina: Page, pedido: PedidoSimulacao) -> None:
    _opcao(pagina, s.ANO, str(pedido.ano_modelo), "ano modelo", str(pedido.ano_modelo))
    _opcao(pagina, s.MARCA, pedido.marca or "", "marca", pedido.marca)
    _opcao(pagina, s.MODELO, pedido.modelo or "", "modelo")
    _opcao(pagina, s.VERSAO, pedido.versao or pedido.modelo or "", "versão")
    _combustivel(pagina, pedido)


def _combustivel(pagina: Page, pedido: PedidoSimulacao) -> None:
    campo = pagina.locator(f"[formcontrolname='{s.COMBUSTIVEL}'] input")
    try:
        pagina.wait_for_function(
            """() => {
                const campo = document.querySelector("[formcontrolname='CodCombustivel'] input");
                return !!campo && campo.value.trim().length > 0;
            }""",
            timeout=4_000,
        )
    except ErroPlaywright:
        pass
    if campo.input_value().strip() or not pedido.combustivel:
        return
    # Sem filtro: digitar "Gasolina e Álcool" apaga a lista, que só tem Flex, Gasolina, Álcool.
    _opcao(pagina, s.COMBUSTIVEL, texto_combustivel(pedido.combustivel), "combustível")


def _cliente(pagina: Page, pedido: PedidoSimulacao) -> None:
    campo = pagina.locator("[formcontrolname='DataNascimento'] input")
    campo.wait_for()
    _data(campo, pedido.data_nascimento or "")
    _opcao(pagina, s.UF, pedido.uf_licenciamento or "", "UF", pedido.uf_licenciamento)


def _condicoes(pagina: Page, pedido: PedidoSimulacao) -> None:
    pagina.locator(f"[formcontrolname='{s.PRODUTO}']").wait_for(timeout=15_000)
    _produto(pagina)
    _tabela(pagina)
    pagina.locator(s.PARCELA).first.wait_for(timeout=ESPERA_MS)
    antes = pagina.locator(s.PARCELA).first.inner_text().strip()
    mudou = _moeda(pagina, s.VALOR, pedido.valor_veiculo, "Valor do veículo")
    if pedido.entrada is not None:
        mudou = _moeda(pagina, s.ENTRADA, pedido.entrada, "Entrada") or mudou
    if mudou:
        _esperar_recalculo(pagina, antes)


def _codigo(pagina: Page, controle: str, codigo: str, nome: str) -> None:
    numero = int("".join(caractere for caractere in codigo if caractere.isdigit()))
    opcoes = _abrir(pagina, controle, str(numero))
    achados = [opcao for opcao in opcoes if _mesmo_codigo(opcao, numero)]
    if len(achados) != 1:
        raise ErroRobo(f"O Daycoval não encontrou o {nome}.")
    pagina.get_by_role("option", name=achados[0], exact=True).click()


def _opcao(pagina: Page, controle: str, descricao: str, nome: str, filtro: str | None = None) -> None:
    opcoes = _abrir(pagina, controle, filtro)
    escolha = escolher(opcoes, descricao, nome)
    pagina.get_by_role("option", name=escolha, exact=True).click()


def _abrir(pagina: Page, controle: str, filtro: str | None) -> list[str]:
    # O clique que abre a lista está no input. No componente de fora ele não dispara.
    campo = pagina.locator(f"[formcontrolname='{controle}'] input")
    lista = pagina.locator(".cdk-overlay-container [role='listbox']")
    _esperar_lista(pagina, campo, lista)
    if filtro:
        _filtrar(pagina, filtro)
    return [opcao.inner_text().strip() for opcao in lista.get_by_role("option").all()]


def _esperar_lista(pagina: Page, campo, lista) -> None:
    ultimo: ErroPlaywright | None = None
    for _ in range(2):
        _sem_spinner(pagina)
        try:
            campo.click(timeout=8_000)
            lista.wait_for(timeout=8_000)
            lista.get_by_role("option").first.wait_for(timeout=8_000)
            return
        except ErroPlaywright as erro:
            ultimo = erro
    raise ErroRobo("O Daycoval não abriu a lista.") from ultimo


def _sem_spinner(pagina: Page) -> None:
    spinner = pagina.locator(".spinner-container")
    if spinner.count() == 0:
        return
    try:
        spinner.first.wait_for(state="hidden", timeout=4_000)
    except ErroPlaywright:
        return


def _filtrar(pagina: Page, filtro: str) -> None:
    """A busca já recebe o foco ao abrir. Clicar nela recria o painel e a lista some."""
    try:
        pagina.wait_for_function(
            """() => {
                const ativo = document.activeElement;
                return !!ativo && !!ativo.closest(".el-select-autocomplete__dropdown-menu");
            }""",
            timeout=3_000,
        )
    except ErroPlaywright:
        return
    pagina.keyboard.type(filtro, delay=20)


def _produto(pagina: Page) -> None:
    opcoes = _abrir(pagina, s.PRODUTO, None)
    leves = [opcao for opcao in opcoes if "LEVES" in opcao.upper() and "UTILIT" not in opcao.upper()]
    if len(leves) != 1:
        raise ErroRobo("O Daycoval não ofereceu um produto de leves.")
    pagina.get_by_role("option", name=leves[0], exact=True).click()


def _tabela(pagina: Page) -> None:
    opcoes = _abrir(pagina, s.TABELA, None)
    if len(opcoes) == 1:
        pagina.get_by_role("option", name=opcoes[0], exact=True).click()
        return
    normais = [opcao for opcao in opcoes if "NORMAL" in opcao.upper()]
    if len(normais) == 1:
        pagina.get_by_role("option", name=normais[0], exact=True).click()
        return
    raise ErroRobo("O Daycoval listou mais de uma tabela: " + "; ".join(opcoes[:8]))


def _moeda(pagina: Page, controle: str, valor: Decimal, nome: str) -> bool:
    campo = pagina.locator(f"[formcontrolname='{controle}']")
    campo.click()
    if moeda_confere(campo.input_value(), valor):
        return False
    campo.evaluate("el => { el.focus(); el.setSelectionRange(0, el.value.length); }")
    campo.press("Backspace")
    for digito in digitos_centavos(valor):
        pressionar_tecla(campo, digito)
    if not moeda_confere(campo.input_value(), valor):
        esperado = formatar_reais(valor).removeprefix("R$ ")
        raise ErroRobo(f"{nome} ficou '{campo.input_value()}', esperado '{esperado}'")
    campo.press("Tab")
    return True


def _data(campo, iso: str) -> None:
    partes = iso.split("-")
    if len(partes) != 3:
        raise ErroRobo("Data de nascimento inválida.")
    ano, mes, dia = partes
    esperado = f"{dia}/{mes}/{ano}"
    campo.click(timeout=8_000)
    campo.press("Escape")
    campo.press_sequentially(f"{dia}{mes}{ano}", delay=40)
    # O portal só grava a data no focusout, quando a máscara completa os 10 caracteres.
    campo.press("Tab")
    if campo.input_value() != esperado:
        raise ErroRobo(f"Data de nascimento ficou '{campo.input_value()}'.")


def _esperar_recalculo(pagina: Page, antes: str) -> None:
    try:
        pagina.wait_for_function(
            """(antes) => {
                const parcela = document.querySelector('p.parcela');
                return parcela && parcela.innerText.trim() && parcela.innerText.trim() !== antes;
            }""",
            arg=antes,
            timeout=ESPERA_MS,
        )
    except ErroPlaywright as erro:
        raise ErroRobo("O Daycoval não recalculou as parcelas com o valor informado.") from erro
    pagina.wait_for_timeout(800)


def _mesmo_codigo(opcao: str, numero: int) -> bool:
    prefixo = opcao.split("-")[0].strip()
    return prefixo.isdigit() and int(prefixo) == numero
