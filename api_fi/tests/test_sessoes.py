from app.robos import sessoes


def test_guarda_e_devolve_a_sessao_do_mesmo_login():
    chave = sessoes.chave("itau", " Vendedor@Loja ", "127.0.0.1:20000")
    sessoes.guardar(chave, {"cookies": [1]})
    assert sessoes.obter(sessoes.chave("itau", "vendedor@loja", "127.0.0.1:20000")) == {"cookies": [1]}
    sessoes.descartar(chave)
    assert sessoes.obter(chave) is None


def test_proxy_diferente_nao_reaproveita_a_sessao():
    chave = sessoes.chave("bv", "u", "127.0.0.1:20000")
    sessoes.guardar(chave, {"cookies": []})
    assert sessoes.obter(sessoes.chave("bv", "u", None)) is None
    sessoes.descartar(chave)


def test_sessao_vencida_e_descartada(monkeypatch):
    chave = sessoes.chave("santander", "u", None)
    sessoes.guardar(chave, {"cookies": []})
    agora = sessoes.time.monotonic()
    monkeypatch.setattr(sessoes.time, "monotonic", lambda: agora + sessoes.VALIDADE_SEGUNDOS + 1)
    assert sessoes.obter(chave) is None
