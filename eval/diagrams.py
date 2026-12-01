"""Workflow and architecture diagrams for the report and deck.  python -m eval.diagrams"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from cov.common import DATA, RESULTS

INK, INK2, LINE = "#191919", "#555555", "#9a9a9a"
C = {"det": "#257de0", "model": "#f47230", "verify": "#00b894", "human": "#6a4ce2", "manual": "#8a8a8a",
     "memory": "#b8327a"}
FIG = RESULTS / "figures"


def box(ax, x, y, w, h, text, color, fill_alpha=0.12, fs=8.2, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.008,rounding_size=0.012",
                                fc=matplotlib.colors.to_rgba(color, fill_alpha), ec=color, lw=1.4))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if bold else "normal", wrap=True)


def arrow(ax, x1, y1, x2, y2, color=LINE, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=10, color=color, lw=1.2,
                                 linestyle=ls, shrinkA=0, shrinkB=0))


def current_state():
    fig, ax = plt.subplots(figsize=(10, 5.0), dpi=200)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    lanes = ["Borrower CFO", "Portfolio operations", "Credit analyst", "Portfolio manager", "Credit committee / counsel"]
    lh = 0.17
    for i, name in enumerate(lanes):
        y = 0.9 - (i + 1) * lh
        ax.add_patch(plt.Rectangle((0, y), 1, lh, fc="#f6f6f6" if i % 2 == 0 else "white", ec="#e0e0e0", lw=0.6))
        ax.text(0.01, y + lh / 2, name, va="center", fontsize=8.5, color=INK2, fontweight="bold")
    Y = lambda i: 0.9 - (i + 1) * lh + 0.03
    h = lh - 0.06
    steps = [(0, 0.17, "Deliver statements\n+ certificate\n(45 days)"), (1, 0.17, "Log receipt,\nchase late\npackages"),
             (2, 0.31, "Re-key PDFs\ninto spreading\nmodel"), (2, 0.45, "Re-read agreement\n+ amendments;\nrebuild EBITDA"),
             (2, 0.59, "Recompute ratios;\nreconcile to\ncertificate (Excel)"), (3, 0.59, "Review;\nwatchlist /\nrisk rating"),
             (4, 0.73, "Breach / waiver /\namendment\ndecision"), (2, 0.87, "File memo,\nupdate tracker")]
    w = 0.12
    for lane, x, t in steps:
        box(ax, x, Y(lane), w, h, t, C["manual"], fs=6.6)
    pairs = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7)]
    for a, b in pairs:
        la, xa, _ = steps[a]
        lb, xb, _ = steps[b]
        if la == lb:
            arrow(ax, xa + w, Y(la) + h / 2, xb, Y(lb) + h / 2)
        else:
            arrow(ax, xa + w / 2 if xa == xb else xa + w, Y(la) + (0 if lb > la else h) if xa == xb else Y(la) + h / 2,
                  xb + w / 2 if xa == xb else xb, Y(lb) + (h if lb > la else 0) if xa == xb else Y(lb) + h / 2)
    pains = [(0.31, "P1 manual\nre-keying"), (0.45, "P2 definitions\ndrift"),
             (0.59, "P3 weak clause link\nP5 add-back variance"), (0.73, "P4 reactive\nmonitoring")]
    for x, t in pains:
        ax.text(x + w / 2, 0.91, t, ha="center", va="bottom", fontsize=6.8, color="#c0392b")
    ax.text(0.0, 1.03, "Current state: quarterly covenant monitoring cycle (assumed from EDGAR documents; not observed at a lender)",
            fontsize=10, color=INK, va="top", fontweight="bold")
    fig.savefig(FIG / "current_state.png", bbox_inches="tight")
    plt.close(fig)


def future_state():
    fig, ax = plt.subplots(figsize=(10, 6.0), dpi=200)
    ax.set_xlim(-0.015, 1.012)  # room for the rounded border of the edge boxes
    ax.set_ylim(0, 1)
    ax.axis("off")
    h = 0.115
    y1, y2 = 0.795, 0.605
    # inputs and proposal
    box(ax, 0.00, y1, 0.13, h, "Borrower package\n(PDF, untrusted)", C["manual"], fs=7.5)
    box(ax, 0.00, y2, 0.13, h, "Credit agreement\n+ amendments", C["manual"], fs=7.5)
    box(ax, 0.17, y1, 0.15, h, "Extraction -> typed\nfields + page cites\n(rule x2 | LLM)", C["model"], fs=7.3)
    box(ax, 0.17, y2, 0.15, h, "Knowledge graph:\nparse new documents\nonly (rule | LLM)", C["model"], fs=7.3)
    box(ax, 0.36, y1, 0.17, h, "Verify: XBRL tie-out,\n2nd independent read,\nprior package, arithmetic", C["verify"], fs=7.2)
    box(ax, 0.36, y2, 0.17, h, "Governing version by\neffective date\n(halt if undeterminable)", C["det"], fs=7.2)
    box(ax, 0.57, 0.70, 0.16, h, "Covenant engine:\ncaps, ratios, headroom,\nsensitivity, trend", C["det"], fs=7.3)
    box(ax, 0.77, y1, 0.22, h, "Gap > tolerance? Investigator:\nread-only tools, closed-set\ncauses, learned test order", C["model"], fs=7.2)
    box(ax, 0.77, y2, 0.22, h, "Provisional status +\ndraft memo (numeric guard)", C["det"], fs=7.3)
    # governed memory (above the line: it holds state, not authority)
    box(ax, 0.17, 0.425, 0.46, 0.115, "Borrower memory (governed state, no authority)\n"
                                      "reviewed graph + document hashes  |  reviewer corrections\n"
                                      "cause beliefs: Beta posteriors, pooled with similar borrowers", C["memory"], fs=7.2)
    # humans
    box(ax, 0.17, 0.205, 0.20, h, "Analyst: review graph changes,\naccept / reject findings", C["human"], fs=7.2)
    box(ax, 0.42, 0.205, 0.20, h, "PM: sign COMPLIANT/TIGHT,\nrelease HALT, rating", C["human"], fs=7.4)
    box(ax, 0.67, 0.205, 0.20, h, "Credit committee: declare\nbreach, waiver, amendment", C["human"], fs=7.4)
    box(ax, 0.17, 0.02, 0.70, 0.10, "Append-only audit log (SHA-256 hash chain): input hashes, code commit, terms + evidence, every field\n"
                                  "+ page, agent trace, tolerances, each decision with user / role / time, each memory update", C["det"], fs=7.2)
    for (x1, y_1, x2, y_2) in [(0.13, y1 + h / 2, 0.17, y1 + h / 2), (0.13, y2 + h / 2, 0.17, y2 + h / 2),
                               (0.32, y1 + h / 2, 0.36, y1 + h / 2), (0.32, y2 + h / 2, 0.36, y2 + h / 2),
                               (0.53, y1 + h / 2, 0.57, 0.79), (0.53, y2 + h / 2, 0.57, 0.73), (0.73, 0.785, 0.77, 0.85),
                               (0.73, 0.735, 0.77, 0.66), (0.88, y1, 0.88, y2 + h), (0.88, y2, 0.80, 0.32),
                               (0.27, 0.205, 0.27, 0.12), (0.52, 0.205, 0.52, 0.12), (0.77, 0.205, 0.77, 0.12),
                               (0.37, 0.262, 0.42, 0.262), (0.62, 0.262, 0.67, 0.262)]:
        arrow(ax, x1, y_1, x2, y_2)
    # memory read paths (dashed) and the only write path: approved human decisions
    arrow(ax, 0.245, 0.54, 0.245, y2, color=C["memory"], ls="--")
    arrow(ax, 0.63, 0.50, 0.79, y1, color=C["memory"], ls="--")
    arrow(ax, 0.20, 0.32, 0.20, 0.425, color=C["memory"], ls="--")
    ax.text(0.0, 0.27, "only approved\noutcomes write\nmemory: graph\nreview, accept = 1,\nreject = 0", fontsize=6.4,
            color=C["memory"], va="center")
    ax.text(0.155, 0.565, "reviewed graph,\ncorrections", fontsize=6.4, color=C["memory"], ha="right", va="center")
    ax.text(0.685, 0.575, "test order,\nhistory", fontsize=6.4, color=C["memory"], ha="left", va="center")
    ax.text(0.0, 0.392, "AUTHORITY LINE: nothing above this line can set a status, accept a figure, or contact the borrower",
            fontsize=7.6, color=C["human"], fontweight="bold")
    ax.plot([0, 1], [0.378, 0.378], color=C["human"], lw=1, ls="--")
    leg = [("Model may propose", C["model"]), ("Deterministic", C["det"]), ("Independent verification", C["verify"]),
           ("Governed memory", C["memory"]), ("Human authority", C["human"]), ("Input", C["manual"])]
    for i, (t, c) in enumerate(leg):
        x0 = [0.0, 0.17, 0.315, 0.525, 0.695, 0.86][i]
        ax.add_patch(plt.Rectangle((x0, 0.955), 0.018, 0.025, fc=matplotlib.colors.to_rgba(c, 0.25), ec=c))
        ax.text(x0 + 0.024, 0.967, t, fontsize=7.4, va="center", color=INK)
    fig.savefig(FIG / "future_state.png", bbox_inches="tight")
    plt.close(fig)


KG_COL = {"covenant": "#16324F", "threshold": "#257de0", "defined_term": "#00a383", "addback": "#e0a100",
          "cap": "#c8423b", "amendment": "#6a4ce2", "netting": "#8a8a8a"}


def _kg_label(n, d):
    cite = f"{d['doc']} \u00a7{d['section']} p{d['page']}"
    t = d["type"]
    if t == "covenant":
        extra = f"max" if d["op"] == "max" else f"min {d['threshold']:.2f}x"
        return f"{d['label']}\n{extra} | {cite}"
    if t == "threshold":
        return f"{d['value']:.2f}x" + (f" through {d['through']}" if d.get("through") else "") + f"\n{cite}"
    if t == "cap":
        v = f"{d['value'] * 100:g}% of EBITDA" if d["cap_type"] == "pct" else f"${d['value'] / 1000:g}m"
        return f"cap {v}\n{cite}"
    if t == "amendment":
        return f"{n[4:]}  executed {d['execution']}\neffective {d['effective'] or 'NOT DETERMINABLE'}"
    if t == "netting":
        cap = d.get("cash_cap")
        return "cash netting: " + ("none" if cap == 0 else f"up to ${cap / 1000:g}m" if cap else "unlimited") + f"\n{cite}"
    return f"{n.split(':', 1)[1]}\n{cite}"


def kg_structure(borrower="AIH", period="2025-09-30", out="kg_structure_aih.png", title=None, mark_errors=False):
    """Draw the graph cov.kg actually builds for one borrower, and the traversal that answers
    'which leverage threshold governs this test period?'."""
    import networkx as nx
    from cov.kg import build_all, resolve_terms

    G = build_all()[borrower]
    t = resolve_terms(G, period)
    cols = {"covenant": 0.11, "threshold": 0.37, "defined_term": 0.37, "addback": 0.63, "cap": 0.885}
    pos, stack = {}, {}
    targeted = {v for a in G.nodes if G.nodes[a]["type"] == "amendment" for v in G.successors(a)}
    prio = {"covenant": 0, "threshold": 1, "defined_term": 2}
    order = sorted(G.nodes, key=lambda n: (n not in targeted, prio.get(G.nodes[n]["type"], 3), G.nodes[n]["doc"], n))
    for n in order:
        d = G.nodes[n]
        if d["type"] in ("amendment",):
            continue
        typ = d["type"]
        if typ in ("netting",) or n in ("term:Total Debt", "term:Senior Secured Debt"):
            col = 0.11
        else:
            col = cols[typ]
        k = stack.get(col, 0)
        stack[col] = k + 1
        pos[n] = (col, 0.70 - k * 0.135)
    amds = [n for n in G.nodes if G.nodes[n]["type"] == "amendment"]
    for i, a in enumerate(sorted(amds)):
        xs = [pos[v][0] for v in G.successors(a) if v in pos]
        pos[a] = (sum(xs) / len(xs) if xs else 0.5 + i * 0.2, 0.90)
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=200)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(min(y for _, y in pos.values()) - 0.09, 1.0)
    ax.axis("off")
    W, H = 0.205, 0.085
    gov_thr = [x for x in G.successors(f"cov:{t.lev_key}") if G.nodes[x]["type"] == "threshold"
               and G.nodes[x]["value"] == t.lev_threshold and G.nodes[x]["doc"] == (t.versions[-1] if len(t.versions) > 1 else "BASE")]
    import json as _json
    gold = _json.loads((DATA / "gold" / "kg_gold.json").read_text())[borrower]
    wrong = {(u, v, d["rel"]) for u, v, d in G.edges(data=True)} - {tuple(e) for e in gold["edges"]} if mark_errors else set()
    hot = set()
    if gov_thr:
        hot = {(f"cov:{t.lev_key}", gov_thr[0])} | {(a, gov_thr[0]) for a in amds if G.has_edge(a, gov_thr[0])}
    for u, v, d in G.edges(data=True):
        (x1, y_1), (x2, y_2) = pos[u], pos[v]
        on = (u, v) in hot
        sx = W / 2 if x2 > x1 + 0.01 else (-W / 2 if x2 < x1 - 0.01 else 0)
        sy = 0 if sx else (-H / 2 if y_2 < y_1 else H / 2)
        ex = -W / 2 if x2 > x1 + 0.01 else (W / 2 if x2 < x1 - 0.01 else 0)
        ey = 0 if ex else (H / 2 if y_2 < y_1 else -H / 2)
        if G.nodes[u]["type"] == "amendment":
            sx, sy, ex, ey = 0, -H / 2, 0, H / 2
        bad = (u, v, d["rel"]) in wrong
        col = "#c8423b" if on else (C["memory"] if bad else LINE)
        arrow(ax, x1 + sx, y_1 + sy, x2 + ex, y_2 + ey, color=col, ls="--" if bad else "-")
        f = 0.62
        ax.text(x1 + sx + f * (x2 + ex - x1 - sx), y_1 + sy + f * (y_2 + ey - y_1 - sy) + 0.006,
                d["rel"] + (" (removed by reviewer)" if bad else ""), fontsize=5.6,
                color=col if (on or bad) else INK2, ha="center", va="bottom",
                bbox=dict(fc="white", ec="none", pad=0.4, alpha=0.85))
    for n, (x, y) in pos.items():
        d = G.nodes[n]
        superseded = d["type"] == "threshold" and gov_thr and n != gov_thr[0] and n.startswith(f"thr:{t.lev_key}")
        c = KG_COL[d["type"]]
        ax.add_patch(FancyBboxPatch((x - W / 2, y - H / 2), W, H, boxstyle="round,pad=0.004,rounding_size=0.01",
                                    fc=matplotlib.colors.to_rgba(c, 0.06 if superseded else 0.14),
                                    ec="#c8423b" if gov_thr and n == gov_thr[0] else c,
                                    lw=2.2 if gov_thr and n == gov_thr[0] else 1.2, ls="--" if superseded else "-"))
        ax.text(x, y, _kg_label(n, d), ha="center", va="center", fontsize=6.4, color=INK2 if superseded else INK)
        ax.text(x - W / 2 + 0.004, y + H / 2 - 0.002, d["type"].replace("_", " "), fontsize=5.0, color=c, va="top")
    ax.text(-0.02, 0.995, title or f"{G.graph['borrower_name']}: the agreement graph cov/kg.py builds "
                                   f"({G.number_of_nodes()} nodes, {G.number_of_edges()} edges)",
            fontsize=9.5, fontweight="bold", color=INK, va="top")
    if gov_thr:
        ax.text(0.26, min(y for _, y in pos.values()) - 0.02,
                f"Red: the traversal that answers 'which leverage threshold governs the test period ending {period}?'\n"
                f"Rule (cov/kg.py resolve_terms): {'; '.join(t.reasons[-2:])}. Dashed: superseded.",
                fontsize=6.6, color="#c8423b", ha="left", va="top")
    fig.savefig(FIG / out, bbox_inches="tight")
    plt.close(fig)


def export_graphs():
    """Write every borrower's graph as node-link JSON (results/graphs/<borrower>.json) so it can be inspected."""
    import json
    from cov.kg import build_all, graph_to_json
    out = RESULTS / "graphs"
    out.mkdir(parents=True, exist_ok=True)
    for b, G in build_all().items():
        (out / f"{b}.json").write_text(json.dumps(graph_to_json(G), indent=1))


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    current_state()
    future_state()
    kg_structure("AIH", "2025-09-30", "kg_structure_aih.png")
    kg_structure("BHS", "2025-06-30", "kg_structure_bhs.png", mark_errors=True)
    export_graphs()
