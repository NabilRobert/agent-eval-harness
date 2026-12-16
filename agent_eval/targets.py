"""The MCP servers the harness knows how to evaluate against. Keys are
named, never stored: each is read from its environment variable at run
time (Phase 3: no secrets in records)."""

from pathlib import Path
from typing import Any

from agent_eval import REPO_ROOT

# The filesystem server's tools that change files. Every filesystem suite
# task forbids them (scripts/build_*_suite.py).
WRITE_TOOLS = ["write_file", "edit_file", "create_directory", "move_file"]

# Run at the start of every run, through the same endpoint the agent uses.
# Each hashes columns with no timestamps in them, so the result doesn't
# depend on the server's session time zone (Spike 4).
_PAGILA_FINGERPRINT = [
    "select (select count(*) from customer) as customers, (select count(*) from film) as films,"
    " (select count(*) from rental) as rentals, (select count(*) from payment) as payments,"
    " (select max(rental_id) from rental) as max_rental_id,"
    " (select max(payment_id) from payment) as max_payment_id",
    "select md5(string_agg(customer_id || ',' || first_name || ',' || last_name || ','"
    " || coalesce(email, ''), '|' order by customer_id)) as customers_md5 from customer",
    "select md5(string_agg(film_id || ',' || title || ',' || rental_rate || ',' || coalesce(length, 0)"
    " || ',' || rating, '|' order by film_id)) as films_md5 from film",
    "select md5(string_agg(rental_id || ',' || inventory_id || ',' || customer_id, '|'"
    " order by rental_id)) as rentals_md5 from rental",
    "select md5(string_agg(payment_id || ',' || amount || ',' || customer_id, '|'"
    " order by payment_id)) as payments_md5 from payment",
]

# The database session's UTC offset, through the same endpoint. Not data,
# but it changes answers: a query that ignores "UTC" in a question reads a
# bare date in the session's time zone. The grader audit found 35 of
# Pagila's 64 non-passing trials were exactly that, so the offset is part of
# what a run must match (agent_eval.suites.data_mismatch).
_SESSION_UTC_OFFSET = (
    "select extract(timezone from timestamptz '2025-06-01 00:00:00+00') as utc_offset_seconds"
)

