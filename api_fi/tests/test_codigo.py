from app.simulacoes import codigo


def _repositorio_falso(monkeypatch, codigos, cancelada=False):
    chamadas = []
    fila = list(codigos)
    monkeypatch.setattr(codigo.repositorio, "aguardar_codigo", lambda sid, aviso: chamadas.append(("aguardar", aviso)) or True)
    monkeypatch.setattr(codigo.repositorio, "consumir_codigo", lambda sid: fila.pop(0) if fila else None)
    monkeypatch.setattr(codigo.repositorio, "retomar_processamento", lambda sid: chamadas.append(("retomar",)) or not cancelada)
    monkeypatch.setattr(codigo.time, "sleep", lambda s: None)
    return chamadas


def test_devolve_o_codigo_digitado_e_retoma(monkeypatch):
    chamadas = _repositorio_falso(monkeypatch, [None, None, "123456"])

    assert codigo.pedido_de_codigo("sim")("Código recusado") == "123456"
    assert chamadas == [("aguardar", "Código recusado"), ("retomar",)]


def test_cancelada_durante_a_espera_devolve_none(monkeypatch):
    _repositorio_falso(monkeypatch, [None, "123456"], cancelada=True)

    assert codigo.pedido_de_codigo("sim")(None) is None


def test_sem_codigo_ate_o_fim_devolve_none(monkeypatch):
    chamadas = _repositorio_falso(monkeypatch, [])
    relogio = iter(range(0, 1000, 60))
    monkeypatch.setattr(codigo.time, "monotonic", lambda: next(relogio))

    assert codigo.pedido_de_codigo("sim")(None) is None
    assert chamadas[-1] == ("retomar",)
