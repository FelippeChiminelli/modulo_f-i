import os
import subprocess
from pathlib import Path

import pytest

os.environ.setdefault("SUPABASE_URL", "http://supabase.teste")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "chave-teste")
os.environ.setdefault("TUNEL_SSH_HOST", "tunel.teste")
os.environ.setdefault("TUNEL_SSH_HOST_FINGERPRINT", "SHA256:hostteste")
os.environ.setdefault("INTERNO_TOKEN", "token-interno-teste")


@pytest.fixture
def chave_ssh(tmp_path: Path) -> tuple[str, str]:
    """Gera uma chave ed25519 real e devolve (chave pública, fingerprint segundo o ssh-keygen)."""
    caminho = tmp_path / "id"
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "agente@teste", "-f", str(caminho)],
        check=True,
    )
    publica = caminho.with_suffix(".pub").read_text().strip()
    saida = subprocess.run(
        ["ssh-keygen", "-lf", str(caminho.with_suffix(".pub"))],
        check=True, capture_output=True, text=True,
    ).stdout
    return publica, saida.split()[1]
