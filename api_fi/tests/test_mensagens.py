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


def test_limpa_botoes_da_analise_pendente_do_omni():
    texto = (
        "Análise pendente A análise do cliente ainda não foi concluída. "
        "Por favor, tente novamente. Tentar novamente Cancelar"
    )

    assert limpar_aviso(texto) == (
        "Análise pendente A análise do cliente ainda não foi concluída. Por favor, tente novamente."
    )


def test_limpa_botoes_do_celular_em_uso_do_c6():
    texto = (
        "Número de celular em uso O número de celular inserido já foi utilizado por outro CPF. "
        "Tem certeza que quer continuar? ALTERAR NÚMERO CONTINUAR"
    )

    assert limpar_aviso(texto).endswith("continuar?")


def test_remove_titulo_repetido():
    texto = "Cliente não elegível Cliente não elegível para simulação de crédito. Ir pra home"

    assert limpar_aviso(texto) == "Cliente não elegível para simulação de crédito."


def test_aviso_vazio_vira_none():
    assert limpar_aviso("  Ok, entendi ") is None
    assert limpar_aviso(None) is None


def test_guarda_a_orientacao_e_o_aviso_do_banco():
    gravado = mensagem_do_erro("O Pan não mostrou as parcelas", "Atenção Serviço indisponível")

    assert gravado == "O Pan não mostrou as parcelas | Tela do banco: Serviço indisponível"


def test_sem_aviso_ou_aviso_repetido_fica_so_a_orientacao():
    assert mensagem_do_erro("Informe a UF de licenciamento.", None) == "Informe a UF de licenciamento."
    assert mensagem_do_erro("O Itaú recusou: CPF inválido", "CPF inválido") == "O Itaú recusou: CPF inválido"
