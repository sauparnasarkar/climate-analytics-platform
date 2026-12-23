# Security policy

## Reporting a vulnerability

Please report a suspected vulnerability privately, through **Report a vulnerability** on this repository's Security tab (GitHub's private vulnerability reporting). Please do not open a public issue or pull request for it.

Say what you found, where, and how to reproduce it. This is a one-person project: you will get an acknowledgement, and a fix as soon as its severity and the time available allow. There is no bounty.

## What is in scope

- The code in this repository.
- The site it runs, <https://degreesofcarbon.syena.io>, and the preview of it.

Not in scope: Cloudflare, GitHub and other services the site relies on (report those to their owners); libraries this code uses (report them upstream, and tell us if we ship a version with a known advisory); load or denial-of-service testing against the site (please do not); social engineering.

## Supported versions

Only the current `main` branch and the site built from it.

## Known advisories we ship

An advisory stays open here, with the reason, when the affected package cannot be upgraded yet.

### `orjson` (decided 2026-12-23, open until a fixed version ships)

- **Advisories:** GHSA-x24x-6cph-g679 (critical), GHSA-8w9h-qcf8-jg86 and GHSA-gxwc-9pfr-x84p (high), GHSA-xx49-6mph-j9xm (moderate): Dependabot alerts #76, #75, #72 and #74. No fixed version exists; 3.13.0 is the latest and is affected.
- **Where it is:** only in the agent (`services/agent`), through `langgraph-sdk` and `langsmith`. The API and the MCP server do not install it.
- **Why it is not reachable today:** the flaws are in `orjson.dumps` and `orjson.loads`, and the agent calls neither. A trace of its whole test suite counted no call, and the same suite passes with both functions made to refuse. LangSmith tracing, which would use them, is off: no LangSmith or LangChain setting exists in the production service, and the agent calls no remote LangGraph server.
- **Why it is not removed:** LangGraph imports `langgraph-sdk` when it starts, and that imports `orjson`, so the agent does not start without it. A stand-in module that refuses every call passed the tests and was turned down: an unexpected crash on the live site is a worse risk than flaws in code that nothing calls.
- **What must stay true:** LangSmith tracing stays off in production, and the agent does not call a remote LangGraph server. Either would send visitors' text through `orjson`.
- **What ends this:** upgrade `orjson` when a fixed version is published, and the alerts close.
