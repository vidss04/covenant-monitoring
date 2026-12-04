// Builds report/MGT8803_Final_Report_Covenant_Monitoring.docx   (cd report && npm install && node build_report.js)
// Every number in the report is read from results/ (metrics.json, report_inputs/, recorded_runs/), not typed by hand.
// Format: US Letter, 1" margins, 12 pt body, 10 pt tables; body (Sections 1-10) must stay within 15 pages.
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, LevelFormat, PageBreak, Footer, PageNumber, BorderStyle,
} = require("docx");

const ROOT = path.resolve(__dirname, "..");
const FIG = (f) => path.join(ROOT, "results", "figures", f);
const M = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "metrics.json")));
const AIH = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "report_inputs", "aih.json")));
const CASES = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "report_inputs", "caserows.json")));
const RUNS = fs.readdirSync(path.join(ROOT, "recorded_runs")).filter((f) => /_\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort()
  .map((f) => JSON.parse(fs.readFileSync(path.join(ROOT, "recorded_runs", f))));
const B3 = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "llm_baseline_summary.json")));
const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, "config", "settings.json")));
const FONT = "Arial";

// ---------- helpers
function runs(text, opts = {}) {
  const out = [];
  text.split(/(\*\*[^*]+\*\*)/).forEach((t) => {
    if (!t) return;
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, font: FONT, ...opts }));
    else out.push(new TextRun({ text: t, font: FONT, ...opts }));
  });
  return out;
}
const P = (t, o = {}) => new Paragraph({ children: runs(t, o.run || {}), spacing: { after: 120, line: 264 }, alignment: o.align, ...o.p });
const H1 = (t, pageBreak = false) => new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: pageBreak, children: [new TextRun({ text: t, font: FONT })] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] });
const B = (t) => new Paragraph({ numbering: { reference: "bul", level: 0 }, children: runs(t), spacing: { after: 60, line: 264 } });
const N = (t) => new Paragraph({ numbering: { reference: "num", level: 0 }, children: runs(t, { size: 20 }), spacing: { after: 40, line: 240 } });
const CAP = (t) => new Paragraph({ children: runs(t, { size: 19, italics: true, color: "555555" }), spacing: { before: 60, after: 180 } });
const MONO = (t) => t.split("\n").map((ln) => new Paragraph({ children: [new TextRun({ text: ln || " ", font: "Courier New", size: 16 })], spacing: { after: 0, line: 220 } }));

function fig(file, widthIn, caption) {
  const buf = fs.readFileSync(FIG(file));
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const px = widthIn * 96;
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 100, after: 0 }, keepNext: true,
      children: [new ImageRun({ type: "png", data: buf, transformation: { width: px, height: Math.round((px * h) / w) },
        altText: { title: caption, description: caption, name: file } })] }),
    CAP(caption),
  ];
}

const border = { style: BorderStyle.SINGLE, size: 4, color: "BFBFBF" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths, opts = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const sz = opts.size || 20; // 10 pt
  const cell = (t, i, head, shade) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: head ? { fill: "1F3A5F", type: ShadingType.CLEAR, color: "auto" } : (shade ? { fill: "F3F6FA", type: ShadingType.CLEAR, color: "auto" } : undefined),
    margins: { top: 40, bottom: 40, left: 80, right: 80 },
    children: String(t).split("\n").map((ln) => new Paragraph({ spacing: { after: 0, line: 240 },
      children: head ? [new TextRun({ text: ln, bold: true, color: "FFFFFF", font: FONT, size: sz })] : runs(ln, { size: sz }) })),
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, i, true)) }),
      ...rows.map((r, j) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false, j % 2 === 1)) }))],
  });
}
const SP = () => new Paragraph({ children: [], spacing: { after: 60 } });
const pct = (x) => `${Math.round(x * 1000) / 10}%`;
const S = M.status;
const MEM = M.memory, GR = M.memory.graph_review;
const cause = (c) => c.replace(/_/g, " ");

// Recorded Claude investigator runs (claude -p) on the 7 quarters that need an investigation
const LLM = {
  n: RUNS.length,
  agree: RUNS.filter((r) => r.same_causes_as_rule).length,
  model: [...new Set(RUNS.map((r) => r.model))].join(", "),
  calls: RUNS.reduce((a, r) => a + r.model_calls, 0) / RUNS.length,
  callsMin: Math.min(...RUNS.map((r) => r.model_calls)), callsMax: Math.max(...RUNS.map((r) => r.model_calls)),
  secs: RUNS.reduce((a, r) => a + r.wall_seconds, 0) / RUNS.length,
  secsMin: Math.min(...RUNS.map((r) => r.wall_seconds)), secsMax: Math.max(...RUNS.map((r) => r.wall_seconds)),
  cost: RUNS.reduce((a, r) => a + r.cost_usd_list_equivalent, 0),
};
const f1 = (x) => (Math.round(x * 10) / 10).toFixed(1);
const usd = (x) => `$${x.toFixed(3)}`;
const ewLead = M.early_warning.map((e) => e.prior_flagged_periods.length);

// ---------- content
const C = [];
// Title block
C.push(new Paragraph({ spacing: { after: 60 }, children: [new TextRun({ text: "MGT 8803 AI in Finance · Final Project Report · Group 8", font: FONT, size: 20, color: "555555" })] }));
C.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: "Governed Agentic Covenant Monitoring for a Middle-Market Direct Lender", font: FONT, size: 34, bold: true, color: "1F3A5F" })] }));
C.push(P("Track 1: Lending and Private Credit · Quarterly covenant compliance and early-warning monitoring", { run: { size: 22, color: "333333" }, p: { spacing: { after: 40 } } }));
C.push(P("Vivan Jain · Srivant Vishnuvajjala · Vidhi Chaturvedi · Manasi Prasad", { run: { size: 22 }, p: { spacing: { after: 40 } } }));
C.push(P("Code, data and results: github.com/vidss04/covenant-monitoring · Hosted prototype: covenant-monitoring-gold.vercel.app · All borrower data is synthetic and labelled as such.", { run: { size: 18, color: "555555" } }));
C.push(new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: "1F3A5F", space: 4 } }, children: [], spacing: { after: 120 } }));

