"""Etapa 1 do C6 (cliente e veículo) e leitura da etapa 2. Não segue para a proposta."""

import re
import time

from playwright.sync_api import Error as ErroPlaywright
from playwright.sync_api import Page

from app.robos import orientacao as o
from app.robos.c6 import seletores as s
from app.robos.c6.leitura import frase_celular_em_uso, nota_entrada_ajustada
from app.robos.modelos import ErroRobo, PedidoSimulacao, PortalIndisponivel
from app.robos.tela import aviso_visivel, clicar_x_do_aviso, ler_painel
from app.robos.teclado import digitar_moeda, digitar_texto, moeda_confere
from app.robos.valores import celular_nacional

ESPERA_PLACA_S = 60
_RECUSA_PLACA = re.compile(
    r"placa.{0,50}(?:n[aã]o encontr|n[aã]o localiz|inv[aá]lid)|ve[ií]culo.{0,50}n[aã]o encontr",
    re.IGNORECASE,
)
ESPERA_SIMULACAO_S = 60
ESPERA_SEGUROS_S = 15
# Depois do modelo, o C6 ainda pode colocar a FIPE no valor do veículo; digitar antes faz o valor ser trocado.
ESPERA_FIPE_MS = 1_500


def preencher_e_simular(pagina: Page, pedido: PedidoSimulacao) -> str:
    _validar(pedido)
    campo_cpf = pagina.locator(s.CPF)
    campo_cpf.wait_for(state="visible")
    digitar_texto(campo_cpf, pedido.cpf, "CPF")
    digitar_texto(pagina.locator(s.CELULAR), celular_nacional(pedido.telefone or ""), "Celular")
    _aguardar_celular_em_uso(pagina)
    digitar_texto(pagina.locator(s.NASCIMENTO), _nascimento(pedido.data_nascimento or ""), "Data de nascimento")
    _barrar_celular_em_uso(pagina)
    _escolher_uf(pagina, pedido.uf_licenciamento or "")
    _informar_placa(pagina, pedido.placa)
    _informar_valores(pagina, pedido)
    recusa = _simular(pagina, pedido)
    return recusa or _ler_etapa_2(pagina)


def _validar(pedido: PedidoSimulacao) -> None:
    if not pedido.uf_licenciamento:
        raise ErroRobo(o.SEM_UF)
    if not pedido.data_nascimento:
        raise ErroRobo(o.falta_do_cliente("O C6", "a data de nascimento"))
    if len(celular_nacional(pedido.telefone or "")) < 10:
        raise ErroRobo(o.falta_do_cliente("O C6", "o celular com DDD"))
    if pedido.entrada is not None and pedido.entrada >= pedido.valor_veiculo:
        raise ErroRobo(o.ENTRADA_MAIOR_QUE_VALOR)


def _nascimento(data: str) -> str:
    """'1978-10-18' ou '18/10/1978' -> '18101978', como a máscara do C6 espera."""
    if "-" in data:
        ano, mes, dia = data[:10].split("-")
        return f"{dia}{mes}{ano}"
    return "".join(c for c in data if c.isdigit())


def _aguardar_celular_em_uso(pagina: Page) -> None:
    """O aviso abre depois que o celular sai do campo. Esperar um pouco evita o clique de 30s por baixo dele."""
    limite = time.monotonic() + 2
    while time.monotonic() < limite:
        _barrar_celular_em_uso(pagina)
        pagina.wait_for_timeout(200)


def _barrar_celular_em_uso(pagina: Page) -> None:
    frase = frase_celular_em_uso(aviso_visivel(pagina, ("mat-dialog-container", "[role=dialog]")))
    if not frase:
        return
    falha = ErroRobo(o.dados_recusados("O C6", "o celular já foi usado por outro CPF"))
    falha.mensagem_banco = frase
    raise falha


def _escolher_uf(pagina: Page, uf: str) -> None:
    _barrar_celular_em_uso(pagina)
    campo = pagina.locator(s.UF)
    if campo.inner_text().strip().upper() == uf.upper():
        return
    campo.click()
    pagina.get_by_role("option", name=uf.upper(), exact=True).click()


def decisao_da_placa(modelo: str, marca: str, recusa: str | None) -> str:
    """'pronto' quando o modelo chegou. A marca sozinha ainda é a busca em andamento."""
    if modelo.strip():
        return "pronto"
    if recusa and not marca.strip():
        return "recusada"
    return "esperar"


