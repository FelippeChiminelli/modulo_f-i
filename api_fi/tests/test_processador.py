from decimal import Decimal

import pytest

from app.core.config import ConfigWorker
from app.robos.modelos import (
    CadastroLoja,
    ComputadorDesconectado,
    CredencialInvalida,
    ErroRobo,
    ForaDoHorario,
    PortalIndisponivel,
    ResultadoSimulacao,
    VersaoAmbigua,
)
from app.simulacoes import processador, tunel

SIMULACAO = {
    "id": "sim-1",
    "banco": "655",
    "profile_id": "vendedor-1",
    "entrada": {
        "negociacao": {"cpf": "000.000.000-00", "placa": "abc-1d23", "valor_veiculo": "75.900,00"}
    },
}


DISPOSITIVO = {"porta_tunel": 20001, "ultimo_sinal_em": None}


@pytest.fixture
def chamadas(monkeypatch):
    registro: dict[str, list] = {"finalizar": [], "credencial": [], "fila": []}
    monkeypatch.setattr(processador.repositorio, "devolver_para_fila", registro["fila"].append)
    monkeypatch.setattr(
        processador.repositorio, "obter_dispositivo_ativo", lambda profile_id: DISPOSITIVO
    )
    monkeypatch.setattr(tunel, "porta_aberta", lambda host, porta: True)
    monkeypatch.setattr(
        processador.repositorio,
        "obter_credencial",
        lambda profile_id, banco: {"usuario": "loja", "senha": "segredo"},
    )
    monkeypatch.setattr(processador.repositorio, "obter_nome_empresa", lambda empresa_id: "Loja Teste")
    monkeypatch.setattr(
        processador.repositorio,
        "finalizar_simulacao",
        lambda simulacao_id, status, resultado=None, erro=None, erro_tipo=None: registro[
            "finalizar"
        ].append((status, resultado, erro, erro_tipo)),
    )
    monkeypatch.setattr(
        processador.repositorio,
        "marcar_credencial",
        lambda profile_id, banco, status: registro["credencial"].append(status),
    )
    return registro


def _com_robo(monkeypatch, robo):
    monkeypatch.setitem(processador.ROBOS, "655", robo)


def _config() -> ConfigWorker:
    return ConfigWorker(WORKER_PASTA_CAPTURAS="")


def test_monta_pedido_normalizando_cpf_placa_e_valor():
    pedido = processador.montar_pedido(SIMULACAO["entrada"])
    assert (pedido.cpf, pedido.placa, pedido.valor_veiculo, pedido.data_nascimento) == (
        "00000000000",
        "ABC1D23",
        Decimal("75900"),
        None,
    )


def test_monta_pedido_repassa_data_de_nascimento():
    entrada = {"negociacao": {**SIMULACAO["entrada"]["negociacao"], "data_nascimento": "1997-02-11"}}
    assert processador.montar_pedido(entrada).data_nascimento == "1997-02-11"


def test_monta_pedido_repassa_campos_do_carbank():
    extras = {"nome": "Cliente Teste", "email": "cliente@exemplo.com", "quilometragem": "30.000"}
    pedido = processador.montar_pedido({"negociacao": {**SIMULACAO["entrada"]["negociacao"], **extras}})
    assert (pedido.nome, pedido.email, pedido.quilometragem) == ("Cliente Teste", "cliente@exemplo.com", 30000)


def test_repassa_nome_da_empresa_ao_robo(monkeypatch, chamadas):
    recebidos = {}

    def robo(pedido, *args):
        recebidos["empresa"] = pedido.empresa
        return ResultadoSimulacao(status="aprovado")

    _com_robo(monkeypatch, robo)
    processador.processar({**SIMULACAO, "empresa_id": "emp-1"}, _config())
    assert recebidos["empresa"] == "Loja Teste"
    assert chamadas["finalizar"][0][0] == "concluida"


def test_simulacao_aprovada_grava_resultado_e_valida_credencial(monkeypatch, chamadas):
    _com_robo(monkeypatch, lambda *args: ResultadoSimulacao(status="aprovado", taxa_mensal=Decimal("2.15")))
    processador.processar(SIMULACAO, _config())
    status, resultado, _, _ = chamadas["finalizar"][0]
    assert status == "concluida" and resultado["taxa_mensal"] == "2.15"
    assert chamadas["credencial"] == ["valida"]


