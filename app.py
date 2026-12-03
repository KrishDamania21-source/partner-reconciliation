import html
import json
import os
import re
import time
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import ExecuteStatementRequestOnWaitTimeout, StatementParameterListItem

st.set_page_config(page_title="Partner Reconciliation", layout="wide")

WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", "8741b4b5ea4f3f0a")  # Serverless Starter Warehouse
PERIOD = "2026-Q3"
DECIDER = "Region manager"
CT = ZoneInfo("America/Chicago")
PIPELINE_DIR = Path(__file__).parent / "pipeline"
ADMIN = st.query_params.get("admin") == "1"

NAVY = "#1F3A5F"
NAVY_LIGHT = "#8C9DB5"
INK = "#1D1F22"
MUTED = "#6B7079"
GRID = "#E6E8EB"
GREEN, AMBER, RED = "#2F7A4D", "#A86A12", "#A8423A"

# ---------------------------------------------------------------- styling
st.markdown(
    f"""
<style>
.block-container {{ padding-top: 4.5rem; max-width: 1440px; }}
[class*="st-key-card"] {{
  background: #FFFFFF; border: 1px solid rgba(29,31,34,.09); border-radius: 12px;
  padding: 24px; box-shadow: 0 1px 2px rgba(29,31,34,.04);
}}
[class*="st-key-insight"] {{
  background: #F2F5F9; border: 1px solid rgba(31,58,95,.14); border-left: 3px solid {NAVY};
  border-radius: 12px; padding: 20px 24px;
}}
.hdr-title {{ font-size: 1.75rem; font-weight: 500; color: {INK}; margin: 0; line-height: 1.2; }}
.hdr-right {{ text-align: right; color: {MUTED}; font-size: .85rem; padding-top: 12px; }}
.eyebrow {{ color: {MUTED}; font-size: .85rem; margin-bottom: 4px; }}
.kpi-value {{ font-size: 1.875rem; font-weight: 400; color: {INK}; line-height: 1.2; font-variant-numeric: tabular-nums; }}
.kpi-cap {{ color: {MUTED}; font-size: .85rem; margin-top: 6px; }}
.insight {{ margin: 0 0 8px 0; color: {INK}; line-height: 1.55; }}
.insight:last-child {{ margin-bottom: 0; }}
.insight b {{ font-weight: 500; color: {NAVY}; }}
.pill {{ display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .8rem; font-weight: 500; white-space: nowrap; }}
.pill-green {{ background: #E7F2EB; color: {GREEN}; }}
.pill-amber {{ background: #FBF0DF; color: {AMBER}; }}
.pill-red   {{ background: #F7E6E4; color: {RED}; }}
.pill-navy  {{ background: #E6EBF2; color: {NAVY}; }}
.pill-grey  {{ background: #EFF0F2; color: {MUTED}; }}
.pos {{ color: {GREEN}; }} .neg {{ color: {RED}; }}
table.x {{ width: 100%; border-collapse: collapse; font-size: .9rem; font-variant-numeric: tabular-nums; }}
table.x th {{ text-align: left; font-weight: 500; color: {MUTED}; padding: 10px 12px; border-bottom: 1px solid rgba(29,31,34,.12); }}
table.x td {{ padding: 12px; border-bottom: 1px solid rgba(29,31,34,.06); color: {INK}; vertical-align: top; }}
table.x tr:last-child td {{ border-bottom: none; }}
table.x .num {{ text-align: right; white-space: nowrap; }}
.card-title {{ font-size: 1rem; font-weight: 500; color: {INK}; margin: 0 0 4px 0; }}
.card-sub {{ color: {MUTED}; font-size: .85rem; margin-bottom: 12px; }}
.amount {{ font-size: 2rem; font-weight: 400; color: {INK}; text-align: right; line-height: 1.1; font-variant-numeric: tabular-nums; }}
.amount-cap {{ color: {MUTED}; font-size: .85rem; text-align: right; }}
.reason {{ color: {INK}; margin: 8px 0; line-height: 1.5; }}
.ifapproved {{ color: {MUTED}; font-size: .9rem; line-height: 1.5; }}
.ifapproved b {{ color: {NAVY}; font-weight: 500; }}
.memo-head {{ display: grid; grid-template-columns: 96px 1fr; row-gap: 4px; font-size: .9rem; margin-bottom: 16px; }}
.memo-head span:nth-child(odd) {{ color: {MUTED}; }}
.stamp {{ display: inline-block; border: 1.5px solid {GREEN}; color: {GREEN}; border-radius: 8px;
          padding: 6px 12px; font-weight: 500; font-size: .9rem; margin-top: 8px; }}
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-card"]) {{
  flex: 1 1 auto;
}}
.fact {{ display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid rgba(29,31,34,.06);
         font-size: .9rem; font-variant-numeric: tabular-nums; }}
.fact span:first-child {{ color: {MUTED}; }}
.step-row {{ display: grid; grid-template-columns: 180px 1fr 280px; gap: 24px; padding: 16px 0 8px 0;
             border-top: 1px solid rgba(29,31,34,.08); align-items: start; }}
.step-row.head {{ border-top: none; padding-top: 0; color: {MUTED}; font-size: .85rem; }}
.step-name {{ font-weight: 500; color: {INK}; }}
.step-rule {{ color: {INK}; line-height: 1.5; }}
.step-caught {{ text-align: right; font-variant-numeric: tabular-nums; }}
.step-caught .big {{ color: {INK}; }}
.step-caught .sub {{ color: {MUTED}; font-size: .85rem; }}
.band {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
.band .layer {{ flex: 1 1 0; min-width: 120px; text-align: center; padding: 10px 12px; border-radius: 8px;
               border: 1px solid rgba(31,58,95,.18); background: #F2F5F9; color: {NAVY}; font-weight: 500; font-size: .9rem; }}
.band .layer span {{ display: block; color: {MUTED}; font-weight: 400; font-size: .8rem; }}
.band .arrow {{ color: {NAVY_LIGHT}; }}
.src-num {{ font-size: 1.5rem; color: {INK}; font-variant-numeric: tabular-nums; line-height: 1.2; margin: 4px 0; }}
.question {{ font-size: 1.375rem; font-weight: 500; color: {INK}; line-height: 1.35; margin: 0 0 8px 0; }}
.ev-label {{ color: {MUTED}; font-size: .85rem; margin: 8px 0 2px 0; }}
.ev {{ color: {INK}; line-height: 1.5; margin: 0 0 4px 0; }}
.ev code {{ font-size: .85rem; }}
ul.rules {{ margin: 0; padding-left: 18px; line-height: 1.7; }}
</style>
""",
    unsafe_allow_html=True,
)


def md(markup: str) -> None:
    """Render trusted HTML. Dollar signs become entities so Streamlit doesn't read $...$ as math."""
    st.markdown(markup.replace("$", "&#36;"), unsafe_allow_html=True)


# ---------------------------------------------------------------- data access
@st.cache_resource
def get_client() -> WorkspaceClient:
    return WorkspaceClient()


@st.cache_data(ttl=120)
def load(table_name: str) -> pd.DataFrame:
    """Load a table from workspace.aa as a pandas DataFrame."""
    return query(f"SELECT * FROM workspace.aa.{table_name}")


@st.cache_data(ttl=120)
def query(statement: str) -> pd.DataFrame:
    """Run a read-only query and return a DataFrame with numeric columns converted."""
    w = get_client()
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=statement,
        wait_timeout="50s",
    )
    state = getattr(resp.status.state, "value", resp.status.state)  # enum or str depending on SDK version
    if state != "SUCCEEDED":
        error = resp.status.error
        detail = getattr(error, "message", None) or "no detail returned"
        st.error(f"Query failed ({resp.status.state}): {detail}")
        st.stop()
    columns = [c.name for c in resp.manifest.schema.columns]
    rows = [list(r) for r in (resp.result.data_array or [])]  # empty tables return no data_array
    df = pd.DataFrame(rows, columns=columns)
    # statement_execution returns every value as a string; convert numeric columns back
    for col in df.columns:
        converted = pd.to_numeric(df[col], errors="coerce")
        if not ((df[col].notna() & converted.isna()).any()):
            df[col] = converted
    return df


@st.cache_data(ttl=120)
def pipeline_counts() -> dict:
    """Live counts for the How it works tab, in one aggregate query. Empty dict on failure."""
    month = ("coalesce(try_to_date(report_month, 'MM/yyyy'), try_to_date(report_month, 'MMM-yyyy'), "
             "try_to_date(report_month, 'yyyy-MM'))")
    statement = f"""
    WITH dup AS (
      SELECT ticket_number, max(base_fare) AS fare, count(*) AS c
      FROM workspace.aa.bookings GROUP BY ticket_number HAVING count(*) > 1
    ),
    r AS (
      SELECT partner_name, {month} AS m, currency, version, sales_reported
      FROM workspace.aa.partner_sales_reports
    ),
    resub AS (
      SELECT partner_name, m, max(version) AS mv FROM r
      GROUP BY partner_name, m HAVING count(DISTINCT version) > 1
    ),
    resub_rows AS (
      SELECT r.*, s.mv, coalesce(fx.usd_per_unit, 1) AS fx
      FROM r JOIN resub s USING (partner_name, m)
      LEFT JOIN workspace.aa.fx_rates fx ON fx.currency = r.currency AND fx.month = r.m
    )
    SELECT
      (SELECT count(*) FROM workspace.aa.bookings) AS bookings,
      (SELECT coalesce(sum(c - 1), 0) FROM dup) AS dup_tickets,
      (SELECT coalesce(round(sum(fare * (c - 1)), 2), 0) FROM dup) AS dup_fare,
      (SELECT count(*) FROM workspace.aa.partner_sales_reports) AS report_rows,
      (SELECT count(*) FROM workspace.aa.partner_sales_reports WHERE currency <> 'USD') AS fx_rows,
      (SELECT count(DISTINCT partner_name) FROM workspace.aa.partner_sales_quarantine WHERE approved_by IS NULL) AS aliases_quarantined,
      (SELECT count(*) FROM workspace.aa.partner_sales_quarantine WHERE approved_by IS NULL) AS quarantined_rows,
      (SELECT count(*) FROM resub) AS resubmissions,
      (SELECT count(*) FROM resub_rows WHERE version < mv) AS superseded_rows,
      (SELECT coalesce(round(sum(CASE WHEN version < mv THEN sales_reported ELSE -sales_reported END * fx), 2), 0)
         FROM resub_rows) AS superseded_overstatement
    """
    w = get_client()
    resp = w.statement_execution.execute_statement(warehouse_id=WAREHOUSE_ID, statement=statement, wait_timeout="50s")
    state = getattr(resp.status.state, "value", resp.status.state)
    if state != "SUCCEEDED":
        return {}
    cols = [c.name for c in resp.manifest.schema.columns]
    return {c: float(v) if v is not None else 0.0 for c, v in zip(cols, resp.result.data_array[0])}


@st.cache_data(ttl=120)
def refreshed_at() -> datetime:
    """Time the cached data was last loaded; resets whenever the cache is cleared."""
    return datetime.now(timezone.utc)


