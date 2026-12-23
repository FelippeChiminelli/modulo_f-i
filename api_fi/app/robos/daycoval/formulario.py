"""Preenche a nova simulação do Daycoval até as parcelas aparecerem.

Não clica em Cadastrar Proposta.
"""

from decimal import Decimal

from playwright.sync_api import Page
from playwright.sync_api import Error as ErroPlaywright

from app.robos import orientacao as o
from app.robos.daycoval import seletores as s
from app.robos.daycoval.catalogo import escolher, texto_combustivel
from app.robos.daycoval.listas import abrir, clicar_opcao, sem_spinner
from app.robos.daycoval.parcelas import esperar_parcelas, ouvir_calculo
from app.robos.modelos import CadastroLoja, ErroRobo, PedidoSimulacao, PortalIndisponivel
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
    return pagina.locator("body").inner_text() + _campos_do_resultado(pagina)


def _campos_do_resultado(pagina: Page) -> str:
    """Valores dentro de campos não aparecem no texto da página; vão anexados com rótulo."""
    linhas = (
        f"Vencimento: {_valor_campo(pagina, s.VENCIMENTO)}",
        f"Valor Financiado R$ {_valor_campo(pagina, s.FINANCIADO)}",
        f"Valor Veículo R$ {_valor_campo(pagina, s.VALOR)}",
        f"Valor Entrada R$ {_valor_campo(pagina, s.ENTRADA)}",
        f"Tabela: {_valor_campo(pagina, s.TABELA, ' input')}",
    )
    return "\n" + "\n".join(linhas)


def _valor_campo(pagina: Page, controle: str, dentro: str = "") -> str:
    try:
        valor = pagina.locator(f"[formcontrolname='{controle}']{dentro}").first.input_value(timeout=2_000)
    except ErroPlaywright:
        return ""
    return valor.replace("R$", "").strip()


def _origem(pagina: Page, codigos: dict[str, str]) -> None:
    _codigo(pagina, s.PROMOTORA, codigos["codigo_promotora"], "código da promotora")
    _codigo(pagina, s.LOJA, codigos["codigo_loja"], "código da loja")
    _codigo(pagina, s.VENDEDOR, codigos["codigo_vendedor"], "código do vendedor")
    _codigo(pagina, s.OPERADOR, codigos["codigo_operador"], "código do operador")


def _chips(pagina: Page) -> None:
    _abrir_operacao(pagina)
    for texto in (s.TIPO_PESSOA, s.OPERACAO, s.CATEGORIA):
        pagina.locator(".el-chips-item-content", has_text=texto).click()


def _abrir_operacao(pagina: Page) -> None:
    """Os chips ficam no bloco Operação, que às vezes abre fechado depois da origem."""
    chip = pagina.locator(".el-chips-item-content", has_text=s.TIPO_PESSOA)
    try:
        if chip.count() and chip.first.is_visible():
            return
    except ErroPlaywright:
        pass
    cabeca = pagina.get_by_text("Operação", exact=True)
    if cabeca.count():
        cabeca.first.click()
        chip.first.wait_for(state="visible")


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
    with ouvir_calculo(pagina) as recusas:
        _produto(pagina)
        _tabela(pagina)
        esperar_parcelas(pagina, recusas)
    antes = pagina.locator(s.PARCELA).first.inner_text().strip()
    mudou = _moeda(pagina, s.VALOR, pedido.valor_veiculo, "Valor do veículo")
    if pedido.entrada is not None:
        mudou = _moeda(pagina, s.ENTRADA, pedido.entrada, "Entrada") or mudou
    if mudou:
        _recalcular(pagina)
        _esperar_recalculo(pagina, antes)


def _recalcular(pagina: Page) -> None:
    """O portal só refaz as parcelas por este botão. Ele não grava proposta."""
    botao = pagina.get_by_role("button", name=s.BOTAO_RECALCULAR)
    if botao.count() == 0:
        return
    sem_spinner(pagina)
    botao.first.click(timeout=10_000)


def valor_ja_escolhido(texto: str) -> bool:
    """A origem que o portal já trouxe preenchida. O rótulo "Operador" e "Selecione" não contam."""
    limpo = " ".join(texto.split())
    if not limpo or "selecione" in limpo.casefold():
        return False
    return any(caractere.isdigit() for caractere in limpo)


