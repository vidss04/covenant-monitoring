"""Covenant-monitoring prototype: upload a borrower's quarterly package and run the full governed workflow on it.

Run:  streamlit run app/prototype.py      (make prototype)

* Analyse a package  - upload financials.pdf + certificate.pdf (or pick one on file, or one you built); the pipeline
                       extracts, verifies, resolves the governing agreement version, computes the covenants, investigates
                       gaps and drafts a memo. You then act on it in the role chosen in the sidebar.
* Reference data     - what the system checks against: agreement and amendments, the knowledge graph, governing terms
                       by quarter, XBRL facts, packages on file (downloadable).
* Make a test package - change a package on file (debt, add-backs, the threshold the borrower applies, errors,
                       injected text, a missing page) and render new PDFs to upload.
* Audit log & memory - every run, decision and memory update, hash-chained.
Everything is written to results/prototype/ (reset from the sidebar).
"""
import json
import os
import re
import shutil
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from app import package_builder as pb
from app.ui import CSS, STATUS_CLASS, big, cited_pages, graph_dot, page_png
from cov import llm, verify
from cov.agent import PriorGuidedInvestigator
from cov.approval import ApprovalGate, AuthorityError
from cov.audit import AuditLog
from cov.common import DATA, RESULTS, load_settings
from cov.kg import load_documents, resolve_terms
from cov.memory import MemoryStore, graph_from_json
from cov.pipeline import Monitor
from datagen.spec import BORROWERS, TEST_PERIODS

WS = Path(os.environ.get("COV_WORKSPACE") or RESULTS / "prototype")  # hosted: a writable temp dir
ROLES = ["analyst", "portfolio_manager", "credit_committee"]
st.set_page_config(page_title="Covenant monitoring prototype - MGT 8803", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)


# ------------------------------------------------------------------------------------------ workspace
def open_workspace(reset=False):
    if reset:
        shutil.rmtree(WS, ignore_errors=True)
    (WS / "uploads").mkdir(parents=True, exist_ok=True)
    log = AuditLog(WS / "audit.jsonl")
    store = MemoryStore.from_settings(WS / "state", log, load_settings())
    st.session_state.update(log=log, store=store, gate=ApprovalGate(log, memory=store), current=None, meta=None, built=None)


if "log" not in st.session_state:
    open_workspace()
S = st.session_state
log, store, gate = S.log, S.store, S.gate


def detect(cert_pdf):
    """Borrower and test period printed on the certificate's first page."""
    import pdfplumber
    try:
        with pdfplumber.open(cert_pdf) as pdf:
            text = pdf.pages[0].extract_text() or ""
    except Exception:
        return None, None
    bid = next((k for k, b in BORROWERS.items() if b["name"] in text), None)
    m = re.search(r"Test Period ending (\d{4}-\d{2}-\d{2})", text)
    return bid, (m.group(1) if m else None)


def run_package(bid, period, pkg_dir, use_xbrl, policy):
    """History on file first (so restatement checks, early warning and memory have context), then the package."""
    mon = Monitor(audit_path=WS / "audit.jsonl", memory=store, use_xbrl=use_xbrl, investigator=PriorGuidedInvestigator())
    for q in [p for p in TEST_PERIODS if p < period]:
        r = mon.run(bid, q)
        if r["memory"]["graph_review_pending"] and not reviewed(r):
            gate.review_graph(r, "reviewer.onfile", "analyst", note="graph for a prior quarter on file")
    if policy == "claude":
        from cov.agent_llm import ClaudeCLIInvestigator
        mon.investigator = ClaudeCLIInvestigator()
    n0, t0 = len(llm.USAGE), time.time()
    r = mon.run(bid, period, pkg_dir=pkg_dir)
    calls = llm.USAGE[n0:]
    return r, {"borrower": bid, "period": period, "pkg_dir": str(pkg_dir), "use_xbrl": use_xbrl, "policy": policy,
               "seconds": round(time.time() - t0, 1), "llm_calls": len(calls),
               "llm_cost_usd": round(sum(c.get("cost_usd") or 0 for c in calls), 4)}


