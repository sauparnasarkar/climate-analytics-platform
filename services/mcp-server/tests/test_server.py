import copy
import json

from starlette.testclient import TestClient
from uvicorn.config import LOGGING_CONFIG

from mcp_server import server
from mcp_server.resolution import CountryLists, fetch_country_lists
from mcp_server.server import _normalize_deploy_prefix, _streamable_http_settings, list_countries


async def test_list_countries_tool_returns_the_three_scopes(api_client):
    body = await list_countries()
    assert set(body.keys()) == {"featured", "expanded", "sovereign"}
    assert isinstance(body["sovereign"], list)


async def test_fetch_country_lists_wraps_the_same_data(api_client):
    lists = await fetch_country_lists()
    assert isinstance(lists, CountryLists)
    assert lists.featured
    assert lists.sovereign


def test_normalize_deploy_prefix():
    # Mirrors api/tests/test_main.py's own test_normalize_deploy_prefix exactly -- the two
    # functions must behave identically since both derive from the same DEPLOY_BASE_PATH env
    # var (ARCHITECTURE.md §5/§6), even though they're separate, hand-mirrored copies.
    assert _normalize_deploy_prefix(None) == ""
    assert _normalize_deploy_prefix("/") == ""
    assert _normalize_deploy_prefix("prefix") == "/prefix"
    assert _normalize_deploy_prefix("/prefix/") == "/prefix"
    assert _normalize_deploy_prefix("prefix/") == "/prefix"


def test_streamable_http_settings_unset_is_permissive_default():
    path, security = _streamable_http_settings(None)
    assert path == "/mcp"
    # None, not an empty TransportSecuritySettings -- the latter's allowed_hosts/allowed_origins
    # default to [], which would reject every request rather than preserving local-dev access.
    assert security is None


def test_streamable_http_settings_set_locks_to_the_tunnel_hostname():
    path, security = _streamable_http_settings("/app-prefix/")
    assert path == "/app-prefix/mcp"
    assert security is not None
    assert security.allowed_hosts == ["degreesofcarbon.syena.io", "climate-analytics.syena.io", "127.0.0.1:8765", "localhost:8765"]
    assert security.allowed_origins == ["https://degreesofcarbon.syena.io", "https://climate-analytics.syena.io"]
    # The retired labs.syena.io host must no longer be accepted.
    assert "labs.syena.io" not in security.allowed_hosts
    assert "https://labs.syena.io" not in security.allowed_origins


def test_streamable_http_settings_allows_the_colocated_agent_over_loopback():
    # services/agent's MCP connection (SPEC.md §8, services/agent/CLAUDE.md's B3 boundary) never
    # goes through the Cloudflare Tunnel -- it's a direct loopback request, so its Host header is
    # always 127.0.0.1:8765 or localhost:8765, never the public hostname. A real deploy dry-run got
    # 421 Misdirected Request before this fix (allowed_hosts locked to the public hostname only).
    _, security = _streamable_http_settings("/app-prefix/")
    assert "127.0.0.1:8765" in security.allowed_hosts
    assert "localhost:8765" in security.allowed_hosts


def test_streamable_http_settings_at_root_serves_the_release_20_subdomain():
    # Root SPEC.md §5.25: DEPLOY_BASE_PATH="/" on climate-analytics.syena.io means the
    # endpoint is /mcp, and that Host/Origin must be accepted -- otherwise every external client gets
    # 421 the moment the tunnel forwards the new host's traffic.
    path, security = _streamable_http_settings("/")
    assert path == "/mcp"
    assert "degreesofcarbon.syena.io" in security.allowed_hosts  # the product's host since the rename
    assert "https://degreesofcarbon.syena.io" in security.allowed_origins
    assert "climate-analytics.syena.io" in security.allowed_hosts  # the retired host still gets its redirect, not a 421


def test_streamable_http_settings_deployed_at_root_still_enables_security():
    # DEPLOY_BASE_PATH="/" is a legitimate "deployed at root" value -- it normalizes to an
    # empty, falsy prefix (matching api/main.py's own _normalize_deploy_prefix("/") == ""),
    # but that must not be mistaken for "not deployed." Keying the security toggle off the
    # normalized prefix instead of the raw env var would silently drop DNS-rebinding
    # protection for this real deploy configuration -- caught in review.
    path, security = _streamable_http_settings("/")
    assert path == "/mcp"
    assert security is not None
    assert security.allowed_hosts == ["degreesofcarbon.syena.io", "climate-analytics.syena.io", "127.0.0.1:8765", "localhost:8765"]


def test_timestamp_uvicorn_logs_prefixes_access_and_default_formats():
    import copy

    from uvicorn.config import LOGGING_CONFIG

    from mcp_server.server import _timestamp_uvicorn_logs

    original = copy.deepcopy(LOGGING_CONFIG)
    try:
        _timestamp_uvicorn_logs()
        for name in ("default", "access"):
            formatter = LOGGING_CONFIG["formatters"][name]
            assert formatter["fmt"].startswith("%(asctime)s ")
            assert formatter["datefmt"] == "%Y-%m-%dT%H:%M:%S%z"
    finally:
        LOGGING_CONFIG.clear()
        LOGGING_CONFIG.update(original)


def _main_http_options(monkeypatch) -> dict:
    """The options `main()` runs the HTTP transport with, without starting a server."""
    seen: dict = {}
    monkeypatch.setattr(server.mcp, "run", lambda **options: seen.update(options))
    monkeypatch.setenv("MCP_TRANSPORT", "streamable-http")
    monkeypatch.delenv("MCP_SERVER_PORT", raising=False)
    monkeypatch.setenv("DEPLOY_BASE_PATH", "/")
    original = copy.deepcopy(LOGGING_CONFIG)  # main() rewrites uvicorn's log formats
    try:
        server.main()
    finally:
        LOGGING_CONFIG.clear()
        LOGGING_CONFIG.update(original)
    return seen


def test_main_limits_the_request_body(monkeypatch):
    options = _main_http_options(monkeypatch)
    assert options.pop("transport") == "streamable-http"
    port = options.pop("port")
    assert options["max_request_body_size"] == server.MAX_REQUEST_BODY_BYTES == 64 * 1024

    def initialize(padding: int) -> bytes:
        params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t" + "x" * padding, "version": "1"}}
        return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params}).encode()

    headers = {"content-type": "application/json", "accept": "application/json, text/event-stream"}
    app = server.mcp.streamable_http_app(**options)
    with TestClient(app, base_url=f"http://127.0.0.1:{port}") as client:
        assert client.post("/mcp", content=initialize(0), headers=headers).status_code == 200
        # Room for far more than the longest real call (about 3 KB), and no more than the limit.
        assert client.post("/mcp", content=initialize(32 * 1024), headers=headers).status_code == 200
        assert client.post("/mcp", content=initialize(server.MAX_REQUEST_BODY_BYTES), headers=headers).status_code == 413