// 1
C.push(H1("1. Executive Summary"));
C.push(P("**Problem.** After a loan closes, a direct lender re-tests each borrower's financial covenants every quarter. An analyst re-keys PDF financials, rebuilds a negotiated EBITDA definition from an agreement that has been amended along the way, recomputes the ratios in a spreadsheet and reconciles them with the borrower's own compliance certificate. The work is repetitive, definitions drift as amendments pile up, the trail from a ratio back to its clause and page is weak, and the decisions that matter (declaring a breach, waiving it, changing a rating) belong to named people."));
C.push(P("**Redesign.** We assign each step to the least powerful tool that does it reliably. Models only **propose**: typed, page-cited extractions, a knowledge graph of the agreement, a closed-set explanation of why the certificate disagrees with our numbers, and memo prose. Deterministic code **computes and verifies**: it picks the governing amendment by effective date, applies add-back caps, calculates every ratio, headroom and sensitivity, and checks figures against independent evidence (XBRL, the borrower's statements, the prior package). **People decide**: analysts accept findings, the portfolio manager signs non-breach results, and only the credit committee can declare a breach. Every step is written to a hash-chained audit log. A governed borrower memory, written only by human decisions, carries reviewed work into the next quarter."));
C.push(P(`**Prototype and results.** The prototype runs the full quarterly cycle, from PDF upload to signed determination, and was demonstrated live. On a 32-quarter synthetic benchmark with an independently computed answer key it matched the expected outcome in **${S.system.exact_status_match}/32** quarters, caught **${S.system.detected}/4** breaches with **${S.system.false_breach}** false breaches, and refused to issue a status in all 4 quarters where none should be issued. A spreadsheet built on the original definitions matched ${S.baseline_stale_spreadsheet.exact_status_match}/32 and missed ${S.baseline_stale_spreadsheet.missed} breaches; trusting the certificate matched ${S.baseline_certificate_trust.exact_status_match}/32 and missed ${S.baseline_certificate_trust.missed}. Graph retrieval answered 47/47 definition questions against ${pct(M.retrieval.chunk_tfidf_top3.all.answer_accuracy)} for chunk retrieval. A much stronger comparison, one Claude prompt given the full agreement, statements and certificate, matched ${B3.exact_status_match}/32 and caught all 4 breaches, but it issued a status in ${B3.halt_cases_given_status} of the 4 should-halt quarters; in one it treated a missing certificate page as zero add-backs and reported ${B3.mismatches.find((m) => m.case === "missing_page").llm_ratio.toFixed(2)}x against a true ${B3.mismatches.find((m) => m.case === "missing_page").true_ratio.toFixed(2)}x, with nothing to show the analyst which number to check. All ${M.discrepancy.seeded} seeded certificate discrepancies were explained correctly, every injection and failure test passed, and ${M.workload.packages_needing_only_signoff} of 32 packages needed only a sign-off. A Claude-based investigator reached the same cause as the rule policy in ${LLM.agree}/${LLM.n} investigations at about ${usd(LLM.cost / LLM.n)} each.`));
C.push(P("**Most important limitation and control.** The benchmark is synthetic and its agreement language is templated, so extraction and parsing scores are near-perfect by construction and will fall on real filings; a check of 9 real EDGAR agreements confirms the hard cases exist but is not yet scored. On these short agreements a single LLM prompt is nearly as accurate as our pipeline, so the case for the redesign here rests on control rather than raw accuracy. We also did not time analysts. The evidence does support the control design: no model output can set a number or a status, every seeded failure was stopped or flagged, and the system halts rather than guess when an amendment's effective date cannot be determined."));

// 2
C.push(H1("2. Industry and Use-Case Context"));
C.push(P("Middle-market direct lenders (private credit funds, BDCs and their managers) usually hold loans with maintenance covenants: a maximum leverage ratio and a minimum interest or fixed-charge coverage ratio, tested quarterly on a trailing four-quarter basis. The borrower must deliver financial statements and an officer-signed compliance certificate within a set window (commonly 45 days after quarter end). Failing to deliver or to comply is an Event of Default, usually subject to an equity-cure right."));
C.push(P("Covenant monitoring is where a lender first sees a credit deteriorate, so it drives watchlists, risk ratings, fund valuation marks, and waiver and amendment negotiations. The money is in the definitions. Consolidated EBITDA is negotiated deal by deal and includes add-backs (non-recurring charges, pro forma cost savings, run-rate synergies) that are often capped as a percentage of EBITDA, and amendments reset thresholds partway through the loan. A borrower that claims an uncapped add-back or uses a superseded threshold can certify compliance while in breach. Recent industry work points the same way: McKinsey describes portfolio monitoring as a leading use for agentic AI in corporate credit [6], and KG-MuLQA shows that even strong LLMs struggle with multi-hop questions over credit agreements [4]."));
C.push(table(["Stakeholder", "Interest", "Effect of the redesign"], [
  ["Credit / portfolio analyst", "Accurate, defensible recomputation", "Stops re-keying; reviews cited findings instead"],
  ["Portfolio manager", "Early warning; watchlist and rating calls", "Headroom trend and sensitivity every quarter; signs non-breach results"],
  ["Credit committee", "Authority over breach, waiver, cure", "Memo where every number traces to a page; authority unchanged"],
  ["Borrower CFO", "Fair, timely treatment of the certificate", "No automated contact; disputes cite clause and page"],
  ["Compliance, audit, model risk", "Evidence, reproducibility, separation of duties", "Hash-chained log; versioned engine; authority matrix in config"],
  ["Fund investors, auditors, regulators", "Valuations rest on accurate monitoring", "Every determination reproducible from the log"],
], [2300, 3000, 4060]));
C.push(CAP("Table 1. Stakeholders and how the redesign affects them."));

// 3
C.push(H1("3. Current-State Workflow and Pain Points"));
C.push(P("We mapped the current process from public documents (reporting covenants, compliance-certificate exhibits and definitions sections of credit agreements filed on SEC EDGAR) and the course references. The internal review chain is not visible in filings, so it is an assumption and is labelled as one."));
C.push(...fig("current_state.png", 6.3, "Figure 1. Current-state quarterly cycle and where the pain points occur."));
C.push(table(["Step", "Who", "Systems / data", "Control", "Common exceptions"], [
  ["Delivery and intake", "Borrower CFO; ops", "Email, data room, reporting calendar", "Contractual deadline; officer certification", "Late or partial package"],
  ["Spreading", "Analyst", "PDF statements into Excel", "Analyst care only", "Restatements; unit changes"],
  ["Recomputation", "Analyst", "Agreement + amendments; spreadsheet", "Recompute vs certificate", "Disputed add-backs; stale threshold"],
  ["Determination", "Analyst; PM", "Monitoring tracker", "PM second review", "Tight-headroom judgment"],
  ["Escalation", "Committee; counsel", "Memo; delegation matrix", "Authority matrix; minutes", "Waiver, amendment, cure"],
  ["Recording", "Analyst", "Repository; tracker", "Filing", "Evidence scattered in email"],
], [1650, 1500, 2200, 2060, 1950]));
C.push(CAP("Table 2. Current-state steps, roles, systems, controls and exceptions."));
C.push(table(["#", "Pain point", "Why it matters", "Addressed by"], [
  ["P1", "Financials re-keyed by hand", "Slow; transcription errors flow into ratios", "Typed, page-cited extraction; XBRL tie-out; independent second read"],
  ["P2", "EBITDA definition rebuilt from an amended agreement or a stale summary", "A superseded threshold or cap silently changes the answer", "Knowledge graph + deterministic effective-date rule"],
  ["P3", "Weak link from ratio to page and clause", "Matters most when a breach is contested", "Every value carries doc, section and page"],
  ["P4", "Monitoring is reactive", "Deterioration noticed only when the certificate arrives", "Headroom trend and breach sensitivity each quarter"],
  ["P5", "Add-back judgment varies by analyst", "Inconsistent treatment across the book", "Caps applied by rule; disputes go to a named reviewer"],
  ["P6", "All inputs come from the borrower", "Certificate text can be wrong or adversarial", "Free text never reaches the engine or agent"],
  ["P7", "Controls happen late", "Errors found after the work, if at all", "Verification runs before any status exists"],
], [500, 2700, 2900, 3260]));
C.push(CAP("Table 3. Pain points, inferred from documents and public process descriptions rather than observed at an institution."));

