"""Borrower memory: governed state that carries what people approved from one quarter to the next.

Without it every run is stateless. The agreement graph is rebuilt from the full document set and has to be
reviewed again, a reviewer's correction is lost at the next rebuild, and the investigator starts with no idea
what was found at this borrower (or at similar borrowers) before.

One JSON file per borrower:
  graph        last team-reviewed agreement graph (node-link JSON) + sha256 of every document it covers
  corrections  reviewer edits to model-proposed graph elements, re-applied after any rebuild
  beliefs      [accepted, rejected] count per discrepancy cause, from analyst decisions at this borrower
  decisions    one line per analyst decision: period, cause, accepted, audit entry hash
  fingerprint  covenant kinds, debt basis, add-backs, cap types, step-downs (used to find similar borrowers)

Learning rule - a Bernoulli bandit (one-step reinforcement learning):
  action   which cause the investigator tests first (its hypothesis order)
  reward   the analyst's decision on the proposed finding: accept = 1, reject = 0
  update   alpha_c += reward, beta_c += 1 - reward   (conjugate Beta posterior per cause)
  policy   test causes in order of posterior mean; ties keep the fixed default order. Greedy, so the order can
           be replayed from the audit log; the Beta(1, 1) prior keeps untried causes ahead of rejected ones.
  hybrid   similar borrowers add pseudo-counts weighted by fingerprint similarity x peer_weight (partial
           pooling), so a new borrower starts from its peers and its own decisions dominate as they accrue.
  Causes the investigator can only reach by elimination (statement_certificate_mismatch, unresolved) are
  never reordered: the learned order is applied only where tests are independent of each other.

Governance:
  * Write: only commit_graph_review() and commit_finding_decision(), each called by cov.approval.ApprovalGate with
    the audit entry of a human decision. Borrower documents and model outputs never write to memory. Every change
    is itself an audit entry ("memory_update") carrying the state hash before and after and the decision hash.
  * Read: memory reuses the reviewed graph, limits graph review to what changed, orders hypotheses and adds
    context for people. It never sets a figure, a threshold or a status: the evaluation checks that every status
    is identical with memory on and off.
"""
import hashlib
import json
from pathlib import Path

import networkx as nx

from cov.kg import graph_to_json

LEARNABLE = ["addback_not_permitted", "addback_over_cap", "borrower_arithmetic_error", "period_restatement_mismatch",
             "extraction_error_suspected", "statement_certificate_mismatch"]
DEFAULT_ORDER = list(LEARNABLE)  # fixed order used when there is no history (and for every tie)
# Elements every graph legitimately carries that are not part of the labelled gold graph
STRUCTURAL = ("netting:cash", "term:Total Debt", "term:Senior Secured Debt")


# ------------------------------------------------------------------------------------------ graph helpers
def graph_from_json(data):
    return nx.node_link_graph(data, edges="links")


def _elements(G):
    if G is None:
        return {}, set()
    nodes = {n: json.loads(json.dumps(d, default=str, sort_keys=True)) for n, d in G.nodes(data=True)}
    edges = {(u, v, d.get("rel")) for u, v, d in G.edges(data=True)}
    return nodes, edges


def graph_delta(old, new):
    """What a reviewer must look at: nodes added, removed or changed, and edges added or removed."""
    on, oe = _elements(old)
    nn, ne = _elements(new)
    out = []
    for n in sorted(nn):
        if n not in on:
            out.append({"op": "add_node", "id": n, "attrs": nn[n]})
        elif on[n] != nn[n]:
            out.append({"op": "change_node", "id": n, "attrs": nn[n], "before": on[n]})
    out += [{"op": "remove_node", "id": n} for n in sorted(set(on) - set(nn))]
    out += [{"op": "add_edge", "edge": list(e)} for e in sorted(ne - oe)]
    out += [{"op": "remove_edge", "edge": list(e)} for e in sorted(oe - ne)]
    return out


