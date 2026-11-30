"""Claude-driven ReAct policy over the same read-only Toolbox as RuleInvestigator.

The model sees only what the tools return (typed numbers, enums, citations). It never receives
clause text or certificate text, and the tool layer has no write operations.
"""
import json

from cov import llm
from cov.agent import CAUSES, TOOL_SPECS, BudgetExceeded

SYSTEM = (
    "You investigate why a lender's covenant calculation differs from a borrower's compliance certificate. "
    "Use the tools to find the cause of each discrepancy. You cannot change any figure or decide compliance; "
    "you only propose causes from this closed set: " + ", ".join(CAUSES) + ". "
    "Cite pages/sections returned by tools. If you cannot explain a gap, use 'unresolved'. "
    "Call submit_findings exactly once when done."
)


class ClaudeInvestigator:
    name = "claude"

    def investigate(self, tb):
        msg = "Investigate the discrepancies for this test period. Start with list_discrepancies."
        if tb.ctx.get("memory_brief"):  # typed history of analyst decisions (cov.memory); never document text
            msg += "\nBorrower memory (analyst decisions only): " + json.dumps(tb.ctx["memory_brief"])
        msgs = [{"role": "user", "content": msg}]
        try:
            while True:
                resp = llm.call("agent", system=SYSTEM, tools=TOOL_SPECS, messages=msgs)
                msgs.append({"role": "assistant", "content": resp.content})
                uses = [b for b in resp.content if b.type == "tool_use"]
                if not uses or resp.stop_reason == "end_turn" and not uses:
                    return [{"component": "*", "cause": "unresolved", "citations": [],
                             "explanation": "agent stopped without submitting findings"}]
                results = []
                for u in uses:
                    if u.name == "submit_findings":
                        out = []
                        for f in u.input.get("findings", []):
                            if f.get("cause") not in CAUSES:  # closed set enforced in code
                                f = {**f, "cause": "unresolved", "explanation": f"invalid cause {f.get('cause')!r}"}
                            out.append(f)
                        tb.trace.append({"step": len(tb.trace) + 1, "tool": "submit_findings", "args": u.input})
                        return out
                    fn = getattr(tb, u.name, None)
                    allowed = {t["name"] for t in TOOL_SPECS}
                    if fn is None or u.name not in allowed:
                        res = {"error": f"unknown tool {u.name!r}"}
                    else:
                        try:
                            res = fn(**(u.input or {}))
                        except BudgetExceeded:
                            raise
                        except Exception as e:  # bad arguments etc.: tell the model, don't crash the run
                            res = {"error": f"{type(e).__name__}: {e}"}
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(res, default=str)})
                msgs.append({"role": "user", "content": results})
        except BudgetExceeded:
            return [{"component": "*", "cause": "unresolved", "citations": [],
                     "explanation": f"step budget of {tb.budget} exhausted"}]


CLI_SYSTEM = SYSTEM + (
    " You work one step at a time. Each reply chooses exactly one action: a tool name with its args, or "
    "submit_findings with the findings. Tool results so far are given to you as JSON. Tools: "
    + "; ".join(f"{t['name']}: {t['description']} args {json.dumps(t['input_schema'].get('properties', {}))}"
                for t in TOOL_SPECS if t["name"] != "submit_findings")
    + ". Do not repeat a call whose result you already have."
)

ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": [t["name"] for t in TOOL_SPECS]},
        "args": {"type": "object", "properties": {"name": {"type": "string"}, "field": {"type": "string"},
                                                  "component": {"type": "string"}}},
        "reason": {"type": "string", "description": "One short sentence: why this action."},
        "findings": {"type": "array", "items": {"type": "object", "properties": {
            "component": {"type": "string"}, "cause": {"type": "string", "enum": CAUSES},
            "explanation": {"type": "string"}, "citations": {"type": "array", "items": {"type": "string"}}},
            "required": ["component", "cause"]}},
    },
    "required": ["action", "reason"],
}


class ClaudeStepInvestigator:
    """ReAct policy, one structured model call per step, on either transport: `claude -p` (Claude Code login) or the
    Anthropic API (ANTHROPIC_API_KEY, used on the hosted site). Each call sees the task, the tool results so far
    (typed JSON only) and the memory brief, and returns one JSON action. The Toolbox enforces the step budget and is
    read-only; causes outside the closed set are rejected in code."""

    @property
    def name(self):
        return "claude_cli" if llm.transport() == "claude_cli" else "claude_api"

    def investigate(self, tb):
        brief = tb.ctx.get("memory_brief")
        history, reasons = [], []
        try:
            for _ in range(tb.budget + 3):  # hard cap on model calls, even if every call has bad arguments
                user = ("Investigate the discrepancies for this test period. Start with list_discrepancies.\n"
                        + (f"Borrower memory (analyst decisions only): {json.dumps(brief)}\n" if brief else "")
                        + f"Tool results so far: {json.dumps(history, default=str)}\n"
                        + f"Steps used: {len(tb.trace)} of {tb.budget}. Choose the next action.")
                a = llm.forced_tool("agent_step", CLI_SYSTEM, user, "next_action", ACTION_SCHEMA)
                reasons.append(a.get("reason", ""))
                if a["action"] == "submit_findings":
                    out = []
                    for f in a.get("findings") or []:
                        if f.get("cause") not in CAUSES:
                            f = {**f, "cause": "unresolved", "explanation": f"invalid cause {f.get('cause')!r}"}
                        out.append(f)
                    tb.trace.append({"step": len(tb.trace) + 1, "tool": "submit_findings", "args": {"findings": out},
                                     "reason": a.get("reason", "")})
                    return out or [{"component": "*", "cause": "unresolved", "citations": [],
                                    "explanation": "agent submitted no findings"}]
                fn = getattr(tb, a["action"], None)
                args = {k: v for k, v in (a.get("args") or {}).items() if v not in (None, "")}
                try:
                    res = fn(**args)
                except BudgetExceeded:
                    raise
                except Exception as e:  # bad arguments: report back to the model, don't crash the run
                    res = {"error": f"{type(e).__name__}: {e}"}
                if tb.trace and tb.trace[-1]["tool"] == a["action"]:
                    tb.trace[-1]["reason"] = a.get("reason", "")
                history.append({"tool": a["action"], "args": args, "result": res})
            return [{"component": "*", "cause": "unresolved", "citations": [],
                     "explanation": "agent did not submit findings within the call limit"}]
        except BudgetExceeded:
            return [{"component": "*", "cause": "unresolved", "citations": [],
                     "explanation": f"step budget of {tb.budget} exhausted"}]


ClaudeCLIInvestigator = ClaudeStepInvestigator  # earlier name, kept for scripts that import it
