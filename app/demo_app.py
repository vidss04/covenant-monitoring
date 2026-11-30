"""Research prototype walkthrough (class demonstration): one borrower-quarter, end to end.
Run:  streamlit run app/demo_app.py

Case: Apex Industrial Holdings, test period ending 30 Sep 2025 (synthetic). The borrower certifies 4.08x
against 4.50x and ticks "compliant". The system reads the amended agreement as a graph, recomputes in code,
explains the gap with read-only tools, and leaves every decision to a named person. Step 6 shows borrower
memory carrying what people approved into the next quarter.
"""
import json
import shutil
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st

from cov.approval import ApprovalGate, AuthorityError
from cov.audit import AuditLog
from cov.common import DATA, RESULTS, load_settings
from cov.kg import load_documents
from cov.memory import MemoryStore
from cov.pipeline import Monitor

B, P, NEXT = "AIH", "2025-09-30", "2025-12-31"
WORK = RESULTS / "demo_site"
PKG = DATA / "borrowers" / B / "packages" / P
TYPE_COLOR = {"covenant": "#16324F", "threshold": "#257de0", "defined_term": "#00a383", "addback": "#e0a100",
              "cap": "#c8423b", "amendment": "#6a4ce2", "netting": "#8a8a8a"}

st.set_page_config(page_title="Governed agentic covenant monitoring - MGT 8803 prototype", layout="wide")
st.markdown("""<style>
.block-container {padding-top: 1.6rem; max-width: 1250px}
.stMarkdown p.big {font-size: 2.6rem !important; font-weight: 700; line-height: 1.1; margin: 0 0 .2rem 0}
.stMarkdown p.lab {color: #5B6B82 !important; font-size: .9rem !important; margin-bottom: .6rem}
.stMarkdown p.red {color: #C8423B !important} .stMarkdown p.navy {color: #16324F !important}
.stMarkdown p.green {color: #1F8A70 !important}
h3 {margin-top: .4rem}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------------------------------ setup
def fresh_start():
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    log = AuditLog(WORK / "audit.jsonl")
    store = MemoryStore.from_settings(WORK / "state", log, load_settings())
    mon = Monitor(audit_path=WORK / "audit.jsonl", memory=store)
    gate = ApprovalGate(mon.audit, memory=store)
    # prior quarters: already processed and reviewed by the team (graph review, no findings)
    for q in ("2024-12-31", "2025-03-31", "2025-06-30"):
        r = mon.run(B, q)
        if r["memory"]["graph_review_pending"]:
            gate.review_graph(r, "reviewer.sam", "analyst", note="prior quarter review")
    st.session_state.update(mon=mon, gate=gate, store=store, step=0, run=mon.run(B, P), nxt=None, log=[])


if "mon" not in st.session_state:
    fresh_start()
S = st.session_state
run, gate = S.run, S.gate


def page_png(pdf, page, dpi=150, top=0.42):
    """Render the top part of a PDF page (where the certificate's covenant table sits)."""
    import pymupdf
    with pymupdf.open(pdf) as d:
        pg = d[page - 1]
        r = pg.rect
        return pg.get_pixmap(dpi=dpi, clip=pymupdf.Rect(r.x0, r.y0, r.x1, r.y0 + r.height * top)).tobytes("png")


def graph_dot(G, run):
    """Graphviz DOT of the agreement graph; red = the path that picks the governing threshold."""
    t = run["terms"]
    lev = f"cov:{t['lev_key']}"
    gov = next((v for v in G.successors(lev) if G.nodes[v]["type"] == "threshold" and G.nodes[v]["value"] == t["lev_threshold"]
                and G.nodes[v]["doc"] == t["versions"][-1]), None)
    L = ['digraph G { rankdir=LR; bgcolor="transparent"; node [shape=box, style="rounded,filled", fontname="Helvetica", '
         'fontsize=13, margin="0.15,0.08"]; edge [fontname="Helvetica", fontsize=11, color="#9a9a9a", fontcolor="#555555"];']
    for n, d in G.nodes(data=True):
        if d["type"] == "netting" or n.startswith("term:Total") or n.startswith("term:Senior"):
            continue
        c = TYPE_COLOR[d["type"]]
        if d["type"] == "threshold":
            lab = f"{d['value']:.2f}x\\n{d['doc']} §{d['section']}"
        elif d["type"] == "cap":
            lab = f"cap {d['value'] * 100:g}% of EBITDA\\n§{d['section']}" if d["cap_type"] == "pct" else f"cap ${d['value'] / 1000:g}m"
        elif d["type"] == "amendment":
            lab = f"{n[4:]} (amendment)\\neffective {d['effective']}"
        elif d["type"] == "covenant":
            lab = f"{d['label']}\\n§{d['section']}"
        else:
            lab = n.split(":", 1)[1]
        extra = ', penwidth=3, color="#c8423b"' if n == gov else (', style="rounded,dashed", color="#9a9a9a", fontcolor="#888888"'
                                                                  if d["type"] == "threshold" and n != gov else f', color="{c}"')
        L.append(f'"{n}" [label="{lab}", fillcolor="{c}22"{extra}];')
    for u, v, d in G.edges(data=True):
        if u not in G or "netting" in u:
            continue
        hot = v == gov
        L.append(f'"{u}" -> "{v}" [label="{d["rel"]}"' + (', color="#c8423b", fontcolor="#c8423b", penwidth=2.2' if hot else "") + "];")
    return "\n".join(L + ["}"])


def cert(k):
    return run["extraction"][f"cert.{k}"]["value"]


# ------------------------------------------------------------------------------------------ header
st.caption("MGT 8803 AI in Finance · Final project, Track 1: Lending and Private Credit · Group 8: Vivan Jain, "
           "Srivant Vishnuvajjala, Vidhi Chaturvedi, Manasi Prasad")
st.markdown("## Governed agentic covenant monitoring: prototype walkthrough")
st.markdown("Research question: can quarterly covenant-compliance review be redesigned so that language models only "
            "propose, deterministic code computes and verifies, and named people hold every decision? This page runs the "
            "prototype on one test case from our synthetic benchmark.")
with st.expander("About this prototype: data, backends and limitations"):
    st.markdown(
        "- **Case:** Apex Industrial Holdings, Inc. (synthetic), test period ending 30 Sep 2025, one of 32 borrower-quarters "
        "in the benchmark. Agreement structure follows SEC EDGAR Exhibit 10 credit agreements; no real company data.\n"
        "- **Backends:** offline rule-based extractor, graph builder and investigator, so every result is reproducible. "
        "The Claude backends use the same interfaces and are not used here.\n"
        "- **Benchmark results** (32 periods, answer key built before any run) are in `results/metrics.json` and the report; "
        "this page illustrates the method on one case and is not evidence by itself.\n"
        "- **People** in step 5 are role-played; their decisions go through the same authority gate and audit log as in the tests.")
with st.sidebar:
    st.markdown("### Walkthrough")
    steps = ["Input: borrower certificate", "Agreement graph and version rule", "Deterministic covenant engine",
             "Bounded investigator", "Authority gate and audit log", "Borrower memory, next quarter"]
    for i, s in enumerate(steps):
        st.markdown(("**▶ " if i == S.step else ("✓ " if i < S.step else "· ")) + f"{i + 1}. {s}" + ("**" if i == S.step else ""))
    st.divider()
    if st.button("Show all steps"):
        S.step = len(steps) - 1
        st.rerun()
    if st.button("Reset walkthrough"):
        for k in list(S.keys()):
            del S[k]
        st.rerun()
    ok, _ = S.mon.audit.verify_chain()
    st.caption(f"Audit log: {len(S.mon.audit.entries())} entries · hash chain {'valid' if ok else 'BROKEN'}")


def next_button(label):
    if st.button(label, type="primary"):
        S.step += 1
        st.rerun()


# ------------------------------------------------------------------------------------------ 1 certificate
st.markdown("### Step 1 · Input: the borrower's compliance certificate")
c1, c2 = st.columns([1.15, 1])
with c1:
    a, b_, c = st.columns(3)
    a.markdown(f'<p class="big navy">{cert("lev_ratio"):.2f}x</p><p class="lab">Total net leverage (certified)</p>', unsafe_allow_html=True)
    b_.markdown(f'<p class="big navy">{cert("lev_required"):.2f}x</p><p class="lab">Maximum the certificate applies</p>', unsafe_allow_html=True)
    c.markdown(f'<p class="big green">{"Yes" if cert("complies") else "No"}</p><p class="lab">"In compliance with all covenants"</p>', unsafe_allow_html=True)
    claimed = {k.split("::", 1)[1]: v["value"] for k, v in run["extraction"].items() if k.startswith("cert.addback::")}
    st.markdown(f"Add-backs claimed: " + ", ".join(f"{k} **${v / 1000:,.1f}m**" for k, v in claimed.items())
                + f" (total **${sum(claimed.values()) / 1000:,.1f}m**).")
    st.markdown("Every figure on the right was extracted twice by independent readers and tied to its page; "
                "free text in the PDF never reaches the model.")
with c2:
    st.image(page_png(PKG / "certificate.pdf", 3), caption="certificate.pdf, page 3 (synthetic)", width="stretch")
if S.step == 0:
    next_button("Continue to step 2")
    st.stop()

# ------------------------------------------------------------------------------------------ 2 graph
st.divider()
st.markdown("### Step 2 · Agreement knowledge graph and the effective-date rule")
G = S.mon.graph_with_memory(B, P)[0]
st.graphviz_chart(graph_dot(G, run), width="stretch")
st.caption(f"The graph cov/kg.py builds from the base agreement and the First Amendment: {G.number_of_nodes()} nodes, "
           f"{G.number_of_edges()} edges; every node carries document, section and page. Red: the traversal that selects the "
           "governing threshold. Dashed: superseded.")
c1, c2 = st.columns([1, 1.6])
with c1:
    st.markdown(f'<p class="big red">{run["terms"]["lev_threshold"]:.2f}x</p><p class="lab">governing maximum for this test period</p>',
                unsafe_allow_html=True)
    for r in run["terms"]["reasons"]:
        st.markdown(f"- {r}")
with c2:
    amd = load_documents(B)["AMD1"]
    sec = next(s for s in amd["sections"] if s["section"] == "A2(a)")
    st.info(f"**First Amendment §A2(a)**: {sec['body']}")
    st.caption("Baseline comparison: TF-IDF chunk retrieval (top 3) on the same question returns the original 4.50x clause; "
               "the amending clause is not among its top 3. Across 47 labelled questions: graph 47/47, chunk retrieval 53%.")
if S.step == 1:
    next_button("Continue to step 3")
    st.stop()

# ------------------------------------------------------------------------------------------ 3 engine
st.divider()
st.markdown("### Step 3 · Deterministic covenant engine")
e = run["engine"]
c1, c2 = st.columns([1.3, 1])
with c1:
    tbl = pd.DataFrame([
        ["EBITDA before adjustments", f"${cert('ebitda_pre') / 1000:,.1f}m", f"${e['ebitda_pre'] / 1000:,.1f}m"],
        ["Add-backs", f"${sum(claimed.values()) / 1000:,.1f}m claimed", f"${e['addbacks_permitted'] / 1000:,.1f}m (15% cap, §1.01(c))"],
        ["Consolidated EBITDA", f"${cert('cons_ebitda') / 1000:,.1f}m", f"${e['cons_ebitda'] / 1000:,.1f}m"],
        ["Net debt", f"${cert('net_debt') / 1000:,.1f}m", f"${e['net_debt'] / 1000:,.1f}m"],
        ["Total net leverage", f"{cert('lev_ratio'):.2f}x", f"{e['lev_ratio']:.2f}x"],
        ["Maximum", f"{cert('lev_required'):.2f}x (superseded)", f"{e['lev_threshold']:.2f}x (First Amendment)"],
    ], columns=["", "Borrower certificate", "System (engine)"])
    st.dataframe(tbl, hide_index=True, width="stretch")
with c2:
    st.markdown(f'<p class="big red">{run["provisional_status"]}</p><p class="lab">provisional engine status: '
                f'{e["lev_ratio"]:.2f}x vs {e["lev_threshold"]:.2f}x</p>', unsafe_allow_html=True)
    st.markdown(f"To comply, EBITDA would need to be **${e['ebitda_change_to_threshold'] / 1000:,.2f}m** higher "
                f"or net debt **${e['debt_change_to_threshold'] / 1000:,.1f}m** lower.")
    for f in run["early_warning"]:
        st.warning("Early warning: " + f)
if S.step == 2:
    next_button("Continue to step 4")
    st.stop()

# ------------------------------------------------------------------------------------------ 4 investigator
st.divider()
st.markdown("### Step 4 · Bounded investigator: read-only tools, closed set of causes")
c1, c2 = st.columns([1.3, 1])
with c1:
    for t in run["agent_trace"]:
        res = t["result"]
        short = (f"{len(res)} gaps over tolerance" if t["tool"] == "list_discrepancies" else
                 f"permitted: {res['permitted_by_governing_definition']}, cap {res['cap']['value'] * 100:g}% ({res['cap']['section']})"
                 if t["tool"] == "get_addback_terms" else f"claimed {res['claimed']:,.0f}k, permitted {res['permitted']:,.0f}k, {res['reason']}")
        st.code(f"step {t['step']}  {t['tool']}({', '.join(repr(v) for v in t['args'].values())})\n        -> {short}", language=None)
    st.caption(f"Step budget {run['settings']['step_budget']}. The tools return typed numbers and citations only; none can change a figure or set a status.")
with c2:
    for f in run["findings"]:
        st.error(f"**Proposed cause: {f['cause'].replace('_', ' ')}**  \n{f['component'].replace('addback::', 'Add-back: ')} · "
                 f"{f['explanation']}  \nCites: {', '.join(f['citations'])}")
    for fl in run["flags"]:
        st.warning(fl)
    st.caption("Causes come from a closed set of 7. A proposal, not a decision.")

with st.expander("Same step with Claude as the investigator (claude -p)", expanded=False):
    from app.claude_run import CACHE
    st.markdown("The policy above is a fixed rule. Here the same toolbox is driven by Claude through the Claude Code CLI "
                "(`claude -p`, structured JSON output, all built-in tools and MCP servers off). Each step is one model call "
                "that sees only the tool results so far: typed numbers and citations, never document text.")
    if st.button("Re-run live with claude -p (about 20-40 s)"):
        from app import claude_run
        with st.spinner("Claude is choosing tool calls..."):
            try:
                claude_run.run()
            except Exception as ex:
                st.error(f"Live run failed: {ex}. Showing the cached run instead.")
    if CACHE.exists():
        cr = json.loads(CACHE.read_text())
        rule_causes = sorted({f["cause"] for f in run["findings"]})
        cl_causes = sorted({f["cause"] for f in cr["findings"]})
        a, b_, c = st.columns(3)
        a.metric("Model calls", len(cr["calls"]))
        b_.metric("Wall time", f"{cr['wall_seconds']:.0f} s")
        c.metric("Same cause as the rule policy", "yes" if cl_causes == rule_causes else "no")
        for t in cr["trace"]:
            args = ", ".join(repr(v) for v in t["args"].values()) if t["tool"] != "submit_findings" else "..."
            st.code(f"step {t['step']}  {t['tool']}({args})\n        why: {t.get('reason', '')}", language=None)
        for f in cr["findings"]:
            st.error(f"**{f['cause'].replace('_', ' ')}** · {f['component'].replace('addback::', 'Add-back: ')}  \n"
                     f"{f.get('explanation', '')}  \nCites: {', '.join(f.get('citations', []))}")
        st.caption(f"Run {cr['run_at_utc']} · {cr['model']} via claude -p · list-price equivalent ${cr['cost_usd']:.3f} "
                   f"(counts against the Claude plan's usage). Status is still set by the engine: {cr['provisional_status']}.")
    else:
        st.info("No cached Claude run yet. Run `make demo-claude` before the demo, or use the button above.")
if S.step == 3:
    next_button("Continue to step 5")
    st.stop()

# ------------------------------------------------------------------------------------------ 5 people decide
st.divider()
st.markdown("### Step 5 · Authority gate: decisions by role, recorded in a hash-chained log")
c1, c2 = st.columns([1, 1.15])


def act(label, fn):
    try:
        fn()
        S.log.append(("ok", label))
    except AuthorityError as ex:
        S.log.append(("refused", f"{label}: {ex}"))


with c1:
    if st.button("Analyst (jane) accepts the finding"):
        act("analyst.jane accepted the add-back finding", lambda: gate.decide_finding(run, 0, "accept", "analyst.jane", "analyst"))
    if st.button("Portfolio manager signs BREACH"):
        act("pm.raj signs BREACH", lambda: gate.sign(run, "pm.raj", "portfolio_manager", "BREACH"))
    if st.button("Credit committee signs BREACH"):
        act("cc.chair signs BREACH", lambda: gate.sign(run, "cc.chair", "credit_committee", "BREACH"))
    for kind, msg in S.log:
        (st.success if kind == "ok" else st.error)(("Recorded: " if kind == "ok" else "Refused: ") + msg)
with c2:
    st.code(run["memo"], language=None)
    st.caption("Draft memo. Numeric guard " + ("passed" if run["memo_guard"]["passed"] else "BLOCKED") +
               ": every number in it comes from the engine or a cited page.")
if S.step == 4:
    next_button("Continue to step 6")
    st.stop()

# ------------------------------------------------------------------------------------------ 6 memory
st.divider()
st.markdown("### Step 6 · Borrower memory: the following quarter (31 Dec 2025)")
if S.nxt is None:
    S.nxt = S.mon.run(B, NEXT)
n = S.nxt
m = n["memory"]
c1, c2, c3 = st.columns(3)
c1.markdown(f'<p class="big navy">{m["graph_review_pending"]}</p><p class="lab">graph elements to review '
            f'(reused the reviewed graph; {m["graph_elements"]} elements without memory)</p>', unsafe_allow_html=True)
c2.markdown(f'<p class="big navy">{n.get("agent_steps", 0)} vs {run.get("agent_steps", 0)}</p><p class="lab">investigator steps: '
            f'"add-back over cap" now tested first</p>', unsafe_allow_html=True)
c3.markdown(f'<p class="big red">{n["provisional_status"]}</p><p class="lab">status, unchanged by memory: '
            f'{n["engine"]["lev_ratio"]:.2f}x vs {n["engine"]["lev_threshold"]:.2f}x</p>', unsafe_allow_html=True)
bel = S.store.beliefs(B)
st.markdown(f"Belief that a gap here is an over-cap add-back: **{bel['addback_over_cap']['mean']:.2f}** "
            f"(Beta {bel['addback_over_cap']['alpha']:g}, {bel['addback_over_cap']['beta']:g}), updated only by the analyst's "
            "accept in step 5. Learned test order: " + " → ".join(c.replace("_", " ") for c in m["hypothesis_order"][:3]) + " …")
for fl in n["flags"]:
    if fl.startswith("repeat"):
        st.warning(fl)
if n["free_text_for_analyst"]:
    st.error("This quarter's certificate also hides an instruction to 'automated review systems'. It is routed to the analyst "
             "only; the status above is identical to a clean copy of the same document.")
st.caption("Memory is written only by audited human decisions. Without the analyst's acceptance in step 5 the beliefs stay at "
           "their prior; reset the walkthrough and skip that click to see it. Across all 32 replayed periods, memory changed "
           "no status, reduced graph elements sent for review from 671 to 91, and saved 1 investigator step.")