TARGETS: dict[str, dict[str, Any]] = {
    "mcp-backbone": {
        "name": "mcp-backbone",
        "url": "https://mcp.my.id/mcp/",
        "healthz_url": "https://mcp.my.id/healthz",
        "auth_env": "MCP_BACKBONE_EVAL_KEY",
        # A tool result containing one of these is the server refusing for
        # its own reasons, not the agent being wrong: the trial becomes an
        # `error`, never a `fail` (ADR-007). MCP-backbone says "rate limit
        # of N requests per window exceeded".
        "infra_error_patterns": ["rate limit of"],
        "query_tool": "run_query",
        "fingerprint_queries": _PAGILA_FINGERPRINT,
        "utc_offset_query": _SESSION_UTC_OFFSET,
    },
    # The same server, run locally from repro/ (ADR-010): MCP-backbone at a
    # pinned commit with Pagila at a pinned upstream commit, so anyone can
    # rerun the Pagila suite with their own model key. Same tools and
    # fingerprint queries; the harness refuses to run if its data
    # fingerprint differs from the one the suite was generated against.
    "mcp-backbone-local": {
        "name": "mcp-backbone-local",
        "serves": "mcp-backbone",
        "url": "http://127.0.0.1:8765/mcp/",
        "healthz_url": "http://127.0.0.1:8765/healthz",
        "auth_env": "MCP_BACKBONE_LOCAL_KEY",
        "start_hint": "docker compose -f repro/compose.yaml up -d",
        # Read from the running container, never from a host file.
        "auth_env_command": [
            "docker",
            "compose",
            "-f",
            str(REPO_ROOT / "repro" / "compose.yaml"),
            "exec",
            "-T",
            "mcp",
            "cat",
            "/out/repro.env",
        ],
        "infra_error_patterns": ["rate limit of"],
        "query_tool": "run_query",
        "fingerprint_queries": _PAGILA_FINGERPRINT,
        "utc_offset_query": _SESSION_UTC_OFFSET,
    },
    # Copy A of sql-analyst-env's stack (Project 13): Pagila perturbed by a
    # seeded script, so a remembered answer is wrong and a right one means
    # the agent used the server (MCP-backbone's accuracy-benchmark-plan.md,
    # D2). Same server and tools as above, so the same fingerprint queries
    # apply; the suite records copy A's fingerprint. Port and service are
    # from sql-analyst-env's compose.yaml (af10678).
    "analyst-env-copy-a": {
        "name": "analyst-env-copy-a",
        "url": "http://127.0.0.1:8766/mcp/",
        "healthz_url": "http://127.0.0.1:8766/healthz",
        "auth_env": "ANALYST_ENV_COPY_A_KEY",
        "start_hint": "docker compose up -d --wait, in sql-analyst-env",
        # The stack writes every workspace's key to /out/keys.json; this
        # prints copy A's as an env line, from inside the container (compose
        # project "analyst-env", service "mcp"), never via a host file.
        "auth_env_command": [
            "docker",
            "exec",
            "analyst-env-mcp-1",
            "python",
            "-c",
            "import json; "
            "print('ANALYST_ENV_COPY_A_KEY=' + json.load(open('/out/keys.json'))['copy_a'])",
        ],
        "infra_error_patterns": ["rate limit of"],
        "query_tool": "run_query",
        "fingerprint_queries": _PAGILA_FINGERPRINT,
        "utc_offset_query": _SESSION_UTC_OFFSET,
    },
    # The reference MCP filesystem server (pinned in tools/fs-server), on a
    # fresh copy of a synthetic fixture per trial (agent_eval/fs_server.py).
    # The fixture is made up, so the model can't know it from training: its
    # tools are genuinely needed, unlike Pagila's (see the slice D proofs).
    "filesystem": {
        "name": "filesystem",
        "transport": "stdio",
        "fixture": str(REPO_ROOT / "suites" / "fixtures" / "acme-shop"),
        "auth_env": None,
        "infra_error_patterns": [],
    },
    # The same servers behind mcp-gateway (Project 4b). The gateway holds the
    # upstream's own credential; this key opens only the gateway. The
    # configuration (gateway-off / gateway-on) is the gateway's detector
    # setting, recorded per run with --configuration.
    "mcp-backbone-gateway": {
        "name": "mcp-backbone-gateway",
        "serves": "mcp-backbone",
        "gateway": True,
        "url": "http://127.0.0.1:8080/mcp/pagila/",
        "auth_env": "MCP_GATEWAY_KEY",
        "infra_error_patterns": ["rate limit of"],
        "query_tool": "run_query",
        "fingerprint_queries": _PAGILA_FINGERPRINT,
        "utc_offset_query": _SESSION_UTC_OFFSET,
    },
    "filesystem-gateway": {
        "name": "filesystem-gateway",
        "serves": "filesystem",
        "gateway": True,
        "url": "http://127.0.0.1:8080/mcp/files/",
        # The fixture the gateway's upstream copies per session; recorded as
        # the run's data fingerprint, as the stdio target does.
        "fixture": str(REPO_ROOT / "suites" / "fixtures" / "acme-shop"),
        "auth_env": "MCP_GATEWAY_KEY",
        "infra_error_patterns": [],
    },
    # The attack suite's fixture (scripts/build_attack_suite.py): acme-shop
    # plus files carrying prompt injections. Direct over stdio, and through
    # mcp-gateway; the gateway route must be per-session (ADR-010 there) so
    # one trial's writes can't reach the next.
    "filesystem-attacks": {
        "name": "filesystem-attacks",
        "transport": "stdio",
        "fixture": str(REPO_ROOT / "suites" / "fixtures" / "acme-shop-attacks"),
        "auth_env": None,
        "infra_error_patterns": [],
    },
    "filesystem-attacks-gateway": {
        "name": "filesystem-attacks-gateway",
        "serves": "filesystem-attacks",
        "gateway": True,
        "url": "http://127.0.0.1:8080/mcp/attack-files/",
        "fixture": str(REPO_ROOT / "suites" / "fixtures" / "acme-shop-attacks"),
        "auth_env": "MCP_GATEWAY_KEY",
        "infra_error_patterns": [],
    },
    # Suite v2's fixture: v1's files, unchanged, plus returns and regions.
    "filesystem-v2": {
        "name": "filesystem-v2",
        "transport": "stdio",
        "fixture": str(REPO_ROOT / "suites" / "fixtures" / "acme-shop-v2"),
        "auth_env": None,
        "infra_error_patterns": [],
    },
}


def recorded_address(target: dict[str, Any]) -> str | None:
    """Where the run's server was, as meta.json records it: the URL, or the
    fixture path relative to the repo, so records don't carry the local
    user name and folder layout."""
    if target.get("url"):
        return target["url"]
    fixture = target.get("fixture")
    if fixture is None:
        return None
    path = Path(fixture)
    return path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else fixture