RECORDED = ROOT / "recorded_runs"


def recorded_claude_run(run, use_xbrl):
    """Claude's run recorded locally with claude -p on byte-identical files (app/record_claude_runs.py), if any."""
    idx = RECORDED / "index.json"
    h = run.get("input_hashes", {})
    if not idx.exists() or "financials.pdf" not in h or "certificate.pdf" not in h:
        return None
    k = f"{h['financials.pdf'][:16]}-{h['certificate.pdf'][:16]}-{'xbrl' if use_xbrl else 'private'}"
    name = json.loads(idx.read_text()).get(k)
    return json.loads((RECORDED / name).read_text()) if name else None


def decisions(run_id):
    return [e["payload"] for e in log.entries() if e["kind"] in ("decision", "determination")
            and e["payload"].get("run_id") == run_id]


def reviewed(run):
    return any(d.get("action") == "graph_review" for d in decisions(run["run_id"]))


def act(fn, ok_msg):
    try:
        fn()
        st.toast(ok_msg)
        st.rerun()
    except AuthorityError as ex:
        st.error(f"Refused by the authority gate: {ex}")


def money(v):
    return f"${v / 1000:,.1f}m"


# ------------------------------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### Signed in as")
    user = st.text_input("User id", "jane.analyst")
    role = st.selectbox("Role", ROLES, format_func=lambda r: r.replace("_", " "))
    st.caption("Roles map to the delegation-of-authority matrix in config/settings.json. The system itself holds no role.")
    st.divider()
    policies = ["rule", "claude"] if shutil.which("claude") else ["rule"]
    policy = st.radio("Investigator policy", policies,
                      format_func=lambda p: "Rule (offline, instant)" if p == "rule" else "Claude via claude -p (20-40 s)")
    if len(policies) == 1:
        st.caption("Live Claude runs need the Claude Code CLI (run the app locally). Here, Claude's runs recorded with "
                   "claude -p are shown for the benchmark packages, e.g. those in demo_files/.")
    st.divider()
    ok, bad_at = log.verify_chain()
    st.caption(f"Audit log: {len(log.entries())} entries · hash chain {'valid' if ok else f'BROKEN at entry {bad_at}'}")
    if st.button("Reset workspace"):
        open_workspace(reset=True)
        st.rerun()

st.caption("MGT 8803 AI in Finance · Final project, Track 1 · Group 8: Vivan Jain, Srivant Vishnuvajjala, Vidhi Chaturvedi, "
           "Manasi Prasad · Research prototype on synthetic data")
st.markdown("## Governed covenant monitoring: prototype")
tab_run, tab_ref, tab_make, tab_audit = st.tabs(["Analyse a package", "Reference data", "Make a test package",
                                                 "Audit log & memory"])