def test_versao_ambigua_aguarda_escolha_do_vendedor(monkeypatch, chamadas):
    def robo(*args):
        raise VersaoAmbigua(["Básico", "Completo"])

    _com_robo(monkeypatch, robo)
    processador.processar(SIMULACAO, _config())
    assert chamadas["finalizar"] == [("aguardando_versao", {"opcoes_versao": ["Básico", "Completo"]}, None, None)]


def test_erro_do_robo_grava_o_print(monkeypatch, chamadas):
    monkeypatch.setattr(processador.capturas, "publicar", lambda pasta, empresa, sim: "emp/sim.png")
    gravadas = []
    monkeypatch.setattr(processador.repositorio, "definir_captura", lambda sim, caminho: gravadas.append((sim, caminho)))

    def robo(*args):
        raise ErroRobo("O banco recusou os dados")

    _com_robo(monkeypatch, robo)
    processador.processar({**SIMULACAO, "empresa_id": "emp"}, _config())
    assert gravadas == [("sim-1", "emp/sim.png")]


def test_acerto_depois_da_repeticao_apaga_o_print(monkeypatch, chamadas):
    apagadas = []
    monkeypatch.setattr(processador.capturas, "apagar_publicada", lambda empresa, sim: apagadas.append((empresa, sim)))
    monkeypatch.setattr(processador.repositorio, "definir_captura", lambda sim, caminho: apagadas.append((sim, caminho)))
    _com_robo(monkeypatch, lambda *args: ResultadoSimulacao(status="aprovado"))
    processador.processar({**SIMULACAO, "empresa_id": "emp", "tentativas": 2}, _config())
    assert apagadas == [("emp", "sim-1"), ("sim-1", None)]


def test_login_recusado_invalida_a_credencial(monkeypatch, chamadas):
    def robo(*args):
        raise CredencialInvalida("Usuário ou senha inválidos")

    _com_robo(monkeypatch, robo)
    processador.processar(SIMULACAO, _config())
    assert chamadas["credencial"] == ["invalida"]
    assert chamadas["finalizar"][0][0::3] == ("erro", "credencial")


def test_pan_e_bbc_sem_tunel_nao_seguem_para_o_site():
    from app.robos.modelos import exigir_internet_da_loja

    with pytest.raises(ComputadorDesconectado, match="Pan"):
        exigir_internet_da_loja(None, "Pan")
    with pytest.raises(ComputadorDesconectado, match="BBC"):
        exigir_internet_da_loja("", "BBC")
    exigir_internet_da_loja("127.0.0.1:20000", "Pan")


def test_pan_sem_tunel_avisa_computador_desconectado(monkeypatch, chamadas):
    def robo(*args):
        raise ComputadorDesconectado("O Pan recusou o acesso pela internet do servidor.")

    _com_robo(monkeypatch, robo)
    processador.processar(SIMULACAO, _config())
    assert chamadas["credencial"] == []
    assert chamadas["finalizar"][0][3] == "computador"


def _falha_de_rede(*args):
    raise PortalIndisponivel("Portal do Bradesco não abriu: Page.goto: net::ERR_SOCKS_CONNECTION_FAILED at https://x")


def test_falha_de_rede_pelo_tunel_culpa_a_internet_da_loja(monkeypatch, chamadas):
    _com_robo(monkeypatch, _falha_de_rede)
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert chamadas["finalizar"][0][2:] == (processador.FALHA_INTERNET_LOJA, "portal")


def test_falha_de_rede_pelo_servidor_continua_instabilidade(monkeypatch, chamadas):
    monkeypatch.setattr(tunel, "porta_aberta", lambda host, porta: False)
    _com_robo(monkeypatch, _falha_de_rede)
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert "ERR_SOCKS_CONNECTION_FAILED" in chamadas["finalizar"][0][2]