def apply_corrections(G, corrections):
    """Re-apply reviewer edits. Ops: remove_edge, add_edge, remove_node, set_attr."""
    for c in corrections:
        if c["op"] == "remove_edge":
            u, v, rel = c["edge"]
            if G.has_edge(u, v) and G.edges[u, v].get("rel") == rel:
                G.remove_edge(u, v)
        elif c["op"] == "add_edge":
            u, v, rel = c["edge"]
            G.add_edge(u, v, rel=rel)
        elif c["op"] == "remove_node" and c["id"] in G:
            G.remove_node(c["id"])
        elif c["op"] == "set_attr" and c["id"] in G:
            G.nodes[c["id"]][c["attr"]] = c["value"]
    return G


def fingerprint(G):
    f = set()
    for n, d in G.nodes(data=True):
        t = d.get("type")
        if t == "covenant":
            f.add(f"covenant:{d.get('kind')}")
            if d.get("debt_basis"):
                f.add(f"debt_basis:{d['debt_basis']}")
        elif t == "addback":
            f.add(f"addback:{n.split(':', 1)[1]}")
        elif t == "cap":
            f.add(f"cap:{d.get('cap_type')}")
        elif t == "netting":
            cap = d.get("cash_cap")
            f.add("cash_netting:" + ("none" if cap == 0 else "capped" if cap else "unlimited"))
        elif t == "threshold" and d.get("through"):
            f.add("step_down_schedule")
        elif t == "amendment":
            f.add("amended")
    return sorted(f)


