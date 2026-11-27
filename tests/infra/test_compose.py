"""Static checks of docker-compose.yml and the Dockerfiles.

These run without Docker. They prove the stack is described safely (pinned images, health
checks, no default secrets, internal networks, hardened app containers). Whether the
containers actually become healthy is checked with Docker (see PROGRESS.md, Phase 3).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
SERVICES = COMPOSE["services"]
LONG_RUNNING = ["frontend", "api", "worker", "postgres", "seaweedfs", "valkey", "openbao", "clamav", "tsa"]
APP_SERVICES = ["api", "worker", "frontend"]
ONE_SHOT = ["migrate", "storage-init", "openbao-init"]
BACKING = ["postgres", "valkey", "seaweedfs"]
ENV_EXAMPLE = {line.split("=", 1)[0] for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
               if line and not line.startswith("#") and "=" in line}


def test_exactly_the_planned_services() -> None:
    assert set(SERVICES) == set(LONG_RUNNING) | set(ONE_SHOT)
    assert len(LONG_RUNNING) == 9


@pytest.mark.parametrize("name", LONG_RUNNING)
def test_every_long_running_service_has_a_health_check(name: str) -> None:
    hc = SERVICES[name].get("healthcheck")
    assert hc and hc.get("test"), name
    assert SERVICES[name].get("restart") == "unless-stopped"


@pytest.mark.parametrize("name", [n for n in SERVICES if "image" in SERVICES[n] and "build" not in SERVICES[n] and n not in APP_SERVICES + ONE_SHOT])
def test_third_party_images_are_pinned(name: str) -> None:
    image = SERVICES[name]["image"]
    repo, _, tag = image.rpartition(":")
    assert repo and tag and tag != "latest" and re.search(r"\d+\.\d+", tag), image


@pytest.mark.parametrize("dockerfile", ["docker/api.Dockerfile", "frontend/Dockerfile"])
def test_dockerfile_base_images_are_pinned(dockerfile: str) -> None:
    text = (ROOT / dockerfile).read_text(encoding="utf-8")
    froms = re.findall(r"^FROM\s+(\S+)", text, re.M)
    stages = set(re.findall(r"^FROM\s+\S+\s+AS\s+(\S+)", text, re.M | re.I))
    assert froms
    for f in froms:
        if f in stages:
            continue  # an earlier build stage of this file, not an image
        assert re.search(r":\d+\.\d+\.\d+", f), f


def test_api_image_runs_as_non_root() -> None:
    text = (ROOT / "docker/api.Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^USER\s+pramaan\s*$", text, re.M)
    assert "nginx-unprivileged" in (ROOT / "frontend/Dockerfile").read_text(encoding="utf-8")


def test_only_the_frontend_publishes_a_port_on_localhost_by_default() -> None:
    published = {n for n, s in SERVICES.items() if s.get("ports")}
    assert published == {"frontend"}
    assert SERVICES["frontend"]["ports"] == ["${PRAMAAN_HTTP_BIND:-127.0.0.1}:${PRAMAAN_HTTPS_PORT:-8443}:8443",
                                             "${PRAMAAN_HTTP_BIND:-127.0.0.1}:${PRAMAAN_HTTP_PORT:-8080}:8080"]


def test_backing_services_have_no_internet() -> None:
    assert COMPOSE["networks"]["backend"]["internal"] is True
    for name in BACKING:
        assert SERVICES[name]["networks"] == ["backend"], name
    assert "egress" in SERVICES["clamav"]["networks"]  # signature downloads only
    assert "egress" not in SERVICES["api"]["networks"] and "egress" not in SERVICES["worker"]["networks"]


@pytest.mark.parametrize("name", APP_SERVICES)
def test_app_containers_are_hardened(name: str) -> None:
    s = SERVICES[name]
    assert s["read_only"] is True and s["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in s["security_opt"]


def test_every_variable_is_in_env_example_and_secrets_are_required() -> None:
    lines = (ROOT / "docker-compose.yml").read_text(encoding="utf-8").splitlines()
    text = "\n".join(line for line in lines if not line.lstrip().startswith("#"))  # skip comments
    refs = re.findall(r"\$\{([A-Z0-9_]+)(:[-?][^}]*)?\}", text)
    assert refs
    for name, modifier in refs:
        assert name in ENV_EXAMPLE, f"{name} missing from .env.example"
        if re.search(r"PASSWORD|TOKEN|SECRET|ACCESS_KEY", name):
            assert modifier.startswith(":?"), f"{name} must be required (${{VAR:?...}})"


def test_no_literal_secrets_in_compose() -> None:
    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k, v
                yield from walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from walk(v)
    for key, value in walk(COMPOSE):
        # A token file path and the list of secret names are not secrets (Phase 18).
        if key in ("PRAMAAN_OPENBAO_TOKEN_FILE", "PRAMAAN_OPENBAO_SECRETS"):
            continue
        if isinstance(key, str) and re.search(r"PASSWORD|TOKEN|SECRET", key) and isinstance(value, str):
            assert "${" in value, f"{key} has a literal value"


def test_startup_order_and_migrations() -> None:
    assert SERVICES["migrate"]["command"] == ["alembic", "upgrade", "head"]
    assert SERVICES["migrate"]["restart"] == "no"
    assert SERVICES["api"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    for dep in BACKING:
        assert SERVICES["api"]["depends_on"][dep]["condition"] == "service_healthy"
    # Phase 18: the app services start only after OpenBao is unsealed and their tokens are issued.
    for name in ("api", "worker"):
        assert SERVICES[name]["depends_on"]["openbao-init"]["condition"] == "service_completed_successfully"
    assert SERVICES["openbao-init"]["depends_on"]["openbao"]["condition"] == "service_healthy"
    # The app connects as the least-privilege role; only migrate knows the owner password.
    assert "pramaan_app:" in SERVICES["api"]["environment"]["PRAMAAN_DATABASE_URL"]
    assert "pramaan_owner:" in SERVICES["migrate"]["environment"]["PRAMAAN_MIGRATION_DATABASE_URL"]
    assert "PRAMAAN_MIGRATION_DATABASE_URL" not in SERVICES["api"]["environment"]


def test_worker_uses_the_json_only_celery_app() -> None:
    assert SERVICES["worker"]["command"][:3] == ["celery", "-A", "app.worker.celery_app"]


def test_nginx_hides_detailed_health_and_version() -> None:
    conf = (ROOT / "frontend/nginx.conf").read_text(encoding="utf-8")
    assert "server_tokens off;" in conf
    assert re.search(r"location = /api/health \{\s*return 404;", conf)
    assert "proxy_pass http://api:8000/;" in conf


def test_dockerignore_keeps_secrets_and_git_out_of_images() -> None:
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for entry in (".git", ".env", "docker/secrets", ".venv", ".tools"):
        assert entry in lines, entry


def test_gitignore_keeps_local_secrets_and_tools_out_of_git() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for entry in (".env", "docker/secrets/", ".tools/", "frontend/node_modules/", ".venv/"):
        assert entry in lines, entry


def test_storage_init_runs_before_the_api_with_admin_keys_only() -> None:
    si = SERVICES["storage-init"]
    assert si["command"] == ["python", "-m", "app.evidence.storage_init"] and si["restart"] == "no"
    assert si["depends_on"]["seaweedfs"]["condition"] == "service_healthy"
    assert SERVICES["api"]["depends_on"]["storage-init"]["condition"] == "service_completed_successfully"
    assert "PRAMAAN_S3_ADMIN_SECRET_KEY" in si["environment"]
    # The runtime services never see the admin identity.
    for name in ("api", "worker"):
        assert not any("ADMIN" in k or "ADMIN" in str(v) for k, v in SERVICES[name]["environment"].items()), name
    assert si["read_only"] is True and si["cap_drop"] == ["ALL"] and si["networks"] == ["backend"]


def test_dev_identity_is_off_in_the_stack_and_sign_in_is_configured() -> None:
    """Phase 16: the header identity is for automated tests only (D136); the stack signs users in."""
    api = SERVICES["api"]["environment"]
    assert api["PRAMAAN_DEV_IDENTITY"] == "false"
    assert SERVICES["worker"]["environment"]["PRAMAAN_DEV_IDENTITY"] == "false"
    assert api["PRAMAAN_OPENBAO_SECRETS"] == "auth_secret"  # the sign-in secret comes from OpenBao (Phase 18)
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "PRAMAAN_DEV_IDENTITY" not in env
    phone = (ROOT / "docker/compose.phone.yml").read_text(encoding="utf-8")
    assert "PRAMAAN_DEV_IDENTITY" not in phone


KEY_SETTINGS = ("PRAMAAN_AUTH_SECRET_KEY", "PRAMAAN_FIELD_HMAC_KEY", "PRAMAAN_RECORD_SIGNING_KEY", "PRAMAAN_OPENBAO_TOKEN")


def test_no_keys_in_env_files_or_compose_only_the_openbao_bootstrap() -> None:
    """Phase 18 exit criterion: keys live in OpenBao; .env and compose name none of them."""
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    compose_text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    for key in KEY_SETTINGS:
        assert not re.search(rf"^{key}=", env, re.M), key
        assert f"{key}:" not in compose_text and f"${{{key}" not in compose_text, key
    assert SERVICES["api"]["environment"]["PRAMAAN_OPENBAO_SECRETS"] == "auth_secret"
    assert SERVICES["worker"]["environment"]["PRAMAAN_OPENBAO_SECRETS"] == "field_hmac,record_signing"


def test_openbao_runs_as_a_real_server_with_its_data_on_disk() -> None:
    bao = SERVICES["openbao"]
    assert bao["command"] == ["server"] and "BAO_DEV_ROOT_TOKEN_ID" not in bao.get("environment", {})
    assert "baodata:/openbao/file" in bao["volumes"] and "baologs:/openbao/logs" in bao["volumes"]
    assert {"baodata", "baologs"} <= set(COMPOSE["volumes"])
    conf = (ROOT / "docker/openbao/pramaan.hcl").read_text(encoding="utf-8")
    assert 'storage "raft"' in conf and 'audit "file"' in conf and "tls_disable" in conf
    assert bao["read_only"] is True and bao["cap_drop"] == ["ALL"] and "ports" not in bao


def test_each_service_mounts_only_its_own_openbao_token() -> None:
    assert SERVICES["api"]["volumes"] == ["./docker/secrets/openbao/api:/run/secrets/openbao:ro",
                                          "./docker/secrets/tsa/public:/run/secrets/tsa:ro"]
    assert "./docker/secrets/openbao/worker:/run/secrets/openbao:ro" in SERVICES["worker"]["volumes"]
    assert not any("openbao/api" in v for v in SERVICES["worker"]["volumes"])
    assert SERVICES["openbao-init"]["volumes"] == ["./docker/secrets/openbao:/run/bao-bootstrap"]
    for name in ("api", "worker"):
        assert SERVICES[name]["environment"]["PRAMAAN_ENCRYPT_AT_REST"] == "true"
        assert SERVICES[name]["environment"]["PRAMAAN_OPENBAO_TOKEN_FILE"] == "/run/secrets/openbao/token"
    for name in ("migrate", "storage-init", "frontend", "postgres", "valkey", "seaweedfs", "clamav"):
        assert not any("openbao" in str(v) for v in SERVICES[name].get("volumes", [])), name


def test_the_local_tsa_is_internal_hardened_and_its_key_goes_nowhere_else() -> None:
    """Phase 19: a local test TSA on the backend network only; the key folder is mounted only into it."""
    tsa = SERVICES["tsa"]
    assert tsa["networks"] == ["backend"] and "ports" not in tsa
    assert tsa["read_only"] is True and tsa["cap_drop"] == ["ALL"] and "no-new-privileges:true" in tsa["security_opt"]
    assert tsa["volumes"] == ["./docker/secrets/tsa/server:/run/tsa:ro"]
    for name, s in SERVICES.items():
        if name != "tsa":
            assert not any("tsa/server" in str(v) for v in s.get("volumes", [])), name
    for name in ("api", "worker"):  # certificates only
        assert "./docker/secrets/tsa/public:/run/secrets/tsa:ro" in SERVICES[name]["volumes"]
        assert SERVICES[name]["environment"]["PRAMAAN_TSA_URL"] == "http://tsa:3161/"
        assert "local test TSA" in SERVICES[name]["environment"]["PRAMAAN_TSA_LABEL"]
    assert SERVICES["api"]["environment"]["PRAMAAN_SEAL_AT_INTAKE"] == "true"
    # The worker must keep running when the TSA is down: no hard dependency on it
    assert "tsa" not in SERVICES["worker"].get("depends_on", {}) and "tsa" not in SERVICES["api"].get("depends_on", {})


def test_the_freetsa_overlay_gives_only_the_worker_the_internet() -> None:
    overlay = yaml.safe_load((ROOT / "docker/compose.freetsa.yml").read_text(encoding="utf-8"))["services"]
    assert overlay["worker"]["networks"] == ["backend", "egress"]
    assert "networks" not in overlay["api"] and set(overlay) == {"worker", "api"}
    assert overlay["worker"]["environment"]["PRAMAAN_TSA_URL"].startswith("https://")


NGINX = (ROOT / "frontend/nginx.conf").read_text(encoding="utf-8")


def test_nginx_serves_https_with_tls_12_and_13_only_and_plain_http_only_redirects() -> None:
    assert "listen 8443 ssl;" in NGINX
    assert "ssl_protocols TLSv1.2 TLSv1.3;" in NGINX and "TLSv1 " not in NGINX and "TLSv1.1" not in NGINX
    assert "ssl_prefer_server_ciphers on;" in NGINX and "ssl_session_tickets off;" in NGINX
    ciphers = re.search(r"ssl_ciphers (\S+);", NGINX).group(1).split(":")  # type: ignore[union-attr]
    assert ciphers and all(c.startswith("ECDHE-") for c in ciphers)  # forward secrecy only
    assert not any(w in NGINX for w in ("RC4", "3DES", "MD5", "NULL", "EXPORT"))
    http = NGINX.split("listen 8443")[0]
    assert "return 301 https://$host:8443$request_uri;" in http
    assert "location = /healthz" in http
    assert "return 421" in http  # an API client on plain HTTP is not silently redirected (ASVS V4.1.2)


def test_nginx_sets_the_security_headers_on_every_response() -> None:
    for header in ("Content-Security-Policy", "Strict-Transport-Security", "X-Content-Type-Options",
                   "Referrer-Policy", "Permissions-Policy", "Cross-Origin-Opener-Policy"):
        assert re.search(rf"add_header {header}\S* .* always;", NGINX), header
    assert "max-age=31536000" in NGINX and "nosniff" in NGINX and "no-referrer" in NGINX
    csp = re.search(r'default "(default-src [^"]*)";', NGINX).group(1)  # type: ignore[union-attr]
    for part in ("default-src 'self'", "frame-ancestors 'none'", "base-uri 'none'", "form-action 'self'",
                 "object-src 'none'", "img-src 'self' data: blob:"):
        assert part in csp, part
    assert "unsafe-eval" not in csp and "script-src 'self'" in csp
    assert "unsafe-inline" not in csp.replace("style-src-attr 'unsafe-inline'", "")
    assert "$request_method !~ ^(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS)$" in NGINX  # no TRACE (ASVS V13.4.4)


def test_nginx_replaces_the_forwarding_headers_and_rate_limits_sign_in_uploads_and_the_rest() -> None:
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in NGINX  # replaces, never appends
    assert "proxy_set_header X-Real-IP $remote_addr;" in NGINX
    assert "$proxy_add_x_forwarded_for" not in NGINX
    zones = dict(re.findall(r"limit_req_zone \S+ zone=(\w+):\w+ rate=(\w+/\w);", NGINX))
    assert set(zones) == {"pramaan_login", "pramaan_upload", "pramaan_api", "pramaan_public", "pramaan_public_poll"}
    assert zones["pramaan_login"] == "10r/m" and zones["pramaan_upload"] == "30r/m"
    assert zones["pramaan_public"] == "6r/m" and zones["pramaan_public_poll"] == "60r/m"  # Phase 23
    assert "limit_req_status 429;" in NGINX and "error_page 429 = @too_many;" in NGINX
    for zone in zones:
        assert f"limit_req zone={zone}" in NGINX
    assert "auth/(login|mfa|password|backup-codes)" in NGINX and "auth/enrol/" in NGINX
    assert "/versions/[^/]+/verify" in NGINX and "/cases/[^/]+/documents" in NGINX


def test_tls_files_are_mounted_read_only_into_the_frontend_only_and_stay_out_of_git() -> None:
    assert "./docker/secrets/tls:/etc/nginx/tls:ro" in SERVICES["frontend"]["volumes"]
    for name, svc in SERVICES.items():
        if name != "frontend":
            assert not any("secrets/tls" in v for v in svc.get("volumes", [])), name
    assert "docker/secrets/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "EXPOSE 8080 8443" in (ROOT / "frontend/Dockerfile").read_text(encoding="utf-8")


def test_phone_overlay_uses_https_and_keeps_the_secure_cookie() -> None:
    overlay = yaml.safe_load((ROOT / "docker/compose.phone.yml").read_text(encoding="utf-8"))
    ports = overlay["services"]["frontend"]["ports"]
    assert len(ports) == 1 and ports[0].endswith(":8443") and ":8080" not in ports[0]
    assert "api" not in overlay["services"]  # no PRAMAAN_SESSION_COOKIE_SECURE=false any more


def test_clamav_accepts_streams_larger_than_the_upload_limit_and_the_quarantine_bucket_is_made() -> None:
    env = SERVICES["clamav"]["environment"]
    assert env["CLAMD_CONF_StreamMaxLength"] == "128M"  # above the 100 MB setting maximum
    assert SERVICES["api"]["environment"]["PRAMAAN_CLAMAV_REQUIRED"] == "${PRAMAAN_CLAMAV_REQUIRED:-true}"
    assert "PRAMAAN_QUARANTINE_BUCKET" in SERVICES["storage-init"]["environment"]


# ---- M4 review fix 4: rate-limit keys use the normalised path -------------------------------------

def _map_rules(name: str) -> list[tuple[re.Pattern[str], str]]:
    body = re.search(r'map "\$request_method:\$api_path" \$' + name + r" \{(.*?)\n\}", NGINX, re.S)
    assert body, f"the {name} map must key on $request_method:$api_path"
    rules = re.findall(r'"~([^"]+)"\s+\$binary_remote_addr;', body.group(1))
    return [(re.compile(r), "") for r in rules]


def _nginx_uri(raw_path: str) -> str:
    """What nginx's $uri holds: percent-escapes decoded, repeated slashes merged (merge_slashes is on)."""
    from urllib.parse import unquote
    return re.sub(r"/{2,}", "/", unquote(raw_path))


