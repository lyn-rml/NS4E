"""Application settings, read once from the environment and the project's .env file.

Every value has one source: the .env file at the repository root (never committed).
The PG* names are PostgreSQL's standard variables, so psql reads the same file.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> parents[2] is the repository root, where .env lives.
# An absolute path means the app finds .env whatever folder it is started from.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Typed settings. Pydantic checks the types and refuses a missing value at startup."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        # .env also holds keys for other tools (e.g. NS4E_ADMIN_PASSWORD for the seed).
        extra="ignore",
    )

    # validation_alias: the field reads the exact variable name used by psql.
    db_host: str = Field(validation_alias="PGHOST")
    db_port: int = Field(validation_alias="PGPORT")
    db_name: str = Field(validation_alias="PGDATABASE")
    db_user: str = Field(validation_alias="PGUSER")
    db_password: str = Field(validation_alias="PGPASSWORD", repr=False)  # never printed in logs

    # Login. The secret signs the tokens: anyone who knows it can forge one,
    # so it is long (32+ characters), random, and only in .env.
    jwt_secret: str = Field(validation_alias="NS4E_JWT_SECRET", min_length=32, repr=False)
    access_token_minutes: int = 60
    login_code_minutes: int = 10      # mockup 3: "Il expire dans 10 minutes"
    login_code_max_attempts: int = 5  # same limit as the CHECK on login_code.attempts
    login_code_resend_seconds: int = 60

    # Machine account: the Java simulator cannot log in with an e-mail code, so it
    # sends this key instead. It opens ONLY GET /nodes/{id}/config (read-only).
    simulator_api_key: str = Field(validation_alias="NS4E_SIMULATOR_API_KEY", min_length=32, repr=False)

    # MQTT broker, used by the perception service with the backend's account
    # (mqtt/acl: may read .../data and .../ack, may write .../cmd).
    mqtt_host: str = Field(validation_alias="MQTT_HOST", default="localhost")
    mqtt_port: int = Field(validation_alias="MQTT_PORT", default=1883)
    mqtt_user: str = Field(validation_alias="MQTT_BACKEND_USER", default="ns4e-backend")
    mqtt_password: str = Field(validation_alias="MQTT_BACKEND_PASSWORD", default="", repr=False)

    # Outgoing mail. In development this is Mailpit, which keeps every message locally.
    smtp_host: str = Field(validation_alias="NS4E_SMTP_HOST")
    smtp_port: int = Field(validation_alias="NS4E_SMTP_PORT")
    mail_from: str = "NS4E <no-reply@ns4e.local>"


@lru_cache
def get_settings() -> Settings:
    """Return the settings, built only on the first call and reused afterwards."""
    return Settings()