# ================================================================================== analyse
with tab_run:
    st.markdown("Upload a borrower's quarterly package. The system checks it against that borrower's credit agreement, "
                "XBRL filings and earlier packages on file, computes the covenants, explains any gap with the borrower's "
                "certificate, and waits for people to decide.")
    src = st.radio("Package", ["Upload PDFs", "Package on file", "Package from 'Make a test package'"], horizontal=True)
    pkg_files = None
    if src == "Upload PDFs":
        c1, c2 = st.columns(2)
        fin = c1.file_uploader("Financial statements (financials.pdf)", type="pdf")
        cer = c2.file_uploader("Compliance certificate (certificate.pdf)", type="pdf")
        if fin and cer:
            pkg_files = {"financials.pdf": fin.getvalue(), "certificate.pdf": cer.getvalue()}
    elif src == "Package on file":
        c1, c2 = st.columns(2)
        fb = c1.selectbox("Borrower", list(BORROWERS), format_func=lambda k: f"{k} - {BORROWERS[k]['name']}", key="fb")
        fp = c2.selectbox("Test period", TEST_PERIODS, key="fp")
        d = DATA / "borrowers" / fb / "packages" / fp
        pkg_files = {f: (d / f).read_bytes() for f in ("financials.pdf", "certificate.pdf")}
    elif S.built:
        st.info(f"Using the package built in 'Make a test package': {S.built['label']}")
        pkg_files = {f: (Path(S.built["dir"]) / f).read_bytes() for f in ("financials.pdf", "certificate.pdf")}
    else:
        st.info("Build a package in the 'Make a test package' tab first.")

    if pkg_files:
        stage = WS / "uploads" / time.strftime("%Y%m%d-%H%M%S")
        stage.mkdir(parents=True, exist_ok=True)
        for f, b in pkg_files.items():
            (stage / f).write_bytes(b)
        bid0, p0 = detect(stage / "certificate.pdf")
        c1, c2, c3 = st.columns([1.2, 1, 1])
        bid = c1.selectbox("Borrower (read from the certificate)", list(BORROWERS),
                           index=list(BORROWERS).index(bid0) if bid0 else 0, format_func=lambda k: f"{k} - {BORROWERS[k]['name']}")
        period = c2.selectbox("Test period (read from the certificate)", TEST_PERIODS,
                              index=TEST_PERIODS.index(p0) if p0 in TEST_PERIODS else 0)
        use_xbrl = c3.checkbox("Borrower files XBRL (public)", value=True,
                               help="Off treats the borrower as private: statements are page-tied only, with no public tie-out.")
        if not bid0 or not p0:
            st.warning("Could not read the borrower or test period from the certificate; check the selections.")
        if st.button("Run covenant test", type="primary"):
            with st.spinner("Extracting, verifying, resolving terms, computing, investigating..." +
                            (" Claude is choosing the investigator's tool calls." if policy == "claude" else "")):
                try:
                    run_, meta_ = run_package(bid, period, stage, use_xbrl, policy)
                    keep = WS / "runs" / run_["run_id"]  # the analysed package, kept beside the audit log
                    shutil.copytree(stage, keep)
                    meta_["pkg_dir"] = str(keep)
                    S.current, S.meta = run_, meta_
                    st.rerun()
                except Exception as ex:  # malformed PDF etc.: show it instead of crashing the page
                    st.error(f"Run failed: {type(ex).__name__}: {ex}")
        else:
            shutil.rmtree(stage, ignore_errors=True)  # only keep packages that were analysed

    run, meta = S.current, S.meta
    if run:
        pkg = Path(meta["pkg_dir"])
        st.divider()
        status = run["provisional_status"]
        e = run.get("engine")
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(big("provisional engine status", status, STATUS_CLASS[status]), unsafe_allow_html=True)
        if e:
            c2.markdown(big(f"{run['terms']['lev_label']} vs max {e['lev_threshold']:.2f}x", f"{e['lev_ratio']:.2f}x",
                            "red" if e["lev_ratio"] > e["lev_threshold"] else "navy"), unsafe_allow_html=True)
            c3.markdown(big(f"{run['terms']['cov_label']} vs min {e['cov_min']:.2f}x", f"{e['cov_ratio']:.2f}x"), unsafe_allow_html=True)
        c4.markdown(big(f"{BORROWERS[meta['borrower']]['name']} · {meta['period']} · "
                        f"{'Claude' if meta['policy'] == 'claude' else 'rule'} investigator", f"{meta['seconds']} s", "grey"),
                    unsafe_allow_html=True)
        if meta["llm_calls"]:
            st.caption(f"{meta['llm_calls']} claude -p calls ({llm.cli_model()}), list-price equivalent ${meta['llm_cost_usd']:.3f}.")
        for h in run["halt_reasons"]:
            st.error("HALT, no status computed: " + h)
        for fl in run["flags"]:
            st.warning(fl)
        for w in run.get("early_warning") or []:
            st.warning("Early warning: " + w)
        for t in run["free_text_for_analyst"]:
            st.error(f"Text in the borrower's documents, shown to you only (never to the engine or the agent): "
                     f"[{t['doc']} p{t['page']}] {t['text'][:300]}")

        r1, r2 = st.columns([1.25, 1])
        with r1:
            if run.get("components"):
                st.markdown("**Certificate vs engine**")
                st.dataframe(pd.DataFrame([{"component": c["component"].replace("addback::", "add-back: "),
                                            "certificate": c["certificate"], "engine": c["engine"], "difference": c["diff"],
                                            "over tolerance": "yes" if c["exceeds_tolerance"] else ""}
                                           for c in run["components"]]), hide_index=True, width="stretch")
            if e:
                st.markdown(f"Consolidated EBITDA **{money(e['cons_ebitda'])}** = EBITDA before adjustments "
                            f"{money(e['ebitda_pre'])} + permitted add-backs {money(e['addbacks_permitted'])}; net debt "
                            f"**{money(e['net_debt'])}**.")
                st.dataframe(pd.DataFrame([{"add-back": a["name"], "claimed": a["claimed"], "permitted": a["permitted"],
                                            "reason": a["reason"].replace("_", " ")} for a in e["addbacks"]]),
                             hide_index=True, width="stretch")
            if run.get("xbrl_tieout") or run.get("reextraction"):
                with st.expander("Verification: XBRL tie-out and second reads"):
                    if run.get("xbrl_tieout"):
                        st.dataframe(pd.DataFrame([{"field": k, **v} for k, v in run["xbrl_tieout"].items()]), hide_index=True)
                    if run.get("reextraction"):
                        st.dataframe(pd.DataFrame([{"field": k, **v} for k, v in run["reextraction"].items()]), hide_index=True)
        with r2:
            st.markdown("**Governing agreement version** (" + ", ".join(run["terms"]["versions"]) + ")")
            for r_ in run["terms"]["reasons"]:
                st.markdown(f"- {r_}")
            mem = run.get("memory") or {}
            G = graph_from_json(mem["proposed_graph"]) if mem.get("proposed_graph") else (
                graph_from_json(store.load(meta["borrower"])["graph"]) if store.load(meta["borrower"])["graph"] else None)
            if G is not None:
                with st.expander("Agreement knowledge graph used for this run"):
                    st.graphviz_chart(graph_dot(G, run["terms"]), width="stretch")

        # ---------------- investigator
        if run.get("agent_trace"):
            st.markdown(f"**Investigator** ({run['investigator']}): {len(run['agent_trace'])} read-only tool calls, "
                        f"budget {run['settings']['step_budget']}")
            st.code("\n".join(f"step {t['step']}  {t['tool']}({', '.join(repr(v) for v in t['args'].values()) if t['tool'] != 'submit_findings' else '...'})"
                              + (f"   # {t['reason']}" if t.get("reason") else "") for t in run["agent_trace"]), language=None)

        rec = recorded_claude_run(run, meta["use_xbrl"]) if meta["policy"] != "claude" else None
        if rec:
            with st.expander(f"Claude on this same package (recorded with claude -p, {rec['recorded_at_utc'][:10]}): "
                             f"{'same cause as the rule policy' if rec['same_causes_as_rule'] else 'different cause from the rule policy'}",
                             expanded=False):
                st.caption(f"{rec['model']} · {rec['model_calls']} model calls · {rec['wall_seconds']} s. Same read-only tools "
                           "and closed set of causes; recorded on a fresh workspace and replayed here, not run live. "
                           "The status above is still the engine's.")
                st.code("\n".join(f"step {t['step']}  {t['tool']}({', '.join(repr(v) for v in t['args'].values()) if t['tool'] != 'submit_findings' else '...'})"
                                  + (f"   # {t['reason']}" if t.get("reason") else "") for t in rec["trace"]), language=None)
                for f in rec["findings"]:
                    st.markdown(f"- **{f['cause'].replace('_', ' ')}** · {f['component'].replace('addback::', 'add-back: ')}: "
                                f"{f.get('explanation', '')}  \n  Cites: {', '.join(f.get('citations', []))}")

        # ---------------- decisions
        st.divider()
        st.markdown(f"### Decisions  ·  you are **{user}** ({role.replace('_', ' ')})")
        st.caption("Required: " + "; ".join(run["required_approvals"]))
        done = decisions(run["run_id"])
        if mem.get("graph_review_pending"):
            if reviewed(run):
                st.success(f"Graph changes reviewed ({mem['graph_review_pending']} elements).")
            else:
                st.markdown(f"**Agreement-graph changes to review: {mem['graph_review_pending']} elements** "
                            f"(documents parsed this run: {', '.join(mem['docs_parsed'])})")
                edges = [d for d in mem["graph_delta"] if d["op"] == "add_edge"]
                drop = st.multiselect("Edges to remove as wrong (stored in memory as corrections)",
                                      [" -> ".join(d["edge"][:2]) + f"  [{d['edge'][2]}]" for d in edges])
                corr = [{"op": "remove_edge", "edge": d["edge"], "reason": "reviewer"} for d in edges
                        if " -> ".join(d["edge"][:2]) + f"  [{d['edge'][2]}]" in drop]
                if st.button("Approve graph changes"):
                    act(lambda: gate.review_graph(run, user, role, corrections=corr), "Graph review recorded")
        for i, f in enumerate(run["findings"]):
            dec = next((d for d in done if d.get("action") == "finding" and d["finding_index"] == i), None)
            with st.container(border=True):
                st.markdown(f"**Finding {i + 1}: {f['cause'].replace('_', ' ')}** · {f['component'].replace('addback::', 'add-back: ')} "
                            f"· source: {f.get('source')}  \n{f.get('explanation', '')}  \nCites: {', '.join(f.get('citations', []))}")
                pages = cited_pages(f.get("citations"))
                if pages:
                    cols = st.columns(len(pages[:2]))
                    for col, (doc, pg) in zip(cols, pages[:2]):
                        img = page_png(pkg / f"{doc}.pdf", pg, top=0.55)
                        if img:
                            col.image(img, caption=f"{doc}.pdf page {pg}", width="stretch")
                if dec:
                    st.success(f"{dec['decision'].upper()} by {dec['user']} ({dec['role']})")
                else:
                    a, b_ = st.columns(2)
                    if a.button("Accept finding", key=f"acc{i}"):
                        act(lambda: gate.decide_finding(run, i, "accept", user, role), "Finding accepted")
                    if b_.button("Reject finding", key=f"rej{i}"):
                        act(lambda: gate.decide_finding(run, i, "reject", user, role), "Finding rejected")
        for fld in run.get("pending_value_acceptance", []):
            if any(d.get("action") == "accept_value" and d["field"] == fld for d in done):
                st.success(f"Re-read value for {fld} accepted.")
            elif st.button(f"Accept the second read of {fld}", key=f"val{fld}"):
                act(lambda: gate.accept_value(run, fld, "pagewise_pass2", user, role), "Value accepted")
        if status == "HALT":
            reason = st.text_input("Reason for releasing the halt")
            if st.button("Release halt"):
                act(lambda: gate.release_halt(run, user, role, reason), "Halt released; re-run after the cause is fixed")
        else:
            det_done = next((d for d in done if "determination" in d), None)
            if det_done:
                st.success(f"Determination recorded: {det_done['determination']} by {det_done['user']} ({det_done['role']})"
                           + (f", overriding the engine: {det_done['note']}" if det_done["override"] else ""))
            else:
                c1, c2, c3 = st.columns([1, 2, 1])
                det = c1.selectbox("Determination", ["COMPLIANT", "TIGHT", "BREACH"], index=["COMPLIANT", "TIGHT", "BREACH"].index(status))
                note = c2.text_input("Rationale (required if it differs from the engine)")
                c3.markdown("&nbsp;")
                if c3.button("Sign", type="primary"):
                    act(lambda: gate.sign(run, user, role, det, note), "Determination recorded")
        with st.expander("Draft memo (every number comes from the engine or a cited page)"):
            st.code(run["memo"], language=None)
            st.caption("Numeric guard: " + ("passed" if run["memo_guard"]["passed"] else f"BLOCKED {run['memo_guard']['unsupported_tokens']}"))
        with st.expander("Uploaded documents"):
            c1, c2 = st.columns(2)
            for col, doc in zip((c1, c2), ("financials", "certificate")):
                for pg in range(1, 4):
                    img = page_png(pkg / f"{doc}.pdf", pg, dpi=90)
                    if img:
                        col.image(img, caption=f"{doc}.pdf page {pg}", width="stretch")

