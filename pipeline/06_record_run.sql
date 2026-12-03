-- Record the run plus a snapshot of the headline KPIs, so the app can show real before/after values.
-- region_status: {region_id: {"n": open items, "t": item type when exactly one}}; nothing is awaiting rerun right after a run.
INSERT INTO workspace.aa.pipeline_runs (run_at, run_by, duration_s, pending_sales, queue_items, overpayment, region_status)
WITH open_items AS (
  SELECT q.region_id, q.item_type
  FROM workspace.aa.approval_queue q
  LEFT ANTI JOIN workspace.aa.decision_log d ON CAST(q.item_id AS STRING) = d.item_id
  WHERE q.status = 'open'
),
by_region AS (
  SELECT r.region_id, COUNT(o.item_type) AS n, CASE WHEN COUNT(o.item_type) = 1 THEN MAX(o.item_type) END AS t
  FROM workspace.aa.region_summary r LEFT JOIN open_items o ON o.region_id = r.region_id
  GROUP BY r.region_id
)
SELECT current_timestamp(), :run_by, CAST(:duration_s AS DOUBLE),
       (SELECT COALESCE(SUM(pending_sales), 0) FROM workspace.aa.partner_quarter_summary),
       (SELECT CAST(COUNT(*) AS INT) FROM open_items),
       (SELECT COALESCE(SUM(GREATEST(total_overpayment, 0)), 0) FROM workspace.aa.region_summary),
       (SELECT to_json(map_from_entries(collect_list(struct(region_id, named_struct('n', n, 't', t))))) FROM by_region)