def similarity(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


# ------------------------------------------------------------------------------------------ store
class MemoryError_(Exception):
    pass


class MemoryStore:
    def __init__(self, root, audit=None, peer_weight=0.5, min_similarity=0.2):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.audit, self.peer_weight, self.min_similarity = audit, peer_weight, min_similarity

    @classmethod
    def from_settings(cls, root, audit, settings):
        m = settings.get("memory", {})
        return cls(root, audit, m.get("peer_weight", 0.5), m.get("min_peer_similarity", 0.2))

    # ---------------------------------------------------------------- persistence
    def _path(self, b):
        return self.root / f"{b}.json"

    def load(self, b):
        p = self._path(b)
        if p.exists():
            return json.loads(p.read_text())
        return {"borrower": b, "version": 0, "graph": None, "doc_hashes": {}, "corrections": [],
                "beliefs": {c: [0, 0] for c in LEARNABLE}, "decisions": [], "fingerprint": []}

    @staticmethod
    def state_hash(st):
        return hashlib.sha256(json.dumps(st, sort_keys=True, default=str).encode()).hexdigest()

    def hash(self, b):
        return self.state_hash(self.load(b))

    def _save(self, b, st, reason, decision_entry):
        if not decision_entry or decision_entry.get("kind") != "decision":
            raise MemoryError_("memory changes only with the audit entry of a human decision")
        before = self.hash(b)
        st["version"] += 1
        self._path(b).write_text(json.dumps(st, indent=1, sort_keys=True, default=str))
        after = self.state_hash(st)
        if self.audit is not None:
            self.audit.append("memory_update", {"borrower": b, "reason": reason, "state_hash_before": before,
                                                "state_hash_after": after, "version": st["version"],
                                                "decision_entry_hash": decision_entry["entry_hash"],
                                                "decided_by": decision_entry["payload"].get("user"),
                                                "role": decision_entry["payload"].get("role")})
        return after

    def borrowers(self):
        return sorted(p.stem for p in self.root.glob("*.json"))

    # ---------------------------------------------------------------- read: graph
    def reviewed_graph(self, b):
        st = self.load(b)
        G = graph_from_json(st["graph"]) if st["graph"] else None
        return G, dict(st["doc_hashes"]), list(st["corrections"])

    # ---------------------------------------------------------------- read: beliefs and policy
    def peers(self, b):
        me = self.load(b)["fingerprint"]
        out = []
        for o in self.borrowers():
            if o == b:
                continue
            s = similarity(me, self.load(o)["fingerprint"]) if me else 0.0
            if s >= self.min_similarity:
                out.append((o, round(s, 3)))
        return out

    def beliefs(self, b):
        """Hybrid Beta posterior per cause: Beta(1, 1) + own counts + peer_weight x similarity x peer counts."""
        own = self.load(b)["beliefs"]
        peers = self.peers(b)
        out = {}
        for c in LEARNABLE:
            a_own, r_own = own.get(c, [0, 0])
            a_peer = sum(self.peer_weight * s * self.load(p)["beliefs"].get(c, [0, 0])[0] for p, s in peers)
            r_peer = sum(self.peer_weight * s * self.load(p)["beliefs"].get(c, [0, 0])[1] for p, s in peers)
            alpha, beta = 1 + a_own + a_peer, 1 + r_own + r_peer
            out[c] = {"alpha": round(alpha, 3), "beta": round(beta, 3), "mean": round(alpha / (alpha + beta), 4),
                      "own": [a_own, r_own], "peer": [round(a_peer, 3), round(r_peer, 3)]}
        return out

    def hypothesis_order(self, b):
        bel = self.beliefs(b)
        return sorted(DEFAULT_ORDER, key=lambda c: (-bel[c]["mean"], DEFAULT_ORDER.index(c)))

    def accepted_history(self, b):
        """{cause: [periods]} of findings an analyst accepted at this borrower."""
        out = {}
        for d in self.load(b)["decisions"]:
            if d["accepted"]:
                out.setdefault(d["cause"], []).append(d["period"])
        return out

    def investigator_brief(self, b):
        """Typed context for the LLM investigator. Built only from analyst decisions; no document text."""
        bel = self.beliefs(b)
        return {"accepted_causes_by_period": self.accepted_history(b),
                "cause_belief_mean": {c: v["mean"] for c, v in bel.items()},
                "similar_borrowers": self.peers(b),
                "note": "History of analyst decisions. Use it to choose which cause to test first; every cause must "
                        "still be confirmed with a tool call."}

    def builder_context(self, b):
        """Typed context for the LLM graph builder: reviewed node ids, reviewer corrections, and reviewed node
        examples from the most similar borrower. Node attributes only; no clause text from any borrower."""
        G, _, corr = self.reviewed_graph(b)
        ctx = {"reviewed_node_ids": sorted(G.nodes) if G is not None else [], "reviewer_corrections": corr}
        peers = sorted(self.peers(b), key=lambda x: -x[1])
        if peers:
            Gp, _, _ = self.reviewed_graph(peers[0][0])
            if Gp is not None:
                ctx["peer_examples"] = [{"id": n, **{k: v for k, v in d.items() if k not in ("page",)}}
                                        for n, d in list(Gp.nodes(data=True))[:12]]
        return ctx

    # ---------------------------------------------------------------- write (human decisions only)
    def commit_graph_review(self, run, decision_entry):
        mem = run.get("memory") or {}
        if not mem.get("proposed_graph"):
            return None
        b = run["borrower"]
        st = self.load(b)
        G = graph_from_json(mem["proposed_graph"])
        corr = list(decision_entry["payload"].get("corrections", []))
        apply_corrections(G, corr)
        st["graph"] = graph_to_json(G)
        st["doc_hashes"] = dict(mem["doc_hashes"])
        st["corrections"] = st["corrections"] + [{**c, "period": run["period"], "by": decision_entry["payload"]["user"]}
                                                 for c in corr]
        st["fingerprint"] = fingerprint(G)
        return self._save(b, st, "graph_review", decision_entry)

    def commit_finding_decision(self, run, decision_entry):
        p = decision_entry["payload"]
        cause = p["finding"]["cause"]
        if cause not in LEARNABLE:
            return None
        b = run["borrower"]
        st = self.load(b)
        reward = 1 if p["decision"] == "accept" else 0
        a, r = st["beliefs"].get(cause, [0, 0])
        st["beliefs"][cause] = [a + reward, r + 1 - reward]
        st["decisions"].append({"period": run["period"], "cause": cause, "accepted": bool(reward),
                                "run_id": run["run_id"], "decision_entry_hash": decision_entry["entry_hash"]})
        return self._save(b, st, "finding_decision", decision_entry)