def _codigo(pagina: Page, controle: str, codigo: str, nome: str) -> None:
    if _ja_escolhido(pagina, controle):
        return
    numero = int("".join(caractere for caractere in codigo if caractere.isdigit()))
    opcoes = abrir(pagina, controle, str(numero))
    achados = [opcao for opcao in opcoes if _mesmo_codigo(opcao, numero)]
    if len(achados) != 1:
        raise CadastroLoja(f"O {nome} cadastrado na credencial do Daycoval não existe no portal. {o.NA_CREDENCIAL}")
    clicar_opcao(pagina, controle, filtro=str(numero), escolha=achados[0])


def _ja_escolhido(pagina: Page, controle: str) -> bool:
    caixa = pagina.locator(f"[formcontrolname='{controle}']")
    if caixa.count() == 0:
        return True
    try:
        if not caixa.first.is_visible():
            return True
    except ErroPlaywright:
        return True
    try:
        valor = caixa.locator("input").first.input_value(timeout=1_000)
    except ErroPlaywright:
        valor = ""
    try:
        texto = caixa.first.inner_text(timeout=1_000)
    except ErroPlaywright:
        texto = ""
    return valor_ja_escolhido(valor) or valor_ja_escolhido(texto)


def _opcao(pagina: Page, controle: str, descricao: str, nome: str, filtro: str | None = None) -> None:
    opcoes = abrir(pagina, controle, filtro)
    clicar_opcao(pagina, controle, filtro, escolher(opcoes, descricao, nome))


def _produto(pagina: Page) -> None:
    opcoes = abrir(pagina, s.PRODUTO, None)
    leves = [opcao for opcao in opcoes if "LEVES" in opcao.upper() and "UTILIT" not in opcao.upper()]
    if len(leves) != 1:
        raise CadastroLoja("O Daycoval não liberou o produto de veículos leves para esta loja. Peça ao seu contato no Daycoval para liberar.")
    clicar_opcao(pagina, s.PRODUTO, None, leves[0])


def _tabela(pagina: Page) -> None:
    opcoes = abrir(pagina, s.TABELA, None)
    if len(opcoes) == 1:
        clicar_opcao(pagina, s.TABELA, None, opcoes[0])
        return
    normais = [opcao for opcao in opcoes if "NORMAL" in opcao.upper()]
    if len(normais) == 1:
        clicar_opcao(pagina, s.TABELA, None, normais[0])
        return
    raise CadastroLoja(f"O Daycoval liberou mais de uma tabela para esta loja e o robô não sabe qual usar ({'; '.join(opcoes[:8])}). {o.SUPORTE}")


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
        raise PortalIndisponivel(f"{nome} ficou '{campo.input_value()}', esperado '{esperado}'")
    campo.press("Tab")
    return True


def _data(campo, iso: str) -> None:
    partes = iso.split("-")
    if len(partes) != 3:
        raise ErroRobo(o.NASCIMENTO_INVALIDO)
    ano, mes, dia = partes
    esperado = f"{dia}/{mes}/{ano}"
    # Digitada tecla a tecla, a máscara perde dígitos ('19/97', '10/21/997'). Inserida de uma vez, não.
    # Foco em vez de clique: o clique abre o calendário, que disputa o foco.
    for _ in range(3):
        sem_spinner(campo.page)
        campo.focus()
        campo.evaluate(
            "(el, v) => { el.value = v; el.dispatchEvent(new Event('input', {bubbles: true})); }",
            f"{dia}{mes}{ano}",
        )
        # O portal só grava a data no focusout, quando a máscara completa os 10 caracteres.
        campo.press("Tab")
        campo.page.wait_for_timeout(1_000)
        if campo.input_value() == esperado:
            return
    raise PortalIndisponivel(f"Data de nascimento ficou '{campo.input_value()}'.")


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
        raise PortalIndisponivel("O Daycoval não recalculou as parcelas com o valor informado.") from erro
    pagina.wait_for_timeout(800)


def _mesmo_codigo(opcao: str, numero: int) -> bool:
    prefixo = opcao.split("-")[0].strip()
    return prefixo.isdigit() and int(prefixo) == numero
