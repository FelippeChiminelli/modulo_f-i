import os

from app.simulacoes import capturas


class _Balde:
    def __init__(self):
        self.enviados = []
        self.removidos = []

    def upload(self, caminho, arquivo, file_options=None):
        self.enviados.append((caminho, arquivo, file_options))

    def remove(self, caminhos):
        self.removidos.extend(caminhos)


def _cliente(balde):
    return type("Cliente", (), {"storage": type("S", (), {"from_": lambda self, nome: balde})()})()


def test_sem_pasta_configurada_usa_o_temporario(tmp_path, monkeypatch):
    monkeypatch.setattr(capturas.tempfile, "gettempdir", lambda: str(tmp_path))
    assert capturas.pasta_da_simulacao("", "sim") == tmp_path / "fi-capturas" / "sim"


def test_sem_print_nao_envia_e_apaga_a_pasta(tmp_path, monkeypatch):
    balde = _Balde()
    monkeypatch.setattr(capturas, "get_supabase", lambda: _cliente(balde))
    (tmp_path / "tela.html").write_text("<html>")
    assert capturas.publicar(tmp_path, "emp", "sim") is None
    assert balde.enviados == []
    assert not tmp_path.exists()


def test_envia_o_print_mais_recente_e_apaga_a_pasta(tmp_path, monkeypatch):
    balde = _Balde()
    monkeypatch.setattr(capturas, "get_supabase", lambda: _cliente(balde))
    velho = tmp_path / "a.png"
    novo = tmp_path / "b.png"
    velho.write_bytes(b"velho")
    novo.write_bytes(b"novo")
    os.utime(velho, (1, 1))
    assert capturas.publicar(tmp_path, "emp", "sim") == "emp/sim.png"
    assert balde.enviados == [("emp/sim.png", b"novo", {"content-type": "image/png", "upsert": "true"})]
    assert not tmp_path.exists()


def test_falha_no_envio_nao_interrompe_e_apaga_a_pasta(tmp_path, monkeypatch):
    class _Quebrado(_Balde):
        def upload(self, caminho, arquivo, file_options=None):
            raise RuntimeError("storage fora")

    monkeypatch.setattr(capturas, "get_supabase", lambda: _cliente(_Quebrado()))
    (tmp_path / "a.png").write_bytes(b"print")
    assert capturas.publicar(tmp_path, "emp", "sim") is None
    assert not tmp_path.exists()


def test_sem_empresa_nao_envia(tmp_path, monkeypatch):
    balde = _Balde()
    monkeypatch.setattr(capturas, "get_supabase", lambda: _cliente(balde))
    (tmp_path / "a.png").write_bytes(b"print")
    assert capturas.publicar(tmp_path, None, "sim") is None
    assert balde.enviados == []
