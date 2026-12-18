"""Service settings read from the environment. The region has no default (plan A5)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GETAUDITS_", extra="ignore")

    database_url: str
    region: str
    cognito_issuer: str
    cognito_client_id: str
    jwks_url: str
    log_level: str = "INFO"