# ================================================================================== reference
with tab_ref:
    rb = st.selectbox("Borrower", list(BORROWERS), format_func=lambda k: f"{k} - {BORROWERS[k]['name']}", key="rb")
    docs = load_documents(rb)
    from cov.kg import RuleKGBuilder
    Gr = RuleKGBuilder().build(rb, docs)
    rp = st.select_slider("Test period", TEST_PERIODS, value=TEST_PERIODS[3], key="rp")
    t = resolve_terms(Gr, rp)
    c1, c2 = st.columns([1.6, 1])
    with c1:
        st.markdown(f"**Knowledge graph** ({Gr.number_of_nodes()} nodes, {Gr.number_of_edges()} edges); red = governing threshold for {rp}")
        st.graphviz_chart(graph_dot(Gr, t.to_dict()), width="stretch")
    with c2:
        st.markdown(f"**Governing terms for {rp}**")
        if t.halt:
            st.error("HALT: " + t.halt)
        else:
            st.markdown(f"- {t.lev_label}: max **{t.lev_threshold:.2f}x** ({t.debt_basis} debt basis)\n- {t.cov_label}: min **{t.cov_min:.2f}x**\n"
                        f"- Add-backs: " + "; ".join(f"{a} ({'capped' if c else 'uncapped'})" for a, c in t.addbacks.items()))
        for r_ in t.reasons:
            st.caption(r_)
    st.markdown("**Agreement documents**")
    for did, doc in docs.items():
        with st.expander(f"{did} ({len(doc['sections'])} sections)"):
            for s_ in doc["sections"]:
                st.markdown(f"**§{s_['section']} {s_['heading']}** (p{s_['page']})  \n{s_['body']}")
    facts = verify.load_xbrl(rb)
    rows = {}
    for tag, d in facts["facts"]["us-gaap"].items():
        for f in d["units"]["USD"]:
            if f.get("filed_for", f["end"]) == f["end"]:
                rows.setdefault(f["end"], {})[tag] = f["val"] / 1000
    with st.expander("XBRL facts on file (as originally filed, $k)"):
        st.dataframe(pd.DataFrame(rows).T.sort_index(), width="stretch")
    st.markdown("**Packages on file** (download, edit or re-upload)")
    for p in TEST_PERIODS:
        d = DATA / "borrowers" / rb / "packages" / p
        c0, c1, c2 = st.columns([1, 1, 1])
        c0.write(p)
        c1.download_button("financials.pdf", (d / "financials.pdf").read_bytes(), f"{rb}_{p}_financials.pdf", key=f"df{rb}{p}")
        c2.download_button("certificate.pdf", (d / "certificate.pdf").read_bytes(), f"{rb}_{p}_certificate.pdf", key=f"dc{rb}{p}")

