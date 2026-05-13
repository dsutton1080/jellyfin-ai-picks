from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    jellyfin_url: str
    jellyfin_api_key: str
    jellyfin_user_id: str

    llm_base_url: str = "http://host.docker.internal:9080/v1"
    llm_model: str = "gemma4-e4b"
    llm_api_key: str = "sk-no-key-needed"
    llm_timeout_seconds: int = 180

    picks_count: int = 12
    safe_bet_ratio: float = 0.7
    candidate_pool_size: int = 60
    history_days: int = 60
    db_path: str = "/data/picks.db"

    collection_write_enabled: bool = False
    collection_name: str = "AI Picks for DeRon"

    uptime_kuma_push_url: str = ""


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()  # type: ignore[call-arg]
    return _settings
