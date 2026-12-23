"""Etapas 1 (cliente) e 2 (veículo) do Bradesco e coleta da etapa 3. Não segue para a proposta."""

import time

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos.bradesco import seletores as s
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel, VersaoAmbigua
from app.robos.tela import ler_painel
from app.robos.teclado import digitar_moeda, digitar_texto
from app.robos.valores import celular_nacional

ESPERA_ETAPA_S = 30
ESPERA_PLACA_S = 25
# Avançar na etapa 2 consulta o SCR do cliente antes de mostrar as parcelas.
ESPERA_SIMULACAO_S = 90
ESPERA_CALCULO_S = 40
ESPERA_VENCIMENTO_S = 5


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao) -> str:
    """Texto da etapa 3 com custos, vencimento e retorno; ou o aviso do banco, se ele parar antes."""
    _validar(pedido)
    abrir_nova_proposta(pagina)
    campo_cpf = pagina.locator(s.CPF)
    campo_cpf.wait_for(state="visible")
    digitar_texto(campo_cpf, pedido.cpf, "CPF")
    digitar_texto(pagina.locator(s.CELULAR), celular_nacional(pedido.telefone or ""), "Celular")
    aviso = _avancar(pagina, lambda: pagina.locator(s.PLACA).is_visible(), ESPERA_ETAPA_S)
    if aviso:
        return aviso
    # A busca da placa só responde depois da UF; sem ela, o Bradesco não devolve o veículo.
    _escolher_uf(pagina, pedido.uf_licenciamento or "")
    _informar_placa(pagina, pedido)
    digitar_moeda(pagina.locator(s.VALOR), pedido.valor_veiculo, "Valor do veículo")
    if pedido.entrada is not None:
        digitar_moeda(pagina.locator(s.ENTRADA), pedido.entrada, "Entrada")
    _marcar_consentimentos(pagina)
    aviso = _avancar(pagina, lambda: "/simulation" in pagina.url, ESPERA_SIMULACAO_S)
    return aviso or _ler_etapa_3(pagina)


def abrir_nova_proposta(pagina: Page, espera_s: float = 30) -> None:
    """O painel abre com Nova proposta cinza. Espera habilitar e só então clica."""
    botao = pagina.locator(s.BOTAO_NOVA).first
    limite = time.monotonic() + espera_s
    while time.monotonic() < limite:
        try:
            if botao.is_visible() and botao.is_enabled():
                botao.click()
                return
        except ErroPlaywright:
            pass
        pagina.wait_for_timeout(250)
    raise PortalIndisponivel("O Bradesco não liberou o botão Nova proposta.")


def _validar(pedido: PedidoSimulacao) -> None:
    if not pedido.uf_licenciamento:
        raise ErroRobo(o.SEM_UF)
    if len(celular_nacional(pedido.telefone or "")) < 10:
        raise ErroRobo(o.falta_do_cliente("O Bradesco", "o celular com DDD"))
    if pedido.entrada is not None and pedido.entrada >= pedido.valor_veiculo:
        raise ErroRobo(o.ENTRADA_MAIOR_QUE_VALOR)


def _avancar(pagina: Page, chegou, espera_s: int) -> str | None:
    """Clica em Avançar e espera a próxima etapa. Devolve o texto do aviso se o banco parar antes."""
    botao = pagina.get_by_role("button", name=s.BOTAO_AVANCAR)
    if botao.is_disabled():
        raise ErroRobo(o.dados_recusados("O Bradesco", _erros_de_campo(pagina) or "campo obrigatório vazio"))
    botao.click()
    limite = time.monotonic() + espera_s
    while time.monotonic() < limite:
        if chegou():
            return None
        dialogo = pagina.locator(s.DIALOGO)
        if dialogo.count() and dialogo.first.is_visible():
            return _texto(dialogo.first)
        erros = _erros_de_campo(pagina)
        if erros:
            raise ErroRobo(o.dados_recusados("O Bradesco", erros))
        pagina.wait_for_timeout(500)
    raise PortalIndisponivel("O Bradesco não passou para a próxima etapa.")


def _escolher_uf(pagina: Page, uf: str) -> None:
    campo = pagina.locator(s.UF)
    if campo.inner_text().strip().upper() == uf.upper():
        return
    campo.click()
    pagina.get_by_role("option", name=uf.upper(), exact=True).click()


def _informar_placa(pagina: Page, pedido: PedidoSimulacao) -> None:
    """A placa preenche ano e modelo; com mais de uma versão, o Bradesco pergunta qual."""
    digitar_texto(pagina.locator(s.PLACA), pedido.placa, "Placa")
    veiculo = pagina.locator(s.VEICULO)
    limite = time.monotonic() + ESPERA_PLACA_S
    while time.monotonic() < limite:
        if _dialogo_de_versoes(pagina) is not None:
            _escolher_versao(pagina, pedido.versao)
            return
        if veiculo.input_value().strip():
            return
        pagina.wait_for_timeout(300)
    raise ErroRobo(o.placa_nao_encontrada("O Bradesco"))


