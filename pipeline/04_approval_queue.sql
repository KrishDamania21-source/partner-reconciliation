-- Canvas nodes: Keep claimed new accounts -> Validate new account claims; Approval queue -> Approval queue output
INSERT OVERWRITE workspace.aa.approval_queue
WITH new_accounts AS (
  SELECT *,
    last_booking_date_before_2026 IS NULL OR last_booking_date_before_2026 < ADD_MONTHS(claim_date, -60) AS new_account_valid
  FROM workspace.aa.account_history
  WHERE claimed_new_by_partner IS NOT NULL
),
alias_items AS (
  SELECT DISTINCT q.partner_name, q.partner_code
  FROM workspace.aa.partner_sales_quarantine q
  WHERE NOT EXISTS (
    SELECT 1 FROM workspace.aa.partner_alias_map m
    WHERE UPPER(TRIM(m.alias)) = UPPER(TRIM(q.partner_name)) AND m.approved_by IS NOT NULL
  )
),
acct_items AS (
  SELECT claimed_new_by_partner AS partner_code, account_id, account_name, last_booking_date_before_2026, claim_date
  FROM new_accounts
  WHERE NOT new_account_valid
),
unverified_items AS (
  SELECT partner_code, metro_route, month, claim_usd
  FROM workspace.aa.partner_reconciliation
  WHERE status = 'unverified claim'
),
overpay_items AS (
  SELECT partner_code, overpayment FROM workspace.aa.partner_incentives WHERE overpayment > 1000
),
pending_sales AS (
  SELECT partner_code, SUM(sales_usd) AS pending_sales_usd
  FROM workspace.aa.partner_reconciliation
  WHERE status IN ('pending approval', 'partially pending approval')
  GROUP BY partner_code
),
all_items AS (
  SELECT CONCAT('alias-', REGEXP_REPLACE(a.partner_name, '[^A-Za-z0-9]+', '-')) AS item_id,
    'alias approval' AS item_type,
    CAST(a.partner_code AS BIGINT) AS partner_code,
    CONCAT('Partner name "', a.partner_name, '" has quarantined reports and no approved alias') AS details,
    ROUND(COALESCE(ps.pending_sales_usd, 0), 2) AS amount_usd
  FROM alias_items a
  LEFT JOIN pending_sales ps ON a.partner_code = ps.partner_code
  UNION ALL
  SELECT CONCAT('newacct-', c.account_id), 'new-account claim', CAST(c.partner_code AS BIGINT),
    CONCAT(c.account_name, ' (', c.account_id, ') claimed as new; last booking ',
           COALESCE(CAST(c.last_booking_date_before_2026 AS STRING), 'none'),
           ' within 5 years of claim on ', CAST(c.claim_date AS STRING)),
    CAST(2000 AS DOUBLE)
  FROM acct_items c
  UNION ALL
  SELECT CONCAT('unverified-', partner_code, '-', metro_route, '-', month), 'unverified claim', CAST(partner_code AS BIGINT),
    CONCAT('Claim of ', CAST(ROUND(claim_usd, 2) AS STRING), ' on ', metro_route, ' for ', month, ' is unverified'),
    claim_usd
  FROM unverified_items
  UNION ALL
  SELECT CONCAT('overpay-', partner_code), 'overpayment review', CAST(partner_code AS BIGINT),
    CONCAT('Incentive overpayment of $', CAST(ROUND(overpayment, 2) AS STRING)), overpayment
  FROM overpay_items
)
SELECT a.item_id, a.item_type, a.partner_code, p.region_id, a.details, ROUND(a.amount_usd, 2) AS amount_usd, 'open' AS status
FROM all_items a
LEFT JOIN workspace.aa.partners p ON a.partner_code = p.partner_code