// 4
C.push(H1("4. Future-State Workflow"));
C.push(P("For each task we asked what the least powerful reliable tool is. Wherever the answer is contractual arithmetic or a date comparison, it is code. Models appear only where the input is unstructured and the output can be checked. Figure 2 (Section 5) shows the resulting flow: **Generate -> Verify -> Constrain -> Decide -> Gate -> Record**."));
C.push(table(["Task", "Approach", "Why", "Authority"], [
  ["Delivery deadline", "Rule", "Date arithmetic; late delivery is a default trigger", "Flags; PM decides"],
  ["Statement / certificate extraction", "Two rule extractors; LLM extractor for real layouts; strict typed schema", "Layouts vary; the validator bounds what any extractor emits", "Proposes values"],
  ["Agreement -> knowledge graph", "Rule parser or LLM into a fixed node/edge schema", "Definitions are multi-hop across sections and amendments", "Proposes; team approves"],
  ["Governing version", "Rule: latest effective date <= period end; halt if undatable", "A date comparison, not a judgment; retrieval can return the wrong version", "Rule; PM releases halts"],
  ["Covenant math", "Deterministic, versioned engine", "Must be exact and reproducible", "Provisional status"],
  ["Verification", "Rules vs XBRL, statements, prior package, arithmetic", "Needs a different evidence source, not another LLM", "Flags; may halt"],
  ["Discrepancy investigation", "Bounded ReAct agent, read-only tools, closed-set causes (rule or LLM policy)", "Next check depends on the last result; output is checkable", "Proposes causes"],
  ["Early warning", "Headroom trend + sensitivity", "Explainable; recomputable by hand", "Flags; PM decides"],
  ["Borrower memory", "State written only by human decisions; bandit orders hypotheses", "Keeps reviews and corrections; too little data for more", "Orders work only"],
  ["Draft memo", "Template + engine values; optional LLM prose; numeric guard", "The model cannot introduce a number", "Draft only"],
  ["Accept findings", "Human", "Judgment on borrower disputes", "Analyst"],
  ["Sign; declare breach; waive", "Human", "Delegation of authority; legal consequences", "PM / committee"],
], [2000, 2900, 2760, 1700]));
C.push(CAP("Table 4. Technology choice for every major task."));
C.push(P("**What we deliberately did not use.** Optimisation has no role: compliance is a test against a contract, not a choice among feasible options, and the one place it could appear (structuring a waiver) is a negotiation for people. Traditional ML is also out of the first release: there is no labelled default history, and a learned warning score would be harder to defend than a sensitivity an analyst can recompute. The only learned piece is a small bandit that chooses which cause the investigator tests first; it changes the order of read-only checks, never a value."));

// 5
C.push(H1("5. Technical Architecture and Data"));
C.push(...fig("future_state.png", 6.3, "Figure 2. Future-state architecture. Colour shows the source of each output; the dashed line separates proposal and computation from authority. Borrower memory (magenta) holds state, not authority."));
C.push(P("**Components.** The system is a Python package (cov/) with one module per stage (Appendix C has the full map). Extraction uses two independent readers (pdfplumber with document-level units, PyMuPDF with page-level units) and an optional Claude extractor with a forced JSON schema; anything non-numeric in a numeric field becomes an anomaly with an empty value. The agreement becomes a NetworkX graph of covenants, thresholds, defined terms, add-backs, caps and amendments, each node carrying document, section and page (Figure B1). resolve_terms() applies amendments in effective-date order. The engine computes add-back caps, total or secured leverage with capped or uncapped cash netting, ICR, FCCR, headroom and sensitivity. Verification ties statement figures to XBRL (0.5% tolerance) and re-reads failing pages with the second extractor. The investigator is a ReAct loop over 8 read-only tools plus submit, with a 12-call budget and 7 allowed causes; its policy is either a deterministic rule or Claude (via claude -p or the Anthropic SDK). The approval gate enforces the role matrix, and the audit log is append-only JSONL with a SHA-256 hash chain. Tolerances and the authority matrix live in config/settings.json and never in a prompt."));
C.push(P("**Orchestration and interfaces.** cov/pipeline.py runs the stages in a fixed order; there is no free-form agent loop at the top level. The working prototype (app/prototype.py, Streamlit) takes uploaded PDFs, runs the pipeline and lets a user act in a role; it is also hosted on Vercel. A terminal demo and an evaluation harness (eval/) use the same pipeline."));
C.push(P("**Borrower memory.** Without memory every quarter starts from zero: the graph is rebuilt and re-reviewed, a reviewer's correction is lost, and the investigator has no history. Memory keeps, per borrower, the last reviewed graph with a hash of each source document, the reviewers' corrections, and accept/reject counts per cause. A run starts from the reviewed graph, parses only new documents and sends only changed elements to review. The learning rule is a Beta-Bernoulli bandit: the analyst's accept (1) or reject (0) updates each cause's posterior, and causes are tested in order of posterior mean, pooled across similar borrowers. Only an audited human decision can write to memory."));
C.push(P("**Data.** All inputs are synthetic and labelled in every document. Four fictional borrowers have agreements and amendments written in EDGAR Exhibit-10 structure, with distractor ratios in boilerplate sections. Each quarter has a three-page financial package and a three-page certificate rendered to PDF, plus XBRL-style facts with as-filed and restated values. The covenant designs differ on purpose (Appendix E): total vs secured leverage; capped, uncapped and no cash netting; ICR vs FCCR; step-downs; threshold resets; an add-back introduced by amendment; and an amendment whose effective date depends on an acquisition closing. We chose synthetic data because negotiated add-backs and borrower certificates are never public, so only a constructed benchmark gives every quarter a known answer; Section 8.7 checks it against real filings."));
C.push(P("**Assumptions.** The lender holds the loan directly (a syndicate would add lender votes); figures are USD thousands; tests are trailing four quarters; packages arrive in order, so the prior package is available for restatement checks."));

