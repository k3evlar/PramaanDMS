"""Application settings, read from environment variables (prefix PRAMAAN_).

Values come from the environment only, normally from the git-ignored `.env` file that
`tools/setup_env.py` generates. Nothing secret is hard-coded. Secrets are pydantic
SecretStr values, so they never appear in logs, reprs or error messages.

Startup fails with a clear message (listing variable names, never values) when a value is
missing, malformed, or a weak placeholder such as "change-me".
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Values that must never reach a running system. `.env.example` uses "change-me".
WEAK_SECRETS = {"", "change-me", "changeme", "password", "admin", "secret", "test", "pramaan"}
MIN_SECRET_LENGTH = 16


def _check_secret(value: SecretStr, name: str) -> SecretStr:
    raw = value.get_secret_value()
    if raw.strip().lower() in WEAK_SECRETS or len(raw) < MIN_SECRET_LENGTH:
        raise ValueError(f"{name} is a placeholder or shorter than {MIN_SECRET_LENGTH} characters; "
                         "run tools/setup_env.py to generate real values")
    return value


def _check_url_password(value: SecretStr, name: str) -> SecretStr:
    """Connection URLs carry a password; reject URLs whose password is a placeholder."""
    raw = value.get_secret_value()
    if "change-me" in raw:
        raise ValueError(f"{name} still contains the placeholder 'change-me'; run tools/setup_env.py")
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PRAMAAN_", extra="ignore", frozen=True)

    env: Literal["dev", "test", "demo"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    expose_api_docs: bool = Field(False, description="Serve /docs and /openapi.json (ASVS V13.4.5)")
    build_commit: str = Field("unknown", pattern=r"^[0-9a-zA-Z._-]{1,64}$")

    # Runtime database URL uses the least-privilege app role (threat T16).
    database_url: SecretStr
    # Migrations run as the schema owner in the one-shot migrate container only.
    migration_database_url: SecretStr | None = None
    valkey_url: SecretStr
    s3_endpoint: AnyHttpUrl
    s3_access_key: SecretStr
    s3_secret_key: SecretStr
    openbao_addr: AnyHttpUrl
    openbao_token: SecretStr
    clamav_host: str = Field("clamav", pattern=r"^[A-Za-z0-9.-]{1,253}$")
    clamav_port: int = Field(3310, ge=1, le=65535)
    health_timeout_seconds: float = Field(2.0, gt=0, le=10)

    # Evidence intake (Phase 5). Limits from REQUIREMENTS.md NFR-06 and section 4.4.
    s3_bucket: str = Field("pramaan-originals", pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    retention_days: int = Field(3650, ge=1, le=36500, description="Object Lock compliance retention for originals")
    max_upload_bytes: int = Field(25 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    max_pages: int = Field(30, ge=1, le=500)
    max_image_pixels: int = Field(40_000_000, ge=1_000_000, le=200_000_000)
    # OCR (Phase 6). The derived bucket holds only cleaned images rebuildable from the originals.
    derived_bucket: str = Field("pramaan-derived", pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    ocr_engine: str = Field("ppocrv5_mobile", pattern=r"^(tesseract|ppocrv5_mobile)$",
                            description="Engine for OCR jobs, chosen by the Phase 6 benchmark (docs/OCR_BENCHMARK.md)")
    # Key for the HMAC field fingerprints (Phase 7, LEGAL_HASH_SPEC.md section 6). Only the
    # worker gets it; the API never fingerprints. Moves to OpenBao in Phase 18 (D57).
    field_hmac_key: SecretStr | None = None
    # The full Legal Hash (Phase 15): folder of the model files, checked against the signed registry
    # (app/legalhash/model_registry.json). Unset: verify uses the Phase 8 field rules only.
    legalhash_model_dir: str | None = Field(None, pattern=r"^/[A-Za-z0-9._/-]{1,200}$")
    # Ed25519 key (derived from this secret) that signs fingerprint records v2. Worker only; moves to
    # OpenBao in Phase 18.
    record_signing_key: SecretStr | None = None
    # Header identity (D82). Since Phase 16 it is for automated tests only: the stack signs users in
    # with a password and a second factor. Refused outside the dev and test environments.
    dev_identity: bool = False

    # Sign-in (Phase 16, ASVS V6 and V7). The server secret encrypts the stored TOTP secrets; it
    # moves to OpenBao in Phase 18. Unset: the sign-in endpoints answer 503.
    auth_secret_key: SecretStr | None = None
    session_idle_minutes: int = Field(15, ge=1, le=120, description="A session ends after this long without a request")
    session_absolute_hours: int = Field(8, ge=1, le=24, description="A session ends this long after sign-in, used or not")
    lockout_threshold: int = Field(5, ge=3, le=20, description="Wrong passwords or codes in a row before a lock")
    lockout_minutes: int = Field(15, ge=1, le=1440)
    # Secure cookies are sent only over HTTPS (browsers also accept them on http://localhost and
    # http://127.0.0.1). The phone overlay on a Wi-Fi address over plain HTTP sets this false.
    session_cookie_secure: bool = True
    # Two-person approvals (Phase 17): a request must be decided and carried out within this time.
    approval_hours: int = Field(24, ge=1, le=168)

    @field_validator("s3_secret_key", "openbao_token")
    @classmethod
    def _strong_secret(cls, v: SecretStr, info) -> SecretStr:  # type: ignore[no-untyped-def]
        return _check_secret(v, f"PRAMAAN_{info.field_name.upper()}")

    @field_validator("record_signing_key")
    @classmethod
    def _record_key(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None:
            return v
        _check_secret(v, "PRAMAAN_RECORD_SIGNING_KEY")
        if len(v.get_secret_value()) < 32:
            raise ValueError("PRAMAAN_RECORD_SIGNING_KEY must be at least 32 characters (run tools/setup_env.py)")
        return v

    @field_validator("auth_secret_key")
    @classmethod
    def _auth_key(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None:
            return v
        _check_secret(v, "PRAMAAN_AUTH_SECRET_KEY")
        if len(v.get_secret_value()) < 32:
            raise ValueError("PRAMAAN_AUTH_SECRET_KEY must be at least 32 characters (run tools/setup_env.py)")
        return v

    @field_validator("field_hmac_key")
    @classmethod
    def _field_key(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None:
            return v
        _check_secret(v, "PRAMAAN_FIELD_HMAC_KEY")
        if len(v.get_secret_value()) < 32:
            raise ValueError("PRAMAAN_FIELD_HMAC_KEY must be at least 32 characters (run tools/setup_env.py)")
        return v

    def field_key(self) -> bytes | None:
        return self.field_hmac_key.get_secret_value().encode() if self.field_hmac_key else None

    @field_validator("database_url", "valkey_url", "migration_database_url")
    @classmethod
    def _no_placeholder_in_url(cls, v: SecretStr | None, info) -> SecretStr | None:  # type: ignore[no-untyped-def]
        if v is None:
            return v
        return _check_url_password(v, f"PRAMAAN_{info.field_name.upper()}")

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def _postgres_url(cls, v: SecretStr | None, info) -> SecretStr | None:  # type: ignore[no-untyped-def]
        if v is not None and not v.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError(f"PRAMAAN_{info.field_name.upper()} must start with postgresql+psycopg://")
        return v

    @field_validator("valkey_url")
    @classmethod
    def _valkey_url(cls, v: SecretStr) -> SecretStr:
        if not v.get_secret_value().startswith(("redis://", "rediss://")):
            raise ValueError("PRAMAAN_VALKEY_URL must start with redis:// or rediss:// (Valkey speaks the same protocol)")
        return v


    @model_validator(mode="after")
    def _dev_identity_only_in_dev(self) -> "Settings":
        if self.dev_identity and self.env not in ("dev", "test"):
            raise ValueError("PRAMAAN_DEV_IDENTITY may only be true when PRAMAAN_ENV is dev or test")
        return self


class ConfigError(RuntimeError):
    """Raised with a readable message when the environment is not configured correctly."""


def load_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as e:
        problems = []
        for err in e.errors():
            field = ".".join(str(p) for p in err["loc"]) or "settings"
            # Never echo input values: they may be secrets.
            problems.append(f"PRAMAAN_{field.upper()}: {err['msg']}")
        raise ConfigError("Invalid configuration:\n  " + "\n  ".join(problems)) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
