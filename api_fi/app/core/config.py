from functools import lru_cache

from pydantic_settings import BaseSettings


class ConfigBase(BaseSettings):
    """O que a API e o worker de simulações têm em comum."""

    SUPABASE_URL: str
    SUPABASE_SERVICE_ROLE_KEY: str

    API_ENV: str = "production"

    @property
    def is_dev(self) -> bool:
        return self.API_ENV == "development"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class Settings(ConfigBase):
    """Configurações da API de F&I carregadas de variáveis de ambiente."""

    API_TITLE: str = "Aucta F&I"
    API_VERSION: str = "0.1.0"

    # Endereço público do gateway SSH ao qual os agentes se conectam.
    TUNEL_SSH_HOST: str
    TUNEL_SSH_PORTA: int = 2222
    TUNEL_SSH_USUARIO: str = "tunel"
    # Fingerprint da chave de host do gateway (formato SHA256:...), fixada pelo agente.
    TUNEL_SSH_HOST_FINGERPRINT: str

    # Token compartilhado com o gateway para consultar chaves autorizadas.
    INTERNO_TOKEN: str


class ConfigWorker(ConfigBase):
    """Worker que tira simulações da fila e roda os robôs dos bancos."""

    WORKER_CONCORRENCIA: int = 2
    WORKER_INTERVALO_SEGUNDOS: float = 2.0
    # "chrome" usa o Google Chrome instalado; o BV bloqueia o Chromium do Playwright sem janela.
    WORKER_CANAL_NAVEGADOR: str | None = "chrome"
    WORKER_NAVEGADOR_VISIVEL: bool = False
    # Prints de falha contêm dados do cliente; vazio desliga.
    WORKER_PASTA_CAPTURAS: str = ".capturas"
    # Os bancos bloqueiam IP de data center: em produção o robô só sai pelo computador da loja.
    # Em dev, false simula direto pela internet desta máquina.
    WORKER_EXIGIR_TUNEL: bool = True
    # Onde o gateway SSH expõe as portas dos túneis (mesma máquina/container do worker).
    WORKER_HOST_TUNEL: str = "127.0.0.1"


@lru_cache()
def get_config_base() -> ConfigBase:
    return ConfigBase()  # pyright: ignore[reportCallIssue]


@lru_cache()
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]


@lru_cache()
def get_config_worker() -> ConfigWorker:
    return ConfigWorker()  # pyright: ignore[reportCallIssue]
