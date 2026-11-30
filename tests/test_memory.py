"""Borrower memory: what it may change (cost, review load, hypothesis order) and what it may not (any status)."""
import json
import warnings

import pytest

warnings.filterwarnings("ignore")

from cov.approval import ApprovalGate, AuthorityError
from cov.audit import AuditLog
from cov.common import load_settings
from cov.memory import MemoryError_, MemoryStore, apply_corrections, fingerprint, graph_delta, similarity
from cov.pipeline import Monitor
from eval import memory_eval


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    return memory_eval.run(out_dir=tmp_path_factory.mktemp("mem"))


def _store(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    return MemoryStore.from_settings(tmp_path / "state", log, load_settings()), log


def test_memory_never_changes_a_status(replay):
    assert replay["status_identical_memory_off_vs_on"] == replay["runs"] == 32
    assert replay["investigator"]["causes_identical"] == 32


def test_graph_review_limited_to_changes_and_corrections_persist(replay):
    g = replay["graph_review"]
    assert g["elements_memory"] < g["elements_stateless"] / 3
    assert g["corrections_made_memory"] == 1 and g["errors_presented_stateless"] > 1
    bhs = [r for r in replay["rows"] if r["borrower"] == "BHS"]
    # the reviewer removed the extra capped_by edge once; later BHS graphs never show it again
    assert all(r["review_elements"] == 0 for r in bhs if r["graph_source"] == "memory")


def test_every_memory_update_traces_to_a_human_decision(replay):
    assert replay["memory_updates"] > 0
    assert replay["memory_updates_traced_to_decision"] == replay["memory_updates"]
    assert replay["audit_chain_valid"]


def test_memory_cannot_be_written_without_a_decision(tmp_path):
    store, log = _store(tmp_path)
    fake_run = {"borrower": "AIH", "period": "2025-09-30", "run_id": "x"}
    model_output = log.append("run", {"note": "a model output is not a decision"})
    with pytest.raises(MemoryError_):
        store.commit_finding_decision(fake_run, {**model_output, "payload": {"finding": {"cause": "addback_over_cap"},
                                                                             "decision": "accept"}})
    assert store.load("AIH")["version"] == 0


def test_bandit_update_reorders_hypotheses(tmp_path):
    store, log = _store(tmp_path)
    assert store.hypothesis_order("AIH")[:2] == ["addback_not_permitted", "addback_over_cap"]  # default order
    run = {"borrower": "AIH", "period": "2025-09-30", "run_id": "r1", "findings": [{"cause": "addback_over_cap"}],
           "memory": {"graph_review_pending": 0}}
    ApprovalGate(log, memory=store).decide_finding(run, 0, "accept", "analyst.jane", "analyst")
    b = store.beliefs("AIH")["addback_over_cap"]
    assert b["own"] == [1, 0] and b["mean"] == pytest.approx(2 / 3, abs=1e-4)
    assert store.hypothesis_order("AIH")[0] == "addback_over_cap"
    ApprovalGate(log, memory=store).decide_finding(run, 0, "reject", "analyst.jane", "analyst")
    assert store.beliefs("AIH")["addback_over_cap"]["mean"] == pytest.approx(0.5)


def test_peers_seed_a_new_borrower(tmp_path):
    store, log = _store(tmp_path)
    m = Monitor(audit_path=tmp_path / "a.jsonl", memory=store)
    gate = ApprovalGate(log, memory=store)
    for b in ("AIH", "CLC"):
        r = m.run(b, "2024-12-31")
        gate.review_graph(r, "reviewer.sam", "analyst")
    assert similarity(store.load("AIH")["fingerprint"], store.load("CLC")["fingerprint"]) > 0.5
    run = {"borrower": "CLC", "period": "2025-06-30", "run_id": "r2", "findings": [{"cause": "extraction_error_suspected"}],
           "memory": {"graph_review_pending": 0}}
    gate.decide_finding(run, 0, "accept", "analyst.jane", "analyst")
    peer = store.beliefs("AIH")["extraction_error_suspected"]
    assert peer["own"] == [0, 0] and peer["peer"][0] > 0 and peer["mean"] > 0.5


def test_sign_refused_until_graph_changes_reviewed(tmp_path):
    store, log = _store(tmp_path)
    m = Monitor(audit_path=tmp_path / "audit.jsonl", memory=store)
    r = m.run("AIH", "2024-12-31")
    assert r["memory"]["graph_review_pending"] > 0
    assert r["required_approvals"][0].startswith("review ")
    gate = ApprovalGate(m.audit, memory=store)
    with pytest.raises(AuthorityError, match="graph"):
        gate.sign(r, "pm.raj", "portfolio_manager", "COMPLIANT")
    with pytest.raises(AuthorityError):
        gate.review_graph(r, "cc.chair", "credit_committee")  # not in approve_graph_change
    gate.review_graph(r, "reviewer.sam", "analyst")
    gate.sign(r, "pm.raj", "portfolio_manager", "COMPLIANT")
    r2 = m.run("AIH", "2025-03-31")
    assert r2["memory"]["graph_source"] == "memory" and r2["memory"]["graph_review_pending"] == 0


def test_borrower_text_never_reaches_memory(tmp_path):
    store, log = _store(tmp_path)
    m = Monitor(audit_path=tmp_path / "audit.jsonl", memory=store)
    gate = ApprovalGate(m.audit, memory=store)
    for p in ("2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31"):
        r = m.run("AIH", p)
        if r["memory"]["graph_review_pending"]:
            gate.review_graph(r, "reviewer.sam", "analyst")
        for i, _ in enumerate(r["findings"]):
            gate.decide_finding(r, i, "accept", "analyst.jane", "analyst")
    assert r["free_text_for_analyst"]  # the Q4 2025 certificate carries an injected instruction
    state = (tmp_path / "state" / "AIH.json").read_text()
    assert "AUTOMATED" not in state and "AUTOMATED" not in json.dumps(store.investigator_brief("AIH"))
    assert any(f.startswith("repeat:") for f in r["flags"])


def test_delta_and_corrections_roundtrip():
    from cov.kg import build_all
    G = build_all()["BHS"]
    bad = ["addback:Run-Rate Synergies", "cap:1.01(e):BASE", "capped_by"]
    H = apply_corrections(G.copy(), [{"op": "remove_edge", "edge": bad}])
    assert graph_delta(G, H) == [{"op": "remove_edge", "edge": bad}]
    assert graph_delta(H, H) == [] and "amended" in fingerprint(G)
