from app.simulacoes.mensagens import limpar_aviso, mensagem_do_erro


def test_limpa_rotulos_de_botoes_do_aviso():
    assert limpar_aviso("Atenção\nSenha expirada.\nOk, entendi") == "Senha expirada."
    assert limpar_aviso("cancel Usuário bloqueado") == "Usuário bloqueado"
    assert limpar_aviso("Erro ao consultar. Ir para a página inicial") == "Erro ao consultar."


def test_limpa_botoes_da_recusa_do_bv():
    texto = (
        "Crédito não autorizado A simulação não atendeu aos nossos critérios de análise. "
        "Ir para a página inicial Tentar com outro CPF"
    )

    assert limpar_aviso(texto) == "Crédito não autorizado A simulação não atendeu aos nossos critérios de análise."


def test_remove_titulo_repetido():
    texto = "Cliente não elegível Cliente não elegível para simulação de crédito. Ir pra home"

    assert limpar_aviso(texto) == "Cliente não elegível para simulação de crédito."


def test_aviso_vazio_vira_none():
    assert limpar_aviso("  Ok, entendi ") is None
    assert limpar_aviso(None) is None


def test_tipo_so_titulo_guarda_motivo_tecnico_e_aviso():
    gravado = mensagem_do_erro("portal", "O Pan não mostrou as parcelas", "Atenção Serviço indisponível")

    assert gravado == "O Pan não mostrou as parcelas | Tela do banco: Serviço indisponível"


def test_tipo_dados_mostra_so_o_aviso_do_banco():
    assert mensagem_do_erro("dados", "O C6 não aceitou os dados", "Atenção CPF inválido Ok") == "CPF inválido"
    assert mensagem_do_erro("dados", "Informe a UF de licenciamento.", None) == "Informe a UF de licenciamento."
