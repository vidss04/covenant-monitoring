"""Shared helpers for the Streamlit pages (graph drawing, PDF page images, styling)."""
import re

TYPE_COLOR = {"covenant": "#16324F", "threshold": "#257de0", "defined_term": "#00a383", "addback": "#e0a100",
              "cap": "#c8423b", "amendment": "#6a4ce2", "netting": "#8a8a8a"}

CSS = """<style>
.block-container {padding-top: 1.6rem; max-width: 1300px}
.stMarkdown p.big {font-size: 2.4rem !important; font-weight: 700; line-height: 1.1; margin: 0 0 .2rem 0}
.stMarkdown p.lab {color: #5B6B82 !important; font-size: .9rem !important; margin-bottom: .6rem}
.stMarkdown p.red {color: #C8423B !important} .stMarkdown p.navy {color: #16324F !important}
.stMarkdown p.green {color: #1F8A70 !important} .stMarkdown p.amber {color: #B07D00 !important}
.stMarkdown p.grey {color: #5B6B82 !important}
</style>"""

STATUS_CLASS = {"BREACH": "red", "TIGHT": "amber", "COMPLIANT": "green", "HALT": "grey"}


def page_png(pdf, page, dpi=130, top=None):
    import pymupdf
    with pymupdf.open(pdf) as d:
        if page < 1 or page > len(d):
            return None
        pg = d[page - 1]
        r = pg.rect
        clip = pymupdf.Rect(r.x0, r.y0, r.x1, r.y0 + r.height * top) if top else None
        return pg.get_pixmap(dpi=dpi, clip=clip).tobytes("png")


def cited_pages(citations):
    """('certificate', 2) pairs from citation strings like 'certificate:p2' or 'certificate p.2'."""
    out = []
    for c in citations or []:
        m = re.search(r"(certificate|financials)\s*:?\s*p\.?\s*(\d+)", c)
        if m and (m.group(1), int(m.group(2))) not in out:
            out.append((m.group(1), int(m.group(2))))
    return out


def graph_dot(G, terms=None):
    """Graphviz DOT of an agreement graph. With resolved terms, the governing threshold is red and others dashed."""
    gov = None
    if terms and terms.get("lev_threshold") is not None:
        lev = f"cov:{terms['lev_key']}"
        gov = next((v for v in G.successors(lev) if G.nodes[v]["type"] == "threshold"
                    and G.nodes[v]["value"] == terms["lev_threshold"] and G.nodes[v]["doc"] == terms["versions"][-1]), None)
    L = ['digraph G { rankdir=LR; bgcolor="transparent"; node [shape=box, style="rounded,filled", fontname="Helvetica", '
         'fontsize=13, margin="0.15,0.08"]; edge [fontname="Helvetica", fontsize=11, color="#9a9a9a", fontcolor="#555555"];']
    for n, d in G.nodes(data=True):
        if d["type"] == "netting" or n.startswith("term:Total") or n.startswith("term:Senior"):
            continue
        c = TYPE_COLOR.get(d["type"], "#8a8a8a")
        if d["type"] == "threshold":
            lab = f"{d['value']:.2f}x" + (f" to {d['through']}" if d.get("through") else "") + f"\\n{d['doc']} §{d['section']}"
        elif d["type"] == "cap":
            lab = (f"cap {d['value'] * 100:g}% of EBITDA" if d["cap_type"] == "pct" else f"cap ${d['value'] / 1000:g}m") + f"\\n{d['doc']} §{d['section']}"
        elif d["type"] == "amendment":
            lab = f"{n[4:]} (amendment)\\neffective {d.get('effective') or 'NOT DETERMINABLE'}"
        elif d["type"] == "covenant":
            lab = f"{d['label']}\\n§{d['section']}" + (f" (min {d['threshold']:.2f}x)" if d.get("threshold") else "")
        else:
            lab = n.split(":", 1)[1]
        if gov and n == gov:
            style = ', penwidth=3, color="#c8423b"'
        elif gov and d["type"] == "threshold" and n.startswith(f"thr:{terms['lev_key']}"):
            style = ', style="rounded,dashed", color="#9a9a9a", fontcolor="#888888"'
        else:
            style = f', color="{c}"'
        L.append(f'"{n}" [label="{lab}", fillcolor="{c}22"{style}];')
    for u, v, d in G.edges(data=True):
        hot = gov is not None and v == gov
        L.append(f'"{u}" -> "{v}" [label="{d["rel"]}"' + (', color="#c8423b", fontcolor="#c8423b", penwidth=2.2' if hot else "") + "];")
    return "\n".join(L + ["}"])


def big(label, value, cls="navy"):
    return f'<p class="big {cls}">{value}</p><p class="lab">{label}</p>'
