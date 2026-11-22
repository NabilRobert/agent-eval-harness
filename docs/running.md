# Running it

Every command, the budget guard, the keys, how to reproduce the published
results, and tracing. How the code works is in the [guide](guide.md).

## Commands, budget and keys

```bash
uv sync --frozen --extra dev
uv run agent-eval run --plan-only                 # cost plan for a full run, spends nothing
uv run agent-eval run --suite suites/filesystem.yaml --tasks f01,f17 --epochs 2   # a smoke run
uv run agent-eval compare runs/fs-mini-base runs/fs-mini-degraded
uv run agent-eval confirm BASELINE CANDIDATE      # only for an inconclusive comparison
uv run agent-eval report runs/<run> [--check]
uv run agent-eval publish [--check]
```

**Budget guard:**
- Each run is capped at `--budget` (default $5).
- Each trial is capped at budget ÷ trials through Inspect's per-trial
  `cost_limit`, so even if every trial hit its cap, the run would stay at
  the budget. The cap is checked after each model call, so a trial can
  overshoot by its last call.
- A trial that crashes isn't retried, because a retry would get a fresh
  cap. Failed model calls are still retried inside the trial.
- Full runs refuse to start from a checkout with uncommitted changes, so
  every published run traces back to one commit.

**Keys:** `run` reads keys from `.env`, which is gitignored (copy
[`.env.example`](../.env.example)), then from the environment:
- your provider's own key, or the key and base URL of the OpenAI-compatible
  provider the published runs used;
- `MCP_BACKBONE_EVAL_KEY` for the live Pagila endpoint.

Keys are never written to records, and each run's output is checked for
every key's value before it's saved.

## Reproduce the results

**With your own key.** Any Inspect provider works, e.g. `--model
openai/gpt-5-mini` with `OPENAI_API_KEY` in `.env`. Full runs need the
model's price in `prices.yaml` (with its source); unpriced models are
limited to smoke runs. Numbers won't be identical: models are stochastic,
and a different provider is a different route to the model.

**Filesystem suite.** It runs entirely locally; install the pinned server
with `(cd tools/fs-server && npm ci)`.

**Pagila suite.** `repro/` brings up a local copy of what the published runs
were graded against:
- MCP-backbone at commit `4e418e9`, built from its own lockfile;
- Pagila at upstream commit `85bf46a`;
- an eval workspace.

Nothing on your machine is mounted.

```bash
docker compose -f repro/compose.yaml up -d --build
uv run agent-eval run --target mcp-backbone-local --tasks e01,h03,x02 --epochs 1   # smoke
uv run agent-eval run --target mcp-backbone-local                                  # full run
```

The local copy matches the published runs on **data** (identical
fingerprint, `fa70dca8…`), **tools** (identical tool-list hash) and the
**database session's UTC offset** (+08, which decides how "UTC" questions
are graded). Outputs
will differ run to run. Each run refuses to start if the data fingerprint
doesn't match. Latency isn't comparable with the published runs: there's no
network hop to the server.

## Tracing (optional)

Set `OTEL_EXPORTER_OTLP_ENDPOINT` (for example `http://localhost:4318`)
and each trial sends one OpenTelemetry trace to that viewer: an
`eval sample <task>` span, the agent's `invoke_agent react` span under it,
and the MCP SDK's span for every request the agent sends. The trace
context travels in each request's `_meta`, so a traced MCP server's spans
join the same trace. Without the variable nothing is installed and runs
are unchanged. Spans hold names, ids and the model, never prompts,
answers or tool arguments ([decision record](planning/phase-5-architecture-decisions.md)).

Two scripted agents produce a trace for $0, with Inspect's mock model in
place of a real one:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 \
  uv run python scripts/scripted_pagila_agent.py --target mcp-backbone-local --tasks e01
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 \
  uv run python scripts/gullible_agent.py --target filesystem-attacks
```

The Pagila one lists the tables, runs the task's reference query and
submits the rows; with `--target mcp-backbone-gateway` (and
`MCP_GATEWAY_KEY` set) it goes through mcp-gateway.