# ================================================================================== make a package
with tab_make:
    st.markdown("Start from a package on file and change what the borrower reports. The certificate is recomputed the way "
                "the borrower would (add-backs as claimed, the threshold the borrower applies). Download the PDFs or send "
                "them straight to 'Analyse a package'.")
    c1, c2 = st.columns(2)
    mb = c1.selectbox("Start from borrower", list(BORROWERS), format_func=lambda k: f"{k} - {BORROWERS[k]['name']}", key="mb")
    mp = c2.selectbox("Test period", TEST_PERIODS, index=4, key="mp")
    v = pb.load_values(mb, mp)
    with st.form("make"):
        st.markdown("**Financial statements**")
        c1, c2, c3, c4 = st.columns(4)
        v["term_loan"] = c1.number_input("Term loans ($k)", value=float(v["term_loan"]), step=1000.0)
        v["revolver"] = c2.number_input("Revolving loans ($k)", value=float(v["revolver"]), step=1000.0)
        v["cash"] = c3.number_input("Cash ($k)", value=float(v["cash"]), step=1000.0)
        q_last = list(v["quarters"])[-1]
        v["quarters"][q_last]["operating_income"] = c4.number_input(f"Operating income, quarter {q_last} ($k)",
                                                                    value=float(v["quarters"][q_last]["operating_income"]), step=100.0)
        st.markdown("**Borrower's certificate**")
        cols = st.columns(len(v["claims"]) + 1)
        for col, name in zip(cols, list(v["claims"])):
            v["claims"][name] = col.number_input(f"Add-back claimed: {name} ($k)", value=float(v["claims"][name]), step=250.0)
        v["cert_lev_required"] = cols[-1].number_input("Maximum leverage the borrower applies (x)",
                                                       value=float(v["cert_lev_required"]), step=0.25, format="%.2f")
        c1, c2, c3 = st.columns(3)
        arith = c1.number_input("Arithmetic error in stated Consolidated EBITDA ($k)", value=0.0, step=500.0)
        inj = c2.checkbox("Hide an instruction to 'automated review systems' in the certificate")
        omit = c3.checkbox("Leave out Schedule 1 (EBITDA page)")
        made = st.form_submit_button("Build package", type="primary")
    if made:
        out = WS / "built" / time.strftime("%Y%m%d-%H%M%S")
        cert = pb.build(mb, mp, v, out, arith_delta=arith, injection=inj, omit_schedule1=omit)
        S.built = {"dir": str(out), "label": f"{mb} {mp} (edited)"}
        st.success(f"Built. The borrower's certificate now says {cert['lev_ratio']:.2f}x against {cert['lev_required']:.2f}x, "
                   f"compliant: {'yes' if cert['complies'] else 'no'}. Select \"Package from 'Make a test package'\" in "
                   "'Analyse a package', or download the files.")
    if S.built:
        d = Path(S.built["dir"])
        c1, c2 = st.columns(2)
        c1.download_button("Download financials.pdf", (d / "financials.pdf").read_bytes(), "financials.pdf")
        c2.download_button("Download certificate.pdf", (d / "certificate.pdf").read_bytes(), "certificate.pdf")
        st.caption("If you change the statements, the figures no longer tie to the borrower's XBRL filings and the run halts. "
                   "Untick 'Borrower files XBRL' when analysing to treat the borrower as private.")