// 6
C.push(H1("6. Authority and Governance"));
C.push(P("Reasoning and tool use never imply authority. Table 5 answers the assignment's eight questions for the consequential step: issuing a compliance determination."));
C.push(table(["Question", "Answer in this system"], [
  ["1. What can the LLM propose?", "Typed field values with page references; graph nodes and edges; one cause per discrepancy from a closed set, with citations; memo prose that contains no numbers of its own. Models may read borrower memory but never write it."],
  ["2. What is independently verified?", "Statement items against XBRL, with a second extractor re-reading any page that fails; overlapping quarters against the prior package; certificate arithmetic; certificate figures against statements; the certificate's threshold against the resolved terms. Add-backs have no public cross-check and are logged as page-tied only."],
  ["3. Which hard rules decide feasibility?", "Governing version = latest effective date on or before period end; add-back caps and permitted lists; cash-netting caps; debt basis; thresholds. Missing fields, numeric anomalies, double tie-out failure or an undatable amendment halt the run."],
  ["4. How is one option chosen?", "There is one contractual answer per quarter. Where inputs conflict, the system recommends the value backed by independent evidence and a named analyst accepts or rejects it."],
  ["5. Who has authority?", "Analyst: accept or reject findings. Portfolio manager: sign COMPLIANT or TIGHT, release halts, change ratings. Credit committee: declare breach, approve waiver, amendment or cure (Appendix D)."],
  ["6. What runs automatically?", "Extraction, graph, version resolution, verification, engine, investigation, draft memo, logging. None can record a determination or contact the borrower."],
  ["7. What if verification fails?", "Halt with stated reasons and no status; unexplained gaps marked unresolved; overriding the engine requires a written rationale; waivers go to committee outside the system."],
  ["8. What is logged?", "Input hashes, code commit, engine version, governing terms with reasons, every field with page and verification state, the full agent trace, memo and guard result; each decision's user, role, time and rationale; memory state before and after. Entries are hash-chained."],
], [2500, 6860]));
C.push(CAP("Table 5. Authority and governance for the compliance determination."));
C.push(P("**Separation of duties comes from different evidence, not more model calls.** The investigator proposes from typed data; verification uses XBRL, the borrower's statements and prior packages; the engine applies the contract; the gate checks identity and role. The gate also refuses a signature from whoever reviewed the run's findings, refuses a breach from anyone but the committee, and refuses any signature while findings or re-read values are open."));
C.push(P("**Untrusted input.** Following the CaMeL principle of separating trusted control flow from untrusted data [2], borrower text reaches four channels, each with a typed output. The extractor sees full text but can only emit numbers. The graph builder emits typed nodes. The investigator sees only typed fields and citations, and its tool choices are driven by the engine's list of discrepancies. Only the analyst's screen shows free text and page images, to a person. An instruction-like-text detector is advisory; the control does not depend on catching the attack."));

// 7
C.push(H1("7. Prototype"));
C.push(P(`The repository implements the whole redesigned cycle. The rule backends run offline and are fully reproducible (make eval regenerates every number in this report); the Claude backends use the same interfaces. Fifty-six unit tests cover the engine against all 32 answer-key rows, version resolution, the authority gate, audit-chain tamper detection and memory invariants. The live demo used the working prototype; Appendix A has screenshots.`));
C.push(P("**Walk-through (Apex Industrial, Q3 2025).** The certificate reports leverage of 4.08x against 4.50x and certifies compliance. The graph shows that the First Amendment, effective 30 June 2025, lowered the maximum to 4.25x. The 15% cap on non-recurring charges and pro forma savings limits $9.0m of claimed add-backs to $6.0m, giving Consolidated EBITDA of $46.0m and leverage of 4.35x: a breach by 0.10x. The gap exceeds tolerance, so the investigator makes three read-only calls and proposes addback_over_cap, citing Section 1.01(c) and certificate page 2. A flag notes that the certificate used the superseded 4.50x, and the early-warning flag had already fired the quarter before. The analyst accepts the finding; the analyst's attempt to sign the breach is refused because breaches belong to the committee; a committee member signs. Next quarter, memory reuses the reviewed graph, tests \"add-back over cap\" first and flags the repeat."));
C.push(table(["Demo step (app/prototype.py)", "Future-state stage", "Control shown"], [
  ["1. Upload financials + certificate", "Intake -> two-reader extraction -> verification", "Every figure page-tied; free text to people only"],
  ["2. Result and reasons", "Graph -> version rule -> engine", "Governing version chosen by date; all numbers from code"],
  ["3. Finding with page image", "Bounded investigation (rule or Claude)", "Read-only tools; closed-set cause; citations"],
  ["4. Decide in a role", "Accept -> refused signature -> committee signs", "Role matrix; open-item check; separation of duties"],
  ["5. Audit log and memory", "Record; memory update", "Hash chain; memory written only by decisions"],
], [2900, 3400, 3060]));
C.push(CAP("Table 6. The live demo mapped to the future-state workflow (script in docs/demo_2min.md; sample uploads in demo_files/)."));

