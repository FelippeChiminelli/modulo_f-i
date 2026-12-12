from app.robos.daycoval.parcelas import recusa_do_calculo


def test_recusa_tira_repeticao_e_valores():
    corpo = {
        "IsResponseOk": False,
        "ErrorMessage": ["Token inválido \ufffd Token inválido - VlVenda: 65196 - VlFinanciado: 52156,8"],
    }

    assert recusa_do_calculo(corpo) == "Token inválido"


def test_recusa_com_travessao():
    corpo = {"IsResponseOk": False, "ErrorMessage": ["Tabela indisponível – Tabela indisponível"]}

    assert recusa_do_calculo(corpo) == "Tabela indisponível"


def test_recusa_sem_mensagem():
    assert recusa_do_calculo({"IsResponseOk": False, "ErrorMessage": []}) == "erro sem descrição"


def test_calculo_ok_nao_e_recusa():
    assert recusa_do_calculo({"IsResponseOk": True, "ErrorMessage": []}) is None
    assert recusa_do_calculo({}) is None
