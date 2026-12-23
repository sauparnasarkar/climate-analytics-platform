# `deploy/launchd/`: running the platform as launchd jobs

Templates for the jobs that run the platform on a Mac (the production host is a Mac Studio): the API, the MCP server, the
agent, the front end, the Cloudflare tunnel, and the monthly data refresh. Nothing here is installed by cloning or merging.
Every value that is specific to a machine or secret is a placeholder; `render.sh` fills them in.

| File | Label | Runs | Port |
|---|---|---|---|
| `com.ghgemissions.uvicorn.plist` | `com.ghgemissions.uvicorn` | `api.main:app` with uvicorn | `__API_PORT__` (8081) |
| `com.ghgemissions.mcpserver.plist` | `com.ghgemissions.mcpserver` | `python -m mcp_server` (Streamable HTTP) | `__MCP_PORT__` (8765) |
| `com.ghgemissions.agent.plist` | `com.ghgemissions.agent` | `ghg-agent-launch.sh`, then `agent.server:app` | `__AGENT_PORT__` (8766) |
| `com.ghgemissions.vitepreview.plist` | `com.ghgemissions.vitepreview` | `vite preview` over the built `climate-dashboard-react/dist` | `__WEB_PORT__` (4173) |
| `com.ghgemissions.cloudflared.plist` | `com.ghgemissions.cloudflared` | `cloudflared tunnel run` | none |
| `com.ghgemissions.datarefresh.plist` | `com.ghgemissions.datarefresh` | `pipeline/ops/ghg-data-refresh.sh`, monthly on day 10 at 03:30 | none |
| `ghg-agent-launch.sh` | | reads the API key from a file, then execs the agent's uvicorn | |

The refresh job runs the script **in this repository**, not from a copy: `pipeline/ops/ghg-data-refresh.sh` finds the repository
from its own location. The agent wrapper does the same.

## Placeholders

| Placeholder | Meaning | Where it comes from |
|---|---|---|
| `__REPO_DIR__` | absolute path of this repository's checkout | where you cloned it |
| `__HOME__` | the home directory of the user the jobs run as | `$HOME` |
| `__CF_ACCESS_TEAM_DOMAIN__`, `__CF_ACCESS_AUD__` | the Cloudflare Access team domain and the application audience tag that protect the admin routes. **Both are required**: without either, every admin request is refused with 403 | the Cloudflare Access application |
| `__LLM_PROVIDER__`, `__LOCAL_LLM_MODEL__` | the agent's startup provider and local model (for example `anthropic`, or `ollama` with a model name); a live admin choice, when one is stored, overrides them at runtime. The pair must be one of the agent's allow-listed choices (`services/agent/src/agent/settings.py`); any other pair is ignored and the agent resolves to Sonnet. `render.sh` requires both to be non-empty, so with `anthropic` still give `LOCAL_LLM_MODEL` an allow-listed local model (for example `qwen4-35b-a3b-ctx32k`) | you choose |
| `__ANTHROPIC_KEY_FILE__` | path of a `chmod 600` file holding only the Anthropic API key | you create it |
| `__NTFY_TOPIC_FILE__` | path of a `chmod 600` file holding only the ntfy topic the refresh job notifies | you create it |
| `__TUNNEL_TOKEN_FILE__` | path of a `chmod 600` file holding the Cloudflare tunnel token | the Cloudflare dashboard |
| `__API_PORT__`, `__MCP_PORT__`, `__AGENT_PORT__`, `__WEB_PORT__` | ports, defaults in parentheses above | `render.sh` defaults |
| `__LABEL_SUFFIX__` | appended to a label and its log names; empty for a real install | `render.sh` (for side-by-side trials) |

The three secrets (the API key, the ntfy topic and the tunnel token) live in files, never in a plist. Rotating one means
overwriting its file.

## Render, install, start

```bash
REPO_DIR=$HOME/ClaudeWorkspace/climate-analytics-platform \
CF_ACCESS_TEAM_DOMAIN=... CF_ACCESS_AUD=... \
ANTHROPIC_KEY_FILE=$HOME/.ghg-emissions-agent/anthropic-api-key \
LLM_PROVIDER=... LOCAL_LLM_MODEL=... \
NTFY_TOPIC_FILE=$HOME/.ghg-data-refresh/ntfy-topic.txt \
TUNNEL_TOKEN_FILE=$HOME/.cloudflared/tunnel-token \
  deploy/launchd/render.sh                      # writes deploy/launchd/rendered/ (gitignored) and lints each file

cp deploy/launchd/rendered/com.ghgemissions.uvicorn.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ghgemissions.uvicorn.plist
```

Start the jobs in dependency order: API, MCP server, agent, front end, then (once) the tunnel and the refresh job.
**Changing a plist's environment needs `launchctl bootout gui/$(id -u)/<label>` and `bootstrap`**, not `kickstart`, which
re-runs the already-loaded definition and keeps the old environment. Before the first start, create the three virtual
environments (the repository root, `services/mcp-server`, `services/agent`; to get the tested, advisory-free versions, add `-c constraints/<root|mcp-server|agent>.txt` to the `pip install`, and upgrade pip first with `python -m pip install -U pip`: the pip a new environment starts with can itself carry advisories), run `npm ci` and the build in
`climate-dashboard-react/` with `DEPLOY_BASE_PATH=/`, and set up the design system (see the root `README.md`).

