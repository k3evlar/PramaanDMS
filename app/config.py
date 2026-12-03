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
    # Phase 18: each service reads its own limited OpenBao token from a file that the openbao-init
    # job writes (docker/secrets/openbao/). A token in the environment is for tests only.
    openbao_token: SecretStr | None = None
    openbao_token_file: str | None = Field(None, pattern=r"^/[A-Za-z0-9._/-]{1,200}$")
    # Named secrets this service loads from OpenBao at start (comma list of: auth_secret,
    # field_hmac, record_signing). Each fills its setting below only when that setting is unset.
    openbao_secrets: str = Field("", pattern=r"^[a-z_,]{0,100}$")
    # Encrypt every stored file (originals, verify copies, cleaned page images) with a data key wrapped
    # by the KEK in OpenBao (Phase 18). The stack sets it true; tests that look at stored bytes leave it off.
    encrypt_at_rest: bool = False
    # Accept plain content rows written before Phase 18 while encryption is on (migrated deployments
    # only; the reset dev stack has none). Off: such a row is refused as tampering.
    allow_plain_content_rows: bool = False
    clamav_host: str = Field("clamav", pattern=r"^[A-Za-z0-9.-]{1,253}$")
    clamav_port: int = Field(3310, ge=1, le=65535)
    health_timeout_seconds: float = Field(2.0, gt=0, le=10)
    # Virus scan before intake (Phase 22, app/evidence/scan.py). Required by default: when clamd cannot be
    # reached the upload is refused (503). false is for tests and offline development only.
    clamav_required: bool = True
    clamav_timeout_seconds: float = Field(30.0, gt=0, le=300)
    # Infected files are kept, encrypted, in their own locked bucket for this many days, never with evidence.
    quarantine_bucket: str = Field("pramaan-quarantine", pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    quarantine_retention_days: int = Field(30, ge=1, le=3650)
    # Proxies whose X-Forwarded-For / X-Real-IP the API believes (comma list of addresses or networks).
    # The default is private ranges: the compose "web" network that nginx sits on. Any other peer is used as is.
    trusted_proxies: str = Field("127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16", pattern=r"^[0-9a-fA-F.:/, ]{0,300}$")

    # Evidence intake (Phase 5). Limits from REQUIREMENTS.md NFR-06 and section 4.4.
    s3_bucket: str = Field("pramaan-originals", pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    retention_days: int = Field(3650, ge=1, le=36500, description="Object Lock compliance retention for originals")
    max_upload_bytes: int = Field(25 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    max_pages: int = Field(30, ge=1, le=500)
    max_image_pixels: int = Field(40_000_000, ge=1_000_000, le=200_000_000)
    # Total size of all decompressed PDF streams (NFR-06, Phase 22, M4 fix). The guard stops counting at this size
    # and refuses the PDF; it can only measure the filters listed in app/evidence/filetypes.py, and refuses the rest.
    max_pdf_page_pixels: int = Field(40_000_000, ge=1_000_000, le=200_000_000, description="One PDF page rendered at 300 dpi")
    max_pdf_decoded_bytes: int = Field(200 * 1024 * 1024, ge=1024 * 1024, le=2 * 1024 ** 3)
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
    # Seals (Phase 19). seal_at_intake: sign every new document version with the OpenBao key
    # `pramaan-seal` before it is saved (the upload fails if signing fails). The worker asks the TSA
    # for a time-stamp token. The default TSA is the local test container (docker-compose.yml); it is
    # not a trusted authority and the label says so. tsa_cert_dir holds tsa.pem (the TSA certificate)
    # and ca.pem (its root): certificates only, never the TSA key.
    seal_at_intake: bool = False
    tsa_url: str = Field("http://tsa:3161/", pattern=r"^https?://[A-Za-z0-9./:_-]{1,200}$")
    tsa_label: str = Field("local test TSA, not a trusted authority", min_length=3, max_length=120)
    tsa_cert_dir: str | None = Field(None, min_length=1, max_length=300)
    # Transparency log (Phase 20). ledger_enabled: the worker runs the sequencer, the checker and the
    # daily export (Celery beat inside the worker). Needs the worker's OpenBao token for `pramaan-ledger`.
    # The sequencer takes events up to the highest id the previous run saw (ids can commit out of order): no clock window.
    # ledger_stall_minutes: the checker alerts when events wait, or signing fails, for longer than this.
    # ledger_export_dir: where the daily signed tree head files go (a host folder mounted into the worker).
    ledger_enabled: bool = False
    ledger_stall_minutes: float = Field(10.0, ge=1, le=1440)
    ledger_sequence_seconds: int = Field(10, ge=2, le=3600)
    ledger_check_minutes: int = Field(5, ge=1, le=1440)
    ledger_export_dir: str | None = Field(None, pattern=r"^/[A-Za-z0-9._/-]{1,200}$")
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
    # Public check page (Phase 23): the largest upload (a phone photo or a PDF), the checks one address may start
    # in a minute, the checks waiting at once (a busy server answers "try again later"), and how long an upload
    # waits for the worker before it is dropped. The file is deleted when the check ends.
    public_max_upload_bytes: int = Field(10 * 1024 * 1024, ge=1024, le=25 * 1024 * 1024)
    public_checks_per_minute: int = Field(6, ge=1, le=600)
    public_pending_max: int = Field(25, ge=1, le=1000)
    public_scratch_minutes: int = Field(15, ge=1, le=240)
    # Periodic re-check of stored originals (Phase 24): the worker re-runs the live check (hash and seal) of a bounded
    # batch of versions every hour, oldest check first, skipping any checked within `integrity_recheck_hours`, so a
    # tamper window does not stay wide for a document nobody opens. Needs the worker's OpenBao token for the seal keys.
    integrity_recheck_enabled: bool = False
    integrity_recheck_batch: int = Field(25, ge=1, le=1000)
    integrity_recheck_hours: float = Field(24.0, ge=0, le=720)
    # Reports (Phase 26): one person may make this many new reports (forensic or Section 63) in an hour. Asking for a
    # report that exists already does not count. Over the limit the answer is 429.
    reports_per_hour: int = Field(30, ge=1, le=10000)
    # Backdating checks (Phase 25): a document dated more than this many days before it was sealed gets a low flag.
    backdating_max_days: int = Field(365, ge=1, le=36500)
    # Two-person approvals (Phase 17): a request must be decided and carried out within this time.
    approval_hours: int = Field(24, ge=1, le=168)

    @field_validator("s3_secret_key", "openbao_token")
    @classmethod
    def _strong_secret(cls, v: SecretStr | None, info) -> SecretStr | None:  # type: ignore[no-untyped-def]
        if v is None:
            return v
        return _check_secret(v, f"PRAMAAN_{info.field_name.upper()}")

    def bao_token(self) -> str | None:
        """This service's OpenBao token: from the token file (the stack) or the setting (tests)."""
        if self.openbao_token_file:
            from pathlib import Path

            try:
                return Path(self.openbao_token_file).read_text(encoding="utf-8").strip() or None
            except OSError:
                return None
        return self.openbao_token.get_secret_value() if self.openbao_token else None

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


SECRET_SETTINGS = {"auth_secret": "auth_secret_key", "field_hmac": "field_hmac_key", "record_signing": "record_signing_key"}


def with_openbao_secrets(s: Settings, key_service=None) -> Settings:  # type: ignore[no-untyped-def]
    """Fill the key settings named in PRAMAAN_OPENBAO_SECRETS from OpenBao's KV store (Phase 18).
    Keys then live only in OpenBao, not in .env or compose. Fails closed when OpenBao does not answer."""
    names = [n for n in s.openbao_secrets.split(",") if n]
    missing = [n for n in names if n in SECRET_SETTINGS and getattr(s, SECRET_SETTINGS[n]) is None]
    if not missing:
        return s
    if key_service is None:
        from .crypto.keys import OpenBaoKeyService

        token = s.bao_token()
        if not token:
            raise ConfigError("PRAMAAN_OPENBAO_TOKEN_FILE is unset or unreadable; run the openbao-init service")
        key_service = OpenBaoKeyService(str(s.openbao_addr), token, timeout=s.health_timeout_seconds * 3)
    try:
        values = {SECRET_SETTINGS[n]: SecretStr(key_service.secret(n)) for n in missing}
    except Exception as e:  # noqa: BLE001 - the message names the secret, never its value
        raise ConfigError(f"could not read {', '.join(missing)} from OpenBao ({type(e).__name__})") from None
    return s.model_copy(update=values)


def load_settings() -> Settings:
    try:
        return with_openbao_secrets(Settings())  # type: ignore[call-arg]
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