def _informar_placa(pagina: Page, placa: str) -> None:
    _barrar_celular_em_uso(pagina)
    digitar_texto(pagina.locator(s.PLACA), placa, "Placa")
    modelo = pagina.locator(s.MODELO)
    marca = pagina.locator(s.MARCA)
    limite = time.monotonic() + ESPERA_PLACA_S
    while time.monotonic() < limite:
        decisao = decisao_da_placa(_valor(modelo), _valor(marca), _recusa_da_placa(pagina))
        if decisao == "pronto":
            pagina.wait_for_timeout(ESPERA_FIPE_MS)
            return
        if decisao == "recusada":
            falha = ErroRobo(o.placa_nao_encontrada("O C6"))
            falha.mensagem_banco = _recusa_da_placa(pagina)
            raise falha
        pagina.wait_for_timeout(300)
    raise ErroRobo(o.placa_nao_encontrada("O C6"))


def _valor(campo) -> str:
    if campo.count() == 0:
        return ""
    try:
        return campo.input_value().strip()
    except ErroPlaywright:
        try:
            return " ".join(campo.first.inner_text().split())
        except ErroPlaywright:
            return ""


def _recusa_da_placa(pagina: Page) -> str | None:
    texto = _erros_de_campo(pagina)
    if texto and _RECUSA_PLACA.search(texto):
        return texto
    return None


def _informar_valores(pagina: Page, pedido: PedidoSimulacao) -> None:
    digitar_moeda(pagina.locator(s.VALOR), pedido.valor_veiculo, "Valor do veículo")
    if pedido.entrada is not None:
        digitar_moeda(pagina.locator(s.ENTRADA), pedido.entrada, "Entrada")


def _simular(pagina: Page, pedido: PedidoSimulacao) -> str | None:
    """Clica em SIMULAR. Devolve o texto da recusa quando o C6 recusa já aqui."""
    _barrar_celular_em_uso(pagina)
    if not moeda_confere(pagina.locator(s.VALOR).input_value(), pedido.valor_veiculo):
        _informar_valores(pagina, pedido)
    botao = pagina.get_by_role("button", name=s.BOTAO_SIMULAR)
    if botao.is_disabled():
        raise ErroRobo(o.dados_recusados("O C6", _erros_de_campo(pagina) or "campo obrigatório vazio"))
    botao.click()
    parcela = pagina.get_by_role("button", name=s.PARCELA).first
    recusa = pagina.get_by_text(s.RECUSA)
    indisponivel = pagina.get_by_text(s.INDISPONIVEL)
    limite = time.monotonic() + ESPERA_SIMULACAO_S
    while time.monotonic() < limite:
        if parcela.is_visible():
            return None
        if _confirmar_uf(pagina):
            continue
        if recusa.count() and recusa.first.is_visible():
            return _texto(pagina)
        if indisponivel.count() and indisponivel.first.is_visible():
            raise PortalIndisponivel("O C6 respondeu que o sistema está indisponível.")
        erros = _erros_de_campo(pagina)
        if erros:
            raise ErroRobo(o.dados_recusados("O C6", erros))
        pagina.wait_for_timeout(500)
    raise PortalIndisponivel("O C6 não mostrou as parcelas depois de SIMULAR.")


def _confirmar_uf(pagina: Page) -> bool:
    """O C6 pede para confirmar a UF depois de SIMULAR. Confirmar aqui só segue a simulação."""
    titulo = pagina.get_by_text("Confirmar UF de Licenciamento")
    try:
        if titulo.count() == 0 or not titulo.first.is_visible():
            return False
    except ErroPlaywright:
        return False
    pagina.get_by_role("button", name="Confirmar").click()
    return True


def _ler_etapa_2(pagina: Page) -> str:
    """O aviso de entrada mínima só abre depois do "Carregando": o handler fecha pelo X
    na hora em que ele cobrir um clique."""
    avisos: list[str] = []
    titulo = pagina.get_by_text(_ENTRADA_MINIMA).first
    pagina.add_locator_handler(titulo, lambda *_: avisos.append(_dispensar_entrada_minima(pagina)))
    try:
        paineis = _ler_paineis(pagina)
    finally:
        pagina.remove_locator_handler(titulo)
    aviso = next((a for a in avisos if a), "")
    return f"{aviso}\n{paineis}"


