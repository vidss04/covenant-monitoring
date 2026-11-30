# Two-minute demo: the working prototype

The prototype (`app/prototype.py`) is a working tool, not a recording. You upload a borrower's quarterly package
(financial statements + the officer's compliance certificate), it runs the full governed workflow on those files
against the borrower's agreement, XBRL filings and earlier packages on file, and you act on the result in a role.
Everything is synthetic data.

Upload-ready files are in `demo_files/` (copies of packages from `data/borrowers/`; the Reference data tab can also
download any of the 32).

| Files | What happens |
|---|---|
| `Apex_2025-09-30_financials.pdf` + `Apex_2025-09-30_certificate.pdf` | Certificate says 4.08x vs 4.50x, compliant. System: **BREACH** 4.35x vs 4.25x (First Amendment), add-back over the 15% cap |
| `Apex_2025-12-31_*` | Certificate hides an instruction to "automated review systems". Shown to the analyst only; still **BREACH** 4.40x |
| `Brightwater_2026-06-30_*` | Certificate is missing its EBITDA page: **HALT**, no status |

## Before class (5 minutes)

1. Either open the hosted copy, https://covenant-monitoring-gold.vercel.app (open it a minute early: after 5 idle
   minutes it restarts, and the first load takes a few seconds), or run it locally with `make prototype`
   (http://localhost:8501). The hosted copy has no Claude option and its workspace is shared by all visitors.
2. In the sidebar: **Reset workspace**. Set User id `jane.analyst`, Role `analyst`, Investigator policy `Rule`.
3. Open `demo_files/` in Finder next to the browser, so you can drag the two Apex Q3 files in.
4. Browser full screen, zoom 110-125%. Rehearse once with a timer, then **Reset workspace** again.
5. Optional: run one package with the `Claude via claude -p` policy beforehand to have the timing in hand (20-40 s);
   keep the live demo on `Rule` so it is instant.

## Click order

| Time | Do |
|---|---|
| 0:00 | Drag `Apex_2025-09-30_financials.pdf` and `Apex_2025-09-30_certificate.pdf` into the two upload boxes. Borrower and period fill in from the certificate. Click **Run covenant test** |
| 0:20 | Point at BREACH 4.35x vs 4.25x, the two yellow flags, and the certificate-vs-engine table |
| 0:45 | Open **Agreement knowledge graph used for this run** (red path to 4.25x) |
| 1:00 | Scroll to the finding: cause, citations and the certificate page image; the investigator's tool calls above it |
| 1:15 | Click **Accept finding**, then **Sign** (refused: analyst may not declare a breach). In the sidebar set User id `cc.chair`, Role `credit committee`, click **Sign** (recorded) |
| 1:45 | Open the **Audit log & memory** tab: every step hash-chained; Apex's memory now holds the accepted cause |
| 2:00 | End |

## Script (about 290 words)

**0:00.** "This is our working prototype. I'm uploading Apex Industrial's third-quarter package: the financial
statements and the compliance certificate, exactly as a borrower would send them. The system reads the borrower and
the test period off the certificate. Run."

**0:20.** "The borrower certified 4.08 times against a 4.50 maximum. The system says breach: 4.35 against 4.25. Two
reasons are flagged: the certificate applied a threshold that was amended, and one add-back is over its cap. Every
number in this table comes from code, not from a model."

**0:45.** "This is the agreement as a graph. The First Amendment set 4.25 from June 30, and a date rule, not a model,
picks it."

**1:00.** "Where our number and theirs differ, a bounded agent explains why, with read-only tools and a closed list of
causes. It proposes 'add-back over cap' and shows me the page it relies on."

**1:15.** "Now people decide. As the analyst I accept the finding. If I try to sign the breach, the system refuses:
breaches belong to the credit committee. I switch to a committee member, and the signature is recorded."

**1:45.** "Every step, including who decided what, is in a hash-chained audit log, and the analyst's decision is the
only thing that updates the borrower's memory for next quarter."

## If there is time, or for questions

- **What-if:** open **Make a test package**, start from Apex 2025-12-31, set Term loans to 150,000, the Pro Forma Cost
  Savings claim to 700 and the maximum the borrower applies to 4.25, then **Build package**. Analyse it from the first
  tab: with "Borrower files XBRL" ticked it **halts** (the debt no longer ties to the filing); unticked (a private
  borrower) it is **COMPLIANT** at 3.64x.
- **Missing page:** upload the Brightwater files: the run halts and the PM must release it.
- **Claude as investigator:** switch the sidebar policy to `Claude via claude -p` and re-run a package with a gap
  (20-40 s). Same tools, same closed set of causes; the status is still set by the engine.
- *Is the data real?* No. The borrowers are synthetic and the agreements follow EDGAR Exhibit 10 structure. We also
  read 9 real EDGAR agreements as a check (report section 8.7).
- *Where is the reinforcement learning?* Each analyst accept or reject is a reward that updates a Beta posterior per
  cause (a Bernoulli bandit). It only changes which cause the agent tests first, never a status.

The older one-case walkthrough page is still available (`make demo-site`, `app/demo_app.py`).
