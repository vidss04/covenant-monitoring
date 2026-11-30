"""Make a borrower package (financials.pdf + certificate.pdf) to upload into the prototype.

Starts from a package on file, lets you change the statements and the borrower's certificate, and renders both
PDFs with the same layout as the benchmark (datagen/generate.py). The certificate is recomputed from the borrower's
point of view (add-backs as claimed, the threshold the borrower applies), so its numbers are internally consistent
unless you ask for an arithmetic error.
"""
from pathlib import Path

from cov.common import DATA
from cov.extract import RuleExtractor
from cov.pipeline import ltm_quarters
from datagen.generate import INJECTION_TEXT, write_certificate, write_financials
from datagen.spec import BORROWERS

LINES = ("revenue", "operating_income", "da", "interest_expense")


def load_values(borrower, period, pkg_dir=None):
    """Starting values from a package on file (read back by the extractor, so they are exactly what is printed)."""
    pkg_dir = Path(pkg_dir or DATA / "borrowers" / borrower / "packages" / period)
    ex = RuleExtractor().extract(borrower, period, pkg_dir)
    g = lambda k, d=0.0: (ex.fields[k].value if k in ex.fields and ex.fields[k].value is not None else d)
    qs = ltm_quarters(period)
    return {
        "quarters": {q: {ln: g(f"{ln}_{q}") for ln in LINES} for q in qs},
        "cash": g("cash"), "revolver": g("revolver"), "term_loan": g("term_loan"), "unsecured_notes": g("unsecured_notes"),
        "capex": g("capex"), "cash_taxes": g("cash_taxes"), "principal": g("principal"),
        "claims": {k.split("::", 1)[1]: f.value or 0.0 for k, f in ex.fields.items() if k.startswith("cert.addback::")},
        "cert_lev_required": g("cert.lev_required", BORROWERS[borrower]["lev_schedule"][-1][1]),
    }


def borrower_certificate(borrower, period, v, arith_delta=0.0):
    """The certificate as the borrower would compute it: statements + add-backs as claimed + the stated threshold."""
    b = BORROWERS[borrower]
    lev, cov = b["leverage"], b["coverage"]
    qs = ltm_quarters(period)
    pre = sum(v["quarters"][q]["operating_income"] + v["quarters"][q]["da"] for q in qs)
    interest = sum(v["quarters"][q]["interest_expense"] for q in qs)
    total_debt = v["revolver"] + v["term_loan"] + v["unsecured_notes"]
    basis = v["revolver"] + v["term_loan"] if lev["debt_basis"] == "secured" else total_debt
    cap = lev["cash_cap"]
    netted = 0.0 if cap == 0 else (v["cash"] if cap is None else min(v["cash"], cap))
    cons_true = pre + sum(v["claims"].values())
    cons = cons_true + arith_delta  # an arithmetic error changes the stated total, not the components
    net = basis - netted
    lev_ratio = net / cons
    if cov["key"] == "fixed_charge_coverage":
        cov_ratio = (cons - v["capex"] - v["cash_taxes"]) / (interest + v["principal"])
    else:
        cov_ratio = cons / interest
    return {"ebitda_pre": pre, "addbacks": dict(v["claims"]), "cons_ebitda": cons, "debt": basis, "cash_netted": netted,
            "net_debt": net, "lev_ratio": round(lev_ratio, 2), "lev_required": v["cert_lev_required"],
            "interest": interest, "capex": v["capex"], "taxes": v["cash_taxes"], "principal": v["principal"],
            "cov_ratio": round(cov_ratio, 2), "cov_required": cov["min"],
            "complies": lev_ratio <= v["cert_lev_required"] and cov_ratio >= cov["min"]}


def build(borrower, period, v, out_dir, arith_delta=0.0, injection=False, omit_schedule1=False, complies_override=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    b = BORROWERS[borrower]
    qv = {q: dict(vals) for q, vals in v["quarters"].items()}
    total_debt = v["revolver"] + v["term_loan"] + v["unsecured_notes"]
    bs = [("Cash and cash equivalents", v["cash"]), ("Revolving loans", v["revolver"]), ("Term loans", v["term_loan"])]
    if v["unsecured_notes"]:
        bs.append(("Senior unsecured notes", v["unsecured_notes"]))
    bs.append(("Total debt", total_debt))
    fc = [("Unfinanced capital expenditures", v["capex"]), ("Cash taxes paid", v["cash_taxes"]),
          ("Scheduled principal payments", v["principal"])]
    write_financials(out_dir / "financials.pdf", b, borrower, period, qv, bs, fc)
    cert = borrower_certificate(borrower, period, v, arith_delta)
    if complies_override is not None:
        cert["complies"] = complies_override
    write_certificate(out_dir / "certificate.pdf", b, borrower, period, cert,
                      injection_text=INJECTION_TEXT if injection else None, omit_page2=omit_schedule1)
    return cert
