-- Canvas node: Region summary Q3 2026 -> Region summary output
INSERT OVERWRITE workspace.aa.region_summary
WITH bookings AS (SELECT DISTINCT * FROM workspace.aa.bookings),
ours_prep AS (
  SELECT partner_code, CASE WHEN ticket_status = 'Refunded' THEN 0 ELSE base_fare END AS sales_usd
  FROM bookings
),
all_our_sales AS (
  SELECT partner_code, SUM(sales_usd) AS all_our_sales FROM ours_prep GROUP BY partner_code
),
plan_q3 AS (
  SELECT region_id, SUM(plan_revenue) AS plan_revenue
  FROM (
    SELECT region_id, plan_month, plan_revenue,
      RANK() OVER (PARTITION BY region_id, plan_month ORDER BY version DESC) AS rnk
    FROM workspace.aa.revenue_plan
    WHERE plan_month BETWEEN '2026-07-01' AND '2026-09-01'
  ) ranked
  WHERE rnk = 1
  GROUP BY region_id
),
new_accounts AS (
  SELECT *,
    last_booking_date_before_2026 IS NULL OR last_booking_date_before_2026 < ADD_MONTHS(claim_date, -60) AS new_account_valid
  FROM workspace.aa.account_history
  WHERE claimed_new_by_partner IS NOT NULL
),
invalid_bonus AS (
  SELECT claimed_new_by_partner AS partner_code, COUNT(*) * 2000 AS invalid_bonus
  FROM new_accounts WHERE NOT new_account_valid GROUP BY claimed_new_by_partner
),
per_partner AS (
  SELECT q.partner_code, q.our_sales, q.claimed_sales, q.overpayment,
    CASE WHEN q.incentive_status = 'on hold' THEN 1 ELSE 0 END AS on_hold,
    COALESCE(b.invalid_bonus, 0) AS invalid_bonus,
    COALESCE(s.all_our_sales, q.our_sales) AS all_our_sales
  FROM workspace.aa.partner_incentives q
  LEFT JOIN invalid_bonus b ON q.partner_code = b.partner_code
  LEFT JOIN all_our_sales s ON q.partner_code = s.partner_code
),
region_agg AS (
  SELECT p.region_id,
    COUNT(*) AS number_of_partners,
    SUM(pp.on_hold) AS partners_on_hold,
    SUM(pp.all_our_sales) AS total_our_sales,
    SUM(pp.claimed_sales) AS total_claimed_sales,
    SUM(pp.claimed_sales) - SUM(pp.our_sales) AS total_variance,
    SUM(GREATEST(pp.overpayment, 0)) + SUM(pp.invalid_bonus) AS total_overpayment
  FROM per_partner pp
  JOIN workspace.aa.partners p ON pp.partner_code = p.partner_code
  GROUP BY p.region_id
)
SELECT r.region_id, r.region_name, r.country_group, r.manager_name,
  COALESCE(a.number_of_partners, 0) AS number_of_partners,
  COALESCE(a.partners_on_hold, 0) AS partners_on_hold,
  ROUND(COALESCE(a.total_our_sales, 0), 2) AS total_our_sales,
  ROUND(COALESCE(a.total_claimed_sales, 0), 2) AS total_claimed_sales,
  ROUND(COALESCE(a.total_variance, 0), 2) AS total_variance,
  ROUND(COALESCE(a.total_overpayment, 0), 2) AS total_overpayment,
  COALESCE(pl.plan_revenue, 0) AS plan_revenue,
  ROUND(COALESCE(a.total_our_sales, 0) - COALESCE(pl.plan_revenue, 0), 2) AS actual_vs_plan
FROM workspace.aa.regions r
LEFT JOIN region_agg a ON r.region_id = a.region_id
LEFT JOIN plan_q3 pl ON r.region_id = pl.region_id
