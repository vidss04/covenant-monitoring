"""Human authority gate. The system computes and proposes; only these functions record decisions,
and each checks the caller's role against the delegation-of-authority matrix in config/settings.json.
Nothing in cov.pipeline or cov.agent calls these functions.
"""
from cov.common import load_settings


class AuthorityError(Exception):
    pass


class ApprovalGate:
    def __init__(self, audit, settings=None, memory=None):
        self.audit = audit
        self.settings = settings or load_settings()
        self.memory = memory  # cov.memory.MemoryStore: written only here, after a decision is logged

    def _check(self, action, role):
        allowed = self.settings["authority"][action]
        if role not in allowed:
            raise AuthorityError(f"role '{role}' may not '{action}' (allowed: {allowed})")

    def _decisions(self, run_id):
        return [e["payload"] for e in self.audit.entries() if e["kind"] == "decision" and e["payload"]["run_id"] == run_id]

    def decide_finding(self, run, idx, decision, user, role, note=""):
        assert decision in ("accept", "reject")
        self._check("accept_finding", role)
        entry = self.audit.append("decision", {"run_id": run["run_id"], "action": "finding", "finding_index": idx,
                                               "finding": run["findings"][idx], "decision": decision,
                                               "user": user, "role": role, "note": note})
        if self.memory is not None and run.get("memory"):
            self.memory.commit_finding_decision(run, entry)  # reward for the learned hypothesis order
        return entry

    def review_graph(self, run, user, role, corrections=(), note=""):
        """Team review of the agreement-graph elements this run added or changed. Corrections are reviewer
        edits (remove_edge / add_edge / remove_node / set_attr); memory stores them and re-applies them."""
        self._check("approve_graph_change", role)
        mem = run.get("memory") or {}
        entry = self.audit.append("decision", {"run_id": run["run_id"], "action": "graph_review", "borrower": run["borrower"],
                                               "period": run["period"], "elements_reviewed": mem.get("graph_review_pending", 0),
                                               "corrections": list(corrections), "user": user, "role": role, "note": note})
        if self.memory is not None:
            self.memory.commit_graph_review(run, entry)
        return entry

    def accept_value(self, run, field, value_source, user, role, note=""):
        self._check("accept_reextracted_value", role)
        return self.audit.append("decision", {"run_id": run["run_id"], "action": "accept_value", "field": field,
                                              "source": value_source, "user": user, "role": role, "note": note})

    def release_halt(self, run, user, role, reason):
        self._check("release_halt", role)
        return self.audit.append("decision", {"run_id": run["run_id"], "action": "release_halt", "user": user,
                                              "role": role, "reason": reason})

    def sign(self, run, user, role, determination, note=""):
        """Record the determination. Breach declarations require the credit committee."""
        if run["provisional_status"] == "HALT":
            raise AuthorityError("run is halted; it must be released and re-run before a determination")
        open_items = {i for i in range(len(run["findings"]))}
        decided = {d["finding_index"] for d in self._decisions(run["run_id"]) if d["action"] == "finding"}
        if open_items - decided:
            raise AuthorityError(f"open findings not yet decided: {sorted(open_items - decided)}")
        if (run.get("memory") or {}).get("graph_review_pending") and not any(
                d["action"] == "graph_review" for d in self._decisions(run["run_id"])):
            raise AuthorityError("agreement-graph changes for this run have not been reviewed")
        needed_values = set(run.get("pending_value_acceptance", []))
        accepted = {d["field"] for d in self._decisions(run["run_id"]) if d["action"] == "accept_value"}
        if needed_values - accepted:
            raise AuthorityError(f"values awaiting acceptance: {sorted(needed_values - accepted)}")
        action = {"BREACH": "declare_breach", "TIGHT": "sign_memo_tight", "COMPLIANT": "sign_memo_compliant"}[determination]
        self._check(action, role)
        if self.settings["separation_of_duties"]["memo_signer_must_differ_from_finding_reviewer"]:
            reviewers = {d["user"] for d in self._decisions(run["run_id"]) if d["action"] in ("finding", "accept_value", "graph_review")}
            if user in reviewers:
                raise AuthorityError("separation of duties: signer reviewed findings for this run")
        if determination != run["provisional_status"] and not note:
            raise AuthorityError("override of the engine status requires a written rationale")
        return self.audit.append("determination", {"run_id": run["run_id"], "borrower": run["borrower"],
                                                   "period": run["period"], "determination": determination,
                                                   "engine_status": run["provisional_status"], "override": determination != run["provisional_status"],
                                                   "user": user, "role": role, "note": note})