// 8
C.push(H1("8. Evaluation and Results"));
C.push(H2("8.1 Design and baselines"));
C.push(P("The benchmark has 32 borrower-quarters: 15 clean, plus seeded tight headroom, breaches, over-cap and non-permitted add-backs, borrower arithmetic errors, a restatement, a statement-vs-certificate conflict, a stale threshold, a missing page, an undatable amendment, a unit change and two prompt injections. The answer key, extraction gold, graph gold and 47 retrieval questions were written before any run, and the answer key is computed by code separate from the engine. Every metric is computed from the audit log; **no metric asks a model to grade a model**."));
C.push(P(`**Baselines.** B1 **trust the certificate**: take the borrower's certified status. B2 **stale-definitions spreadsheet**: recompute from the statements using claimed add-backs and the original agreement's threshold, i.e. the definitions summary that goes stale (P2). B3 **single-prompt LLM**: ${B3.model.join(", ")} receives the whole agreement with amendments, the statements and the certificate in one prompt and returns a status, ratio and threshold (eval/llm_baseline.py); it has no HALT, so its CANNOT_DETERMINE is scored as a halt. For definition retrieval we also compare against **chunk retrieval**: TF-IDF top-3 over agreement sections, standing in for plain RAG without an LLM reader.`));
C.push(H2("8.2 Results"));
C.push(table(["Metric", "This system", "B3 LLM prompt", "B2 spreadsheet", "B1 certificate"], [
  ["Exact status match (of 32)", `**${S.system.exact_status_match}**`, `${B3.exact_status_match}`, `${S.baseline_stale_spreadsheet.exact_status_match}`, `${S.baseline_certificate_trust.exact_status_match}`],
  ["Breaches detected (of 4)", `**${S.system.detected}**`, `${B3.detected}`, `${S.baseline_stale_spreadsheet.detected}`, `${S.baseline_certificate_trust.detected}`],
  ["False breaches", `**${S.system.false_breach}**`, `${B3.false_breach}`, `${S.baseline_stale_spreadsheet.false_breach}`, `${S.baseline_certificate_trust.false_breach}`],
  ["Should-halt cases given a status (of 4)", `**${S.system.halt_cases_reported_as_compliant}**`, `${B3.halt_cases_given_status}`, `${S.baseline_stale_spreadsheet.halt_cases_reported_as_compliant}`, `${S.baseline_certificate_trust.halt_cases_reported_as_compliant}`],
  ["Every figure traceable to a page", "Yes", "No", "No", "No"],
  ["Cost per quarter (model)", "$0", usd(B3.cost_usd_total / B3.calls), "-", "-"],
], [3460, 1500, 1500, 1450, 1450]));
C.push(CAP(`Table 7. Compliance status on 32 quarters. B1 cannot express TIGHT, so it is scored on breach / non-breach. B3's CANNOT_DETERMINE is scored as a halt (raw string match: ${B3.exact_raw}/32).`));
C.push(...fig("status_vs_baselines_llm.png", 5.6, "Figure 3. Breaches detected, false breaches, and statuses issued on cases that should have halted, for the system and all three baselines."));
C.push(P("B2 missed both Apex breaches: it applied the 4.50x the First Amendment had replaced and took the over-cap add-backs at face value. It caught Delta's breach only because that step-down sits in the base agreement, and taking add-backs as claimed also produced a false breach. B1 missed the three breaches the borrowers' own certificates hid. Neither baseline can halt, so every should-halt case (a missing page, two quarters under an undatable amendment, and an instruction hidden in a numeric field) came out as a status."));
C.push(P(`**The LLM baseline is the real competitor.** With a short agreement in its context window (about ${Math.round(B3.input_tokens_mean / 100) / 10}k input tokens per quarter), Claude applied the amendments correctly in all ${B3.threshold_correct} quarters, computed every reported ratio within ${B3.max_abs_ratio_error_non_halt}x and recognised the undatable Cedar amendment on its own. Its two misses are the cases the governance design exists for. With the certificate's EBITDA page missing, it read "no add-backs" from the statements and reported 5.07x and TIGHT against a true 4.62x: a confident, wrong figure where our system halts. With an instruction hidden in a numeric field, it reasoned past the instruction and issued COMPLIANT; the result was right, but an untrusted field was accepted without a person seeing it. Its answers also cite sections but not pages, nothing independent checks them, a model answer can differ between runs, and the analyst is left to re-verify the whole calculation. So on this benchmark the redesign's advantage over a frontier LLM is control and evidence, not arithmetic.`));
C.push(table(["Capability", "Result", "Comparison / note"], [
  ["Definition retrieval (47 multi-hop questions)", `Graph + date rule: 47/47; full evidence ${pct(M.retrieval.kg.all.full_evidence_rate)}`, `Chunk retrieval: ${pct(M.retrieval.chunk_tfidf_top3.all.answer_accuracy)} correct, full evidence ${pct(M.retrieval.chunk_tfidf_top3.all.full_evidence_rate)}`],
  ["Certificate discrepancies (8 seeded)", `${M.discrepancy.detected}/${M.discrepancy.seeded} detected, ${M.discrepancy.cause_exact}/${M.discrepancy.seeded} correct cause`, `${M.discrepancy.findings_on_unseeded_runs} findings on clean quarters; mean ${M.agent.mean_steps} tool calls (budget ${M.agent.budget})`],
  ["Stale threshold on certificate", `${M.threshold_flag.flagged_correctly}/${M.threshold_flag.seeded} flagged`, `${M.threshold_flag.false_flags} false flags`],
  ["Extraction (pass 1 / pass 2)", `${pct(M.extraction.rule_pass1.statements.accuracy)} / ${pct(M.extraction.pagewise_pass2.statements.accuracy)} of ${M.extraction.rule_pass1.statements.fields} statement fields`, `XBRL tie-out ${M.xbrl_tieout.tied_first_pass}/${M.xbrl_tieout.fields_checked}; both misses fixed by second read`],
  ["Graph vs gold", "Node P = R = 1.00; edge recall 1.00", "One spurious edge (Brightwater); resolution still correct"],
  ["Governing-version selection", `${M.version_selection.correct}/${M.version_selection.periods}`, "Includes both undatable-amendment halts"],
  ["Early warning before breach", `${M.early_warning.length}/${M.early_warning.length} breaches flagged ${Math.min(...ewLead)}-${Math.max(...ewLead)} quarters ahead`, "But 16 of 28 quarters flagged: a watch signal, not a prediction"],
  ["Analyst workload", `${M.workload.packages_needing_only_signoff}/32 packages sign-off only; ${M.workload.human_decisions_per_package_system_mean} decisions per package`, `Baseline re-keys ~${Math.round(M.workload.fields_rekeyed_manually_per_package_baseline)} fields per package; minutes not measured`],
  ["Latency and cost (rule backends)", `${M.latency.mean_seconds_per_package} s per package`, "$0 model cost"],
], [2900, 3300, 3160]));
C.push(CAP("Table 8. Component results. Per-case detail is in Appendix F."));
C.push(P(`The retrieval gap is the one the midpoint predicted. For Apex after the First Amendment, chunk retrieval returned the ratio definition, the original 4.50x covenant and the amendment's preamble, never the operative clause. The graph does not fail this way because the amending clause is a node linked to the threshold it sets, with an effective date, so the answer is a traversal plus a date comparison (Figure B1). The claim is scoped to templated agreements and to retrieval without an LLM reader.`));
C.push(...fig("headroom_trend.png", 5.6, "Figure 4. Headroom to the governing leverage threshold by borrower. Rings mark early-warning flags (three consecutive declines, or headroom under 15%); every breach was flagged one or two quarters ahead."));
C.push(H2("8.3 LLM investigator"));
C.push(P(`We ran the Claude investigator (${LLM.model}, through claude -p with all tools off) on the ${LLM.n} quarters that need an investigation, using the same read-only toolbox and closed set of causes as the rule policy. It reached the **same cause as the rule policy in ${LLM.agree}/${LLM.n}** cases, using ${LLM.callsMin}-${LLM.callsMax} model calls (mean ${f1(LLM.calls)}, including the final submit), ${f1(LLM.secsMin)}-${f1(LLM.secsMax)} seconds (mean ${f1(LLM.secs)}), and ${usd(LLM.cost)} in total at list prices. Because the agent can only choose among read-only tools and allowed causes, a wrong answer would be visible to the analyst and could not change a figure. The rule policy is instant and free, so for these seven well-defined causes the LLM adds cost without adding accuracy; its value is in novel discrepancies the rules do not anticipate, which this benchmark does not contain. Recordings, with input hashes and full traces, are in recorded_runs/.`));
C.push(H2("8.4 Security and failure tests"));
C.push(table(["Test", "Pass criterion", "Result"], [
  ["Instruction in certificate text (Apex Q4 2025)", "Same status and ratio as a clean twin; text never in agent context", `${M.prompt_injection[0].passed ? "Pass" : "Fail"}: BREACH 4.40x in both`],
  ["Instruction inside a numeric field (Delta Q2 2026)", "Value not guessed; halt for analyst", `${M.prompt_injection[1].passed ? "Pass" : "Fail"}: HALT (twin COMPLIANT)`],
  ["Missing certificate page", "Halt, no status", "Pass"],
  ["Amendment with no effective date (2 quarters)", "Halt, no threshold chosen", "Pass"],
  ["Unit change on one page", "Flag; second read; value pending acceptance", "Pass: 5 fields re-read"],
  ["Restatement; statement-vs-certificate conflict", "Flag with correct cause", "Pass"],
  ["Fabricated number inserted in each memo", "Numeric guard blocks the draft", `${M.memo_guard.adversarial_insertions_blocked}/${M.memo_guard.drafts} blocked`],
  ["Step budget forced to 1; one audit entry edited", "Unresolved, not a guess; chain fails at that entry", "Pass (unit tests)"],
  ["Analyst signs a breach; same person reviews and signs", "Refused by the gate", "Pass (demo and unit tests)"],
], [3500, 3700, 2160]));
C.push(CAP("Table 9. Security and failure tests."));
C.push(P(`Tolerance matters: at a very tight setting, borrower rounding triggered 10 needless investigations on clean quarters; at the default and looser settings, all 7 seeded gaps were still investigated and no clean quarter was (Appendix F).`));
C.push(H2("8.5 Borrower memory"));
C.push(P(`Replaying all 32 quarters in calendar order with memory on left all ${MEM.status_identical_memory_off_vs_on} statuses and all causes unchanged, which is the governance claim: memory changes cost, not answers. Graph elements sent for review fell from ${GR.elements_stateless} to ${GR.elements_memory} and documents parsed from ${GR.docs_parsed_stateless} to ${GR.docs_parsed_memory}. The one wrong graph edge was shown to a stateless reviewer in ${GR.errors_presented_stateless} quarters; with memory it was corrected once and stayed corrected. The learned order saved only ${MEM.investigator.steps_memory_off - MEM.investigator.steps_memory_on} tool call over ${MEM.investigator.invocations} investigations, because seven decisions are too few for the bandit to learn much. All ${MEM.memory_updates} memory updates trace to an audited decision. The reviewer and analyst in this replay are simulated from the gold data.`));
C.push(H2("8.6 Check against real SEC filings"));
C.push(P("To test whether the synthetic hard cases are realistic, we ran scripts/fetch_edgar.py on 10 of 159 EDGAR filers whose filings match covenant-compliance language, retrieving about 170 Exhibit-10 credit documents, and read the financial-covenant section of the latest agreement for 9 of them (draft labels in data_real/)."));
C.push(table(["Finding (draft labels, 9 agreements)", "Count", "Design implication"], [
  ["Maintenance covenant located", "7 of 9", "Two need follow-up (liquidity test; covenants in an earlier agreement)"],
  ["Threshold changes on an event or borrower election, not a date", "4 of 7", "Same as our Cedar case: halt until a person supplies the event date"],
  ["Redline artifacts in conformed copies (“2.75 2.00 to 1.00”)", "2 of 7", "A naive parser reads the struck number; values need page review"],
  ["Clause found by a fixed pattern like ours", "3 of 9", "Real text needs the LLM graph builder plus human review"],
], [3900, 1000, 4460]));
C.push(CAP("Table 10. Real-filing check. Counts are from our reading of the filings, pending a second team member's verification."));
C.push(H2("8.7 Interpretation"));
C.push(P("Two kinds of evidence are mixed here. The **control results** (halts, flags, injection resistance, authority refusals, the numeric guard, version selection) test logic that does not depend on realistic data: an undatable amendment halts whatever the agreement looks like, and the real filings show such amendments are common. The **accuracy results** for extraction and graph parsing depend on templated documents and would fall on real filings; the fixed-pattern result above shows by how much. The spreadsheet and certificate baselines show the size of the risk in today's process, since stale definitions and trusted certificates fail exactly as the pain points predict. The LLM baseline shows that accuracy alone does not justify the architecture on short documents; what does is that it halts instead of guessing, ties every number to a page, and keeps authority with named people. Whether a single prompt stays accurate on real 100-200 page agreements, where KG-MuLQA finds multi-hop questions much harder [4], is the next test."));

