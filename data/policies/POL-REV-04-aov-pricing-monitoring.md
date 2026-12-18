# POL-REV-04: GMV, Order Volume & AOV Variance Investigation

**Policy ID:** POL-REV-04  
**Effective Date:** 2018-04-01  
**Owner:** Revenue Operations (RevOps)

## 1. Revenue Decomposition Standard
Monthly GMV changes must never be attributed solely to order volume. Analysts must decompose GMV (`price + freight_value`) into:
1. **Order Volume Effect** (`delta_orders * baseline_aov`)
2. **Average Order Value (AOV) Mix Effect** (category mix shift toward lower-ticket items or reduced items per order)
3. **Cancellation / Unavailability Drag** (`order_status IN ('canceled', 'unavailable')`)

## 2. Investigation Trigger
Any month-over-month GMV decline exceeding **3.0%** despite stable or growing order counts triggers a mandatory **Category Mix & Pricing Driver Investigation** (`POL-REV-04`).
