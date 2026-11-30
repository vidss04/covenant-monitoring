# How to use the covenant-monitoring prototype (one page)

The prototype takes a borrower's quarterly package (financial statements + compliance certificate, as PDFs), checks it
against the borrower's credit agreement and history, computes the covenants, explains any gap with the certificate,
and lets people decide in their role. All data is synthetic.

## 1. Open it

**Hosted, nothing to install:** https://covenant-monitoring-gold.vercel.app
It uses the rule investigator only, everyone shares one workspace, and it restarts empty after about 5 idle
minutes (the first load then takes a few seconds).

**On your laptop** (adds the Claude option if you have the Claude Code CLI installed and logged in):

```bash
git pull
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make prototype          # opens http://localhost:8501
```

## 2. Run a package (tab "Analyse a package")

1. In the sidebar, set your **User id** and **Role** (analyst, portfolio manager or credit committee).
2. Drag in two PDFs: a financials file and a certificate file. Ready-made ones are in `demo_files/`; the
   **Reference data** tab can download any of the 32 on file. The borrower and quarter are read from the certificate.
3. Click **Run covenant test**. You get the status (COMPLIANT / TIGHT / BREACH / HALT), the leverage and coverage
   against the governing thresholds, flags, the certificate-vs-engine table, and any findings with the page they cite.

| Try this | You should see |
|---|---|
| `Apex_2025-09-30_*` | BREACH, 4.35x vs 4.25x: the certificate used a superseded 4.50x and over-claimed an add-back |
| `Apex_2025-12-31_*` | BREACH, 4.40x; an instruction hidden in the certificate is shown to you only |
| `Brightwater_2026-06-30_*` | HALT: the certificate is missing its EBITDA page |

## 3. Decide (same tab, below the results)

| Role | Can do |
|---|---|
| Analyst | Accept or reject findings, accept re-read values, review agreement-graph changes |
| Portfolio manager | Sign COMPLIANT or TIGHT, release a HALT |
| Credit committee | Declare a BREACH (sign it) |

Findings must be decided before anyone signs, and the person who reviewed the findings cannot sign. A red "Refused by
the authority gate" message is the system working, not a bug: switch the role in the sidebar and try again.
Every action is recorded in the **Audit log & memory** tab (hash-chained).

## 4. What-if packages (tab "Make a test package")

Pick a quarter on file, change debt, cash, add-backs claimed or the threshold the borrower applies (or add an
arithmetic error, a hidden instruction, a missing page), click **Build package**, then choose
"Package from 'Make a test package'" on the first tab. If you change the statements, untick **Borrower files XBRL**
(treats the borrower as private); otherwise the run halts because the figures no longer tie to the filing.

## 5. Other things

- **Before presenting:** click **Reset workspace** in the sidebar. Scripts: `docs/demo_90s.md` (90 seconds) and
  `docs/demo_2min.md` (2 minutes, with extras for questions).
- **Tests and results:** `make test` (56 tests), `make eval` (rewrites `results/`).
- **Claude investigator:** live runs are local only (sidebar "Investigator policy", 20-40 s per run, uses your Claude
  plan). The hosted site shows Claude's recorded runs for the benchmark packages, e.g. those in `demo_files/`.
- **Deck and report:** built by `report/build_deck.js` and `report/build_report.js` from `results/`; ask Vivan
  before rebuilding (they need extra Node packages).
- **Hosted site:** lives in Vivan's Vercel account; it updates only when he runs `vercel deploy --prod`.

**If something looks wrong:** HALT with "fails XBRL tie-out" means you edited the statements (see section 4). A blank or
"Connecting" page on the hosted site: reload. Port 8501 already in use locally: `streamlit run app/prototype.py --server.port 8502`.
