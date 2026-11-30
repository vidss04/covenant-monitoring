"""Borrower memory evaluation: replay all 32 test periods in calendar order, with and without memory.

People are simulated, and the simulation is stated in every record it writes:
  * graph reviewer - compares each new or changed graph element with the labelled gold graph (data/gold/kg_gold.json)
    and removes or fixes what the gold graph does not contain
  * analyst        - accepts a proposed finding when its cause matches the answer key, rejects it otherwise
Both act through cov.approval.ApprovalGate, so every memory change is tied to an audited decision.

Run: python -m eval.memory_eval   (also called by eval.run_eval)
"""
import json
import shutil
from collections import Counter

from cov.agent import PriorGuidedInvestigator
from cov.approval import ApprovalGate
from cov.audit import AuditLog
from cov.common import DATA, RESULTS, load_settings
from cov.memory import STRUCTURAL, MemoryStore, graph_delta
from cov.pipeline import Monitor

KEY = {(r["borrower"], r["period"]): r for r in json.loads((DATA / "gold" / "answer_key.json").read_text())}
GOLD = json.loads((DATA / "gold" / "kg_gold.json").read_text())
REVIEWER, ANALYST = ("reviewer.sim", "analyst"), ("analyst.sim", "analyst")


def reviewer_corrections(borrower, delta):
    """Simulated team review of graph changes against the labelled gold graph."""
    gn = {n["id"]: n for n in GOLD[borrower]["nodes"]}
    ge = {tuple(e) for e in GOLD[borrower]["edges"]}
    out = []
    for d in delta:
        if d["op"] == "add_edge":
            u, v, rel = d["edge"]
            if (u, v, rel) not in ge and u not in STRUCTURAL and v not in STRUCTURAL:
                out.append({"op": "remove_edge", "edge": [u, v, rel], "reason": "not in the agreement (reviewer)"})
        elif d["op"] in ("add_node", "change_node"):
            n = d["id"]
            if n in STRUCTURAL:
                continue
            if n not in gn:
                out.append({"op": "remove_node", "id": n, "reason": "not in the agreement (reviewer)"})
                continue
            for a in ("value", "threshold", "execution", "effective", "cap_type"):
                if a in gn[n] and gn[n][a] is not None and d["attrs"].get(a) != gn[n][a]:
                    out.append({"op": "set_attr", "id": n, "attr": a, "value": gn[n][a], "reason": "reviewer fix"})
    return out


def calendar_order():
    pairs = [(b.name, p.name) for b in sorted((DATA / "borrowers").iterdir()) for p in sorted((b / "packages").iterdir())]
    return sorted(pairs, key=lambda x: (x[1], x[0]))


def replay(memory_on, out_dir):
    audit_path = out_dir / ("audit_memory_on.jsonl" if memory_on else "audit_memory_off.jsonl")
    audit_path.unlink(missing_ok=True)
    store = None
    if memory_on:
        shutil.rmtree(out_dir / "state", ignore_errors=True)
        store = MemoryStore.from_settings(out_dir / "state", AuditLog(audit_path), load_settings())
    mon = Monitor(audit_path=audit_path, memory=store, investigator=None if memory_on else PriorGuidedInvestigator())
    gate = ApprovalGate(mon.audit, memory=store)
    rows = []
    for b, p in calendar_order():
        r = mon.run(b, p)
        k = KEY[(b, p)]
        row = {"borrower": b, "period": p, "status": r["provisional_status"], "expected": k["expected_status"],
               "steps": r.get("agent_steps", 0), "causes": sorted({f["cause"] for f in r["findings"]}),
               "expected_cause": k["expected_cause"]}
        # what a stateless run puts in front of the reviewer: its whole graph, rebuilt from the documents on hand
        fresh = mon.kg_builder.build(b, mon.available_documents(b, p))
        fresh_delta = graph_delta(None, fresh)
        row["stateless_review_elements"] = len(fresh_delta)
        row["stateless_errors_presented"] = len(reviewer_corrections(b, fresh_delta))
        row["stateless_docs_parsed"] = len(mon.available_documents(b, p))
        if memory_on:
            m = r["memory"]
            row.update({"graph_source": m["graph_source"], "docs_parsed": len(m["docs_parsed"]),
                        "review_elements": m["graph_review_pending"], "hypothesis_order": m["hypothesis_order"][:2],
                        "addback_over_cap_belief": m["beliefs"]["addback_over_cap"],
                        "repeat_flags": [f for f in r["flags"] if f.startswith("repeat:")]})
            corr = reviewer_corrections(b, m["graph_delta"]) if m["graph_review_pending"] else []
            row["corrections_made"] = len(corr)
            if m["graph_review_pending"]:
                gate.review_graph(r, *REVIEWER, corrections=corr, note="simulated reviewer: data/gold/kg_gold.json")
        for i, f in enumerate(r["findings"]):
            ok = f["cause"] == k["expected_cause"]
            gate.decide_finding(r, i, "accept" if ok else "reject", *ANALYST, note="simulated analyst: answer key")
        rows.append(row)
    return rows, store, AuditLog(audit_path)


