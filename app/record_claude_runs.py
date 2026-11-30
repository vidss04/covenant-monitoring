"""Record the Claude investigator on the benchmark quarters that need an investigation, so the hosted prototype can
show what Claude did without calling it there.   python -m app.record_claude_runs   (make record-claude)

Runs locally through `claude -p` (your Claude Code login). Each recording is keyed by the SHA-256 of the two PDFs, so
the prototype shows it only when someone uploads byte-identical files (e.g. from demo_files/ or the Reference data tab).
The engine, verification and status are unchanged; only the investigator's proposals are recorded.
"""
import json
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cov import llm
from cov.agent import PriorGuidedInvestigator
from cov.agent_llm import ClaudeStepInvestigator
from cov.audit import sha256_file
from cov.common import DATA
from datagen.spec import TEST_PERIODS

OUT = ROOT / "recorded_runs"
# the 7 benchmark quarters whose certificate gap goes to the investigator (eval: discrepancy rows with steps > 0)
TARGETS = [("AIH", "2025-09-30"), ("AIH", "2025-12-31"), ("AIH", "2026-06-30"), ("BHS", "2024-12-31"),
           ("BHS", "2025-06-30"), ("BHS", "2025-12-31"), ("DSW", "2025-12-31")]


def key(fin_hash, cert_hash, use_xbrl=True):
    return f"{fin_hash[:16]}-{cert_hash[:16]}-{'xbrl' if use_xbrl else 'private'}"


def record(bid, period):
    from cov.pipeline import Monitor
    pkg = DATA / "borrowers" / bid / "packages" / period
    tmp = OUT / "_audit.jsonl"
    rule = Monitor(audit_path=tmp, investigator=PriorGuidedInvestigator())
    mon = Monitor(audit_path=tmp, investigator=PriorGuidedInvestigator())
    for q in [p for p in TEST_PERIODS if p < period]:
        rule.run(bid, q)
        mon.run(bid, q)
    rr = rule.run(bid, period)
    mon.investigator = ClaudeStepInvestigator()
    n0, t0 = len(llm.USAGE), time.time()
    r = mon.run(bid, period)
    calls = llm.USAGE[n0:]
    tmp.unlink(missing_ok=True)
    rule_causes = sorted({f["cause"] for f in rr["findings"] if f.get("source") == "investigator"})
    cl = [f for f in r["findings"] if f.get("source") == "investigator"]
    return {"borrower": bid, "period": period, "recorded_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "transport": "claude_cli", "model": llm.cli_model(), "use_xbrl": True,
            "input_hashes": {"financials.pdf": sha256_file(pkg / "financials.pdf"), "certificate.pdf": sha256_file(pkg / "certificate.pdf")},
            "provisional_status": r["provisional_status"], "trace": r["agent_trace"], "findings": cl,
            "rule_causes": rule_causes, "rule_steps": rr.get("agent_steps", 0),
            "same_causes_as_rule": sorted({f["cause"] for f in cl}) == rule_causes,
            "model_calls": len(calls), "wall_seconds": round(time.time() - t0, 1),
            "cost_usd_list_equivalent": round(sum(c.get("cost_usd") or 0 for c in calls), 4)}


def main():
    OUT.mkdir(exist_ok=True)
    index = json.loads((OUT / "index.json").read_text()) if (OUT / "index.json").exists() else {}
    for bid, period in TARGETS:
        rec = record(bid, period)
        name = f"{bid}_{period}.json"
        (OUT / name).write_text(json.dumps(rec, indent=1, default=str))
        index[key(rec["input_hashes"]["financials.pdf"], rec["input_hashes"]["certificate.pdf"])] = name
        (OUT / "index.json").write_text(json.dumps(index, indent=1, sort_keys=True))
        print(f"{bid} {period}: {rec['provisional_status']}, claude {sorted({f['cause'] for f in rec['findings']})} "
              f"vs rule {rec['rule_causes']}, {rec['model_calls']} calls, {rec['wall_seconds']} s", flush=True)


if __name__ == "__main__":
    main()
