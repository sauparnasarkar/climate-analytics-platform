// Shared by vite.config.ts (Node, build-time) and main.tsx (browser, runtime) — the
// one invariant both need: "strip a single trailing slash, except the bare '/' case
// stays as '/'." Kept as one plain, dependency-free function so both can import it
// (Vite transpiles vite.config.ts's local imports the same as app code) instead of
// each re-deriving the same string operation independently.
export function stripTrailingSlash(path: string): string {
  return path === '/' ? '/' : path.replace(/\/$/, '');
}

export function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/** Workbox `runtimeCaching` pattern for the API under a given base (with trailing slash).
 * Workbox tests a RegExp route against the request's full `url.href`
 * (`https://host/api/...`), not its pathname, so the earlier `^${base}api/` could never match and
 * the NetworkFirst `api-cache` was never created (2026-10-11 audit).
 * Anchored after the origin rather than left unanchored, so `/x/api/` or `/apiary` don't match.
 * Still a RegExp, not a function: the generated sw.js cannot close over build-time variables. */
export function apiRuntimeCachePattern(base: string): RegExp {
  return new RegExp(`^https?://[^/]+${escapeRegExp(base)}api/`);
}

/** The Data Explorer's table rows, `api/explorer/data` under a given base, which have their own, much smaller saved-copy cache: one whole selection can be 15 MB or
 * more once unpacked (SPEC.md §5.38), against the many small answers the shared API cache is sized for. Its route goes before the API's, since the first match wins. */
export function explorerDataCachePattern(base: string): RegExp {
  return new RegExp(`^https?://[^/]+${escapeRegExp(base)}api/explorer/data(\\?|$)`);
}

/** How many of those answers are kept. */
export const EXPLORER_DATA_COPIES = 3;

// Paths the tunnel routes to *backends* (api/, services/mcp-server, services/agent) rather than to
// this SPA. At a prefixed base (labs.syena.io/app-prefix/) the service worker's scope
// was already narrow; at the root base of climate-analytics.syena.io (SPEC.md §5.25) it
// covers the whole origin, so a top-level navigation to one of these (e.g. an Access login redirect
// on /agent/admin, or someone opening /api/health) must go to the network, not be answered with the
// SPA shell.
export const BACKEND_PATH_SEGMENTS = ['api', 'mcp', 'agent'] as const;

/** Workbox `navigateFallbackDenylist` patterns for a given base (with trailing slash): static files
 * (any path ending in an extension), the Access-gated /admin page, every backend prefix, and Cloudflare's
 * root-level edge paths (`/cdn-cgi/`, `/.well-known/`). Workbox
 * tests these against `pathname + search`, hence the optional trailing query. */
export function navigateFallbackDenylist(base: string): RegExp[] {
  const b = escapeRegExp(base);
  const segment = (name: string) => new RegExp(`^${b}${name}(/[^?]*)?(\\?.*)?$`);
  return [
    /\.[a-zA-Z0-9]{2,5}(\?.*)?$/,
    segment('admin'),
    ...BACKEND_PATH_SEGMENTS.map(segment),
    // Cloudflare's own edge endpoints live at the origin *root*, whatever `base` is. Critical for Access:
    // after Google login the browser returns to `/cdn-cgi/access/authorized?...`, a top-level navigation
    // the edge must see to set the Access cookie. At the root base the service worker's scope covers it,
    // and without this entry the worker answered it with the cached SPA shell -- so the cookie was never
    // set, the router saw an unknown path and redirected to the landing page: `/admin` "routed to the
    // landing page". (Under the old prefixed base the worker's scope never included /cdn-cgi.)
    // `/.well-known/` (e.g. Access's protected-resource metadata) is edge-served the same way.
    /^\/cdn-cgi\//,
    /^\/\.well-known\//,
  ];
}

/** The `vite preview` / `vite dev` proxy key for a backend segment under a base. A plain prefix key (`${base}agent`) would also match `/agentadmin/...`
 * and send it to the backend with the prefix cut off, so this is a regex key (Vite treats a leading `^` that way): the segment, then a slash, a query or the end. */
export function backendProxyKey(base: string, segment: string): string {
  return `^${escapeRegExp(base)}${segment}(?:[/?]|$)`;
}

const DEFAULT_API_TARGET = 'http://localhost:8081';
const LOOPBACK_TARGET = /^http:\/\/(127\.0\.0\.1|localhost):\d{2,5}$/;

/** Where the dev and preview servers proxy `/api` to: production's API port by default. `API_PROXY_TARGET` points a preview at its own API instance instead.
 * Loopback only: this is a proxy target, so a value naming another host would send the app's API calls there. A bad value stops the server rather than being ignored. */
export function apiProxyTarget(value: string | undefined): string {
  if (!value) return DEFAULT_API_TARGET;
  if (!LOOPBACK_TARGET.test(value)) throw new Error(`API_PROXY_TARGET must be http://127.0.0.1:<port> or http://localhost:<port>, not ${JSON.stringify(value)}`);
  return value;
}