def execute(statement: str, params: dict | None = None, timeout_s: int = 600) -> tuple[bool, str]:
    """Run one statement, polling past the 50s wait limit. Returns (ok, error detail)."""
    w = get_client()
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=statement,
        parameters=[StatementParameterListItem(name=k, value=None if v is None else str(v))
                    for k, v in (params or {}).items()],
        wait_timeout="50s",
        on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CONTINUE,
    )
    deadline = time.time() + timeout_s
    state = getattr(resp.status.state, "value", resp.status.state)
    while state in ("PENDING", "RUNNING") and time.time() < deadline:
        time.sleep(2)
        resp = w.statement_execution.get_statement(resp.statement_id)
        state = getattr(resp.status.state, "value", resp.status.state)
    if state != "SUCCEEDED":
        error = resp.status.error
        return False, f"{state}: {getattr(error, 'message', None) or 'no detail returned'}"
    return True, ""


def run_sql(statement: str, params: dict | None = None) -> bool:
    """Run an INSERT/UPDATE/MERGE. Values go in as named parameters (:name). Returns True on success."""
    ok, detail = execute(statement, params)
    if not ok:
        st.error(f"Write failed ({detail})")
    return ok


def run_pipeline(run_by: str = "Run pipeline button") -> bool:
    """Rebuild the gold tables by running pipeline/*.sql in order (a port of the Lakeflow Designer canvas).

    The last step records the run with its duration and a KPI snapshot (named parameters :run_by, :duration_s).
    """
    started = time.time()
    for path in sorted(PIPELINE_DIR.glob("*.sql")):
        sql = path.read_text()
        params = {"run_by": run_by, "duration_s": round(time.time() - started, 1)} if ":run_by" in sql else None
        ok, detail = execute(sql, params)
        if not ok:
            st.error(f"Pipeline step {path.name} failed ({detail})")
            return False
    return True


def reset_demo() -> bool:
    """Clear decisions and briefs, un-approve the demo alias, and rebuild the gold tables."""
    for statement in (
        "DELETE FROM workspace.aa.decision_log",
        "DELETE FROM workspace.aa.region_briefs",
        "UPDATE workspace.aa.partner_alias_map SET approved_by = NULL, approved_date = NULL "
        "WHERE alias = 'Lonestar Journeys Inc.'",
    ):
        if not run_sql(statement):
            return False
    return run_pipeline("Reset demo")


# ---------------------------------------------------------------- formatting helpers
def money(x) -> str:
    """Whole dollars with a true minus sign: −$10,002."""
    if x is None or pd.isna(x):
        return "—"
    x = round(float(x))
    return f"−${abs(x):,}" if x < 0 else f"${x:,}"


def thousands(x) -> str:
    x = float(x)
    return f"−${abs(x) / 1000:,.0f}K" if x < 0 else f"${x / 1000:,.0f}K"


def esc(x) -> str:
    return html.escape(str(x))


def pill(text: str, tone: str) -> str:
    return f'<span class="pill pill-{tone}">{esc(text)}</span>'


def signed_cell(x) -> str:
    return f'<span class="{"pos" if x >= 0 else "neg"}">{money(x)}</span>'