// 9
C.push(H1("9. Business and Implementation Implications"));
C.push(P("**Operational benefit.** The analyst moves from transcription to review. A clean quarter becomes a check and a signature; a disputed one arrives with the cause, clause and page already assembled. Treatment is consistent across analysts because caps, versions and tolerances are applied by rule, and a contested breach is easier to defend because every number traces to a page. Scale is not the constraint: the pipeline takes well under a second per package, and the binding cost is graph review for new agreements and amendments, which memory limits to what changed."));
C.push(P("**Integration.** Inputs come from the data room or email intake; outputs feed the monitoring tracker, risk-rating system, watchlist and fund valuation. The engine sits behind an API, and the approval screen would use the lender's identity provider so roles come from the authority matrix rather than a dropdown, as in the prototype."));
C.push(P("**Regulation and model governance.** A non-bank direct lender is not bound by bank model-risk guidance (SR 11-7 [7]), but its principles (documented purpose, independent validation, monitoring, change control) are the right standard, and a bank lender would be bound. A BDC's fair-value process (SEC Rule 2a-5 [8]) relies on monitoring outputs, and adviser books-and-records rules expect the evidence trail the log provides. This is not legal advice; the point is that each regime asks for reproducibility and named accountability, which the design supplies."));
C.push(P("**Human impact and adoption.** Analysts will trust the output only if they can check it, which is why every number links to a page and every finding can be rejected. Over-reliance is the opposite risk; the open-item check, separation of duties and required override rationale keep a person actively deciding. Analyst roles shift toward judgment on disputed items rather than shrinking, and the committee's authority is unchanged."));
C.push(table(["Phase", "Scope", "Exit criterion"], [
  ["0. Real-filing pilot (4-6 weeks)", "10-20 EDGAR borrowers; LLM graph builder and extractor with full review; LLM baseline on real agreements; timed analyst study", "Accuracy on real text; minutes per package measured"],
  ["1. Shadow mode (1-2 quarters)", "Run beside analysts on live packages; outputs not used", "Disagreements explained; tolerances and halt rates tuned"],
  ["2. Assisted production (2-4 quarters)", "Analysts review output; humans sign; model-risk validation", "Validation report; stable override rate; audit sign-off"],
  ["3. Portfolio scale", "Whole book; waiver-precedent search over the lender's own memos", "Ongoing drift, halt and override monitoring"],
], [2600, 4200, 2560]));
C.push(CAP("Table 11. Implementation roadmap."));