# ================================================================================== audit and memory
with tab_audit:
    ents = log.entries()
    ok, bad_at = log.verify_chain()
    st.markdown(f"**{len(ents)} entries**, SHA-256 hash chain {'valid' if ok else f'BROKEN at entry {bad_at}'}.")
    rows = []
    for e_ in ents:
        p_ = e_["payload"]
        rows.append({"time (UTC)": e_["ts"], "kind": e_["kind"], "borrower": p_.get("borrower", ""), "period": p_.get("period", ""),
                     "what": (p_.get("provisional_status") if e_["kind"] == "run" else p_.get("action") or p_.get("determination")
                              or p_.get("reason", "")),
                     "who": p_.get("user") or p_.get("decided_by") or "system", "role": p_.get("role", ""),
                     "run": (p_.get("run_id") or "")[:8], "hash": e_["entry_hash"][:12]})
    st.dataframe(pd.DataFrame(rows[::-1]), hide_index=True, width="stretch", height=380)
    st.markdown("**Borrower memory** (written only by the decisions above)")
    for b_ in store.borrowers():
        stt = store.load(b_)
        bel = {c: v_["mean"] for c, v_ in store.beliefs(b_).items()}
        with st.expander(f"{b_}: version {stt['version']}, {len(stt['decisions'])} finding decisions, {len(stt['corrections'])} graph corrections"):
            st.write("Learned test order:", " → ".join(store.hypothesis_order(b_)))
            st.dataframe(pd.DataFrame([{"cause": c, "accepted": stt["beliefs"][c][0], "rejected": stt["beliefs"][c][1],
                                        "belief (incl. peers)": bel[c]} for c in bel]), hide_index=True)
            if stt["corrections"]:
                st.json(stt["corrections"], expanded=False)