def html_table(headers: list[tuple[str, str]], rows: list[list[str]]) -> str:
    """headers: (label, 'num' or ''); rows: cells that are already escaped HTML."""
    th = "".join(f'<th class="{a}">{esc(h)}</th>' for h, a in headers)
    body = "".join(
        "<tr>" + "".join(f'<td class="{headers[i][1]}">{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows
    )
    return f'<table class="x"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def kpi(label: str, value: str, caption: str, scope: str = ""):
    with st.container(key=f"card-kpi-{scope}{re.sub(r'[^a-z]', '', label.lower())}"):
        md(
            f'<div class="eyebrow">{esc(label)}</div><div class="kpi-value">{esc(value)}</div>'
            f'<div class="kpi-cap">{esc(caption)}</div>')


def tidy_details(text: str) -> str:
    return re.sub(r"\$(-?\d+(?:\.\d+)?)", lambda m: money(float(m.group(1))), str(text))


def alias_from_details(details: str) -> str | None:
    m = re.search(r'"(.+?)"', details or "")
    return m.group(1) if m else None


def fmt_ts(value) -> str:
    ts = pd.to_datetime(value, errors="coerce", utc=True)
    return "—" if pd.isna(ts) else ts.tz_convert(CT).strftime("%b %-d, %Y %-I:%M %p CT")


def fmt_date(value) -> str:
    """Calendar dates stay as they are; timestamps are shown as their America/Chicago date."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return "—"
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return datetime.strptime(value.strip(), "%Y-%m-%d").strftime("%b %-d, %Y")
    ts = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(ts):
        return "—"
    if isinstance(value, pd.Timestamp) and value.tzinfo is None and value == value.normalize():
        return value.strftime("%b %-d, %Y")
    return ts.tz_convert(CT).strftime("%b %-d, %Y")


def bold(escaped: str) -> str:
    """Allow <b> tags in otherwise escaped text."""
    return escaped.replace("&lt;b&gt;", "<b>").replace("&lt;/b&gt;", "</b>")


@alt.theme.register("ledger", enable=True)
def _ledger_theme():
    return alt.theme.ThemeConfig({"config": {
        "font": "IBM Plex Sans",
        "background": "#FFFFFF",
        "padding": {"left": 4, "right": 8, "top": 4, "bottom": 4},
        "view": {"stroke": None},
        "axis": {"labelColor": MUTED, "titleColor": MUTED, "gridColor": GRID, "domain": False,
                 "tickColor": GRID, "labelFontSize": 12, "titleFontWeight": 400},
        "legend": {"labelColor": MUTED, "titleColor": MUTED, "orient": "top", "titleFontWeight": 400},
    }})


# ---------------------------------------------------------------- load data
if st.session_state.pop("refresh", False):  # set by write callbacks; survives an interrupted rerun
    st.cache_data.clear()
regions = load("region_summary")
queue = load("approval_queue")
decisions = load("decision_log")
partners = load("partners")
summary = load("partner_quarter_summary")
incentives = load("partner_incentives")
recon = load("partner_reconciliation")
quarantine = load("partner_sales_quarantine")
briefs = load("region_briefs")
aliases = load("partner_alias_map")
agreements = load("incentive_agreements")
accounts = load("account_history")
reports = load("partner_sales_reports")
fx = load("fx_rates")
plan_table = load("revenue_plan")
runs = load("pipeline_runs")

regions["overpayment"] = regions["total_overpayment"].clip(lower=0)
summary["overpayment_clipped"] = summary["overpayment"].clip(lower=0)
partner_names = dict(zip(partners["partner_code"], partners["partner_name"]))
region_names = dict(zip(regions["region_id"], regions["region_name"]))
pending_by_partner = dict(zip(summary["partner_code"], summary["pending_sales"]))
psum = summary.merge(partners[["partner_code", "partner_name", "region_id"]], on="partner_code")
regions["pending_sales"] = regions["region_id"].map(psum.groupby("region_id")["pending_sales"].sum()).fillna(0)
# Partner "our sales" includes verified sales still pending approval, matching region_summary totals.
psum["our_total"] = psum["our_sales"] + psum["pending_sales"]

last_run = pd.to_datetime(runs["run_at"], utc=True).max() if not runs.empty else pd.NaT

# One decision per item: the latest wins (older duplicate rows are ignored).
if not decisions.empty:
    decisions["item_id"] = decisions["item_id"].astype(str)
    decisions["decided_at"] = pd.to_datetime(decisions["decided_at"], utc=True)
    decisions = decisions.sort_values("decided_at").drop_duplicates("item_id", keep="last")
latest_decision = dict(zip(decisions["item_id"], decisions["decided_at"])) if not decisions.empty else {}


def at_stake(item) -> float:
    """amount_usd, or for alias items without one, the partner's sales pending approval."""
    amount = pd.to_numeric(item["amount_usd"], errors="coerce")
    if pd.isna(amount) and item["item_type"] == "alias approval":
        amount = pending_by_partner.get(item["partner_code"], float("nan"))
    return amount


queue["item_id"] = queue["item_id"].astype(str)
queue["at_stake"] = [at_stake(i) for _, i in queue.iterrows()] if not queue.empty else []
routed = queue[queue["status"] == "open"]
decided_mask = routed["item_id"].isin(latest_decision)
open_items = routed[~decided_mask].sort_values("at_stake", ascending=False, na_position="last")
# Decided since the last pipeline run: still in the gold tables until the pipeline reruns.
awaiting_items = routed[routed["item_id"].map(
    lambda i: i in latest_decision and (pd.isna(last_run) or latest_decision[i] > last_run)).astype(bool)
].sort_values("at_stake", ascending=False)
open_by_partner = open_items.groupby("partner_code").size().to_dict()
open_by_region = open_items.groupby("region_id").size().to_dict()

REASON = {"alias approval": "name to approve", "overpayment review": "overpayment to confirm",
          "new-account claim": "bonus to review", "unverified claim": "claim to verify"}


def status_for(column: str, value) -> tuple[str, str]:
    """(key, label) for a partner (column='partner_code') or region (column='region_id').

    On hold while anything is open in the queue; awaiting rerun when everything is decided but the
    pipeline hasn't run since the latest decision; complete otherwise."""
    mine = open_items[open_items[column] == value]
    if len(mine):
        reason = REASON.get(mine.iloc[0]["item_type"], "item to decide") if len(mine) == 1 else f"{len(mine)} to decide"
        return "on hold", f"On hold · {reason}"
    if len(awaiting_items[awaiting_items[column] == value]):
        return "awaiting rerun", "Awaiting rerun"
    return "complete", "Complete"


STATUS_TONE = {"on hold": "amber", "awaiting rerun": "navy", "complete": "green"}


def status_pill(column: str, value) -> str:
    key, label = status_for(column, value)
    return pill(label, STATUS_TONE[key])


regions["status"] = [status_for("region_id", r) for r in regions["region_id"]]
regions["status"] = regions["status"].map(lambda t: t[0])

@st.dialog("Reset the demo?")
def confirm_reset():
    st.write("This deletes every row in decision_log and region_briefs, sets the name "
             "“Lonestar Journeys Inc.” back to unapproved, and reruns the pipeline.")
    with st.container(horizontal=True, gap="small"):
        go = st.button("Reset demo", type="primary", key="reset-confirm")
        if st.button("Cancel", key="reset-cancel"):
            st.rerun()
    if go:
        with st.spinner("Resetting and rerunning the pipeline…"):
            ok = reset_demo()
        if ok:
            st.cache_data.clear()
            for k in [k for k in st.session_state if str(k).startswith("done-")]:
                del st.session_state[k]
            st.session_state["toast"] = "Demo reset to the starting state"
            st.rerun()


if toast := st.session_state.pop("toast", None):
    st.toast(toast)

# ---------------------------------------------------------------- header
h1, h2 = st.columns([3, 1], vertical_alignment="top")
with h1:
    md('<div class="hdr-title">Partner Reconciliation</div>')
    st.caption("Q3 2026 · Illustrative data")
with h2:
    md(f'<div class="hdr-right">Last refreshed: {refreshed_at().astimezone(CT).strftime("%b %-d, %Y %-I:%M %p CT")}'
       f'<br>Pipeline last run: {fmt_ts(last_run)}</div>')
    with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
        run_clicked = st.button("Run pipeline", key="run-pipeline")
        if ADMIN and st.button("Reset demo", key="reset-demo", type="tertiary"):
            confirm_reset()
    if run_clicked:
        with st.spinner("Running the pipeline: rebuilding 5 gold tables…"):
            ok = run_pipeline()
        if ok:
            st.cache_data.clear()
            st.session_state["toast"] = "Pipeline finished; numbers and statuses are up to date"
            st.rerun()

tab_overview, tab_approvals, tab_briefs, tab_how = st.tabs(
    ["Overview", "Approvals", "Region briefs", "How it works"], key="main_tab", on_change="rerun")

# ================================================================ Overview
with tab_overview:
    total_sales = regions["total_our_sales"].sum()
    total_plan = regions["plan_revenue"].sum()
    overpay_total = regions["overpayment"].sum()
    pending_total = summary["pending_sales"].sum()

    # --- three insights, generated from the data
    insights = []
    if overpay_total >= 1:
        top_r = regions.sort_values("overpayment", ascending=False).iloc[0]
        top_p = psum[psum["region_id"] == top_r["region_id"]].sort_values("sales_variance", key=abs, ascending=False)
        share = top_r["overpayment"] / overpay_total
        p = top_p.iloc[0] if not top_p.empty and abs(top_p.iloc[0]["sales_variance"]) >= 100 else None
        why = (f"{money(abs(p['sales_variance']))} more than verified "
               f"({esc(p['top_explanation'].rstrip('.').lower())})") if p is not None else ""
        if share >= 0.995 and p is not None:
            insights.append(f"All of the <b>{money(overpay_total)}</b> overpayment we avoided comes from "
                            f"{esc(p['partner_name'])} in {esc(top_r['region_name'])}, which claimed {why}.")
        else:
            driver = f", driven by {esc(p['partner_name'])} claiming {why}" if p is not None else ""
            insights.append(f"<b>{esc(top_r['region_name'])}</b> accounts for {share:.0%} of the "
                            f"{money(overpay_total)} overpayment we avoided{driver}.")
    pend = psum[psum["pending_sales"] > 0].sort_values("pending_sales", ascending=False)
    if not pend.empty:
        p = pend.iloc[0]
        extra = f" and {len(pend) - 1} other partner{'s' if len(pend) > 2 else ''}" if len(pend) > 1 else ""
        insights.append(f"<b>{money(pending_total)}</b> in sales is pending approval, from "
                        f"{esc(p['partner_name'])} in {esc(region_names.get(p['region_id'], p['region_id']))}{extra}, "
                        f"held until its reporting name is approved.")
    above = regions[regions["actual_vs_plan"] >= 0]
    worst = regions.sort_values("actual_vs_plan").iloc[0]
    insights.append(f"<b>{len(above)} of {len(regions)}</b> regions are at or above plan and "
                    f"{len(regions) - len(above)} below; {esc(worst['region_name'])} has the largest gap at "
                    f"{money(worst['actual_vs_plan'])}.")
    with st.container(key="insight"):
        md("".join(f'<p class="insight">{s}</p>' for s in insights))

    st.write("")
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi("Our sales vs plan", money(total_sales), f"{total_sales / total_plan:.1%} of the {money(total_plan)} plan")
    with k2:
        kpi("Overpayment avoided", money(overpay_total), "Incentive we'd pay if partner claims were trusted")
    with k3:
        kpi("Sales pending approval", money(pending_total), "Verified sales held until partner names are approved")
    with k4:
        kpi("Items to approve", str(len(open_items)), "Open in the approval queue")

    st.write("")
    c1, c2 = st.columns(2)
    order = regions.sort_values("total_our_sales", ascending=False)["region_name"].tolist()
    y_enc = alt.Y("region_name:N", sort=order, title=None,
                  axis=alt.Axis(labelColor=INK, labelFontSize=13, labelLimit=160, minExtent=96))
    x_axis = alt.Axis(format="$~s", tickCount=5)
    x_max = max(regions["total_our_sales"].max(), regions["plan_revenue"].max(),
                (regions["total_claimed_sales"] + regions["pending_sales"]).max()) * 1.12
    x_scale = alt.Scale(domain=[0, x_max], nice=False)

    with c1, st.container(key="card-chart1"):
        md('<p class="card-title">Actual vs plan by region</p>'
                    '<p class="card-sub">Bars are our verified sales; the dotted mark is plan</p>')
        d1 = regions[["region_name", "total_our_sales", "plan_revenue", "actual_vs_plan"]].copy()
        d1["gap_label"] = d1["actual_vs_plan"].map(lambda v: ("+" if v >= 0 else "") + thousands(v))
        d1["label_x"] = d1[["total_our_sales", "plan_revenue"]].max(axis=1)
        d1["Our sales"] = d1["total_our_sales"].map(money)
        d1["Plan"] = d1["plan_revenue"].map(money)
        d1["Gap"] = d1["actual_vs_plan"].map(money)
        tip = [alt.Tooltip("region_name:N", title="Region"), alt.Tooltip("Our sales:N"),
               alt.Tooltip("Plan:N"), alt.Tooltip("Gap:N", title="Actual vs plan")]
        base = alt.Chart(d1)
        bars = base.mark_bar(color=NAVY, cornerRadiusEnd=3, height=22).encode(
            x=alt.X("total_our_sales:Q", title=None, axis=x_axis, scale=x_scale), y=y_enc, tooltip=tip)
        plan = base.mark_point(shape="M0,-1L0,1", size=1100, filled=False, color=INK, strokeDash=[3, 2], strokeWidth=2, opacity=1).encode(
            x="plan_revenue:Q", y=y_enc, tooltip=tip)
        gap = base.mark_text(align="left", dx=8, fontSize=12).encode(
            x="label_x:Q", y=y_enc, text="gap_label:N",
            color=alt.condition("datum.actual_vs_plan >= 0", alt.value(GREEN), alt.value(RED)), tooltip=tip)
        st.altair_chart((bars + plan + gap).properties(height=280), width="stretch")

    with c2, st.container(key="card-chart2"):
        md('<p class="card-title">Partner claims vs verified sales</p>'
                    '<p class="card-sub">Approved claims plus sales pending approval; the dotted mark is our '
                    'verified sales</p>')
        segs = ["Approved claims", "Pending (if approved)"]
        long = pd.concat([
            regions.assign(segment=segs[0], value=regions["total_claimed_sales"], seg_order=0),
            regions.assign(segment=segs[1], value=regions["pending_sales"], seg_order=1),
        ])
        long = long[long["value"] > 0].copy()
        long["Amount"] = long["value"].map(money)
        long["Verified"] = long["total_our_sales"].map(money)
        tip2 = [alt.Tooltip("region_name:N", title="Region"), alt.Tooltip("segment:N", title="Segment"),
                alt.Tooltip("Amount:N"), alt.Tooltip("Verified:N", title="Our verified sales")]
        stack = alt.Chart(long).mark_bar(height=22).encode(
            x=alt.X("value:Q", stack="zero", title=None, axis=x_axis, scale=x_scale),
            y=y_enc,
            color=alt.Color("segment:N", title=None, scale=alt.Scale(domain=segs, range=[NAVY, NAVY]),
                            legend=alt.Legend(symbolType="square")),
            opacity=alt.Opacity("segment:N", scale=alt.Scale(domain=segs, range=[1.0, 0.4]), legend=None),
            order=alt.Order("seg_order:Q"),
            tooltip=tip2,
        )
        ver = regions[["region_name", "total_our_sales", "total_claimed_sales", "pending_sales"]].copy()
        ver["Verified"] = ver["total_our_sales"].map(money)
        ver["Approved claims"] = ver["total_claimed_sales"].map(money)
        ver["Pending"] = ver["pending_sales"].map(money)
        marker = alt.Chart(ver).mark_point(shape="M0,-1L0,1", size=1100, filled=False, color=INK, strokeDash=[3, 2], strokeWidth=2, opacity=1).encode(
            x="total_our_sales:Q", y=y_enc,
            tooltip=[alt.Tooltip("region_name:N", title="Region"), alt.Tooltip("Verified:N", title="Our verified sales"),
                     alt.Tooltip("Approved claims:N"), alt.Tooltip("Pending:N", title="Pending (if approved)")])
        st.altair_chart((stack + marker).properties(height=280), width="stretch")

    st.write("")
    with st.container(key="card-regions"):
        md('<p class="card-title">By region</p>')
        rows = []
        for _, r in regions.sort_values("region_name").iterrows():
            status = status_pill("region_id", r["region_id"])
            rows.append([esc(r["region_name"]), esc(r["manager_name"]), money(r["total_our_sales"]),
                         signed_cell(r["actual_vs_plan"]), money(r["overpayment"]), status])
        md(html_table([("Region", ""), ("Manager", ""), ("Our sales", "num"), ("Actual vs plan", "num"),
                                ("Overpayment", "num"), ("Status", "")], rows))

# ================================================================ Approvals
TYPE_TONE = {"alias approval": "amber", "new-account claim": "navy", "overpayment review": "red",
             "unverified claim": "grey"}

# (button label, decision logged) for the recommended action first, then the alternative.
ACTIONS = {
    "alias approval": (("Approve name", "approve name"), ("Reject name", "reject name")),
    "overpayment review": (("Pay verified amount", "pay verified"), ("Pay claimed amount", "pay claimed")),
    "new-account claim": (("Deny bonus", "deny bonus"), ("Pay bonus anyway", "pay bonus")),
}
DEFAULT_ACTIONS = (("Approve", "approved"), ("Reject", "rejected"))


def pct(x) -> str:
    x = float(x) * 100
    return f"{x:.1f}%".replace(".0%", "%")


def agreement(partner_code):
    a = agreements[agreements["partner_code"] == partner_code]
    return a.iloc[0] if not a.empty else None


def new_account_facts(item) -> dict | None:
    """Account, claim date, last booking and years between, for a new-account claim."""
    m = re.search(r"\((A\d+)\)", str(item["details"]))
    acct = accounts[accounts["account_id"] == m.group(1)] if m else accounts.iloc[0:0]
    if acct.empty:
        return None
    a = acct.iloc[0]
    claim = pd.to_datetime(a["claim_date"], errors="coerce")
    last = pd.to_datetime(a["last_booking_date_before_2026"], errors="coerce")
    agr = agreement(item["partner_code"])
    lookback = int(agr["new_account_lookback_years"]) if agr is not None else 5
    years = (claim - last).days / 365.25 if pd.notna(claim) and pd.notna(last) else float("nan")
    return {"id": a["account_id"], "name": a["account_name"], "claim": claim, "last": last,
            "years": years, "lookback": lookback}


def describe(item) -> tuple[str, str]:
    """Plain-English reason and the recommended action for a queue item, as HTML."""
    partner = partner_names.get(item["partner_code"], str(item["partner_code"]))
    amount = item["at_stake"]
    kind = item["item_type"]
    details = str(item["details"])
    if kind == "alias approval":
        alias = alias_from_details(details) or "an unknown name"
        n = int((quarantine["alias"] == alias).sum()) if "alias" in quarantine else 0
        reason = (f'{partner} sent {n} report{"s" if n != 1 else ""} under the name "{alias}", which isn\'t an '
                  f"approved alias yet, so those sales are held out of its incentive.")
        rec = (f'Approve the name if it is {partner}. "{alias}" is then mapped to {partner} and '
               f"<b>{money(amount)}</b> in held sales starts counting.")
    elif kind == "new-account claim":
        f = new_account_facts(item)
        if f:
            reason = (f"{partner} claimed {f['name']} as a new account, but it booked with us on "
                      f"{fmt_date(f['last'])}, {f['years']:.1f} years before the claim, inside the "
                      f"{f['lookback']}-year window.")
        else:
            reason = tidy_details(details)
        rec = f"Deny the bonus. The account isn't new under the agreement, so the <b>{money(amount)}</b> isn't owed."
    elif kind == "overpayment review":
        inc = incentives[incentives["partner_code"] == item["partner_code"]]
        if not inc.empty:
            i = inc.iloc[0]
            reason = (f"{partner} claimed {money(i['claimed_incentive'])} in incentive; our verified sales earn "
                      f"{money(i['our_incentive'])}.")
            rec = (f"Pay the verified amount, <b>{money(i['our_incentive'])}</b>. "
                   f"The {money(amount)} difference isn't paid out.")
        else:
            reason, rec = tidy_details(details), "Pay the verified amount."
    elif kind == "unverified claim":
        reason = tidy_details(details) + ". We have no matching bookings."
        rec = f"Reject unless the partner can show bookings. Approving counts <b>{money(amount)}</b> toward its incentive."
    else:
        reason, rec = tidy_details(details), "Decide on the evidence; it applies on the next pipeline run."
    return esc(reason), bold(esc(rec))


def why_is_this_here(item) -> None:
    """Rule, check and evidence for a queue item, plus the condition as SQL behind a toggle."""
    kind, code = item["item_type"], item["partner_code"]
    partner = partner_names.get(code, str(code))
    item_key = re.sub(r"[^A-Za-z0-9]", "-", str(item["item_id"]))
    sql = ""

    def head(rule: str, check: str):
        md(f'<p class="ev-label">Rule</p><p class="ev">{esc(rule)}</p>'
           f'<p class="ev-label">Check</p><p class="ev">{check}</p><p class="ev-label">Evidence</p>')

    if kind == "alias approval":
        alias = alias_from_details(item["details"]) or ""
        approved = aliases[(aliases["partner_code"] == code) & aliases["approved_by"].notna()]["alias"].tolist()
        head("Reports only count under a partner name a manager has approved.",
             f'Is "{esc(alias)}" on the approved list for {esc(partner)}? <b>No</b>, so its reports are quarantined.')
        md(html_table([("Approved spellings", ""), ("Unapproved name", "")],
                      [["<br>".join(esc(a) for a in approved) or "—", esc(alias)]]))
        q = quarantine[quarantine["alias"] == alias] if "alias" in quarantine else quarantine.iloc[0:0]
        st.write("")
        md(html_table([("Month", ""), ("Route", ""), ("Tickets", "num"), ("Sales", "num")],
                      [[esc(r.report_month), esc(r.route_reported), f"{int(r.tickets_reported):,}",
                        money(r.sales_reported)] for r in q.itertuples()]
                      + [["<b>Total</b>", "", f"<b>{int(q['tickets_reported'].sum()):,}</b>",
                          f"<b>{money(q['sales_reported'].sum())}</b>"]]))
        sql = (f"SELECT alias, approved_by\nFROM workspace.aa.partner_alias_map\n"
               f"WHERE partner_code = {code}\n  AND alias = '{alias}'\n  AND approved_by IS NOT NULL;\n"
               f"-- no rows: reports under this name go to partner_sales_quarantine")

    elif kind == "overpayment review":
        inc = incentives[incentives["partner_code"] == code]
        agr = agreement(code)
        if inc.empty:
            md('<p class="ev">No incentive row found for this partner.</p>')
            return
        i = inc.iloc[0]
        cap = money(agr["incentive_cap"]) if agr is not None else "—"
        head("Incentive is paid on verified sales: tier rate × sales, plus the stretch bonus if earned, capped.",
             f"Does the claimed incentive exceed ours by more than $1,000? "
             f"<b>Yes</b>, by {money(i['claimed_incentive'] - i['our_incentive'])}.")
        md(html_table([("", ""), ("Ours (verified)", "num"), ("Claimed", "num")], [
            ["Sales", money(i["our_sales"]), money(i["claimed_sales"])],
            ["Tier rate", pct(i["our_tier_rate"]), pct(i["claimed_tier_rate"])],
            ["Stretch rate", pct(i["our_stretch_rate"]), pct(i["claimed_stretch_rate"])],
            ["Cap", cap, cap],
            ["<b>Incentive</b>", f"<b>{money(i['our_incentive'])}</b>", f"<b>{money(i['claimed_incentive'])}</b>"],
        ]))
        gaps = recon[(recon["partner_code"] == code) & recon["sales_variance"].notna()
                     & (recon["sales_variance"].abs() >= 1)]
        if not gaps.empty:
            g = gaps.groupby("explanation")["sales_variance"].agg(["size", "sum"]).sort_values("sum", ascending=False)
            st.write("")
            md('<p class="ev">Where the sales gap comes from</p>')
            md(html_table([("Explanation", ""), ("Route-months", "num"), ("Claimed over ours", "num")],
                          [[esc(str(e).rstrip(".")), f"{int(r['size'])}", money(r["sum"])] for e, r in g.iterrows()]
                          + [["<b>Total</b>", f"<b>{int(g['size'].sum())}</b>", f"<b>{money(g['sum'].sum())}</b>"]]))
        sql = (f"SELECT partner_code, our_incentive, claimed_incentive,\n"
               f"       claimed_incentive - our_incentive AS overpayment\n"
               f"FROM workspace.aa.partner_incentives\n"
               f"WHERE partner_code = {code}\n  AND claimed_incentive - our_incentive > 1000;")

    elif kind == "new-account claim":
        f = new_account_facts(item)
        if not f:
            md(f'<p class="ev">{esc(tidy_details(item["details"]))}</p>')
            return
        head(f"The new-account bonus is paid only if the account hasn't booked with us in {f['lookback']} years.",
             f"Were there at least {f['lookback']} years between the last booking and the claim? "
             f"<b>No</b>, only {f['years']:.1f}.")
        md(html_table([("Account", ""), ("Claim date", ""), ("Last booking", ""), ("Years between", "num"),
                       ("Rule", "num")],
                      [[esc(f"{f['name']} ({f['id']})"), esc(fmt_date(f["claim"])), esc(fmt_date(f["last"])),
                        f"{f['years']:.1f}", f"{f['lookback']} years"]]))
        sql = (f"SELECT account_id, account_name, last_booking_date_before_2026, claim_date,\n"
               f"       months_between(claim_date, last_booking_date_before_2026) / 12 AS years_between\n"
               f"FROM workspace.aa.account_history\n"
               f"WHERE account_id = '{f['id']}'\n"
               f"  AND months_between(claim_date, last_booking_date_before_2026) / 12 < {f['lookback']};")
    else:
        md(f'<p class="ev">{esc(tidy_details(item["details"]))}</p>')

    if sql and st.toggle("Show the SQL", key=f"sql-{item_key}"):
        st.code(sql, language="sql")


def decide(item, code: str, note: str, label: str) -> None:
    """Button callback: log one decision per item (MERGE, latest wins) and apply an approved alias."""
    item_id, item_type = str(item["item_id"]), str(item["item_type"])
    if st.session_state.get(f"done-{item_id}"):
        return  # a second click that arrived before the rerun
    st.session_state[f"done-{item_id}"] = True
    ok = run_sql(
        "MERGE INTO workspace.aa.decision_log t "
        "USING (SELECT :item_id AS item_id, :item_type AS item_type, :decision AS decision, "
        ":decided_by AS decided_by, current_timestamp() AS decided_at, :note AS note) s "
        "ON t.item_id = s.item_id "
        "WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *",
        {"item_id": item_id, "item_type": item_type, "decision": code, "decided_by": DECIDER, "note": note},
    )
    if ok and code == "approve name":
        alias = alias_from_details(item["details"])
        ok = bool(alias) and run_sql(
            "UPDATE workspace.aa.partner_alias_map "
            "SET approved_by = :decided_by, approved_date = current_date() WHERE alias = :alias",
            {"decided_by": DECIDER, "alias": alias},
        )
    if ok:
        st.session_state["refresh"] = True
        st.cache_data.clear()
        st.session_state["queue_msg"] = "Logged. Run the pipeline to update the numbers."
        st.session_state["toast"] = f"{label}: {partner_names.get(item['partner_code'], item['partner_code'])}"
    else:
        st.session_state.pop(f"done-{item_id}", None)


def decision_label(item_id: str) -> str:
    row = decisions[decisions["item_id"] == item_id] if not decisions.empty else decisions
    if row.empty:
        return ""
    code = str(row.iloc[0]["decision"])
    for (lab, c) in sum((list(v) for v in ACTIONS.values()), []) + list(DEFAULT_ACTIONS):
        if c == code:
            return lab
    return code.capitalize()


with tab_approvals:
    if msg := st.session_state.pop("queue_msg", None):
        st.success(msg)

    if open_items.empty and awaiting_items.empty:
        st.info("Nothing waiting for approval.")

    for _, item in pd.concat([open_items, awaiting_items]).iterrows():
        item_id, item_type = str(item["item_id"]), str(item["item_type"])
        decided = item_id in latest_decision
        partner = partner_names.get(item["partner_code"], item["partner_code"])
        region = region_names.get(item["region_id"], item["region_id"])
        reason, rec = describe(item)
        (rec_label, rec_code), (alt_label, alt_code) = ACTIONS.get(item_type, DEFAULT_ACTIONS)
        with st.container(key=f"card-item-{re.sub(r'[^A-Za-z0-9]', '-', item_id)}"):
            left, right = st.columns([3, 1], vertical_alignment="top")
            with left:
                status_line = (f'<p class="ifapproved">Decided: <b>{esc(decision_label(item_id))}</b> on '
                               f'{esc(fmt_ts(latest_decision[item_id]))}. Run the pipeline to apply it.</p>'
                               if decided else f'<p class="ifapproved">Recommended: {rec}</p>')
                md(
                    f'{pill(item_type.capitalize(), TYPE_TONE.get(item_type, "grey"))} '
                    f'{pill("Awaiting rerun", "navy") if decided else ""}'
                    f'<p class="card-title" style="margin-top:12px">{esc(partner)} · {esc(region)}</p>'
                    f'<p class="reason">{reason}</p>{status_line}')
            with right:
                md(f'<div class="amount">{money(item["at_stake"])}</div>'
                   f'<div class="amount-cap">at stake</div>')
            with st.expander("Why is this here?"):
                why_is_this_here(item)
            locked = decided or bool(st.session_state.get(f"done-{item_id}"))
            with st.container(horizontal=True, gap="small"):
                st.button(rec_label, key=f"rec-{item_id}", type="primary", disabled=locked,
                          on_click=decide, args=(item, rec_code, "recommended", rec_label))
                st.button(alt_label, key=f"alt-{item_id}", type="tertiary", disabled=locked,
                          on_click=decide, args=(item, alt_code, "override", alt_label))

    st.write("")
    with st.container(key="card-decisions"):
        md('<p class="card-title">Decision log</p>'
           '<p class="card-sub">One row per item; a later decision replaces an earlier one</p>')
        if decisions.empty:
            md('<p class="card-sub">No decisions yet</p>')
        else:
            qinfo = queue.set_index("item_id")
            alias_items = {"alias-" + re.sub(r"[^A-Za-z0-9]+", "-", str(a)): c
                           for a, c in zip(aliases["alias"], aliases["partner_code"])}
            rows = []
            for _, d in decisions.sort_values("decided_at", ascending=False).iterrows():
                iid = str(d["item_id"])
                code = qinfo.loc[iid]["partner_code"] if iid in qinfo.index else alias_items.get(iid)
                label = f"{str(d['item_type']).capitalize()} · {partner_names.get(code, iid)}"
                dec, note = str(d["decision"]), str(d.get("note") or "")
                tone = ("green" if note == "recommended" or dec == "approved"
                        else "amber" if note == "override" else "red")
                kind = " (recommended)" if note == "recommended" else " (override)" if note == "override" else ""
                applied = pd.notna(last_run) and d["decided_at"] <= last_run
                rows.append([esc(label), pill(decision_label(iid), tone) + f'<span class="card-sub">{esc(kind)}</span>',
                             esc(d["decided_by"]), esc(fmt_ts(d["decided_at"])),
                             pill("Applied", "green") if applied else pill("Awaiting rerun", "navy")])
            md(html_table([("Item", ""), ("Decision", ""), ("Who", ""), ("When", ""), ("Pipeline", "")], rows))

# ================================================================ Region briefs
with tab_briefs:
    if msg := st.session_state.pop("brief_msg", None):
        st.success(msg)

    region_name = st.selectbox("Region", regions["region_name"].tolist(), width=320)
    r = regions[regions["region_name"] == region_name].iloc[0]
    region_id = r["region_id"]
    region_partners = psum[psum["region_id"] == region_id].sort_values("sales_variance", key=abs, ascending=False)

    # Draft commentary from the numbers only (template, no LLM).
    gap = r["actual_vs_plan"]
    sentences = [
        f"{region_name} closed Q3 2026 with {money(r['total_our_sales'])} in sales, "
        f"{money(abs(gap))} {'ahead of' if gap >= 0 else 'behind'} plan of {money(r['plan_revenue'])}."
    ]
    if not region_partners.empty:
        top = region_partners.iloc[0]
        if abs(top["sales_variance"]) >= 100:
            sentences.append(
                f"The largest variance is {top['partner_name']}, whose claims are "
                f"{money(abs(top['sales_variance']))} {'above' if top['sales_variance'] > 0 else 'below'} our records "
                f"({top['top_explanation'].rstrip('.')})."
            )
        else:
            sentences.append("Partner claims match our records.")
    on_hold = region_partners[region_partners["incentive_status"] == "on hold"]
    if not on_hold.empty:
        names = ", ".join(on_hold["partner_name"])
        sentences.append(
            f"{names} {'is' if len(on_hold) == 1 else 'are'} on hold with "
            f"{money(on_hold['pending_sales'].sum())} in sales pending alias approval."
        )
    if r["overpayment"] >= 1:
        sentences.append(f"Incentive overpayment if claims were trusted: {money(r['overpayment'])}.")
    draft = " ".join(sentences)

    existing = briefs[(briefs["region_id"] == region_id) & (briefs["period"] == PERIOD)] if not briefs.empty else briefs
    approved = existing.sort_values("approved_at").iloc[-1] if not existing.empty else None

    with st.container(key="card-memo"):
        memo_date = fmt_date(approved["approved_at"]) if approved is not None else datetime.now(CT).strftime("%b %-d, %Y")
        md(
            '<p class="card-title">Q3 2026 region brief</p>'
            f'<div class="memo-head"><span>Region</span><span>{esc(region_name)}</span>'
            f'<span>Manager</span><span>{esc(r["manager_name"])}</span>'
            f'<span>Date</span><span>{esc(memo_date)}</span></div>')
        if approved is not None:
            md(f'<p class="reason">{esc(approved["final"])}</p>')
        else:
            final = st.text_area("Commentary", value=draft, height=128, key=f"brief-{region_id}",
                                 label_visibility="collapsed")

        st.write("")
        rows = []
        for _, p in region_partners.iterrows():
            status = status_pill("partner_code", p["partner_code"])
            variance = p["sales_variance"]
            rows.append([esc(p["partner_name"]), money(p["our_total"]), money(p["claimed_sales"]),
                         money(variance if abs(variance) >= 1 else 0), money(p["overpayment_clipped"]),
                         money(p["pending_sales"]), esc(p["top_explanation"].rstrip(".")), status])
        md(html_table([("Partner", ""), ("Our sales", "num"), ("Claimed", "num"), ("Variance", "num"),
                                ("Overpayment", "num"), ("Pending", "num"), ("Main explanation", ""),
                                ("Status", "")], rows))

        if approved is not None:
            md(f'<div class="stamp">Approved by {esc(approved["approved_by"])} on '
                        f'{esc(fmt_ts(approved["approved_at"]))}</div>')
        else:
            st.write("")
            if st.button("Approve brief", type="primary"):
                ok = run_sql(
                    "INSERT INTO workspace.aa.region_briefs "
                    "VALUES (:region_id, :period, :draft, :final, :approved_by, current_timestamp())",
                    {"region_id": region_id, "period": PERIOD, "draft": draft, "final": final, "approved_by": DECIDER},
                )
                if ok:
                    st.cache_data.clear()
                    st.session_state["brief_msg"] = f"Brief for {region_name} approved."
                    st.session_state["toast"] = f"Brief for {region_name} approved"
                    st.rerun()

# ================================================================ How it works
STEPS = ["The problem", "The logic", "How it runs"]


def parse_month(value) -> pd.Timestamp:
    for fmt in ("%m/%Y", "%b-%Y", "%Y-%m"):
        ts = pd.to_datetime(str(value), format=fmt, errors="coerce")
        if pd.notna(ts):
            return ts
    return pd.NaT


def month_format(value) -> str:
    v = str(value)
    if re.fullmatch(r"\d{2}/\d{4}", v):
        return "MM/YYYY"
    if re.fullmatch(r"[A-Za-z]{3}-\d{4}", v):
        return "Mon-YYYY"
    if re.fullmatch(r"\d{4}-\d{2}", v):
        return "YYYY-MM"
    return "other"


def set_step(i: int) -> None:
    st.session_state["how_step_idx"] = min(max(i, 0), len(STEPS) - 1)


def go_step(delta: int) -> None:
    set_step(st.session_state.get("how_step_idx", 0) + delta)


def step_nav(step: int) -> None:
    st.write("")
    with st.container(horizontal=True, gap="small"):
        if step > 0:
            st.button(f"← {STEPS[step - 1]}", key=f"back-{step}", on_click=go_step, args=(-1,))
        st.space("stretch")
        if step < len(STEPS) - 1:
            st.button(f"{STEPS[step + 1]} →", key=f"next-{step}", type="primary", on_click=go_step, args=(1,))


# ---- shared visual vocabulary for the How it works screens
def ico(paths: str, size: int = 20, color: str = "currentColor") -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')

I = {
    "money": '<rect width="20" height="12" x="2" y="6" rx="2"/><circle cx="12" cy="12" r="2"/><path d="M6 12h.01M18 12h.01"/>',
    "play": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
    "flag": '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><path d="M4 22v-7"/>',
    "log": '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
    "db": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/>',
    "wallet": '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
    "file": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4M16 13H8M16 17H8M10 9H8"/>',
    "brief": '<rect width="20" height="14" x="2" y="7" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "arrow": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "flow": '<rect width="8" height="8" x="3" y="3" rx="2"/><path d="M7 11v4a2 2 0 0 0 2 2h4"/><rect width="8" height="8" x="13" y="13" rx="2"/>',
    "filter": '<path d="M22 3H2l8 9.46V19l4 2v-8.54L22 3z"/>',
    "check_c": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "help": '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3M12 17h.01"/>',
    "book": '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2zM22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    "zap": '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
    "user": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m16 11 2 2 4-4"/>',
    "chat": '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
    "cal": '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
}
GREY = "#9AA0A8"
P1_CSS = f"""<style>
.p1-eyebrow {{ font-size: .75rem; letter-spacing: .08em; color: {MUTED}; font-weight: 500; margin-bottom: 8px; }}
.p1-h1 {{ font-size: 2rem; font-weight: 500; color: {INK}; line-height: 1.2; margin: 0 0 8px 0; }}
.p1-sub {{ font-size: 1rem; color: {MUTED}; max-width: 640px; }}
.p1-row-label {{ font-size: .85rem; font-weight: 500; margin: 0 0 8px 0; }}
.p1-flow {{ display: flex; align-items: stretch; gap: 8px; flex-wrap: wrap; }}
.p1-arrow {{ display: flex; align-items: center; justify-content: center; width: 24px; }}
.p1-box {{ border-radius: 12px; padding: 12px 16px; display: flex; flex-direction: column; justify-content: center;
  gap: 8px; min-width: 140px; font-size: .9rem; }}
.p1-today .p1-box {{ background: #F4F5F7; border: 1px dashed #C9CDD3; color: {MUTED}; }}
.p1-with  .p1-box {{ background: #F2F5F9; border: 1px solid rgba(31,58,95,.25); color: {NAVY}; }}
.p1-with  .p1-box.p1-strong {{ background: {NAVY}; color: #FFFFFF; border-color: {NAVY}; }}
.p1-src {{ display: flex; align-items: center; gap: 8px; }}
.p1-title {{ font-weight: 500; display: flex; align-items: center; gap: 8px; }}
.p1-chips {{ display: flex; gap: 6px; flex-wrap: wrap; }}
.p1-chip {{ font-size: .78rem; padding: 2px 8px; border-radius: 999px; background: #FFFFFF; border: 1px solid #D5D9DE; }}
.p1-meta {{ display: flex; align-items: center; gap: 6px; font-size: .8rem; }}
.p1-big {{ font-size: 1.75rem; color: {INK}; font-variant-numeric: tabular-nums; line-height: 1.2; }}
.p1-ico {{ color: {NAVY}; margin-bottom: 8px; }}
.p1-tt {{ font-weight: 500; color: {INK}; margin-bottom: 2px; }}
.p1-cap {{ color: {MUTED}; font-size: .88rem; }}
.p1-band {{ background: #EEF2F7; border-radius: 16px; padding: 24px 28px; margin: 8px 0; }}
.p1-band-h {{ font-size: 1.4rem; font-weight: 500; color: {NAVY}; line-height: 1.3; }}
.p1-mono {{ font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .78rem; margin-top: 8px;
   display: flex; flex-direction: column; gap: 2px; }}
.p1-mono .b {{ color: {GREY}; text-decoration: line-through; }}
.p1-mono .a {{ color: {NAVY}; }}
.p1-good {{ display: flex; gap: 8px; flex-wrap: wrap; }}
.p1-good span {{ display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px;
        background: #F2F5F9; border: 1px solid rgba(31,58,95,.18); color: {NAVY}; font-size: .88rem; }}
.p1-foot {{ color: {MUTED}; font-size: .78rem; margin-top: 16px; }}
</style>"""



with tab_how:
    counts = pipeline_counts()

    def n(key: str) -> int:
        return int(counts.get(key, 0))

    plural = lambda k, word: f"{k} {word}{'s' if k != 1 else ''}"  # noqa: E731
    explained = recon[~recon["explanation"].isin(["Matched", "pending approval", "partially pending approval"])]

    # ---- derived facts used across the three screens
    alias_to_code = dict(zip(aliases["alias"], aliases["partner_code"]))
    rep = reports.assign(partner_code=reports["partner_name"].map(alias_to_code),
                         month=reports["report_month"].map(parse_month),
                         fmt=reports["report_month"].map(month_format))
    spellings = rep.groupby("partner_code")["partner_name"].unique()
    top_code = spellings.map(len).idxmax() if not spellings.empty else None
    top_spellings = list(spellings[top_code]) if top_code is not None else []
    formats = rep.groupby("fmt")["report_month"].first()
    fx_rows = rep[rep["currency"] != "USD"].copy()
    fx_lookup = {(c, pd.to_datetime(m).strftime("%Y-%m")): r for c, m, r in
                 zip(fx["currency"], fx["month"], fx["usd_per_unit"])}
    fx_rows["rate"] = [fx_lookup.get((c, m.strftime("%Y-%m")) if pd.notna(m) else None, float("nan"))
                       for c, m in zip(fx_rows["currency"], fx_rows["month"])]
    fx_rows["usd"] = fx_rows["sales_reported"] * fx_rows["rate"]
    versions = rep.groupby(["partner_name", "month"])["version"].transform("nunique")
    resub_rows = rep[versions > 1].sort_values(["partner_name", "month", "version"])
    max_version = resub_rows.groupby(["partner_name", "month"])["version"].transform("max")
    tax_refund = recon[recon["explanation"].str.contains("tax|refund", case=False, na=False)
                       & ~recon["explanation"].str.contains("pending", case=False, na=False)]
    region_counts = regions["status"].value_counts().to_dict()
    n_complete = region_counts.get("complete", 0)

    # One session_state key drives both the stepper highlight and the content; only callbacks change it.
    step = st.session_state.setdefault("how_step_idx", 0)
    with st.container(horizontal=True, gap="small"):
        for i, name in enumerate(STEPS):
            st.button(f"{i + 1}  {name}", key=f"stepper-{i}", type="primary" if i == step else "secondary",
                      on_click=set_step, args=(i,))
    st.write("")

    st.markdown(P1_CSS, unsafe_allow_html=True)

    # ============ 1 The problem
    if step == 0:
        # ---- hero
        with st.container(key="card-hero"):
            md('<div class="p1-eyebrow">WHY THIS EXISTS</div>'
               '<div class="p1-h1">Less time reconciling. More time deciding.</div>'
               '<div class="p1-sub">Commercial data lives in different systems, owned by different teams, '
               'in different formats.</div>')
        st.write("")

        # ---- before / after
        def sources(color: str) -> str:
            items = [("money", "Bookings"), ("file", "Partner reports"), ("brief", "Agreements")]
            return ('<div class="p1-box" style="flex:0 0 180px">' + "".join(
                f'<div class="p1-src">{ico(I[k], 18, color)}<span>{t}</span></div>' for k, t in items) + '</div>')

        def arrow(color: str) -> str:
            return f'<div class="p1-arrow">{ico(I["arrow"], 18, color)}</div>'

        n_routed = len(routed)
        with st.container(key="card-beforeafter"):
            md('<p class="p1-row-label" style="color:#6B7079">Today</p>'
               '<div class="p1-flow p1-today">' + sources(GREY) + arrow(GREY)
               + '<div class="p1-box" style="flex:2 1 260px"><div class="p1-title">Manual reconciliation</div>'
                 '<div class="p1-chips">' + "".join(f'<span class="p1-chip">{c}</span>'
                                                   for c in ["Names", "Currency", "Versions", "Gaps"])
               + f'</div><div class="p1-meta">{ico(I["clock"], 14, GREY)} Analyst time</div></div>'
               + arrow(GREY)
               + f'<div class="p1-box" style="flex:1 1 160px"><div class="p1-title">{ico(I["help"], 18, GREY)}'
                 'Decision, often on the partner\'s claim</div></div></div>'
               + f'<p class="p1-row-label" style="color:{NAVY};margin-top:20px">With automation</p>'
               '<div class="p1-flow p1-with">' + sources(NAVY) + arrow(NAVY)
               + f'<div class="p1-box p1-strong" style="flex:1 1 160px"><div class="p1-title">'
                 f'{ico(I["flow"], 18, "#FFFFFF")}Business rules, run automatically</div></div>'
               + arrow(NAVY)
               + f'<div class="p1-box" style="flex:1 1 140px"><div class="p1-title">{ico(I["filter"], 18, NAVY)}'
                 f'Exceptions only</div><div class="p1-meta">{plural(n_routed, "item")} in the queue</div></div>'
               + arrow(NAVY)
               + f'<div class="p1-box" style="flex:1 1 160px"><div class="p1-title">{ico(I["check_c"], 18, NAVY)}'
                 'Decision on verified numbers</div></div></div>')
        st.write("")

        # ---- principles
        def tile(col, key: str, icon: str, title: str, line: str, big: str = "") -> None:
            with col, st.container(key=key):
                head = (f'<div class="p1-big">{big}</div>' if big
                        else f'<div class="p1-ico">{ico(I[icon], 22, NAVY)}</div>')
                md(f'{head}<div class="p1-tt">{title}</div><div class="p1-cap">{line}</div>')

        c1, c2, c3 = st.columns(3)
        tile(c1, "card-pr-rules", "book", "Rules written once", "Definitions live in the data model")
        tile(c2, "card-pr-auto", "zap", "Automation over ad hoc", "Analysts focus on the why")
        tile(c3, "card-pr-people", "user", "People own decisions", "Exceptions routed with evidence")

        # ---- use case band
        md('<div class="p1-band"><div class="p1-eyebrow">THE USE CASE: PARTNER INCENTIVES</div>'
           '<div class="p1-band-h">How much do we owe each partner, and can we trust the claim?</div></div>')

        md('<p class="card-title" style="margin-top:8px">Why it matters</p>')
        m1, m2, m3 = st.columns(3)
        tile(m1, "card-wm-over", "", "Overpaying", "Avoided by paying verified sales",
             big=money(regions["overpayment"].sum()))
        tile(m2, "card-wm-disp", "chat", "Disputes", "Slow answers strain partners")
        tile(m3, "card-wm-close", "cal", "Slow close", "Weeks of spreadsheets and email")
        st.write("")

        md('<p class="card-title">Three sources</p>')
        s1, s2, s3 = st.columns(3)
        tile(s1, "card-src-bookings", "", "Bookings", "Owned by the airline", big=f'{n("bookings"):,}')
        tile(s2, "card-src-reports", "", "Partner reports", "Owned by each partner", big=f'{n("report_rows"):,}')
        tile(s3, "card-src-agreements", "", "Agreements &amp; plan", "Owned by the commercial team",
             big=f"{len(agreements)}")
        st.write("")

        # ---- why they don't match, with live before -> after
        canon = partner_names.get(top_code, "")
        raw_name = next((s for s in top_spellings if s != canon), top_spellings[0] if top_spellings else "")
        fxr = fx_rows.dropna(subset=["usd"])
        fxr = fxr.assign(odd=fxr["fmt"] != "YYYY-MM").sort_values("odd", ascending=False)
        fx_ex = fxr.iloc[0] if not fxr.empty else None
        rs = resub_rows.head(0)
        if not resub_rows.empty:
            first = resub_rows.iloc[0]
            rs = resub_rows[(resub_rows["partner_name"] == first["partner_name"])
                            & (resub_rows["month"] == first["month"])]
        tr = tax_refund.sort_values("sales_variance", ascending=False)
        tr_ex = tr.iloc[0] if not tr.empty else None

        def ex(before: str, after: str) -> str:
            return f'<div class="p1-mono"><span class="b">{esc(before)}</span><span class="a">→ {esc(after)}</span></div>'

        md('<p class="card-title">Why they don\'t match</p><p class="card-sub">Live examples from this quarter</p>')
        w = st.columns(4)
        examples = [
            ("card-why-names", "Name spellings", f"{len(top_spellings)} for one partner",
             ex(raw_name, canon) if raw_name else ""),
            ("card-why-formats", "Currency and dates", f"{len(fx_rows)} rows in GBP",
             ex(f"£{fx_ex['sales_reported']:,.0f} · {fx_ex['report_month']}",
                f"${fx_ex['usd']:,.0f} · {fx_ex['month']:%Y-%m}") if fx_ex is not None else ""),
            ("card-why-resub", "Resubmissions", plural(n("resubmissions"), "report"),
             ex(f"v{int(rs['version'].min())} · ${rs[rs['version'] == rs['version'].min()]['sales_reported'].sum():,.0f}",
                f"v{int(rs['version'].max())} kept · ${rs[rs['version'] == rs['version'].max()]['sales_reported'].sum():,.0f}")
             if not rs.empty else ""),
            ("card-why-tax", "Taxes and refunds left in", f"{len(tax_refund)} route-months",
             ex(f"${tr_ex['claim_usd']:,.0f} claimed", f"${tr_ex['sales_usd']:,.0f} verified")
             if tr_ex is not None else ""),
        ]
        for col, (key, title, big, sample) in zip(w, examples):
            with col, st.container(key=key):
                md(f'<div class="eyebrow">{title}</div><div class="src-num">{big}</div>{sample}')
        st.write("")

        md('<p class="card-title">What good looks like</p>'
           '<div class="p1-good">' + "".join(
               f'<span>{ico(I["check"], 14, NAVY)}{t}</span>' for t in
               ["One trusted number per partner", "Every gap explained",
                "Exceptions cleared before payment", "Every decision on record"]) + '</div>')
        step_nav(step)
        md('<div class="p1-foot">Built by Krish Damania using Databricks and AI coding tools. '
           'All data is illustrative.</div>')

    # ============ 2 The logic (the seven rules)
    elif step == 1:
        dupes = query("""
            SELECT b.ticket_number, any_value(p.partner_name) AS partner, min(b.issue_date) AS issued,
                   count(*) AS copies, max(b.base_fare) AS fare
            FROM workspace.aa.bookings b LEFT JOIN workspace.aa.partners p USING (partner_code)
            GROUP BY b.ticket_number HAVING count(*) > 1 ORDER BY fare DESC""")
        q_open = quarantine[quarantine["approved_by"].isna()] if "approved_by" in quarantine else quarantine
        inc = incentives.assign(o=incentives["overpayment"].clip(lower=0)).sort_values("o", ascending=False)
        over = inc[inc["o"] > 1000]
        g = (explained.groupby("explanation")["sales_variance"].agg(["size", "sum"])
             .sort_values("sum", ascending=False))

        def t_dupes():
            md(html_table([("Ticket", ""), ("Partner", ""), ("Issued", ""), ("Copies", "num"), ("Fare", "num")],
                          [[f"{int(r.ticket_number)}", esc(r.partner), esc(r.issued), f"{int(r.copies)}", money(r.fare)]
                           for r in dupes.itertuples()]))

        def t_names():
            rows = []
            for code, names in spellings.items():
                ok = set(aliases[(aliases["partner_code"] == code) & aliases["approved_by"].notna()]["alias"])
                for nm in names:
                    rows.append([esc(nm), esc(partner_names.get(code, code)),
                                 pill("Approved", "green") if nm in ok else pill("Quarantined", "amber")])
            md(html_table([("Name as reported", ""), ("Maps to", ""), ("Status", "")], rows))
            if not q_open.empty:
                st.write("")
                md(html_table([("Quarantined name", ""), ("Month", ""), ("Route", ""), ("Tickets", "num"),
                               ("Sales", "num")],
                              [[esc(r.partner_name), esc(r.report_month), esc(r.route_reported),
                                f"{int(r.tickets_reported):,}", money(r.sales_reported)] for r in q_open.itertuples()]))

        def t_versions():
            md(html_table([("Partner name", ""), ("Month", ""), ("Version", "num"), ("Submitted", ""),
                           ("Sales reported", "num"), ("", "")],
                          [[esc(r.partner_name), esc(r.report_month), f"{int(r.version)}", esc(r.submitted_date),
                            money(r.sales_reported),
                            pill("Counts", "green") if r.version == mv else pill("Superseded", "grey")]
                           for r, mv in zip(resub_rows.itertuples(), max_version)]))

        def t_fx():
            md(html_table([("Partner name", ""), ("Month", ""), ("GBP", "num"), ("Rate", "num"), ("USD", "num")],
                          [[esc(r.partner_name), esc(r.report_month), f"£{r.sales_reported:,.0f}",
                            f"{r.rate:.2f}", money(r.usd)] for r in fx_rows.sort_values("month").itertuples()]))

        def t_recon():
            md(html_table([("Explanation", ""), ("Route-months", "num"), ("Claimed over ours", "num")],
                          [[esc(str(e).rstrip(".")), f"{int(r['size'])}", money(r["sum"])] for e, r in g.iterrows()]))

        def t_incentives():
            md(html_table([("Partner", ""), ("Our incentive", "num"), ("Claimed", "num"), ("Overpayment", "num"),
                           ("Status", "")],
                          [[esc(partner_names.get(r.partner_code, r.partner_code)), money(r.our_incentive),
                            money(r.claimed_incentive), money(r.o), status_pill("partner_code", r.partner_code)]
                           for r in inc.itertuples()]))

        def t_queue():
            md(html_table([("Item", ""), ("Partner", ""), ("Region", ""), ("At stake", "num"), ("", "")],
                          [[pill(str(r.item_type).capitalize(), TYPE_TONE.get(r.item_type, "grey")),
                            esc(partner_names.get(r.partner_code, r.partner_code)),
                            esc(region_names.get(r.region_id, r.region_id)), money(r.at_stake),
                            pill("Decided", "grey") if r.item_id in latest_decision else pill("Open", "amber")]
                           for r in routed.itertuples()]))
            st.caption("Decide these in the Approvals tab")

        design = [
            ("Deduplicate", "Each ticket number counts once, however many times it appears in bookings.",
             plural(n("dup_tickets"), "duplicate ticket"), f"{money(counts.get('dup_fare', 0))} not double-counted",
             t_dupes),
            ("Standardize names", "Every spelling maps to one partner. A spelling no manager has approved is "
             "quarantined, not counted.",
             f"{plural(n('aliases_quarantined'), 'unapproved name')} · {n('quarantined_rows')} reports",
             f"{money(pending_total)} held for approval", t_names),
            ("Latest version only", "When a partner resubmits a month, only the newest version counts.",
             f"{plural(n('resubmissions'), 'resubmission')} · {n('superseded_rows')} rows superseded",
             f"{money(counts.get('superseded_overstatement', 0))} overstatement avoided", t_versions),
            ("Convert currency", "Non-USD reports convert to USD at the rate for the report month.",
             f"{len(fx_rows)} GBP rows", f"{money(fx_rows['usd'].sum())} in USD", t_fx),
            ("Reconcile", "Compare our sales with each claim by route and month, and explain every gap.",
             f"{len(explained)} explained gaps · {plural(g.shape[0], 'reason')}",
             f"{money(explained['sales_variance'].sum())} claimed over ours", t_recon),
            ("Incentives", "Tier rate × verified sales, plus a 1% stretch bonus at 110% of target, capped.",
             plural(len(over), "overpayment"), f"{money(over['o'].sum())} not paid out", t_incentives),
            ("Route to a person", "Anything the rules can't settle goes to the region manager with the evidence.",
             f"{plural(len(routed), 'item')} routed · {len(open_items)} open",
             f"{money(routed['at_stake'].sum())} at stake", t_queue),
        ]

        with st.container(key="card-design"):
            md('<p class="card-title">Seven rules, applied in order</p>'
               '<p class="card-sub">Counts and dollar impact are queried live</p>'
               '<div class="step-row head"><span>Step</span><span>The rule we wrote</span>'
               '<span class="step-caught">Caught</span></div>')
            for i, (name, rule, caught, impact, table) in enumerate(design, 1):
                md(f'<div class="step-row"><span class="step-name">{i}. {esc(name)}</span>'
                   f'<span class="step-rule">{esc(rule)}</span>'
                   f'<span class="step-caught"><span class="big">{esc(caught)}</span><br>'
                   f'<span class="sub">{esc(impact)}</span></span></div>')
                with st.expander("See the rows"):
                    table()

        st.write("")
        with st.container(key="card-band"):
            md('<div class="band">'
               '<div class="layer">Raw<span>bookings, partner reports</span></div><div class="arrow">→</div>'
               '<div class="layer">Clean<span>names, versions, FX, duplicates</span></div><div class="arrow">→</div>'
               '<div class="layer">Gold tables<span>reconciliation, incentives, queue</span></div>'
               '<div class="arrow">→</div>'
               '<div class="layer">App<span>decisions and briefs</span></div></div>')
            st.caption("Databricks Unity Catalog + SQL · Streamlit app · decisions written back to Delta tables")
            with st.expander("Certified rules"):
                md('<ul class="rules">'
                   "<li>Sales = base fare net of refunds, excluding taxes, in USD</li>"
                   "<li>Each ticket is counted once</li>"
                   "<li>Only the latest version of a partner report counts</li>"
                   "<li>FX is converted at the rate for the report month</li>"
                   "<li>Plan = the latest approved plan version</li>"
                   "<li>Incentive = tier rate × sales, plus a 1% stretch bonus at 110% of target, capped</li>"
                   "<li>New-account bonus only if the account hasn't booked with us in 5 years</li>"
                   "</ul>")
        step_nav(step)

    # ============ 3 How it runs (loop, one-click change, roles, outcomes)
    else:
        n_open, n_await = len(open_items), len(awaiting_items)
        current = "decides" if n_open else "records" if n_await else "runs"

        st.markdown(f"""<style>
[class*="st-key-card-stage-"][class*="-now"] {{ background: {NAVY} !important; border-color: {NAVY} !important; }}
[class*="st-key-card-stage-"][class*="-now"] .p1-tt, [class*="st-key-card-stage-"][class*="-now"] .p1-cap,
[class*="st-key-card-stage-"][class*="-now"] .p1-live, [class*="st-key-card-stage-"][class*="-now"] .p1-ico,
[class*="st-key-card-stage-"][class*="-now"] button p {{ color: #FFFFFF !important; }}
.p1-step {{ font-size: .72rem; letter-spacing: .08em; color: {MUTED}; font-weight: 500; }}
[class*="st-key-card-stage-"][class*="-now"] .p1-step {{ color: #C9D3E0; }}
.p1-live {{ color: {INK}; font-size: .85rem; margin-top: 8px; font-variant-numeric: tabular-nums; }}
.p1-loop-arrow {{ height: 100%; display: flex; align-items: center; justify-content: center; color: {NAVY_LIGHT}; }}
/* Equal-height step cards, content at the top */
.st-key-loop-row [data-testid="stHorizontalBlock"] {{ align-items: stretch !important; }}
.st-key-loop-row [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {{ height: 100%; justify-content: center; }}
.st-key-loop-row [class*="st-key-card-stage-"] {{ height: 100%; justify-content: flex-start; }}
/* Return connector: same 7 tracks and gaps as the card row, drawn with CSS borders */
/* Streamlit sizes each column as weight/total of the row minus an equal share of the gaps; mirror that exactly */
.p1-return {{ --g: 1rem; --k: calc(100% / 4.42 - var(--g) * 6 / 7); --a: calc(14% / 4.42 - var(--g) * 6 / 7);
             display: grid; grid-template-columns: var(--k) var(--g) var(--a) var(--g) var(--k) var(--g) var(--a) var(--g) var(--k) var(--g) var(--a) var(--g) var(--k);
             --c: {NAVY_LIGHT}; height: 44px; margin-top: -1rem; margin-bottom: 14px; }}
.p1-return > div {{ border-bottom: 1.5px dashed var(--c); }}
.p1-return .up {{ grid-column: 1; margin-left: calc(50% - .75px); border-left: 1.5px dashed var(--c); position: relative; }}
.p1-return .mid {{ grid-column: 2 / 13; position: relative; }}
.p1-return .down {{ grid-column: 13; margin-right: calc(50% - .75px); border-right: 1.5px dashed var(--c); }}
.p1-return .up::before {{ content: ""; position: absolute; left: -6.75px; top: -3px; width: 0; height: 0;
                         border-left: 6px solid transparent; border-right: 6px solid transparent;
                         border-bottom: 8px solid var(--c); }}
.p1-return .mid span {{ position: absolute; left: 50%; bottom: 0; transform: translate(-50%, 50%); background: #F7F8FA;
                       padding: 0 10px; color: {MUTED}; font-size: .78rem; line-height: 1.4; white-space: nowrap; }}
@media (max-width: 640px) {{ .p1-return {{ display: none; }} }}
.p1-cmp {{ max-width: 760px; display: grid; grid-template-columns: 1.2fr 1fr 24px 1fr; align-items: center; row-gap: 12px;
           column-gap: 12px; font-size: .92rem; }}
.p1-cmp .h {{ color: {MUTED}; font-size: .78rem; }}
.p1-cmp .k {{ color: {MUTED}; }}
.p1-cmp .bv {{ color: {GREY}; font-variant-numeric: tabular-nums; }}
.p1-cmp .av {{ color: {NAVY}; font-weight: 500; font-variant-numeric: tabular-nums; }}
.p1-tag {{ display: inline-block; font-size: .75rem; padding: 2px 8px; border-radius: 999px; background: #E6EBF2;
          color: {NAVY}; font-weight: 500; margin-bottom: 8px; }}
</style>""", unsafe_allow_html=True)

        # ---- hero
        with st.container(key="card-hero3"):
            md('<div class="p1-eyebrow">HOW IT RUNS</div>'
               '<div class="p1-h1">One click to decide. Every decision on record.</div>'
               '<div class="p1-sub">People decide the exceptions. The pipeline does the rest.</div>')
        st.write("")

        # ---- the loop
        def go_approvals() -> None:
            st.session_state["main_tab"] = "Approvals"

        def stage(col, key: str, num: int, icon: str, title: str, sub: str, live: str) -> None:
            with col, st.container(key=f"card-stage-{key}{'-now' if key == current else ''}"):
                md(f'<div class="p1-ico">{ico(I[icon], 22, "currentColor")}</div>'
                   f'<div class="p1-step">STEP {num}{" · NOW" if key == current else ""}</div>'
                   f'<div class="p1-tt">{title}</div><div class="p1-cap">{sub}</div>'
                   f'<div class="p1-live">{live}</div>')
                if key == "decides":
                    st.button("Go to Approvals →", key="go-approvals", type="tertiary", on_click=go_approvals)

        loop_row = st.container(key="loop-row")
        cols = loop_row.columns([1, .14, 1, .14, 1, .14, 1], gap="small")
        flags = " ".join(pill(f"{c} {label}", tone) for c, label, tone in [
            (region_counts.get("on hold", 0), "on hold", "amber"),
            (region_counts.get("awaiting rerun", 0), "awaiting", "navy"),
            (n_complete, "complete", "green")] if c) or "No regions flagged"
        stage(cols[0], "runs", 1, "play", "Runs", "Rules applied",
              f"{n('report_rows'):,} report rows · {n('bookings'):,} bookings")
        stage(cols[2], "flags", 2, "flag", "Flags", "Statuses assigned", flags)
        stage(cols[4], "decides", 3, "user", "Decides", "Manager clears exceptions", plural(n_open, "open item"))
        stage(cols[6], "records", 4, "log", "Records", "Logged and rerun",
              f"{plural(len(decisions), 'decision')} logged<br>Last run {fmt_ts(last_run).replace(', 2026', '')}")
        for c in (cols[1], cols[3], cols[5]):
            with c:
                md(f'<div class="p1-loop-arrow">{ico(I["arrow"], 20, NAVY_LIGHT)}</div>')
        # Dashed return connector: down from Step 4, under the row, up into Step 1 (arrowhead fixed-size).
        with loop_row:
            md('<div class="p1-return"><div class="up"></div><div class="mid"><span>next run</span></div>'
               '<div class="down"></div></div>')

        # ---- what one click changes
        def label_for(n_items: int, item_type) -> tuple[str, str]:
            if n_items >= 2:
                return "on hold", f"On hold · {n_items} to decide"
            if n_items == 1:
                return "on hold", f"On hold · {REASON.get(item_type, 'to decide')}"
            return "complete", "Complete"

        snaps = runs.copy()
        snaps["run_at"] = pd.to_datetime(snaps["run_at"], utc=True)
        snaps = snaps.sort_values("run_at")
        has_snap = snaps[snaps["region_status"].notna()] if "region_status" in snaps else snaps.head(0)

        def snap_region(row, region_id) -> tuple[str, str]:
            info = json.loads(row["region_status"]).get(str(region_id), {"n": 0, "t": None})
            return label_for(int(info.get("n") or 0), info.get("t"))

        alias_rows = routed[routed["item_type"] == "alias approval"]
        alias_dec = decisions[decisions["item_id"].str.startswith("alias-")] if not decisions.empty else decisions
        mode, target = None, None
        if not alias_rows.empty and alias_rows.iloc[0]["item_id"] not in latest_decision:
            mode, target = "preview", alias_rows.iloc[0]
        elif not alias_rows.empty:
            mode, target = "awaiting", alias_rows.iloc[0]
        elif not alias_dec.empty:
            d = alias_dec.sort_values("decided_at").iloc[-1]
            before = has_snap[has_snap["run_at"] < d["decided_at"]]
            after = has_snap[has_snap["run_at"] > d["decided_at"]]
            if not before.empty and not after.empty:
                mode, target = "changed", (d, before.iloc[-1], after.iloc[0])
        if mode is None and not open_items.empty:
            mode, target = "preview", open_items.iloc[0]

        with st.container(key="card-oneclick"):
            md('<p class="card-title">What one click changes</p>')
            if mode is None:
                md('<p class="card-sub">No exceptions open</p>')
            else:
                if mode == "changed":
                    d, b, a = target
                    code = aliases.set_index("alias")["partner_code"].get(
                        alias_from_details(str(d.get("note") or "")) or "", None)
                    code = code or next((c for al, c in zip(aliases["alias"], aliases["partner_code"])
                                         if "alias-" + re.sub(r"[^A-Za-z0-9]+", "-", str(al)) == d["item_id"]), None)
                    region_id = partners.set_index("partner_code")["region_id"].get(code)
                    tag = "What changed"
                    head = f"{decision_label(d['item_id'])} · {partner_names.get(code, '')}"
                    bk, bl = snap_region(b, region_id)
                    ak, al_ = snap_region(a, region_id)
                    rows = [("Sales pending approval", money(b["pending_sales"]), money(a["pending_sales"])),
                            (f"{region_names.get(region_id, 'Region')} status", pill(bl, STATUS_TONE[bk]),
                             pill(al_, STATUS_TONE[ak])),
                            ("Items in queue", f"{int(b['queue_items'])}", f"{int(a['queue_items'])}"),
                            ("Overpayment avoided", money(b["overpayment"]), money(a["overpayment"]))]
                    note = f"Run before vs first run after the decision ({fmt_ts(a['run_at'])})"
                else:
                    item = target
                    rid, pcode = item["region_id"], item["partner_code"]
                    rec_label = ACTIONS.get(item["item_type"], DEFAULT_ACTIONS)[0][0]
                    tag = "Preview: if approved" if mode == "preview" else "Decided · awaiting rerun"
                    head = f"{rec_label} · {partner_names.get(pcode, pcode)}"
                    others = open_items[(open_items["region_id"] == rid) & (open_items["item_id"] != item["item_id"])]
                    pk, pl = label_for(len(others), others["item_type"].iloc[0] if len(others) else None)
                    is_alias = item["item_type"] == "alias approval"
                    cur_pending = summary["pending_sales"].sum()
                    rows = [("Sales pending approval", money(cur_pending),
                             money(cur_pending - (item["at_stake"] if is_alias else 0))),
                            (f"{region_names.get(rid, rid)} status", status_pill("region_id", rid), pill(pl, STATUS_TONE[pk])),
                            ("Items in queue", f"{n_open}", f"{max(n_open - (mode == 'preview'), 0)}"),
                            ("Overpayment avoided", money(regions['overpayment'].sum()),
                             "Recalculated on rerun" if is_alias else money(regions['overpayment'].sum()))]
                    note = "Projected; the rerun may surface new exceptions"
                md(f'<span class="p1-tag">{tag}</span><div class="p1-tt" style="margin-bottom:12px">{esc(head)}</div>'
                   '<div class="p1-cmp"><span class="h"></span><span class="h">Before</span><span></span>'
                   '<span class="h">After</span>'
                   + "".join(f'<span class="k">{k}</span><span class="bv">{bv}</span>'
                             f'<span>{ico(I["arrow"], 16, NAVY_LIGHT)}</span><span class="av">{av}</span>'
                             for k, bv, av in rows)
                   + f'</div><div class="p1-cap" style="margin-top:12px">{note}</div>')
        st.write("")

        # ---- who does what
        md('<p class="card-title">Who does what</p>')
        r1, r2, r3 = st.columns(3)
        for col, key, icon, title, line, tone_key, ptxt in [
            (r1, "card-role-mgr", "user", "Region manager", "Decides exceptions", "on hold", "On hold"),
            (r2, "card-role-data", "db", "Data team", "Runs the pipeline", "awaiting rerun", "Awaiting rerun"),
            (r3, "card-role-fin", "wallet", "Finance", "Pays complete partners", "complete", "Complete"),
        ]:
            with col, st.container(key=key):
                md(f'<div class="p1-ico">{ico(I[icon], 22, NAVY)}</div><div class="p1-tt">{title}</div>'
                   f'<div class="p1-cap" style="margin-bottom:8px">{line}</div>{pill(ptxt, STATUS_TONE[tone_key])}')
        st.write("")

        # ---- outcomes
        o1, o2, o3 = st.columns(3)
        alias_routed = routed[routed["item_type"] == "alias approval"]
        pending_now = summary["pending_sales"].sum()
        with o1:
            kpi("Overpayment avoided", money(regions["overpayment"].sum()), "Incentive not paid on unverified claims",
                scope="out-")
        with o2:
            kpi("Sales pending one decision", money(pending_now),
                (f"Counts once {plural(len(alias_routed), 'name')} {'is' if len(alias_routed) == 1 else 'are'} approved")
                if pending_now >= 1 else "Nothing pending", scope="out-")
        with o3:
            kpi("Regions complete", f"{n_complete} of {len(regions)}", "Nothing open, every decision applied",
                scope="out-")
        st.write("")

        # ---- under the hood
        with st.expander("Under the hood"):
            md('<p class="card-title">Decision log</p>')
            qcodes = dict(zip(queue["item_id"], queue["partner_code"]))
            acodes = {"alias-" + re.sub(r"[^A-Za-z0-9]+", "-", str(a)): c
                      for a, c in zip(aliases["alias"], aliases["partner_code"])}
            if decisions.empty:
                md('<p class="card-sub">No decisions yet</p>')
            else:
                md(html_table([("Item", ""), ("Decision", ""), ("Who", ""), ("When", "")],
                              [[esc(f"{str(r.item_type).capitalize()} · " + partner_names.get(
                                    qcodes.get(r.item_id) or acodes.get(r.item_id), r.item_id)),
                                esc(decision_label(r.item_id)), esc(r.decided_by),
                                esc(fmt_ts(r.decided_at))]
                               for r in decisions.sort_values("decided_at", ascending=False).itertuples()]))
            md('<p class="card-title" style="margin-top:16px">Pipeline runs</p>')
            hist = snaps.sort_values("run_at", ascending=False).head(15)
            dur = hist["duration_s"] if "duration_s" in hist else pd.Series([None] * len(hist), index=hist.index)
            md(html_table([("Run time", ""), ("Triggered by", ""), ("Duration", "num")],
                          [[esc(fmt_ts(r.run_at)), esc(r.run_by),
                            "—" if pd.isna(dsec) else f"{dsec:.0f}s"]
                           for r, dsec in zip(hist.itertuples(), dur)]))
        step_nav(step)
        md('<div class="p1-foot">Built by Krish Damania using Databricks and AI coding tools. '
           'All data is illustrative.</div>')
