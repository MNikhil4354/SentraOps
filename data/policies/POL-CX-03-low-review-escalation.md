# POL-CX-03: Customer Dissatisfaction & Low-Review Remediation

**Policy ID:** POL-CX-03  
**Effective Date:** 2018-03-01  
**Owner:** Customer Experience Operations

## 1. Trigger Conditions
Customer review scores of **1 or 2 stars** combined with delivery delays (`order_delivered_customer_date > order_estimated_delivery_date`) or missing/damaged item complaints require root-cause clustering before bulk outreach.

## 2. Retention & Compensation Authority
- **Automated Draft Only:** SentraOps may draft personalized apologies or recovery tasks, but **cannot send customer emails or issue vouchers autonomously**.
- **Approval Gate:** Any customer goodwill voucher or freight refund requires explicit human approval bound to the exact recipient list, order IDs, and BRL amount.
- **Key Risk Metric:** If `pct_low_score` on late deliveries exceeds **45%**, escalate immediately to Carrier & Seller Operations.
