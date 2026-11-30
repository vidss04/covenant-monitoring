"""Inputs the report builder reads that are not in metrics.json: the worked case (Apex Q3 2025) and the
per-case table. Both come from the evaluation audit log.   python -m report.prep_report_inputs
Writes results/report_inputs/aih.json and results/report_inputs/caserows.json."""
import json

from cov.audit import AuditLog
from cov.common import DATA, RESULTS

OUT = RESULTS / "report_inputs"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    key = {(r["borrower"], r["period"]): r for r in json.loads((DATA / "gold" / "answer_key.json").read_text())}
    entries = [e for e in AuditLog(RESULTS / "audit_log.jsonl").entries() if e["kind"] == "run"]
    runs = [e["payload"] for e in entries]
    w = next(e for e in entries if e["payload"]["borrower"] == "AIH" and e["payload"]["period"] == "2025-09-30")["payload"]
    (OUT / "aih.json").write_text(json.dumps({
        "memo": w["memo"], "trace": w["agent_trace"], "terms_reasons": w["terms"]["reasons"],
        "audit_keys": list(w.keys()), "input_hashes": w["input_hashes"], "settings": w["settings"]}, indent=1, default=str))
    rows = []
    for r in runs:
        k = key[(r["borrower"], r["period"])]
        e = r.get("engine")
        rows.append([r["borrower"], r["period"][:7], k["case"].replace("_", " "), k["expected_status"], r["provisional_status"],
                     f"{e['lev_ratio']:.2f}x / {e['lev_threshold']:.2f}x" if e else "-",
                     ", ".join(sorted({f["cause"].replace("_", " ") for f in r["findings"]})) or "-"])
    (OUT / "caserows.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
