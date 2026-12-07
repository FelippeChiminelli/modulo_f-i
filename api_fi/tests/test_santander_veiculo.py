from app.robos.santander.veiculo import escolher_modelo

OPCOES = ["CRUZE HB Sport LT 1.8 16V FlexP. 5p Mec", "CRUZE HB Sport LT 1.8 16V FlexP. 5p Aut"]


def test_um_modelo_dispensa_escolha():
    assert escolher_modelo(["CRUZE HB Sport LT 1.8 16V FlexP. 5p Mec"], None) == 0


def test_varios_modelos_sem_versao_pedem_escolha():
    assert escolher_modelo(OPCOES, None) is None


def test_versao_escolhida_no_crm_casa_com_a_opcao():
    assert escolher_modelo(OPCOES, "CRUZE HB Sport LT 1.8 16V FlexP. 5p Aut") == 1


def test_versao_que_nao_existe_pede_escolha_de_novo():
    assert escolher_modelo(OPCOES, "Onix 1.0") is None
