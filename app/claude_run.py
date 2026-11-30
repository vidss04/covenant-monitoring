"""Run the demo case (Apex, Q3 2025) with the Claude investigator via `claude -p`, and cache the result for the
walkthrough page.   python -m app.claude_run     (or: make demo-claude)

Everything except the investigator is the same deterministic pipeline. The cache lets the live demo show a real
Claude run without waiting 20-40 seconds in front of the room; the page can also re-run it live.
"""
import json
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cov import llm
from cov.agent_llm import ClaudeCLIInvestigator
from cov.common import RESULTS
from cov.pipeline import Monitor

B, P = "AIH", "2025-09-30"
CACHE = RESULTS / "demo_cache" / f"claude_investigator_{B}_{P}.json"


def run():
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    audit = CACHE.parent / "claude_run_audit.jsonl"
    audit.unlink(missing_ok=True)
    llm.USAGE.clear()
    mon = Monitor(audit_path=audit, investigator=ClaudeCLIInvestigator())
    for q in ("2024-12-31", "2025-03-31", "2025-06-30"):  # prior quarters: no gaps, so no model calls
        mon.run(B, q)
    t0 = time.time()
    r = mon.run(B, P)
    out = {"borrower": B, "period": P, "run_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "transport": "claude_cli", "model": llm.cli_model(), "wall_seconds": round(time.time() - t0, 1),
           "provisional_status": r["provisional_status"], "trace": r["agent_trace"],
           "findings": [f for f in r["findings"] if f.get("source") == "investigator"],
           "calls": list(llm.USAGE), "cost_usd": round(sum(u.get("cost_usd") or 0 for u in llm.USAGE), 4)}
    CACHE.write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    o = run()
    print(json.dumps({k: o[k] for k in ("model", "wall_seconds", "provisional_status", "findings", "cost_usd")}, indent=1))
    for t in o["trace"]:
        print(f"step {t['step']}: {t['tool']}({t['args']})  -- {t.get('reason', '')}")
