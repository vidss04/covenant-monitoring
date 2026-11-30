# 90-second demo script (working prototype)

**Site:** https://covenant-monitoring-gold.vercel.app (or `make prototype` locally)
**Files:** `demo_files/Apex_2025-09-30_financials.pdf` and `demo_files/Apex_2025-09-30_certificate.pdf`

## Set up beforehand (not part of the 90 seconds)

1. Open the site a minute early (it restarts after 5 idle minutes). Click **Reset workspace** in the sidebar.
2. Sidebar: User id `jane.analyst`, Role `analyst`. Browser zoom 110-125%.
3. Have the `demo_files` folder open next to the browser.

## Script (about 220 words)

| Time | Say | Do |
|---|---|---|
| 0:00 | "This is our working prototype. I'm uploading Apex Industrial's third-quarter package: the financial statements and the officer's compliance certificate, as the borrower sends them." | Drag both Apex Q3 files into the two upload boxes. Click **Run covenant test** |
| 0:15 | "The borrower certified 4.08 times against a 4.50 maximum: compliant. Our system says breach: 4.35 against 4.25. The certificate used a threshold that was amended, and over-claimed an add-back. Every number here comes from code, not a model." | Point at BREACH, then the two yellow flags |
| 0:35 | "The agreement is stored as a graph. The First Amendment set 4.25 from June 30, and a date rule picks it." | Open **Agreement knowledge graph used for this run**, point at the red path |
| 0:50 | "A bounded agent explains the gap with read-only tools and a fixed list of causes: add-back over its cap, with the page it relies on. Claude, recorded on this same package, reached the same cause." | Scroll to the finding and its page image; point at the **Claude on this same package** line |
| 1:05 | "Only people decide. The analyst accepts. If the analyst tries to sign the breach, the system refuses: breaches belong to the credit committee. A committee member signs, and every step is in a tamper-evident log." | Click **Accept finding**, then **Sign** (refused). Sidebar: User id `cc.chair`, Role `credit committee`. Click **Sign** |
| 1:30 | End | |

## Tips

- If short on time, skip the graph at 0:35 and say the sentence over the result.
- The user id must change, not just the role: the person who accepted the finding may not also sign.
- Backup if the site is down: run it locally (`make prototype`), or present slide 10 (Apex Q3 results).
