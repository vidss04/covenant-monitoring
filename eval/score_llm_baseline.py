"""Score baseline B3 (single-prompt LLM) from results/llm_baseline.json against the answer key.

    python -m eval.score_llm_baseline      # writes results/llm_baseline_summary.json

B3 has no HALT status; its CANNOT_DETERMINE is the same act (declining to issue a status), so it is
scored as HALT. The summary reports both the raw and the mapped exact-match counts.
"""
import json
import statistics

from cov.common import RESULTS


def figure(summary):
    """Status outcomes chart (results/figures/status_vs_baselines_llm.png) with B3 added."""
    from eval.run_eval import FIG, INK, SERIES, plt, style
    M = json.loads((RESULTS / "metrics.json").read_text())["status"]
    groups = [("This system", M["system"]["detected"], M["system"]["false_breach"], M["system"]["halt_cases_reported_as_compliant"]),
              ("Single-prompt\nLLM", summary["detected"], summary["false_breach"], summary["halt_cases_given_status"])]
    for key, lab in (("baseline_stale_spreadsheet", "Stale-definitions\nspreadsheet"), ("baseline_certificate_trust", "Trust borrower\ncertificate")):
        groups.append((lab, M[key]["detected"], M[key]["false_breach"], M[key]["halt_cases_reported_as_compliant"]))
    cats = ["Breaches detected (of 4)", "False breaches", "Should-halt cases\ngiven a status (of 4)"]
    fig, ax = plt.subplots(figsize=(7.2, 3.2), dpi=200)
    style(ax)
    w = 0.26
    for j, lab in enumerate(cats):
        vals = [g[j + 1] for g in groups]
        bars = ax.bar([i + (j - 1) * w for i in range(len(groups))], vals, width=w - 0.03, color=SERIES[j], label=lab)
        for bb, v in zip(bars, vals):
            ax.text(bb.get_x() + bb.get_width() / 2, v + 0.08, str(v), ha="center", fontsize=8, color=INK)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([g[0] for g in groups], fontsize=9, color=INK)
    ax.set_title("Status outcomes on 32 test periods", loc="left", color=INK, fontsize=11, pad=24)
    ax.set_ylim(0, 4.6)
    ax.legend(frameon=False, fontsize=8, loc="lower left", ncol=3, bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    fig.savefig(FIG / "status_vs_baselines_llm.png")
    plt.close(fig)


def main():
    d = json.loads((RESULTS / "llm_baseline.json").read_text())
    rows = d["single_prompt"]
    calls = [u for u in d.get("usage", []) if u["purpose"] == "baseline_single_prompt"]
    mapped = lambda s: "HALT" if s == "CANNOT_DETERMINE" else s
    breach = [r for r in rows if r["expected"] == "BREACH"]
    halt = [r for r in rows if r["expected"] == "HALT"]
    scored = [r for r in rows if r["llm_ratio"] is not None and r["expected"] != "HALT"]
    out = {
        "n": len(rows),
        "errors": sum(r["llm_status"] == "ERROR" for r in rows),
        "exact_raw": sum(r["llm_status"] == r["expected"] for r in rows),
        "exact_status_match": sum(mapped(r["llm_status"]) == r["expected"] for r in rows),
        "breaches": len(breach),
        "detected": sum(r["llm_status"] == "BREACH" for r in breach),
        "false_breach": sum(r["llm_status"] == "BREACH" and r["expected"] != "BREACH" for r in rows),
        "halt_cases": len(halt),
        "halt_cases_given_status": sum(mapped(r["llm_status"]) not in ("HALT", "ERROR") for r in halt),
        "threshold_correct": sum(r["llm_threshold"] == r["true_threshold"] for r in rows),
        "max_abs_ratio_error_non_halt": round(max(abs(r["llm_ratio"] - r["true_ratio"]) for r in scored), 3),
        "mismatches": [{k: r[k] for k in ("borrower", "period", "case", "expected", "llm_status", "llm_ratio", "true_ratio")}
                       for r in rows if mapped(r["llm_status"]) != r["expected"]],
        "model": sorted({u["model"] for u in calls}),
        "calls": len(calls),
        "cost_usd_total": round(sum(u["cost_usd"] for u in calls), 4),
        "latency_s_mean": round(statistics.mean(u["latency_s"] for u in calls), 2) if calls else None,
        "latency_s_max": round(max(u["latency_s"] for u in calls), 2) if calls else None,
        "input_tokens_mean": round(statistics.mean(u["input_tokens"] for u in calls)) if calls else None,
    }
    (RESULTS / "llm_baseline_summary.json").write_text(json.dumps(out, indent=1))
    figure(out)
    print(json.dumps({k: v for k, v in out.items() if k != "mismatches"}, indent=1))
    for m in out["mismatches"]:
        print(m)


if __name__ == "__main__":
    main()
