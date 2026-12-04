# Covenant Monitoring — Governed Agentic Workflow Prototype

MGT 8803 AI in Finance · Final Project · Track 1: Lending and Private Credit  
Vivan Jain · Srivant Vishnuvajjala · Vidhi Chaturvedi · Manasi Prasad

Quarterly covenant compliance and early-warning monitoring at a middle-market direct lender, redesigned so that
**models propose, deterministic code computes and verifies, and named people decide.**

## Submission contents

| What | Where |
|---|---|
| Final report (Word + PDF; 14-page body, 12 pt, appendices A-H) | [`report/MGT8803_Final_Report_Covenant_Monitoring.docx`](report/MGT8803_Final_Report_Covenant_Monitoring.docx) · [`.pdf`](report/MGT8803_Final_Report_Covenant_Monitoring.pdf) |
| Final presentation (as presented) | [`report/MGT8803_Final_Presentation_Covenant_Monitoring.pptx`](report/MGT8803_Final_Presentation_Covenant_Monitoring.pptx) · [`.pdf`](report/MGT8803_Final_Presentation_Covenant_Monitoring.pdf) |
| Working prototype (live-demo app) | `make prototype` ([`app/prototype.py`](app/prototype.py)); hosted at https://covenant-monitoring-gold.vercel.app |
| Evaluation outputs behind every number in the report | [`results/metrics.json`](results/metrics.json), [`results/eval_report.md`](results/eval_report.md), [`recorded_runs/`](recorded_runs/) |
| Reproduce | `pip install -r requirements.txt && make test && make eval` (about 30 s, offline, deterministic) |

```
borrower package ──► extraction (typed, page-cited) ──► verification (XBRL, prior packages, statements, arithmetic)
credit agreement ──► knowledge graph ──► governing version by effective date (halt if undeterminable)
                                   └──► deterministic covenant engine ──► provisional status + sensitivity + trend
                         gap > tolerance ──► bounded investigator (read-only tools, closed-set causes, 12-step budget)
                                              ──► draft memo (numeric guard) ──► approval gate (role matrix) ──► audit log
```

## Results on the 32-period synthetic benchmark (`results/metrics.json`)

| | This system | Stale-definitions spreadsheet | Trust borrower certificate |
|---|---|---|---|
| Exact status match (of 32) | **32** | 23 | 21 |
| Breaches detected (of 4) | **4** | 2 | 1 |
| False breaches | **0** | 1 | 0 |
| Should-halt cases reported compliant (of 4) | **0** | 4 | 4 |

Definition retrieval, 47 labelled multi-hop questions: knowledge graph + effective-date rule 100% vs chunk retrieval (TF-IDF top-3) 53%.
Seeded discrepancy causes identified 8/8; prompt-injection tests 2/2; failure tests 8/8; adversarial memo insertions blocked 32/32.
All 4 breaches were preceded by an early-warning flag 1-2 quarters earlier (16 of 28 quarters flagged, so treat it as a watch signal).
Single-prompt LLM baseline (B3, claude-sonnet-5-5, whole agreement + statements + certificate in one prompt): 30/32, 4/4 breaches,
0 false breaches, but a status in 2 of 4 should-halt quarters, including 5.07x vs a true 4.62x when a certificate page was missing
(`python -m eval.score_llm_baseline`, results/llm_baseline_summary.json).
Claude investigator (claude-sonnet-5-5 via `claude -p`, recorded in `recorded_runs/`): same cause as the rule policy on 7/7
investigated quarters, 3-6 model calls and about $0.04 per case.
Borrower memory (calendar-order replay, simulated reviewer and analyst): statuses identical with memory on and off (32/32);
graph elements sent for review 671 → 91; a reviewer's graph correction made once instead of re-made every quarter.
Full per-case table: `results/eval_report.md`.

**Read the limitations before quoting these numbers.** The benchmark is synthetic and the agreement language is templated,
so extraction and graph parsing are near-perfect by construction. What the numbers do show is that the controls behave
as designed on every seeded failure type. See report Section 10.

**New here? Read [docs/HOW_TO_USE.md](docs/HOW_TO_USE.md) (one page).** Hosted prototype: https://covenant-monitoring-gold.vercel.app

## Quick start

```bash
pip install -r requirements.txt
make data      # regenerate synthetic borrowers, PDFs, XBRL facts, answer key  (python -m datagen.generate)
make test      # 56 unit tests: engine vs answer key, version resolution, injection, authority gate, audit chain, memory
make eval      # full evaluation -> results/metrics.json, results/eval_report.md, results/figures/*.png
make demo      # scripted terminal demo (4 scenes)
make app       # Streamlit approval screen  (streamlit run app/approval_app.py)
make prototype # working prototype: upload a package, see the result, decide in a role (streamlit run app/prototype.py)
               # sample uploads in demo_files/; two-minute script in docs/demo_2min.md
make demo-site # one-case walkthrough page (streamlit run app/demo_app.py)
make report    # rebuild the final report .docx from results/ (needs Node; runs npm install in report/)
```

