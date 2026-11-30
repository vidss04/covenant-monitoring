"""Claude client with usage logging. Two transports, chosen by config (agent.llm_transport) or the
COV_LLM_TRANSPORT environment variable:

  claude_cli     - `claude -p` (Claude Code CLI) with --json-schema structured output. Runs on the user's
                   Claude login; no API key needed. Every built-in tool, MCP server, hook, setting file and
                   slash command is switched off, and it runs in an empty directory, so the model only sees
                   the prompt we send. Default.
  anthropic_sdk  - Anthropic Python SDK; needs ANTHROPIC_API_KEY. Supports native tool use (ClaudeInvestigator).

Structured calls (forced_tool) work on both. The tool-using investigator uses native tool calls on the SDK and
a JSON action loop on the CLI (cov/agent_llm.py ClaudeCLIInvestigator).
"""
import json
import os
import shutil
import subprocess
import tempfile
import time

from cov.common import load_settings

USAGE = []  # one row per call: purpose, transport, model, tokens, cost, latency


class LLMError(Exception):
    pass


def transport():
    """Explicit choice (env, then config) wins; with no claude CLI but an API key (e.g. the hosted site), use the API."""
    t = os.environ.get("COV_LLM_TRANSPORT") or load_settings()["agent"].get("llm_transport", "claude_cli")
    if t == "claude_cli" and not shutil.which("claude") and os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic_sdk"
    return t


def available():
    if transport() == "claude_cli":
        return shutil.which("claude") is not None
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


# ------------------------------------------------------------------------------------------ claude -p
def cli_model():
    return load_settings()["agent"].get("cli_model", "claude-sonnet-5-5")


def cli_structured(purpose, system, user, schema, model=None, timeout=None):
    """One `claude -p` call that must return JSON matching `schema`. Returns the parsed object."""
    exe = shutil.which("claude")
    if not exe:
        raise LLMError("claude CLI not found on PATH")
    model = model or cli_model()
    timeout = timeout or load_settings()["agent"].get("cli_timeout_s", 180)
    cmd = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(schema), "--tools", "",
           "--system-prompt", system, "--model", model, "--no-session-persistence", "--setting-sources", "",
           "--strict-mcp-config", "--disable-slash-commands"]
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="cov_llm_") as cwd:  # empty dir: no CLAUDE.md, no project files
        proc = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=cwd, timeout=timeout)
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise LLMError(f"claude -p returned no JSON (exit {proc.returncode}): {(proc.stderr or proc.stdout)[:300]}")
    u = out.get("usage", {})
    USAGE.append({"purpose": purpose, "transport": "claude_cli", "model": model,
                  "input_tokens": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                  "output_tokens": u.get("output_tokens", 0), "cost_usd": out.get("total_cost_usd"),
                  "latency_s": round(time.time() - t0, 2)})
    if out.get("is_error") or out.get("structured_output") is None:
        raise LLMError(f"claude -p failed ({out.get('subtype')}): {str(out.get('result'))[:300]}")
    return out["structured_output"]


# ------------------------------------------------------------------------------------------ Anthropic SDK
def client():
    import anthropic
    return anthropic.Anthropic()


def call(purpose, **kwargs):
    """Anthropic SDK messages call (native tool use). Requires ANTHROPIC_API_KEY."""
    kwargs.setdefault("model", load_settings()["agent"]["llm_model"])
    kwargs.setdefault("max_tokens", 2000)
    t0 = time.time()
    resp = client().messages.create(**kwargs)
    USAGE.append({"purpose": purpose, "transport": "anthropic_sdk", "model": kwargs["model"],
                  "input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
                  "latency_s": round(time.time() - t0, 2)})
    return resp


def forced_tool(purpose, system, user, tool_name, schema, **kw):
    """Structured output: a dict validated against `schema`, on either transport."""
    if transport() == "claude_cli":
        return cli_structured(purpose, system, user, schema)
    kw.setdefault("model", cli_model())  # same model on both transports
    resp = call(purpose, system=system, messages=[{"role": "user", "content": user}],
                tools=[{"name": tool_name, "description": "Return the structured result.", "input_schema": schema}],
                tool_choice={"type": "tool", "name": tool_name}, **kw)
    for b in resp.content:
        if b.type == "tool_use":
            return b.input
    raise LLMError("no structured output returned")
