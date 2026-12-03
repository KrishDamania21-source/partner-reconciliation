# Partner Reconciliation

A Streamlit app on Databricks Apps that reconciles partner-reported sales against our own bookings for Q3 2026 (illustrative data). It shows actual vs plan by region, flags overpaid incentive claims, and routes anything the rules can't settle to a region manager for a decision.

## Layout

- `app.py`: the Streamlit app (Overview, Approvals, Region briefs, How it works)
- `pipeline/01–06_*.sql`: the pipeline that rebuilds the gold tables in `workspace.aa`, run in order by the app's **Run pipeline** button
- `server.py`, `security.py`, `app_diagnostics.py`: Databricks Apps entry point and helpers
- `app.yaml`: app command

## Running it

Deploy as a Databricks App and grant the app's service principal `USE SCHEMA, SELECT, MODIFY` on `workspace.aa`. The SQL warehouse comes from the `WAREHOUSE_ID` environment variable.

Add `?admin=1` to the app URL to show the **Reset demo** button, which clears decisions and briefs, un-approves the demo alias and reruns the pipeline.
