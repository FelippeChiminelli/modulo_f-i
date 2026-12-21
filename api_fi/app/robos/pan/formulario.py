"""Preenche o comparador do Pan até o cartão de parcelas.

Para no cartão de parcelas. Os detalhes saem depois, na tela da proposta.
"""

import re
import time
from decimal import Decimal

from playwright.sync_api import Page
from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import TimeoutError as TempoEsgotado

from app.robos import orientacao as o
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel, VersaoAmbigua
from app.robos.pan import seletores as s
from app.robos.datas import digitos_nascimento
from app.robos.pan.leitura import digitos_telefone
from app.robos.teclado import digitar_texto, limpar_campo, moeda_confere, pressionar_tecla
from app.robos.valores import formatar_reais

ESPERA_COMPARADOR_MS = 40_000
ESPERA_VEICULO_MS = 15_000
ESPERA_SIMULACAO_MS = 60_000
ESPERA_PRAZOS_MS = 5_000


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao) -> str:
    _configurar_agente(pagina)
    recusa = _informar_cliente(pagina, pedido)
    if recusa:
        return recusa
    _informar_veiculo(pagina, pedido)
    return _simular(pagina, pedido.valor_veiculo)


def _configurar_agente(pagina: Page) -> None:
    titulo = pagina.locator(s.TITULO_AGENTE)
    try:
        titulo.wait_for(timeout=6_000)
    except TempoEsgotado:
        return
    _escolher_primeira(pagina, s.AGENTE, s.AGENTE_PRIMEIRO, "agente certificado")
    _escolher_primeira(pagina, s.OPERADOR, s.OPERADOR_PRIMEIRO, "operador")
    salvar = pagina.locator(s.SALVAR_AGENTE)
    try:
        salvar.evaluate("el => el.scrollIntoView({block: 'center'})")
        salvar.click(force=True, timeout=3_000)
    except ErroPlaywright:
        pass


def _escolher_primeira(pagina: Page, campo_id: str, opcao_id: str, nome: str) -> None:
    campo = pagina.locator(campo_id)
    opcao = pagina.locator(opcao_id)
    for _ in range(3):
        campo.click(force=True)
        opcao.wait_for(state="attached", timeout=3_000)
        opcao.evaluate("el => el.click()")
        pagina.wait_for_timeout(300)
        if campo.input_value().strip():
            return
    raise PortalIndisponivel(f"Não foi possível escolher o primeiro {nome}")


def _informar_cliente(pagina: Page, pedido: PedidoSimulacao) -> str | None:
    cpf = pagina.locator(s.CPF)
    digitar_texto(cpf, pedido.cpf, "CPF", forcar_clique=True)
    cpf.press("Enter")
    if not _esperar_comparador(pagina):
        return "Cliente não elegível."
    try:
        pagina.get_by_text("Comparador de ofertas").wait_for(timeout=ESPERA_COMPARADOR_MS)
    except TempoEsgotado as erro:
        raise PortalIndisponivel("O Pan não mostrou o comparador de ofertas") from erro

    if not pedido.telefone:
        raise ErroRobo(o.falta_do_cliente("O Pan", "o celular com DDD"))
    digitar_texto(pagina.locator(s.CELULAR), digitos_telefone(pedido.telefone), "Celular", forcar_clique=True)
    _preencher_nascimento(pagina, pedido.data_nascimento or "")
    return None


def _esperar_comparador(pagina: Page) -> bool:
    """False quando o Pan recusa o cliente no CPF. Esgotado o tempo, o portal não abriu."""
    aviso = pagina.get_by_text(re.compile(r"cliente n[ãa]o eleg[ií]vel", re.IGNORECASE))
    limite = time.monotonic() + ESPERA_COMPARADOR_MS / 1000
    while time.monotonic() < limite:
        if "comparador" in pagina.url:
            return True
        try:
            if aviso.first.is_visible():
                return False
        except ErroPlaywright:
            pass
        pagina.wait_for_timeout(400)
    raise PortalIndisponivel("O Pan não abriu o comparador depois do CPF")


def _preencher_nascimento(pagina: Page, nascimento: str) -> None:
    campo = pagina.locator(s.NASCIMENTO)
    if campo.count() == 0 or not campo.first.is_visible():
        return
    digitos = digitos_nascimento(nascimento)
    atual = re.sub(r"\D", "", campo.first.input_value() or "")
    if atual == digitos:
        return
    digitar_texto(campo.first, digitos, "Data de nascimento", forcar_clique=True)


def _sem_veiculo(mensagem: str) -> ErroRobo:
    """Mensagem fixa: o aviso lido da tela nesse ponto traz o nome e o CPF do cliente."""
    erro = ErroRobo(mensagem)
    erro.mensagem_banco = mensagem
    return erro