def run(stateless_status=None, out_dir=None):
    out_dir = out_dir or RESULTS / "memory"
    out_dir.mkdir(parents=True, exist_ok=True)
    on, store, log_on = replay(True, out_dir)
    off, _, _ = replay(False, out_dir)
    stateless_status = stateless_status or {(r["borrower"], r["period"]): r["status"] for r in off}
    ent = log_on.entries()
    decisions = {e["entry_hash"] for e in ent if e["kind"] == "decision"}
    updates = [e["payload"] for e in ent if e["kind"] == "memory_update"]
    inv_on = [r for r in on if r["steps"]]
    inv_off = [r for r in off if r["steps"]]
    by_q = {}
    for r in on:
        q = by_q.setdefault(r["period"], Counter())
        q["stateless"] += r["stateless_review_elements"]
        q["memory"] += r["review_elements"]
    out = {
        "note": "Calendar-order replay. Graph reviewer and analyst are simulated from the gold graph and the answer key.",
        "status_identical_to_stateless": sum(r["status"] == stateless_status[(r["borrower"], r["period"])] for r in on),
        "status_identical_memory_off_vs_on": sum(a["status"] == b["status"] for a, b in zip(on, off)),
        "runs": len(on),
        "graph_review": {
            "elements_stateless": sum(r["stateless_review_elements"] for r in on),
            "elements_memory": sum(r["review_elements"] for r in on),
            "runs_needing_review_memory": sum(1 for r in on if r["review_elements"]),
            "docs_parsed_stateless": sum(r["stateless_docs_parsed"] for r in on),
            "docs_parsed_memory": sum(r["docs_parsed"] for r in on),
            "errors_presented_stateless": sum(r["stateless_errors_presented"] for r in on),
            "corrections_made_memory": sum(r["corrections_made"] for r in on),
            "by_quarter": {q: dict(c) for q, c in sorted(by_q.items())},
        },
        "investigator": {
            "invocations": len(inv_on), "steps_memory_off": sum(r["steps"] for r in inv_off),
            "steps_memory_on": sum(r["steps"] for r in inv_on),
            "causes_identical": sum(a["causes"] == b["causes"] for a, b in zip(on, off)),
            "rows": [{"borrower": a["borrower"], "period": a["period"], "cause": a["causes"], "steps_off": b["steps"],
                      "steps_on": a["steps"], "order_on": a["hypothesis_order"]} for a, b in zip(on, off) if a["steps"]],
        },
        "repeat_flags": [{"borrower": r["borrower"], "period": r["period"], "flag": f} for r in on for f in r["repeat_flags"]],
        "beliefs_final": {b: {c: v for c, v in store.load(b)["beliefs"].items() if v != [0, 0]} for b in store.borrowers()},
        "aih_over_cap_belief_by_period": [(r["period"], r["addback_over_cap_belief"]) for r in on if r["borrower"] == "AIH"],
        "peer_similarity": {b: dict(store.peers(b)) for b in store.borrowers()},
        "corrections": {b: store.load(b)["corrections"] for b in store.borrowers() if store.load(b)["corrections"]},
        "memory_updates": len(updates),
        "memory_updates_traced_to_decision": sum(u["decision_entry_hash"] in decisions for u in updates),
        "audit_chain_valid": log_on.verify_chain()[0],
        "rows": on,
    }
    (out_dir / "memory_metrics.json").write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    M = run()
    print(json.dumps({k: v for k, v in M.items() if k not in ("rows",)}, indent=1, default=str)[:4000])