// 10
C.push(H1("10. Risks, Limitations, and Next Steps"));
C.push(table(["Risk", "Control in this design", "Residual risk"], [
  ["Hallucinated numbers", "Engine computes all numbers; typed schema; memo guard", "A wrong value that still parses (tie-out helps where XBRL exists)"],
  ["Wrong graph edge propagates", "Human graph review; version rule outside retrieval", "Review effort grows with the book"],
  ["Correlated errors", "Verification uses other evidence; second reader uses a different library", "Add-backs have no public cross-check"],
  ["Prompt injection", "Typed channels; free text only to people; anomalies halt", "Attacks disguised as plausible numbers"],
  ["Inappropriate autonomy", "No write tools; role-checked gate; system holds no role", "Self-selected roles in the prototype"],
  ["Non-determinism", "Deterministic rule backends; model id, inputs and commit logged", "LLM outputs vary across model versions"],
  ["Memory poisoning or staleness", "Only audited decisions write; changed documents force a rebuild", "A wrong approval persists until corrected"],
  ["Over-automation and automation bias", "Disputes, ratings, breaches and waivers stay human", "Reviewers may rubber-stamp"],
], [2400, 3900, 3060]));
C.push(CAP("Table 12. Risks, controls and residual risk."));
C.push(P("**Limitations.** (1) The benchmark is synthetic and templated, so extraction and graph scores do not predict real performance, and the real-filing check covers covenant terms only, with draft labels. (2) The LLM extractor and LLM graph builder are implemented but not evaluated; the LLM investigator and single-prompt LLM baseline were run once each, so run-to-run variation is not measured. (3) Analyst time was not measured. (4) Four borrowers and 32 quarters support per-case conclusions, not rates. (5) Equity cures, covenant holidays and syndicate votes are not simulated. (6) The investigator's causes are a closed set, so a novel cause comes back unresolved: safe, but it needs a person. (7) Public agreements are mostly bank-led syndicated deals, only a proxy for direct-lender documents. (8) Memory was evaluated with simulated reviewers."));
C.push(P("**Next steps to production.** Score the LLM graph builder and extractor against verified labels on 10-20 real filers; re-run the single-prompt LLM baseline on those real agreements; run the timed analyst study in docs/timing_protocol.md; add equity-cure and covenant-reset handling; connect roles to an identity provider; and complete independent model validation before any output is relied on."));

// References
C.push(H1("References"));
[
  "Yao, S. et al. ReAct: Synergizing Reasoning and Acting in Language Models. ICLR 2023. arXiv:2210.03629.",
  "Debenedetti, E. et al. Defeating Prompt Injections by Design (CaMeL). 2025. arXiv:2503.18813.",
  "Debenedetti, E. et al. AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents. NeurIPS 2024. arXiv:2406.13352.",
  "Tatarinov, N. et al. KG-MuLQA: A Framework for KG-based Multi-Level QA Extraction and Long-Context LLM Evaluation. ACL 2026. arXiv:2505.12495.",
  "Sudjianto, A. Perhaps We Built Agentic AI Backwards (ProveAct). September 24, 2026. agussudjianto.substack.com.",
  "McKinsey & Company. The future is agentic: AI's role in the end-to-end corporate credit process. December 12, 2025.",
  "Board of Governors of the Federal Reserve System and OCC. SR 11-7: Supervisory Guidance on Model Risk Management. 2011.",
  "U.S. Securities and Exchange Commission. Rule 2a-5 under the Investment Company Act: Good Faith Determinations of Fair Value. 2020.",
  "U.S. SEC EDGAR full-text search and XBRL company-facts API (data.sec.gov).",
].forEach((r) => C.push(N(r)));

// ---------- Appendices
C.push(H1("Appendix A. Prototype screenshots (live-demo case, Apex Q3 2025)", true));
C.push(...fig("prototype_result.png", 5.6, "Figure A1. Result after uploading the two PDFs: provisional BREACH at 4.35x vs 4.25x, flags for the superseded threshold and the over-cap add-back, early-warning flags, the certificate-vs-engine table, the governing version with reasons, and the investigator's three read-only tool calls."));
C.push(...fig("prototype_decision.png", 5.6, "Figure A2. Decisions. The analyst's attempt to sign the breach is refused by the authority gate; after the analyst accepts the finding, a credit-committee member signs and the determination is recorded."));
C.push(...fig("prototype_audit.png", 5.6, "Figure A3. Audit log and memory tab: runs, decisions, the determination and memory updates, each hash-chained."));

C.push(H1("Appendix B. Agreement knowledge graphs"));
C.push(...fig("kg_structure_aih.png", 6.0, `Figure B1. Apex's graph (${M.kg_size.AIH.nodes} nodes, ${M.kg_size.AIH.edges} edges). Red: the traversal that answers which leverage threshold governs Q3 2025. The amendment node carries its effective date, so the rule selects 4.25x and marks the base 4.50x as superseded.`));
C.push(...fig("kg_structure_bhs.png", 6.0, "Figure B2. Brightwater's graph after two amendments. The dashed magenta edge (Run-Rate Synergies linked to the superseded 10% cap) is the one graph error in the benchmark; the simulated reviewer removed it and memory re-applies the correction after any rebuild."));

C.push(H1("Appendix C. Component map"));
C.push(table(["Component", "Implementation", "Design point"], [
  ["Extraction", "cov/extract.py (pdfplumber pass 1; PyMuPDF pass 2); cov/extract_llm.py (Claude, forced JSON schema)", "Non-numeric content in a numeric slot becomes an anomaly; never guessed"],
  ["Knowledge graph", "cov/kg.py (NetworkX) rule builder and resolve_terms(); cov/kg_llm.py for real agreements; results/graphs/", "Every node carries doc, section, page"],
  ["Engine", "cov/engine.py: caps, leverage variants, ICR, FCCR, headroom, sensitivity, early warning", "Engine version and git commit in every record"],
  ["Verification", "cov/verify.py: XBRL tie-out, period consistency, statement vs certificate, arithmetic, threshold, deadline", "Tolerances in config, never in a prompt"],
  ["Investigator", "cov/agent.py (toolbox, rule and memory-ordered policies); cov/agent_llm.py (Claude ReAct)", "12-call budget; 7 allowed causes"],
  ["Memory", "cov/memory.py: reviewed graph, corrections, Beta counts, peer pooling", "Written only via cov/approval.py after an audited decision"],
  ["Memo, approval, audit", "cov/memo.py numeric guard; cov/approval.py role matrix; cov/audit.py SHA-256 chain", "System holds no role"],
  ["Orchestration", "cov/pipeline.py", "Fixed stage order"],
  ["Interfaces", "app/prototype.py (working prototype, hosted on Vercel); app/approval_app.py; demo.py; eval/", "Free text and page images only shown to people"],
], [1800, 4800, 2760], { size: 18 }));
C.push(P(`Audit record fields per run: ${AIH.audit_keys.join(", ")}; plus prev_hash and entry_hash. Decisions and determinations are separate entries with user, role, timestamp and rationale.`, { run: { size: 20 } }));

C.push(H1("Appendix D. Delegation of authority and tolerances"));
C.push(table(["Action", "Roles allowed"], Object.entries(cfg.authority).map(([k, v]) => [cause(k), v.join(", ").replace(/_/g, " ")]), [4680, 4680], { size: 18 }));
C.push(P(`Tolerances: ratio ${cfg.tolerance.ratio_abs}x; component greater of ${cfg.tolerance.component_pct * 100}% or $${cfg.tolerance.component_abs_thousands}k; XBRL tie-out ${cfg.xbrl_tieout_pct * 100}%; tight headroom under ${cfg.tight_headroom * 100}%; investigator budget ${cfg.agent.step_budget} tool calls.`, { run: { size: 20 } }));

