# Partner Reconciliation

**Less time reconciling. More time deciding.**

A working prototype of a partner incentive reconciliation tool, built on Databricks (Unity Catalog, SQL, Databricks Apps) with a Streamlit front end. Partners report their own sales and claim an incentive. The pipeline checks every claim against our own bookings, calculates what we actually owe, and sends only the exceptions to a region manager to decide.

All data is illustrative: one quarter (Q3 2026), six fictional travel partners, five regions, made up end to end.

![Overview: sales vs plan, overpayment avoided, sales pending approval and status by region](docs/screenshots/overview.png)

## The problem

Commercial data lives in different systems, owned by different teams, in different formats. Before anyone can decide what to pay a partner, someone has to reconcile it by hand: matching names, converting currencies, chasing resubmitted reports and explaining gaps. Under time pressure, partners often get paid on whatever they claimed.

This prototype tests a different approach: write the business rules once, run them automatically, and let people decide only the exceptions.

## What it finds in the sample data

- **$36,091 we would have overpaid** if every partner were paid on their claim
- **$277,030 of sales held** for one decision, because a partner reported under a name nobody had approved
- 6 duplicate tickets, 1 resubmitted report, 12 rows in GBP, and 21 gaps explained by four causes (refunds not removed, taxes included, both, or timing)

## Architecture

```
Raw (as received)  ->  Clean  ->  Gold tables  ->  App
bookings              dedupe        reconciliation   Overview
partner reports       alias map     incentives       Approvals
agreements, plan      latest ver.   approval queue   Region briefs
FX, mappings          FX, metros    region summary   How it works
                                         ^                |
                                         +-- decisions ---+
                                            written back
```

- **Raw:** bookings (our source of truth), partner sales reports (every partner in its own format), incentive agreements, revenue plan, FX rates, account history, and mapping tables for partner aliases, airports and terms.
- **Clean:** the same records, corrected. Duplicate tickets removed, every partner spelling mapped to an approved partner (unapproved names are quarantined, not counted), only the latest version of a resubmitted report kept, dates parsed from three formats, GBP converted at the month's rate, airports mapped to metro areas.
- **Gold:** tables shaped for the questions the app asks: partner reconciliation, partner incentives, approval queue, region summary.
- **Write-back:** the app records every decision (who and when) in Delta tables. The next pipeline run reads them, so numbers only change through the pipeline, with an audit trail.

## The seven rules

| Step | Rule | Caught (sample data) |
|---|---|---|
| 1. Deduplicate | Each ticket number counts once | 6 duplicates |
| 2. Standardize names | Every spelling maps to one partner; unapproved spellings are quarantined | 1 name, 5 reports, $277K held |
| 3. Latest version only | A resubmitted month keeps only the newest version | 1 resubmission, 3 rows superseded |
| 4. Convert currency | Non-USD reports convert at the report month's rate | 12 GBP rows |
| 5. Reconcile | Compare ours vs claimed by partner, metro and month; explain every gap | 21 gaps, 4 causes |
| 6. Incentives | Tier rate on all verified sales, +1% at 110% of quarterly target, capped | 1 overpayment |
| 7. Route to a person | Anything the rules can't settle goes to the region manager with evidence | 3 items |

## Workflow

```mermaid
flowchart LR
    A[Raw data<br/>bookings, partner reports,<br/>agreements, plan, FX] --> B[Run pipeline<br/>7 rules in SQL]
    B --> C[Gold tables<br/>reconciliation, incentives,<br/>approval queue, region summary]
    C --> D{Anything the rules<br/>can't settle?}
    D -- No --> G[Complete<br/>Finance pays]
    D -- Yes --> E[On hold<br/>Region manager decides<br/>in Approvals]
    E --> F[Decision logged<br/>one row per item, who and when]
    F --> H[Awaiting rerun]
    H -- Run pipeline --> B
```

Every partner and region carries one of three statuses:

| Status | Meaning | Who acts |
|---|---|---|
| **On hold** · reason | Has an open item: a name to approve, an overpayment to confirm or a bonus to review | Region manager |
| **Awaiting rerun** | Every item is decided, but the pipeline hasn't run since the latest decision | Run pipeline |
| **Complete** | Nothing open and the numbers reflect every decision | Finance pays |

A typical run: approve the name *Lonestar Journeys Inc.* → **Run pipeline** → Texas sales pending drop from $277,030 to $0 and the queue shrinks.

## Screenshots

**Approvals:** each exception with the evidence, a recommendation and one-click decisions

![Approvals](docs/screenshots/approvals.png)

**Region briefs**

![Region briefs](docs/screenshots/region-briefs.png)

**How it works:** the problem, the logic and how it runs

![How it works: the problem](docs/screenshots/how-it-works-problem.png)

![How it works: the logic](docs/screenshots/how-it-works-logic.png)

![How it works: how it runs](docs/screenshots/how-it-works-runs.png)

## Design decisions

- **Grain first.** Bookings are one row per ticket; partner reports are one row per partner, route and month. The two are reconciled at partner, metro and month, the most detailed level both sides can honestly support.
- **RANK, not ROW_NUMBER, for report versions.** Two airports in the same metro (JFK and Newark) can produce two legitimate rows from the same report version. ROW_NUMBER silently kept one and dropped the other, about $50K of real sales in the sample. RANK keeps ties.
- **Full outer join for reconciliation.** Gaps can be on either side: a partner who didn't report, or a claim with no bookings behind it.
- **Incentives calculated twice,** on verified sales and on the claim. The difference is the overpayment.
- **Our side never depends on the partner's status.** Our sales come from our bookings, even while a partner's name is still waiting for approval.
- **Rules, not AI, for money.** The core is deterministic so every dollar is explainable. AI belongs at the edges (drafting region briefs, partner follow-ups, explaining variances), with a person approving.
- **Answer key first.** Expected results were built before the pipeline (`data/answer_key.json`) and every stage was checked against them.

## Repository

- `app.py`: the Streamlit app (Overview, Approvals, Region briefs, How it works)
- `pipeline/01–06_*.sql`: rebuilds the gold tables, run in order by the app's **Run pipeline** button
- `data/`: the illustrative source tables and the answer key
- `docs/screenshots/`: screenshots of each screen
- `server.py`, `security.py`, `app_diagnostics.py`: Databricks Apps entry point, security headers and diagnostics
- `app.yaml`: app command

## Running it

1. Load the CSVs in `data/` as tables in a Unity Catalog schema (the code uses `workspace.aa`).
2. Run the pipeline SQL in `pipeline/` in order, or deploy the app and use **Run pipeline**.
3. Deploy as a Databricks App, add a SQL warehouse as an app resource, and grant the app's service principal `USE CATALOG`, `USE SCHEMA`, `SELECT` and `MODIFY` on the schema. Set the `WAREHOUSE_ID` environment variable.
4. Add `?admin=1` to the app URL to show **Reset demo**, which clears decisions and briefs and restores the starting state.

---

Built by Krish Damania using Databricks and AI coding tools. All data is illustrative.
