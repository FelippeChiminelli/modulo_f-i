from app.robos.carbank.veiculo import modelo_da_descricao, versoes_da_placa

MODELOS = ["CROSSFOX", "FOX", "FUSCA", "GOL", "SPACEFOX"]


def test_modelo_e_o_inicio_da_descricao():
    assert modelo_da_descricao(MODELOS, "FOX ROCK IN RIO G2 1.6 VHT 8V 4p Basico") == 1
    assert modelo_da_descricao(MODELOS, "SPACEFOX TREND 1.6") == 4
    assert modelo_da_descricao(MODELOS, "POLO 1.0") is None


def test_versoes_filtradas_pelas_descricoes_da_placa():
    textos = [
        "FOX (BlackFox I-Trend) G2 1.0 TEC 4p (Completo)",
        "FOX ROCK IN RIO G2 1.6 VHT 8V 4p (Basico)",
        "FOX (Rock in Rio) G2 1.6 VHT 8V 4p (Completo)",
    ]
    descricoes = ["FOX ROCK IN RIO G2 1.6 VHT 8V 4p Basico", "FOX ROCK IN RIO G2 1.6 VHT 8V 4p Completo"]

    assert versoes_da_placa(textos, descricoes) == [1, 2]
    assert versoes_da_placa(textos, ["OUTRO CARRO"]) == [0, 1, 2]
