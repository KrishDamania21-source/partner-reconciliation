-- Canvas nodes: Standardize report month -> Match partner alias -> Keep approved partners
--               -> Collect quarantined rows -> Quarantine output
-- Reports whose partner name is unapproved (or not in the alias map at all) are held here.
INSERT OVERWRITE workspace.aa.partner_sales_quarantine
WITH std AS (
  SELECT
    CASE
      WHEN report_month RLIKE '^[0-9]{4}-[0-9]{2}$' THEN report_month
      WHEN report_month RLIKE '^[0-9]{2}/[0-9]{4}$' THEN CONCAT(SPLIT(report_month, '/')[1], '-', SPLIT(report_month, '/')[0])
      WHEN report_month RLIKE '^[A-Za-z]{3}-[0-9]{4}$' THEN DATE_FORMAT(TO_DATE(report_month, 'LLL-yyyy'), 'yyyy-MM')
      ELSE report_month
    END AS report_month,
    partner_name, partner_ref, route_reported, carrier, cabin_reported, tickets_reported,
    sales_reported, currency, refunds_netted, submitted_date, version
  FROM workspace.aa.partner_sales_reports
),
matched AS (
  SELECT s.*, m.alias, m.partner_code, m.approved_by, m.approved_date
  FROM std s
  JOIN workspace.aa.partner_alias_map m ON UPPER(TRIM(s.partner_name)) = UPPER(TRIM(m.alias))
),
unmatched AS (
  SELECT s.*
  FROM std s
  LEFT ANTI JOIN workspace.aa.partner_alias_map m ON UPPER(TRIM(s.partner_name)) = UPPER(TRIM(m.alias))
)
SELECT * FROM matched WHERE NOT COALESCE(approved_by IS NOT NULL, false)
UNION ALL
SELECT *, CAST(NULL AS STRING), CAST(NULL AS BIGINT), CAST(NULL AS STRING), CAST(NULL AS DATE) FROM unmatched
