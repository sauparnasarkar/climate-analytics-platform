import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from .log_retention import trim_daily
from .routers import correlation, country_profile, countries, coverage, explorer, forecasts, historical, overview, scenarios
from .schemas import HealthResponse


def _normalize_deploy_prefix(raw: str | None) -> str:
    """Mirrors vite.config.ts's normalizeBase — reads the *same* DEPLOY_BASE_PATH env
    var the frontend build uses, so the two can't drift out of sync on what prefix is
    being stripped. Returned with no trailing slash (this strips a leading path
    segment, unlike the frontend's use of it as a base URL)."""
    if not raw or raw == "/":
        return ""
    return "/" + raw.strip("/")


DEPLOY_PATH_PREFIX = _normalize_deploy_prefix(os.environ.get("DEPLOY_BASE_PATH"))
DEPLOY_PATH_PREFIX_BYTES = DEPLOY_PATH_PREFIX.encode("utf-8")


class StripDeployPrefixMiddleware:
    """Cloudflare Tunnel forwards the full request path (e.g.
    /app-prefix/api/overview) with no prefix-stripping, but our routes
    are mounted at plain /api/... — strip the deploy prefix before routing, so the
    same app works both directly (Tailscale/local, no prefix) and behind the tunnel.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and DEPLOY_PATH_PREFIX:
            path = scope["path"]
            # Path-boundary check — a plain startswith() would also match e.g.
            # /app-prefix-foo, which isn't actually under this prefix.
            if path == DEPLOY_PATH_PREFIX or path.startswith(DEPLOY_PATH_PREFIX + "/"):
                scope["path"] = path[len(DEPLOY_PATH_PREFIX):] or "/"
                raw_path = scope.get("raw_path")
                if raw_path is not None and raw_path.startswith(DEPLOY_PATH_PREFIX_BYTES):
                    scope["raw_path"] = raw_path[len(DEPLOY_PATH_PREFIX_BYTES):] or b"/"
        await self.app(scope, receive, send)


# root_path=DEPLOY_PATH_PREFIX makes FastAPI/Starlette's own URL generation
# prefix-aware — notably /docs and /redoc compute their openapi.json URL from
# scope["root_path"] (see FastAPI.setup()'s swagger_ui_html/redoc_html closures),
# and openapi.json's "servers" entry is populated from it too. Confirmed empirically
# (constructed ASGI scopes directly) that this combination — root_path set here,
# StripDeployPrefixMiddleware still doing the actual path-stripping below — produces
# a correctly-prefixed openapi.json reference without any double-stripping: once our
# middleware strips DEPLOY_PATH_PREFIX from scope["path"], Starlette's own
# root_path-aware route matching (starlette._utils.get_route_path) is a no-op since
# path no longer starts with root_path by the time it runs.
#
# redirect_slashes (Starlette's default-on trailing-slash 307) is a separate matter:
# it builds its Location header from scope["path"] alone and is NOT root_path-aware
# regardless of the above — confirmed via direct source reading of
# starlette/routing.py — so it still redirects to a broken, prefix-less URL. None of
# our routes need slash-forgiving matching, so it stays disabled outright.
def docs_urls(environ=os.environ) -> dict:
    """The interactive docs and the schema list every route and its parameters. Off unless API_ENABLE_DOCS=1 is set (for development)."""
    on = environ.get("API_ENABLE_DOCS") == "1"
    return {"docs_url": "/docs" if on else None, "redoc_url": "/redoc" if on else None, "openapi_url": "/openapi.json" if on else None}


@asynccontextmanager
async def lifespan(_: FastAPI):
    trimming = asyncio.create_task(trim_daily())
    yield
    trimming.cancel()


app = FastAPI(
    title="GHG Emissions Analysis API",
    redirect_slashes=False,
    root_path=DEPLOY_PATH_PREFIX,
    lifespan=lifespan,
    **docs_urls(),
)

app.add_middleware(StripDeployPrefixMiddleware)

app.add_middleware(
    CORSMiddleware,
    # Production traffic works today without "https://climate-analytics.syena.io" listed here too --
    # dashboard and API are served same-origin behind the Cloudflare Tunnel, and a same-origin
    # browser request never triggers a CORS check at all. Listed explicitly anyway (see
    # services/mcp-server/SPEC.md §8.2) so the intent ("only our own dashboard's origin may
    # read /api/* via a cross-origin request") is expressed in code rather than being an
    # accident of same-origin deployment -- e.g. a future subdomain or staging environment on a
    # different origin should have to be added here deliberately, not inherit access simply
    # because nothing else was ever listed.
    # The dashboard moved from labs.syena.io/app-prefix/ to its own sub-domain (SPEC.md §5.25), then to
    # degreesofcarbon.syena.io when the product became Degrees of Carbon. The retired climate-analytics.syena.io
    # stays listed: a page cached by an old service worker still calls /api for a moment before the replacement
    # worker moves it to the new origin.
    allow_origins=["http://localhost:5173", "https://degreesofcarbon.syena.io", "https://climate-analytics.syena.io"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

# Answers from this size up are sent gzipped to a caller that accepts it. A whole Data Explorer selection is up to 18 MB of JSON, which otherwise crosses the tunnel
# to the edge as it is; anything smaller than this would gain nothing worth the work. The level is a middle one: the highest costs several times the time for a few
# per cent of the size, and compressing holds up the server's other requests while it runs.
GZIP_MINIMUM_BYTES = 1000
GZIP_LEVEL = 5
app.add_middleware(GZipMiddleware, minimum_size=GZIP_MINIMUM_BYTES, compresslevel=GZIP_LEVEL)

app.include_router(overview.router, prefix="/api")
app.include_router(historical.router, prefix="/api")
app.include_router(country_profile.router, prefix="/api")
app.include_router(forecasts.router, prefix="/api")
app.include_router(scenarios.router, prefix="/api")
app.include_router(explorer.router, prefix="/api")
app.include_router(countries.router, prefix="/api")
app.include_router(coverage.router, prefix="/api")
app.include_router(correlation.router, prefix="/api")


@app.get("/api/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok")