def _informar_veiculo(pagina: Page, pedido: PedidoSimulacao) -> None:
    placa = pagina.locator(s.PLACA)
    placa.wait_for()
    for _ in range(25):
        if not placa.is_disabled():
            break
        pagina.wait_for_timeout(200)
    else:
        raise ErroRobo(f"O Pan não liberou a placa. Confira o celular do cliente. {o.NO_LEAD}")
    if pedido.placa not in (placa.input_value() or "").upper():
        digitar_texto(placa, pedido.placa, "Placa", forcar_clique=True)
        placa.press("Enter")
    sem_veiculo = pagina.get_by_text(s.SEM_VEICULO)
    try:
        pagina.locator(s.VALOR).first.or_(sem_veiculo).first.wait_for(state="visible", timeout=ESPERA_VEICULO_MS)
    except TempoEsgotado as erro:
        raise _sem_veiculo(o.placa_nao_encontrada("O Pan")) from erro
    if sem_veiculo.first.is_visible():
        raise _sem_veiculo(o.placa_nao_encontrada("O Pan"))
    _escolher_versao(pagina, pedido.versao)
    _digitar_reais(pagina.locator(s.VALOR).first, pedido.valor_veiculo, "Valor de venda")
    _digitar_reais(pagina.locator(s.ENTRADA).first, pedido.entrada or Decimal(0), "Valor de entrada")
    if pedido.uf_licenciamento:
        _escolher_uf(pagina, pedido.uf_licenciamento)


def _escolher_versao(pagina: Page, versao: str | None) -> None:
    opcoes = pagina.locator("#listbox-plate [role='option']")
    if opcoes.count() == 0 or not opcoes.first.is_visible():
        return
    textos = [texto.strip() for texto in opcoes.all_inner_texts() if texto.strip()]
    if versao:
        alvo = next((opcao for opcao in opcoes.all() if versao.casefold() in opcao.inner_text().casefold()), None)
        if alvo is None:
            raise VersaoAmbigua(textos)
        alvo.click()
        return
    if len(textos) > 1:
        raise VersaoAmbigua(textos)
    if textos:
        opcoes.first.click()


def _escolher_uf(pagina: Page, uf: str) -> None:
    campo = pagina.locator(s.UF).first
    if campo.input_value().strip().upper() == uf.upper():
        return
    campo.click(force=True)
    pagina.get_by_role("option", name=uf.upper(), exact=True).click()


def _digitar_reais(campo, valor: Decimal, nome: str) -> None:
    """A máscara do Pan trata os dígitos como reais e completa os centavos."""
    esperado = valor.quantize(Decimal("1"))
    digitos = str(int(esperado))
    for _ in range(2):
        limpar_campo(campo, forcar_clique=True)
        for digito in digitos:
            pressionar_tecla(campo, digito)
        campo.press("Tab")
        if moeda_confere(campo.input_value(), esperado):
            return
    raise PortalIndisponivel(f"{nome} ficou '{campo.input_value()}', esperado '{formatar_reais(esperado)}'")


def _simular(pagina: Page, valor: Decimal) -> str:
    propostas = pagina.get_by_role("button", name=s.BOTAO_VER_PROPOSTA)
    antes = propostas.count()
    recusa = pagina.get_by_text(s.TITULO_RECUSA, exact=True)
    pagina.get_by_role("button", name=s.BOTAO_SIMULAR).click()
    limite = time.monotonic() + ESPERA_SIMULACAO_MS / 1000
    while time.monotonic() < limite:
        if propostas.count() > antes:
            return _texto_do_cartao(pagina, valor)
        if recusa.count() and recusa.first.is_visible():
            return _texto_da_recusa(recusa.first)
        pagina.wait_for_timeout(500)
    raise PortalIndisponivel("O Pan não mostrou a oferta")


def _texto_da_recusa(titulo) -> str:
    """Título e explicação da janela de recusa, sem os botões."""
    explicacao = titulo.evaluate("el => el.nextElementSibling ? el.nextElementSibling.innerText : ''")
    return f"{titulo.inner_text().strip()}. {' '.join(explicacao.split())}".strip()


def _texto_do_cartao(pagina: Page, valor: Decimal) -> str:
    """A lista de prazos do cartão chega depois do botão; sem esperar, só sai o prazo exibido."""
    limite = time.monotonic() + ESPERA_PRAZOS_MS / 1000
    while True:
        cartao, tem_prazos = _ler_cartao(pagina, valor)
        if tem_prazos or time.monotonic() >= limite:
            return cartao
        pagina.wait_for_timeout(300)


def _ler_cartao(pagina: Page, valor: Decimal) -> tuple[str, bool]:
    cartoes = pagina.evaluate(
        """() => [...document.querySelectorAll('button')]
            .filter(botao => (botao.innerText || '').trim() === 'Visualizar proposta')
            .map(botao => {
                let el = botao.parentElement
                while (el && !el.querySelector('#saleValue')) el = el.parentElement
                if (!el) return {texto: '', opcoes: ''}
                const venda = el.querySelector('#saleValue')?.value || ''
                const entrada = el.querySelector('#requestedEntry')?.value || ''
                const combo = el.querySelector("[aria-controls='listbox-installment']")?.value || ''
                const opcoes = [...el.querySelectorAll('[role=option]')].map(o => (o.innerText || '').trim()).join(' ')
                return {texto: `${el.innerText} Entrada: ${entrada} Venda: ${venda} ${combo} ${opcoes}`, opcoes}
            })"""
    )
    esperado = formatar_reais(valor.quantize(Decimal("1"))).removeprefix("R$ ")
    for cartao in cartoes:
        if esperado in cartao["texto"].replace("\xa0", " "):
            return cartao["texto"], bool(cartao["opcoes"].strip())
    if cartoes and cartoes[0]["texto"]:
        return cartoes[0]["texto"], bool(cartoes[0]["opcoes"].strip())
    raise PortalIndisponivel("O Pan não mostrou a oferta desta simulação")