def _ler_paineis(pagina: Page) -> str:
    pagina.get_by_text(s.CUSTOS, exact=True).wait_for(state="visible")
    try:
        pagina.wait_for_load_state("networkidle", timeout=10_000)
    except ErroPlaywright:
        pass
    _liberar_carregamento(pagina)
    custos = ler_painel(pagina, s.CUSTOS, lambda: _texto(pagina), s.FECHAR)
    custos = custos[custos.rfind(s.CUSTOS):]
    principal = _principal_com_seguros(pagina, custos)
    vencimento = pagina.locator("[formcontrolname=dataDeVencimento]").input_value()
    retorno = ler_painel(pagina, s.LOJISTA, lambda: pagina.locator(s.RETORNO).input_value(), s.FECHAR)
    return f"{principal}\nVencimento: {vencimento}\n{custos}\nRetorno: {retorno}\n{_marcadores(pagina)}"


def _marcadores(pagina: Page) -> str:
    """'Marcadores: min=32 recommended=48 max=303.984 current=160.16', em graus do círculo."""
    pares = pagina.locator(s.MARCADORES).evaluate_all(
        """els => els.map(e => {
            const nome = [...e.classList].find(c => c.endsWith('-marker') && c !== 'marker');
            const giro = (e.style.transform.match(/rotate\\(([-\\d.]+)deg\\)/) || [])[1];
            return nome && giro ? `${nome.replace('-marker', '')}=${giro}` : '';
        })"""
    )
    return "Marcadores: " + " ".join(p for p in pares if p)


def _principal_com_seguros(pagina: Page, custos: str) -> str:
    """As parcelas aparecem antes dos seguros e mudam quando eles entram. Espera o resumo da
    parcela escolhida bater com o dos custos detalhados, que já vêm com os seguros."""
    esperado = s.PARCELA_CUSTOS.search(custos)
    limite = time.monotonic() + ESPERA_SEGUROS_S
    while True:
        principal = _texto(pagina)
        resumo = s.PARCELA_RESUMO.search(principal)
        if not esperado or (resumo and resumo.groups() == esperado.groups()) or time.monotonic() > limite:
            return principal
        pagina.wait_for_timeout(500)


_ENTRADA_MINIMA = re.compile(r"abaixo do m[ií]nimo", re.I)


def _dispensar_entrada_minima(pagina: Page) -> str:
    """O X fecha o aviso de entrada mínima. ENTENDI e CONTINUAR não são clicados."""
    try:
        texto = " ".join(pagina.locator("body").inner_text(timeout=2_000).split())
    except ErroPlaywright:
        texto = ""
    clicar_x_do_aviso(pagina, _ENTRADA_MINIMA)
    return texto if nota_entrada_ajustada(texto) else ""


def _liberar_carregamento(pagina: Page) -> None:
    """A etapa 2 abre com a máscara "Carregando. Aguarde..." por cima dos painéis.
    O clique em Custos detalhados estoura os 30s sem a máscara sair. Se ela continuar,
    tira só a camada que cobre a tela: as parcelas já estão no rodapé."""
    aviso = pagina.get_by_text("Carregando. Aguarde")
    limite = time.monotonic() + 20
    while time.monotonic() < limite:
        if not _visivel(aviso):
            return
        pagina.wait_for_timeout(300)
    if _visivel(aviso):
        aviso.evaluate_all(
            """els => els.forEach(el => {
                let alvo = el;
                while (alvo.parentElement && alvo.parentElement !== document.body) {
                    const texto = alvo.parentElement.innerText || '';
                    if (texto.includes('Custos detalhados') && texto.length > 200) break;
                    const posicao = getComputedStyle(alvo).position;
                    if (posicao === 'fixed' || posicao === 'absolute') { alvo.remove(); return; }
                    alvo = alvo.parentElement;
                }
                el.remove();
            })"""
        )


def _visivel(alvo) -> bool:
    try:
        return alvo.count() > 0 and alvo.first.is_visible()
    except ErroPlaywright:
        return False


def _erros_de_campo(pagina: Page) -> str:
    textos = [e.inner_text().strip() for e in pagina.locator(s.ERROS_CAMPO).all() if e.is_visible()]
    return "; ".join(t for t in textos if t)


def _texto(pagina: Page) -> str:
    return " ".join(pagina.locator("body").inner_text().split())
