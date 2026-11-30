"""The claude -p investigator loop, with the model replaced by scripted replies (no CLI calls in tests)."""
import warnings

warnings.filterwarnings("ignore")

from cov import llm
from cov.agent_llm import ClaudeCLIInvestigator
from cov.pipeline import Monitor


def _run_with(monkeypatch, tmp_path, replies):
    it = iter(replies)
    monkeypatch.setattr(llm, "cli_structured", lambda *a, **k: next(it))
    m = Monitor(audit_path=tmp_path / "a.jsonl", investigator=ClaudeCLIInvestigator())
    for q in ("2024-12-31", "2025-03-31", "2025-06-30"):
        m.run("AIH", q)
    return m.run("AIH", "2025-09-30")


def test_cli_policy_uses_toolbox_and_closed_set(monkeypatch, tmp_path):
    r = _run_with(monkeypatch, tmp_path, [
        {"action": "list_discrepancies", "args": {}, "reason": "start"},
        {"action": "check_cap", "args": {"name": "Pro Forma Cost Savings"}, "reason": "cap"},
        {"action": "submit_findings", "reason": "done", "findings": [
            {"component": "addback::Pro Forma Cost Savings", "cause": "addback_over_cap", "citations": ["BASE:1.01(c)"]},
            {"component": "lev_ratio", "cause": "made_up_cause"}]}])
    assert r["provisional_status"] == "BREACH"  # set by the engine, whatever the model says
    causes = [f["cause"] for f in r["findings"]]
    assert causes == ["addback_over_cap", "unresolved"]  # out-of-set cause rejected in code
    assert [t["tool"] for t in r["agent_trace"]] == ["list_discrepancies", "check_cap", "submit_findings"]
    assert r["agent_trace"][1]["reason"] == "cap"


def test_cli_policy_bad_args_cannot_loop_forever(monkeypatch, tmp_path):
    bad = {"action": "check_cap", "args": {"wrong": "x"}, "reason": "bad"}
    r = _run_with(monkeypatch, tmp_path, [bad] * 50)
    assert r["findings"][-1]["cause"] == "unresolved"