def test_the_rate_limit_maps_use_the_normalised_path_captured_before_the_location_rewrite() -> None:
    assert not re.search(r"map \"[^\"]*\$request_uri", NGINX)  # the raw URI is what the bypass used
    server = NGINX[NGINX.index("listen 8443"):]
    assert server.index("set $api_path $uri;") < server.index("location /api/ {")  # before the rewrite changes $uri
    assert "merge_slashes off" not in NGINX


@pytest.mark.parametrize("raw", ["/api/auth/login", "/api//auth/login", "/api///auth//login", "/api/auth/log%69n",
                                 "/api/auth/%6Cogin", "/api/%61uth/login", "/api/auth/login/"])
def test_every_spelling_of_the_sign_in_path_lands_in_the_sign_in_limit(raw: str) -> None:
    key = f"POST:{_nginx_uri(raw)}"
    assert any(r.search(key) for r, _ in _map_rules("login_key")), raw


@pytest.mark.parametrize("raw", ["/api//cases/abc/documents", "/api/cases/abc/docum%65nts", "/api/documents/x//versions/y/verify"])
def test_every_spelling_of_an_upload_path_lands_in_the_upload_limit(raw: str) -> None:
    key = f"POST:{_nginx_uri(raw)}"
    assert any(r.search(key) for r, _ in _map_rules("upload_key")), raw


def test_encoded_slashes_and_nul_in_an_api_path_are_refused() -> None:
    m = re.search(r'if \(\$request_uri ~\* "([^"]+)"\) \{\s*return 400;', NGINX)
    assert m
    rule = re.compile(m.group(1), re.I)
    for bad in ("/api/auth%2flogin", "/api/auth%2Flogin", "/api/a%5cb", "/api/x%00y"):
        assert rule.search(bad), bad
    for good in ("/api/auth/login", "/api/auth/login?next=%2Fcases", "/assets/a%2fb.js"):
        assert not rule.search(good), good