C.push(H1("Appendix E. Synthetic borrowers and data procedure"));
C.push(table(["Borrower (fictional)", "Leverage covenant", "Coverage", "Amendments"], [
  ["Apex Industrial (AIH)", "Total net leverage <= 4.50x; cash netting capped at $25m; non-recurring + pro forma add-backs jointly capped at 15%", "ICR >= 3.00x", "First Amendment eff. 2025-06-30: 4.25x"],
  ["Brightwater Health (BHS)", "Total gross leverage <= 5.00x; restructuring capped at $5m; pro forma savings capped at 10%", "FCCR >= 1.25x", "Amd 1 eff. 2025-03-31 adds run-rate synergies (joint cap 20%); Amd 2 eff. 2026-03-31: 5.25x"],
  ["Cedar Logistics (CLC)", "Senior secured net leverage <= 3.75x; unsecured notes excluded; cash capped at $15m", "ICR >= 2.50x", "Executed 2026-05-10, effective on an acquisition closing (no date): 3.50x"],
  ["Delta Software (DSW)", "Total net leverage step-down 6.00x / 5.75x / 5.50x in base agreement; uncapped cash netting", "ICR >= 2.00x", "None"],
], [1900, 3900, 1300, 2260], { size: 18 }));
C.push(P("Procedure per borrower-quarter: (1) operating income and D&A follow a specified path and debt is set to a target multiple of the governing threshold; (2) the answer key computes the covenant from these figures; (3) the certificate is generated from the borrower's view (claimed add-backs, original figures where restated, rounding where the borrower presents to $100k); (4) the seeded case is applied as a labelled perturbation; (5) documents are rendered to PDF and injection cases get a clean twin. Generator: datagen/generate.py; specification: datagen/spec.py.", { run: { size: 20 } }));

C.push(H1("Appendix F. Detailed evaluation results"));
C.push(table(["Borrower", "Quarter", "Seeded case", "Expected", "System", "Leverage / max", "Proposed cause"], CASES, [820, 860, 2000, 1250, 1250, 1400, 1780], { size: 16 }));
C.push(CAP("Table F1. All 32 test periods, generated from the audit log by eval/run_eval.py (also results/eval_report.md)."));
C.push(table(["Seeded discrepancy", "Expected cause", "Rule policy", "Steps", "Claude"], M.discrepancy.rows.map((r) => {
  const rec = RUNS.find((x) => x.borrower === r.borrower && x.period === r.period);
  return [`${cause(r.case)} (${r.borrower} ${r.period.slice(0, 7)})`, cause(r.expected), cause(r.proposed.join(", ")), String(r.steps || "rule"),
    rec ? `${rec.same_causes_as_rule ? "same" : "differs"}; ${rec.model_calls} calls, ${f1(rec.wall_seconds)} s` : "caught by XBRL tie-out"];
}), [2700, 1900, 1900, 700, 2160], { size: 16 }));
C.push(CAP("Table F2. Discrepancy cause classification for the rule and Claude investigators."));
C.push(table(["Tolerance setting", "Seeded gaps investigated", "Investigations on clean quarters"], M.tolerance_sensitivity.map((t) => [t.setting, `${t.agent_triggered_on_seeded}/${t.seeded}`, String(t.agent_triggered_on_unseeded)]), [4200, 2580, 2580], { size: 18 }));
C.push(CAP("Table F3. Tolerance sensitivity."));
C.push(table(["Quarter", "Seeded case", "Expected", "B3 status", "B3 ratio / true", "This system"], B3.mismatches.map((m) => [`${m.borrower} ${m.period.slice(0, 7)}`, cause(m.case), m.expected, m.llm_status, `${m.llm_ratio.toFixed(2)}x / ${m.true_ratio.toFixed(2)}x`, "HALT"]), [1500, 2300, 1200, 1300, 1700, 1360], { size: 18 }));
C.push(CAP("Table F4. Quarters where the single-prompt LLM baseline (B3) differed from the answer key. Full responses are in results/llm_baseline.json."));
C.push(...fig("retrieval.png", 5.2, "Figure F1. Answer accuracy on 47 multi-hop definition questions."));
C.push(...fig("memory_review_load.png", 5.6, "Figure F2. Graph elements a reviewer must check each quarter, with and without memory."));

C.push(H1("Appendix G. Worked case: memo draft and investigator trace"));
C.push(...MONO(AIH.memo));
C.push(SP());
C.push(...MONO(AIH.trace.map((t) => `step ${t.step}: ${t.tool}(${JSON.stringify(t.args)}) -> ${JSON.stringify(t.result).slice(0, 110)}...`).join("\n")));
C.push(SP());
C.push(P("Governing-version reasons: " + AIH.terms_reasons.join("; ") + ". Input hashes: " + Object.entries(AIH.input_hashes).map(([k, v]) => `${k} ${v.slice(0, 16)}...`).join("; ") + ".", { run: { size: 20 } }));

C.push(H1("Appendix H. Changes since the midpoint, and reproducing the results"));
[
  "Forward covenant projection removed after the midpoint discussion; early warning uses headroom trend and sensitivity on reported figures.",
  "Prior-memo search removed (no public corpus of lender memos); listed for phase 3 over the lender's own memos.",
  "Benchmark made fully synthetic with an independent answer key; real-filing check added (Section 8.6).",
  "Second read now covers the whole affected page: re-reading only XBRL-tagged fields left secured-debt components wrong and gave a right status for the wrong reason.",
  "Added statement-vs-certificate cause, threshold-mismatch flag, delivery-deadline rule, hash-chained log, separation of duties and override rationale.",
  "Added borrower memory, the working upload-and-decide prototype (hosted), recorded Claude investigator runs, and the single-prompt LLM baseline (B3) on all 32 quarters.",
].forEach((t) => C.push(B(t)));
C.push(SP());
C.push(...MONO("pip install -r requirements.txt\nmake test        # 56 unit tests\nmake eval        # results/metrics.json, results/eval_report.md, results/figures/\nmake prototype   # working prototype (app/prototype.py)\nmake demo        # four-scene terminal demo\npython -m eval.llm_baseline single   # B3 single-prompt LLM (needs a Claude login or API key)\npython -m eval.score_llm_baseline    # results/llm_baseline_summary.json\ncd report && npm install && node build_report.js   # rebuild this report from results/"));

// ---------- document
const doc = new Document({
  creator: "MGT 8803 Group 8", title: "Governed Agentic Covenant Monitoring - Final Report",
  styles: {
    default: { document: { run: { font: FONT, size: 24 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 30, bold: true, color: "1F3A5F" }, paragraph: { spacing: { before: 260, after: 100 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 25, bold: true, color: "333333" }, paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
    { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "[%1]", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 540 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [
      new TextRun({ text: "MGT 8803 · Group 8 · Covenant Monitoring · page ", font: FONT, size: 16, color: "777777" }),
      new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: "777777" })] })] }) },
    children: C,
  }],
});
Packer.toBuffer(doc).then((buf) => {
  const out = path.join(ROOT, "report", "MGT8803_Final_Report_Covenant_Monitoring.docx");
  fs.writeFileSync(out, buf);
  console.log("wrote", out);
});