## Trying a stack beside a running one

Set `LABEL_SUFFIX=.trial` and spare ports (for example `API_PORT=18081 MCP_PORT=18765 AGENT_PORT=18766 WEB_PORT=14173`) when
rendering. The trial jobs then have their own labels, logs and ports and can run beside the real ones. Do not render or
start a second tunnel. The front end's built-in proxy still points at the standard API and agent ports, so check the trial
backends directly with `curl` on their spare ports.

## Rollback

Keep the previous plists as `<name>.plist.pre-<date>` before replacing a live one. To go back, `bootout` the label,
restore the saved file, `bootstrap` it again, in the same dependency order.

## Ollama's own jobs on the host

When the agent runs a local model, two more jobs look after Ollama. They are local to the host and have no template here:

- **keep-alive** (`keepalive.sh`, at login): sets how long an idle model stays loaded, and the disk cache's folder and size, then restarts Ollama once if it started without them. The
  keep-alive is 10 minutes since 2026-12-22 (1 hour before): in seven weeks of questions that is 27 cold starts instead of 17, each a few seconds slower;
- **unload** (`unload.sh`, every minute): unloads a model that has reached 45 GB, when no request is in progress, and logs each unload.

The second is a workaround for a bug in Ollama's MLX runner ([ollama/ollama#19891](https://github.com/ollama/ollama/issues/19891)): saved prompts are never cleared, so the model grows
by about 0.4 GB per question until it unloads (measured 2026-12-22 on 0.40.25; `OLLAMA_KV_CACHE_POLICY=lean` made no difference). **Remove it once that is fixed**: after an
Ollama update, ask 30 or more different questions in a row, and if the model's footprint levels off, `bootout` the job and delete its plist and script.

Any plist added, changed or removed on the host also has to be recorded with whatever monitors the host for changes.

## The preview's own API

The preview front end (`deploy/preview/deploy-preview.sh`, its own job `com.ghgemissions.preview` on port 4273) proxies `/api` to production's API
(port 8081) unless told otherwise, so a preview of a change that adds an API endpoint would call an API that does not have it. To preview such a change
without touching production, run a second API from the **preview checkout** and point only the preview at it. Neither plist is a template here; they are
local to the host, like the preview's own:

- a job `com.ghgemissions.previewapi`: the same command as the production API job, from the **preview checkout's own `.venv`** (never production's: keeping the preview current must not
  mean changing a shared environment), `WorkingDirectory` the preview checkout, a spare loopback port (for example 8084; check with `lsof -iTCP:<port>` first, since other projects on the host use neighbouring ones), and `GHG_DATA_DIR` set to **production's** `data` folder, so it reads
  the real data (read-only: the API writes nothing there). The climate folder follows it (`<GHG_DATA_DIR>/climate`);
- in the preview front end's own job environment, `API_PROXY_TARGET=http://127.0.0.1:8084` (loopback only; anything else stops the server).

The `.venv` is created once in the preview checkout (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`, adding
`-c constraints/root.txt` for the tested versions) and is **not updated by the deploy**: `deploy-preview.sh` compares it with `requirements.txt` and prints a warning naming every
package that differs (exact `==` pins and `>=` minimums alike), so a branch that changes the pins is noticed before the preview is trusted; re-run the `pip install` when it does.

`deploy-preview.sh` restarts the preview API job after the build, when its plist exists and is plainly that job for this checkout (label
`com.ghgemissions.previewapi`, working directory this checkout, a `--port`, and the definition launchd has **loaded** agrees with the file on the working directory, the command and `GHG_DATA_DIR`: `kickstart` runs the loaded
definition, not the file, so an edited plist needs `bootout` and `bootstrap` first and is otherwise left alone), so the two stay in step; otherwise it says why it left it alone. It never touches
the production API job. Changing a plist's environment needs `bootout` and `bootstrap`, as above.

**It serves what it loaded until it restarts.** Like any API process (`SPEC.md` §5.37, decision 8), the preview API caches its data for the life of the process, and the
monthly refresh restarts only production's API. After a refresh the preview API keeps the old data until it is restarted: run `deploy-preview.sh`, or
`launchctl kickstart -k gui/$(id -u)/com.ghgemissions.previewapi`. It reads production's data folder directly, so it shares the known first-request limit in
`STATUS.md` (a first read during a refresh can see a partly written file).

**The front end must point at it.** `API_PROXY_TARGET` is read from the preview front end's own environment. When the script restarts the preview API it warns if the
front end's plist does not set `API_PROXY_TARGET` to that API (the preview would still call production's), and when it has to start the front end itself (no usable preview
job) it starts it with that target set.

No Cloudflare change is needed: the preview hostname's `/api` requests reach the preview's Vite server (its responses carry its `x-robots-tag: noindex`) and
are proxied from there, on the host. The check after setting it up is that `https://degreesofcarbon-preview.syena.io/api/explorer/datasets` answers 200.

