from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "mysql+asyncmy://xuanji:dev-only@127.0.0.1:3306/xuanji?charset=utf8mb4"
    environment: str = "development"
    web_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    cookie_secure: bool = False
    session_days: int = Field(default=14, ge=1, le=30)
    db_pool_size: int = Field(default=4, ge=1, le=12)
    development_admin_password: SecretStr | None = None
    production_admin_account_id: UUID | None = None
    content_editor_account_ids: tuple[UUID, ...] = ()
    community_reviewer_ids: tuple[UUID, ...] = ()
    community_matching_enabled: bool | None = None
    benefit_trial_enabled: bool = True
    star_checkin_enabled: bool = True
    star_invite_enabled: bool = True
    commerce_catalog_enabled: bool | None = None
    commerce_benefits_enabled: bool = True
    commerce_demo_enabled: bool = False
    commerce_demo_account_ids: tuple[UUID, ...] = ()
    participation_excluded_account_ids: tuple[UUID, ...] = ()
    participation_min_accounts: int = Field(default=5, ge=2)

    auth_code_secret: SecretStr | None = None
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_sender: str = ""
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_security: Literal["starttls", "tls", "plain"] = "starttls"
    wechat_app_id: str = ""
    wechat_app_secret: SecretStr | None = None
    wechat_virtual_pay_enabled: bool = False
    wechat_virtual_pay_ios_enabled: bool = False
    wechat_virtual_pay_offer_id: str = Field(default="", max_length=64)
    wechat_virtual_pay_app_key: SecretStr | None = None
    wechat_virtual_pay_product_id: str = Field(default="", max_length=64)
    wechat_virtual_pay_price_fen: int = Field(default=0, ge=0)
    wechat_push_token: SecretStr | None = None
    wechat_push_encoding_aes_key: SecretStr | None = None

    ai_provider: Literal["openai", "deepseek"] = "openai"
    ai_base_url: str | None = None
    ai_api_key: SecretStr | None = None
    ai_model: str = ""
    ai_embedding_model: str = ""
    ai_timeout_seconds: int = Field(default=35, ge=5, le=90)
    ai_max_concurrent: int = Field(default=2, ge=1, le=4)

    @property
    def commerce_catalog_available(self) -> bool:
        if self.commerce_catalog_enabled is None:
            return self.environment == "development"
        return self.commerce_catalog_enabled

    @property
    def matching_available(self) -> bool:
        if self.community_matching_enabled is None:
            return self.environment == "development"
        return self.community_matching_enabled

    @property
    def development_admin_enabled(self) -> bool:
        password = self.development_admin_password
        return (
            self.environment == "development"
            and password is not None
            and MIN_PASSWORD_LENGTH <= len(password.get_secret_value()) <= MAX_PASSWORD_LENGTH
        )

    @property
    def ai_enabled(self) -> bool:
        return bool(self.ai_model and self.ai_api_key and self.ai_api_key.get_secret_value())

    @property
    def email_codes_enabled(self) -> bool:
        return bool(
            self.smtp_host
            and self.smtp_sender
            and self.auth_code_secret
            and len(self.auth_code_secret.get_secret_value()) >= 32
            and (not self.smtp_username or self.smtp_password)
        )

    @property
    def wechat_login_enabled(self) -> bool:
        return bool(
            self.wechat_app_id
            and self.wechat_app_secret
            and self.wechat_app_secret.get_secret_value()
        )

    @property
    def wechat_payment_configured(self) -> bool:
        return bool(
            self.wechat_login_enabled
            and self.wechat_virtual_pay_offer_id.strip()
            and self.wechat_virtual_pay_product_id.strip()
            and self.wechat_virtual_pay_price_fen
            and self.wechat_virtual_pay_app_key
            and self.wechat_virtual_pay_app_key.get_secret_value().strip()
        )

    @property
    def model_base_url(self) -> str:
        if self.ai_base_url:
            return self.ai_base_url
        if self.ai_provider == "deepseek":
            return "https://api.deepseek.com"
        return "https://api.openai.com/v1"

    @model_validator(mode="after")
    def require_secure_production(self) -> "Settings":
        if self.environment == "production":
            if not self.cookie_secure:
                raise ValueError("Production requires Secure session cookies.")
            if any(not origin.startswith("https://") for origin in self.web_origins):
                raise ValueError("Production origins must use HTTPS.")
            if self.smtp_host and self.smtp_security == "plain":
                raise ValueError("Production SMTP requires TLS.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