def test_falha_de_rede_pelo_tunel_ainda_repete_uma_vez(monkeypatch, chamadas):
    _com_robo(monkeypatch, _falha_de_rede)
    processador.processar(SIMULACAO, _config())
    assert chamadas["fila"] == ["sim-1"] and chamadas["finalizar"] == []


def _timeout_de_rede(*args):
    raise PortalIndisponivel(
        "Portal do Pan não abriu: Page.goto: net::ERR_TIMED_OUT at https://veiculos.bancopan.com.br/login"
    )


def test_timeout_pelo_tunel_culpa_a_internet_da_loja(monkeypatch, chamadas):
    _com_robo(monkeypatch, _timeout_de_rede)
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert chamadas["finalizar"][0][2:] == (processador.FALHA_INTERNET_LOJA, "portal")


def test_timeout_pelo_servidor_continua_instabilidade(monkeypatch, chamadas):
    monkeypatch.setattr(tunel, "porta_aberta", lambda host, porta: False)
    _com_robo(monkeypatch, _timeout_de_rede)
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert "ERR_TIMED_OUT" in chamadas["finalizar"][0][2]


def test_goto_timeout_pelo_tunel_culpa_a_internet_da_loja(monkeypatch, chamadas):
    _com_robo(monkeypatch, _robo_portal_fora())
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert chamadas["finalizar"][0][2:] == (processador.FALHA_INTERNET_LOJA, "portal")


def test_goto_timeout_pelo_servidor_continua_instabilidade(monkeypatch, chamadas):
    monkeypatch.setattr(tunel, "porta_aberta", lambda host, porta: False)
    _com_robo(monkeypatch, _robo_portal_fora())
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert "Timeout 30000ms exceeded" in chamadas["finalizar"][0][2]


def test_timeout_de_campo_pelo_tunel_continua_instabilidade(monkeypatch, chamadas):
    def robo(*args):
        raise PortalIndisponivel("O BV não mostrou o campo: Locator.wait_for: Timeout 30000ms exceeded.")

    _com_robo(monkeypatch, robo)
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert "Locator.wait_for: Timeout 30000ms exceeded" in chamadas["finalizar"][0][2]


def test_fora_do_horario_nao_invalida_a_credencial(monkeypatch, chamadas):
    def robo(*args):
        raise ForaDoHorario("Fora do horário comercial")

    _com_robo(monkeypatch, robo)
    processador.processar(SIMULACAO, _config())
    assert chamadas["credencial"] == []
    assert chamadas["finalizar"] == [("erro", None, "Fora do horário comercial", "fora_do_horario")]


def test_falha_inesperada_nao_vaza_detalhes(monkeypatch, chamadas):
    def robo(*args):
        raise RuntimeError("stack interno")

    _com_robo(monkeypatch, robo)
    processador.processar(SIMULACAO, _config())
    assert chamadas["finalizar"] == [("erro", None, processador.ERRO_INESPERADO, "inesperado")]


def test_queda_ao_ler_credencial_grava_erro(monkeypatch, chamadas):
    def falha(profile_id, banco):
        raise RuntimeError("Server disconnected")

    monkeypatch.setattr(processador.repositorio, "obter_credencial", falha)
    processador.processar(SIMULACAO, _config())
    assert chamadas["finalizar"] == [("erro", None, processador.ERRO_INESPERADO, "inesperado")]


def test_daycoval_recebe_o_veiculo_do_estoque_e_os_codigos(monkeypatch, chamadas):
    monkeypatch.setattr(
        processador.repositorio,
        "obter_veiculo",
        lambda empresa_id, placa: {
            "marca_veiculo": "Nissan",
            "modelo_veiculo": "Kicks SV",
            "ano_veiculo": 2018,
            "combustivel_veiculo": "flex",
        },
    )
    monkeypatch.setattr(
        processador.repositorio,
        "obter_credencial",
        lambda profile_id, banco: {
            "usuario": "loja",
            "senha": "segredo",
            "campos_extras": {"codigo_operador": "1678"},
        },
    )
    recebidos = {}

    def robo(pedido, usuario, senha, proxy_socks, visivel, pasta, canal, campos_extras=None):
        recebidos["marca"] = pedido.marca
        recebidos["ano"] = pedido.ano_modelo
        recebidos["extras"] = campos_extras
        return ResultadoSimulacao(status="aprovado")

    monkeypatch.setitem(processador.ROBOS, "707", robo)
    processador.processar({**SIMULACAO, "banco": "707", "empresa_id": "emp-1"}, _config())
    assert recebidos == {"marca": "Nissan", "ano": 2018, "extras": {"codigo_operador": "1678"}}