def _dialogo_de_versoes(pagina: Page):
    """O Bradesco às vezes abre o mesmo pedido de versão duas vezes; o de cima cobre o de baixo."""
    dialogos = pagina.locator(s.DIALOGO)
    for indice in range(dialogos.count() - 1, -1, -1):
        dialogo = dialogos.nth(indice)
        if dialogo.is_visible() and (_opcoes_versao(dialogo).count() or s.PEDIDO_VERSAO.search(dialogo.inner_text())):
            return dialogo
    return None


def _opcoes_versao(dialogo):
    radios = dialogo.locator(s.OPCAO_VERSAO)
    if radios.count():
        return radios
    return dialogo.locator(s.OPCAO_VERSAO_SIMPLES)


def _escolher_versao(pagina: Page, versao: str | None) -> None:
    limite = time.monotonic() + ESPERA_PLACA_S
    while time.monotonic() < limite:
        dialogo = _dialogo_de_versoes(pagina)
        if dialogo is None:
            return
        _confirmar_versao(dialogo, versao)
        dialogo.wait_for(state="hidden")
    raise PortalIndisponivel("O Bradesco manteve aberto o pedido da versão do veículo.")


def _confirmar_versao(dialogo, versao: str | None) -> None:
    opcoes = _opcoes_versao(dialogo)
    opcoes.first.wait_for()
    textos = [" ".join(t.split()) for t in opcoes.all_inner_texts()]
    unicos = list(dict.fromkeys(t for t in textos if t))
    alvo = 0 if len(unicos) == 1 else _indice_da_versao(textos, versao) if versao else None
    if alvo is None:
        raise VersaoAmbigua(unicos)
    opcoes.nth(alvo).click()
    dialogo.get_by_role("button", name=s.BOTAO_CONFIRMAR).click()


def _indice_da_versao(textos: list[str], versao: str) -> int | None:
    procurada = " ".join(versao.split()).casefold()
    for comparar in (lambda t: t.casefold() == procurada, lambda t: procurada in t.casefold()):
        for indice, texto in enumerate(textos):
            if comparar(texto):
                return indice
    return None


def _marcar_consentimentos(pagina: Page) -> None:
    caixas = pagina.locator(s.CAIXAS)
    for indice in range(caixas.count()):
        caixa = caixas.nth(indice)
        if s.CONSENTIMENTOS.search(caixa.inner_text()):
            caixa.locator("input").check()


def _ler_etapa_3(pagina: Page) -> str:
    pagina.get_by_text(s.CUSTOS, exact=True).wait_for(state="visible")
    principal = _parcelas_calculadas(pagina)
    custos = ler_painel(pagina, s.CUSTOS, lambda: _texto(pagina.locator("body")), s.FECHAR)
    custos = custos[max(custos.find(s.INICIO_CUSTOS), 0) :]
    retorno = ler_painel(pagina, s.LOJISTA, lambda: pagina.locator(s.RETORNO).input_value(), s.FECHAR)
    return f"{principal}\nVencimento: {_vencimento(pagina)}\n{custos}\nRetorno: {retorno}"


def _parcelas_calculadas(pagina: Page) -> str:
    """A etapa 3 abre em "Recalculando valores..." com os campos vazios; espera as parcelas."""
    limite = time.monotonic() + ESPERA_CALCULO_S
    texto = ""
    while time.monotonic() < limite:
        texto = _texto(pagina.locator("body"))
        if s.RECALCULANDO not in texto and s.PARCELA_NA_TELA.search(texto):
            pagina.wait_for_timeout(1_000)
            return _texto(pagina.locator("body"))
        pagina.wait_for_timeout(500)
    return texto


def _vencimento(pagina: Page) -> str:
    """O campo da data é preenchido um pouco depois das parcelas."""
    campo = pagina.locator(s.VENCIMENTO)
    limite = time.monotonic() + ESPERA_VENCIMENTO_S
    while time.monotonic() < limite:
        valor = campo.input_value().strip()
        if valor:
            return valor
        pagina.wait_for_timeout(300)
    return ""


def _erros_de_campo(pagina: Page) -> str:
    textos = [e.inner_text().strip() for e in pagina.locator(s.ERROS_CAMPO).all() if e.is_visible()]
    return "; ".join(t for t in textos if t)


def _texto(elemento) -> str:
    return " ".join(elemento.inner_text().split())
