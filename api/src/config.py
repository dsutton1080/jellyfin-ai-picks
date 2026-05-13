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

    # Pipe-separated allowlist of studio names that should get auto-collections.
    # Set to "" to fall back to STUDIO_MIN_ITEMS-only filtering (any studio above
    # the threshold gets a collection — produces a lot of collections).
    studio_allowlist: str = (
        "Warner Bros. Pictures|Marvel Studios|Universal Pictures|"
        "20th Century Fox|20th Century Studios|Paramount Pictures|"
        "Columbia Pictures|Walt Disney Pictures|Walt Disney Animation Studios|"
        "Pixar|Lucasfilm Ltd.|DreamWorks Animation|DreamWorks Pictures|"
        "DC Films|Lionsgate|New Line Cinema|A24|Apple TV|HBO|Netflix"
    )
    studio_min_items: int = 5
    studio_collection_prefix: str = ""
    studio_art_dir: str = "/studio-art"

    @property
    def studio_allowlist_set(self) -> set[str]:
        return {s.strip() for s in self.studio_allowlist.split("|") if s.strip()}

    uptime_kuma_push_url: str = ""


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()  # type: ignore[call-arg]
    return _settings
