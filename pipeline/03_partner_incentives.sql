-- Canvas node: Incentive calc per partner -> Partner incentive output
INSERT OVERWRITE workspace.aa.partner_incentives
WITH rollup AS (
  SELECT partner_code,
    SUM(CASE WHEN counts_toward_incentive THEN sales_usd ELSE 0 END) AS our_sales,
    SUM(CASE WHEN counts_toward_incentive THEN claim_usd ELSE 0 END) AS claimed_sales,
    MAX(CASE WHEN status IN ('pending approval', 'partially pending approval') THEN 1 ELSE 0 END) AS has_pending
  FROM workspace.aa.partner_reconciliation
  GROUP BY partner_code
),
rates AS (
  SELECT r.*, a.tier1_threshold, a.tier2_threshold, a.tier1_rate, a.tier2_rate, a.incentive_cap,
    a.quarterly_target, a.stretch_threshold_pct, a.stretch_bonus_rate,
    CASE WHEN r.our_sales >= a.tier2_threshold THEN a.tier2_rate
         WHEN r.our_sales >= a.tier1_threshold THEN a.tier1_rate ELSE 0 END AS our_tier_rate,
    CASE WHEN r.our_sales >= a.quarterly_target * (1 + a.stretch_threshold_pct) THEN a.stretch_bonus_rate ELSE 0 END AS our_stretch_rate,
    CASE WHEN r.claimed_sales >= a.tier2_threshold THEN a.tier2_rate
         WHEN r.claimed_sales >= a.tier1_threshold THEN a.tier1_rate ELSE 0 END AS claimed_tier_rate,
    CASE WHEN r.claimed_sales >= a.quarterly_target * (1 + a.stretch_threshold_pct) THEN a.stretch_bonus_rate ELSE 0 END AS claimed_stretch_rate
  FROM rollup r
  JOIN workspace.aa.incentive_agreements a ON r.partner_code = a.partner_code
)
SELECT partner_code,
  ROUND(our_sales, 2) AS our_sales,
  ROUND(claimed_sales, 2) AS claimed_sales,
  our_tier_rate, our_stretch_rate, claimed_tier_rate, claimed_stretch_rate,
  ROUND(LEAST(our_sales * (our_tier_rate + our_stretch_rate), incentive_cap), 2) AS our_incentive,
  ROUND(LEAST(claimed_sales * (claimed_tier_rate + claimed_stretch_rate), incentive_cap), 2) AS claimed_incentive,
  ROUND(LEAST(claimed_sales * (claimed_tier_rate + claimed_stretch_rate), incentive_cap)
      - LEAST(our_sales * (our_tier_rate + our_stretch_rate), incentive_cap), 2) AS overpayment,
  CASE WHEN has_pending = 1 THEN 'on hold' ELSE 'final' END AS incentive_status
FROM rates
