# Two-minute demo: prototype walkthrough (one case, end to end)

The walkthrough page runs the prototype live on one benchmark case: **Apex Industrial Holdings, test period ending
30 Sep 2025** (synthetic). The borrower certifies 4.08x against 4.50x and ticks "compliant". The prototype finds a breach:
4.35x against the 4.25x set by the First Amendment, once the 15% add-back cap is applied.

## Before class (5 minutes, once)

1. From the repository root, install the requirements once: `pip install -r requirements.txt` (or use the existing `.venv`).
2. Start the page: `make demo-site` (same as `streamlit run app/demo_app.py`). It opens at http://localhost:8501.
3. In the browser: full screen, zoom to 110-125% so the back row can read it, and leave the left sidebar open
   (it shows the six steps).
4. Run `make demo-claude` once (about 20-40 s). It runs step 4 with Claude via `claude -p` and caches the result,
   so the 'Same step with Claude' panel in step 4 opens instantly. Optional; skip it if you won't show that panel.
5. Click **Reset walkthrough** in the sidebar. The page now shows only step 1.
6. Rehearse once with a timer, then **Reset walkthrough** again before presenting.

Backup if the page fails: `python demo.py` in a terminal (same case, text only), or the deck's walkthrough slide.

## What to click, in order

| Time | On screen | Click |
|---|---|---|
| 0:00 | Step 1: certificate | (nothing) then **Continue to step 2** |
| 0:20 | Step 2: agreement graph | **Continue to step 3** |
| 0:45 | Step 3: engine, BREACH | **Continue to step 4** |
| 1:00 | Step 4: investigator trace | **Continue to step 5** |
| 1:15 | Step 5: authority gate | **Analyst (jane) accepts the finding**, then **Portfolio manager signs BREACH** (refused), then **Credit committee signs BREACH** (recorded), then **Continue to step 6** |
| 1:40 | Step 6: memory, next quarter | (nothing) |
| 2:00 | end | |

The order in step 5 matters: if you click a signature before the analyst accepts the finding, it is refused for
that reason instead ("open findings not yet decided"). That is also correct behaviour, but it costs time.

## Script (about 290 words)

**Step 1 (0:00).** "This is our prototype running on one case from our benchmark. Apex Industrial sends its quarterly
compliance certificate: leverage 4.08 times against a maximum of 4.50, and the officer certifies compliance. Every
number here was read twice by independent extractors and tied to its page."

**Step 2 (0:20).** "To check it, we don't search the agreement for similar text. We parse it into a knowledge graph:
covenants, thresholds, add-backs, caps and amendments, each with document, section and page. The First Amendment lowered
the maximum to 4.25, effective June 30. A date rule, not a model, picks the governing version. Plain chunk retrieval
returns the old 4.50 clause."

**Step 3 (0:45).** "Deterministic code then applies the 15 percent cap on add-backs. Nine million claimed, six permitted,
so leverage is 4.35 against 4.25: a breach the certificate hid."

**Step 4 (1:00).** "Where our number and the borrower's differ, a bounded agent explains why. It has three read-only calls,
a closed list of causes and a step budget. It proposes 'add-back over cap', with citations. It cannot change a number
or set a status."

**Step 5 (1:15).** "Only people decide. The analyst accepts the finding. The portfolio manager tries to sign the breach and
is refused, because breaches belong to the credit committee. The committee signs, and every step goes into a
hash-chained audit log."

**Step 6 (1:40).** "Finally, memory. Next quarter the system reuses the reviewed graph, so nothing needs re-review. Because
the analyst accepted that cause, it now tests 'over cap' first and flags the repeat. The status itself is unchanged by
memory. Only human decisions write to it."

## Likely questions

- *Is the data real?* No. The borrowers are synthetic and the agreements follow EDGAR Exhibit 10 structure. We also read 9
  real EDGAR agreements as a check (report section 8.7).
- *Where is the reinforcement learning?* In step 6: each analyst accept or reject is a reward that updates a Beta posterior
  per cause (a Bernoulli bandit). It only changes the order in which the agent tests causes, never a status.
- *Why not let the LLM compute?* Code can be validated and replayed; a model's arithmetic cannot. The LLM backends use the
  same interfaces and run through `claude -p` on a Claude login. Step 4 has a 'Same step with Claude' panel showing a
  real run on this case: same cause as the rule policy, 5 model calls, about 20 seconds.