def test_banco_sem_robo(chamadas):
    processador.processar({**SIMULACAO, "banco": "999"}, _config())
    assert chamadas["finalizar"][0][2] == "Banco ainda não disponível no Aucta"


def test_grava_a_orientacao_e_o_aviso_do_banco(monkeypatch, chamadas):
    def robo(*args):
        erro = ErroRobo("O BV não liberou o veículo após a pré-análise")
        erro.mensagem_banco = "CPF com restrição para esta operação"
        raise erro

    _com_robo(monkeypatch, robo)
    processador.processar(SIMULACAO, _config())
    assert chamadas["finalizar"] == [
        ("erro", None, "O BV não liberou o veículo após a pré-análise | Tela do banco: CPF com restrição para esta operação", "dados")
    ]


def test_cadastro_da_loja_tem_tipo_proprio(monkeypatch, chamadas):
    def robo(*args):
        raise CadastroLoja("O código da promotora cadastrado na credencial do Daycoval não existe no portal.")

    _com_robo(monkeypatch, robo)
    processador.processar(SIMULACAO, _config())
    assert chamadas["finalizar"][0][3] == "cadastro"


def _robo_portal_fora():
    def robo(*args):
        raise PortalIndisponivel("Portal BV não abriu: Page.goto: Timeout 30000ms exceeded.")

    return robo


def test_portal_que_nao_carregou_volta_para_a_fila_uma_vez(monkeypatch, chamadas):
    _com_robo(monkeypatch, _robo_portal_fora())
    processador.processar({**SIMULACAO, "tentativas": 1}, _config())
    assert chamadas["fila"] == ["sim-1"]
    assert chamadas["finalizar"] == []


def test_na_segunda_tentativa_o_portal_fora_vira_erro(monkeypatch, chamadas):
    _com_robo(monkeypatch, _robo_portal_fora())
    processador.processar({**SIMULACAO, "tentativas": 2}, _config())
    assert chamadas["fila"] == []
    assert chamadas["finalizar"][0][0::3] == ("erro", "portal")


@pytest.mark.parametrize("erro", [CredencialInvalida("senha"), ForaDoHorario("fechado"), ErroRobo("CPF inválido")])
def test_erro_que_nao_muda_com_nova_tentativa_nao_repete(monkeypatch, chamadas, erro):
    def robo(*args):
        raise erro

    _com_robo(monkeypatch, robo)
    processador.processar({**SIMULACAO, "tentativas": 1}, _config())
    assert chamadas["fila"] == []
    assert chamadas["finalizar"][0][0] == "erro"


def _robo_que_guarda_proxy(proxies: list):
    def robo(pedido, usuario, senha, proxy_socks, *args):
        proxies.append(proxy_socks)
        return ResultadoSimulacao(status="aprovado")

    return robo


def test_robo_sai_pelo_tunel_do_vendedor(monkeypatch, chamadas):
    proxies: list = []
    _com_robo(monkeypatch, _robo_que_guarda_proxy(proxies))
    processador.processar(SIMULACAO, _config())
    assert proxies == ["127.0.0.1:20001"]


@pytest.mark.parametrize("dispositivo", [None, DISPOSITIVO])
def test_sem_tunel_aberto_robo_sai_pelo_servidor(monkeypatch, chamadas, dispositivo):
    proxies: list = []
    _com_robo(monkeypatch, _robo_que_guarda_proxy(proxies))
    monkeypatch.setattr(processador.repositorio, "obter_dispositivo_ativo", lambda profile_id: dispositivo)
    monkeypatch.setattr(tunel, "porta_aberta", lambda host, porta: False)
    processador.processar(SIMULACAO, _config())
    assert proxies == [None]
    assert chamadas["finalizar"][0][0] == "concluida"