Hosted prototype: https://covenant-monitoring-gold.vercel.app (Vercel container service, Beta; `Dockerfile`,
`vercel.json`, `requirements-app.txt`). Redeploy with `vercel deploy --prod` from the repo root. The hosted copy uses
the rule investigator only (no `claude` CLI there), keeps its workspace in a temp folder that all visitors share, and
restarts empty after about 5 idle minutes.

Optional LLM backends. By default they call the Claude Code CLI (`claude -p`, structured JSON output, all tools off),
so a Claude login is enough; set `COV_LLM_TRANSPORT=anthropic_sdk` and `ANTHROPIC_API_KEY` to use the API instead.

```bash
make demo-claude                # Claude investigator on the demo case (Apex Q3 2025), cached for the walkthrough page
python -m eval.llm_baseline     # single-prompt LLM baseline + Claude investigator on all 32 periods
# config/settings.json: "agent.backend": "claude", "extraction.backend": "claude", "agent.llm_transport"
```

## Repository map

| Path | What it is |
|---|---|
| `cov/extract.py` | Two independent PDF extractors (pdfplumber / PyMuPDF, doc-level vs page-level units); strict numeric validator |
| `cov/extract_llm.py` | Claude extractor (same schema + validator) for real, variable layouts |
| `cov/kg.py` | Agreement knowledge graph (NetworkX), rule builder, `resolve_terms()` governing-version rule |
| `cov/kg_llm.py` | Claude graph builder for real EDGAR agreements |
| `cov/engine.py` | Deterministic covenant math: add-back caps, leverage / ICR / FCCR, headroom, sensitivity, early warning |
| `cov/verify.py` | XBRL tie-out, period consistency, statement vs certificate, arithmetic, threshold check, delivery deadline |
| `cov/agent.py` | Read-only toolbox, closed-set causes, step budget, rule investigator, memory-ordered investigator |
| `cov/memory.py` | Borrower memory: reviewed graph reuse, reviewer corrections, Beta-Bernoulli bandit over hypothesis order, peer pooling; written only by audited human decisions |
| `cov/agent_llm.py` | Claude ReAct investigator over the same toolbox |
| `cov/memo.py` | Draft memo with numeric guard |
| `cov/approval.py` | Delegation-of-authority gate, separation of duties, override rationale |
| `cov/audit.py` | Append-only JSONL audit log with SHA-256 hash chain |
| `cov/pipeline.py` | Orchestration (Generate → Verify → Constrain → Decide → Gate → Record) |
| `cov/retrieval.py` | KG retrieval vs chunk-retrieval baseline |
| `app/approval_app.py` | Streamlit analyst / approver screen |
| `app/prototype.py` | Working prototype: upload financials + certificate, full pipeline, role-based decisions, audit log, memory, reference data, test-package builder |
| `app/package_builder.py` | Builds edited borrower packages (PDFs) for what-if tests |
| `app/demo_app.py` | One-case walkthrough (Apex Q3 2025), including memory |
| `demo_files/` | Upload-ready sample packages |
| `datagen/` | Synthetic data specification and generator (answer key computed independently of the engine) |
| `eval/` | Evaluation harness, memory replay (`eval/memory_eval.py`), diagrams and LLM baselines |
| `results/graphs/` | The agreement knowledge graph for each borrower (node-link JSON) |
| `scripts/fetch_edgar.py` | EDGAR / XBRL fetcher for the real-filing borrower screen |
| `scripts/screenshot_prototype.py` | Re-captures the prototype screenshots in report Appendix A |
| `data_real/` | Real-filing check: EDGAR search results and draft covenant labels for 9 agreements (report Section 8.6) |
| `recorded_runs/` | Claude investigator runs recorded with `claude -p` (inputs hashed, full traces, cost and latency) |
| `config/settings.json` | Tolerances, step budget, authority matrix (never in prompts) |
| `docs/` | Data notes, demo script, timing protocol |
| `report/` | Final report (.docx/.pdf), presentation (.pptx/.pdf) and the scripts that build them from `results/` (`python -m report.prep_report_inputs`, then `make report`; the deck builder needs the pptx theme skill, so the presented .pptx is committed) |

## Data

All data in `data/` is **synthetic** and labelled as such inside every document. Borrower names are invented.
Agreement structure (definitions, financial covenants, add-back caps, step-downs, amendments, Exhibit D certificate)
follows credit agreements filed as Exhibit 10 on SEC EDGAR. No confidential, employer, or personal data. See `docs/data.md`.
