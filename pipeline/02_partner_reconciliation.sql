-- Canvas nodes: bookings -> Remove duplicate rows -> Add origin/destination metro code -> Add route and sales columns
--   -> Our sales by partner route month
-- partner reports -> Standardize report month -> Match partner alias -> Keep approved partners
--   -> Rank and Keep latest Version -> Clean and split route -> Map origin/destination airport code
--   -> Map origin/destination city name -> Resolve metro route -> Aggregate -> Join FX rates -> Convert sales to USD
-- -> Reconcile ours vs partner -> Check quarantine reason -> Label reconciliation rows
-- -> Error Matching Engine -> Error Matching Case Statement -> Reconciliation output
INSERT OVERWRITE workspace.aa.partner_reconciliation
WITH city_map AS (
  SELECT * FROM VALUES
    ('Dallas', 'DFW'), ('New York', 'NYC'), ('Los Angeles', 'LAX'), ('Cancun', 'CUN'),
    ('Miami', 'MIA'), ('NYC', 'NYC'), ('LON', 'LON') AS t(name, metro)
),
-- our side
bookings AS (SELECT DISTINCT * FROM workspace.aa.bookings),
ours_rows AS (
  SELECT b.*, lo.metro_code AS origin_metro, ld.metro_code AS dest_metro
  FROM bookings b
  LEFT JOIN workspace.aa.location_map lo ON UPPER(TRIM(b.origin)) = UPPER(TRIM(lo.airport_code))
  LEFT JOIN workspace.aa.location_map ld ON UPPER(TRIM(b.destination)) = UPPER(TRIM(ld.airport_code))
),
ours_prep AS (
  SELECT *,
    CONCAT(origin_metro, '-', dest_metro) AS metro_route,
    CASE WHEN ticket_status = 'Refunded' THEN 0 ELSE base_fare END AS sales_usd,
    DATE_FORMAT(issue_date, 'yyyy-MM') AS month,
    CASE WHEN ticket_status = 'Refunded' THEN base_fare ELSE 0 END AS refund_usd
  FROM ours_rows
),
ours AS (
  SELECT partner_code, metro_route, month,
    SUM(sales_usd) AS sales_usd,
    COUNT(ticket_number) AS tickets,
    SUM(refund_usd) AS refunds,
    SUM(taxes_fees) AS taxes,
    SUM(CASE WHEN issue_date >= DATE_SUB(LAST_DAY(issue_date), 2) THEN sales_usd ELSE 0 END) AS late_sales
  FROM ours_prep
  GROUP BY partner_code, metro_route, month
),
-- partner side
std AS (
  SELECT
    CASE
      WHEN report_month RLIKE '^[0-9]{4}-[0-9]{2}$' THEN report_month
      WHEN report_month RLIKE '^[0-9]{2}/[0-9]{4}$' THEN CONCAT(SPLIT(report_month, '/')[1], '-', SPLIT(report_month, '/')[0])
      WHEN report_month RLIKE '^[A-Za-z]{3}-[0-9]{4}$' THEN DATE_FORMAT(TO_DATE(report_month, 'LLL-yyyy'), 'yyyy-MM')
      ELSE report_month
    END AS report_month,
    partner_name, route_reported, tickets_reported, sales_reported, currency, version
  FROM workspace.aa.partner_sales_reports
),
approved AS (
  SELECT s.*, m.partner_code
  FROM std s
  JOIN workspace.aa.partner_alias_map m ON UPPER(TRIM(s.partner_name)) = UPPER(TRIM(m.alias))
  WHERE m.approved_by IS NOT NULL
),
latest AS (
  SELECT * FROM (
    SELECT *, RANK() OVER (PARTITION BY partner_code, route_reported, report_month ORDER BY version DESC) AS rnk
    FROM approved
  ) WHERE rnk = 1
),
split AS (
  SELECT *,
    TRIM(SPLIT(REGEXP_REPLACE(route_reported, '[–/]', '-'), '-')[0]) AS origin_part,
    TRIM(SPLIT(REGEXP_REPLACE(route_reported, '[–/]', '-'), '-')[1]) AS dest_part
  FROM latest
),
resolved AS (
  SELECT s.*,
    CONCAT(COALESCE(lo.metro_code, c1.metro), '-', COALESCE(ld.metro_code, c2.metro)) AS metro_route
  FROM split s
  LEFT JOIN workspace.aa.location_map lo ON UPPER(TRIM(s.origin_part)) = UPPER(TRIM(lo.airport_code))
  LEFT JOIN workspace.aa.location_map ld ON UPPER(TRIM(s.dest_part)) = UPPER(TRIM(ld.airport_code))
  LEFT JOIN city_map c1 ON UPPER(TRIM(s.origin_part)) = UPPER(TRIM(c1.name))
  LEFT JOIN city_map c2 ON UPPER(TRIM(s.dest_part)) = UPPER(TRIM(c2.name))
),
partner_agg AS (
  SELECT partner_code, metro_route, report_month, currency,
    SUM(sales_reported) AS sales, SUM(tickets_reported) AS tickets
  FROM resolved
  GROUP BY partner_code, metro_route, report_month, currency
),
partner_usd AS (
  SELECT a.*, ROUND(a.sales * COALESCE(f.usd_per_unit, 1), 2) AS sales_usd
  FROM partner_agg a
  LEFT JOIN workspace.aa.fx_rates f
    ON UPPER(TRIM(a.currency)) = UPPER(TRIM(f.currency)) AND UPPER(TRIM(a.report_month)) = f.month
),
-- quarantined report keys
q_parts AS (
  SELECT partner_code, report_month,
    TRIM(SPLIT(REGEXP_REPLACE(route_reported, '[–/]', '-'), '-')[0]) AS opart,
    TRIM(SPLIT(REGEXP_REPLACE(route_reported, '[–/]', '-'), '-')[1]) AS dpart
  FROM workspace.aa.partner_sales_quarantine
),
q_keys AS (
  SELECT DISTINCT p.partner_code,
    CONCAT(COALESCE(o.metro_code, c1.metro), '-', COALESCE(d.metro_code, c2.metro)) AS metro_route,
    p.report_month
  FROM q_parts p
  LEFT JOIN workspace.aa.location_map o ON UPPER(TRIM(p.opart)) = UPPER(TRIM(o.airport_code))
  LEFT JOIN workspace.aa.location_map d ON UPPER(TRIM(p.dpart)) = UPPER(TRIM(d.airport_code))
  LEFT JOIN city_map c1 ON UPPER(TRIM(p.opart)) = UPPER(TRIM(c1.name))
  LEFT JOIN city_map c2 ON UPPER(TRIM(p.dpart)) = UPPER(TRIM(c2.name))
),
-- reconcile
joined AS (
  SELECT o.partner_code, o.metro_route, o.month, o.sales_usd, o.tickets, o.refunds, o.taxes, o.late_sales,
    p.sales_usd AS claim_usd, p.tickets AS partner_tickets
  FROM ours o
  FULL JOIN partner_usd p
    ON o.partner_code = p.partner_code
   AND UPPER(TRIM(o.metro_route)) = UPPER(TRIM(p.metro_route))
   AND UPPER(TRIM(o.month)) = UPPER(TRIM(p.report_month))
),
with_q AS (
  SELECT j.*, k.report_month AS quarantined
  FROM joined j
  LEFT JOIN q_keys k
    ON j.partner_code = k.partner_code
   AND UPPER(TRIM(j.metro_route)) = UPPER(TRIM(k.metro_route))
   AND UPPER(TRIM(j.month)) = UPPER(TRIM(k.report_month))
),
labeled AS (
  SELECT *,
    CASE
      WHEN sales_usd IS NOT NULL AND claim_usd IS NOT NULL AND quarantined IS NOT NULL THEN 'partially pending approval'
      WHEN sales_usd IS NOT NULL AND claim_usd IS NOT NULL THEN 'reported'
      WHEN quarantined IS NOT NULL THEN 'pending approval'
      WHEN sales_usd IS NOT NULL THEN 'partner didn''t report'
      ELSE 'no bookings on our side'
    END AS status
  FROM with_q
),
labeled2 AS (
  SELECT *,
    CASE WHEN status IN ('pending approval', 'partially pending approval') THEN NULL ELSE ROUND(claim_usd - sales_usd, 2) END AS sales_variance,
    CASE WHEN status IN ('pending approval', 'partially pending approval') THEN NULL ELSE partner_tickets - tickets END AS ticket_variance,
    status NOT IN ('pending approval', 'partially pending approval') AS counts_toward_incentive,
    sales_usd AS recipe_a,
    sales_usd + refunds AS recipe_b,
    sales_usd + taxes AS recipe_c,
    sales_usd + taxes + refunds AS recipe_d,
    sales_usd - late_sales AS recipe_e
  FROM labeled
)
SELECT *,
  CASE
    WHEN status <> 'reported' THEN status
    WHEN ABS(claim_usd - recipe_a) / recipe_a <= 0.01 THEN 'Matched'
    WHEN ABS(claim_usd - recipe_b) / recipe_b <= 0.01 THEN 'Refunds not removed'
    WHEN ABS(claim_usd - recipe_c) / recipe_c <= 0.01 THEN 'Taxes included'
    WHEN ABS(claim_usd - recipe_d) / recipe_d <= 0.01 THEN 'Taxes and refunds included'
    WHEN claim_usd < recipe_a AND ABS(claim_usd - recipe_e) / recipe_e <= 0.01 THEN 'Timing: late tickets not yet reported.'
    ELSE 'Unexplained'
  END AS explanation
FROM labeled2
