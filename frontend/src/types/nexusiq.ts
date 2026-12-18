export interface HealthResponse {
  status: string;
  version: string;
  olist_as_of_date?: string;
  database: {
    connected: boolean;
    database?: string;
    pgvector_enabled?: boolean;
  };
}

export interface MonthlyMetric {
  month: string;
  orders: number;
  product_revenue_brl: number;
  freight_brl: number;
  gmv_brl: number;
  aov_brl: number;
}

export interface StateDeliveryMetric {
  customer_state: string;
  delivered_orders: number;
  late_pct: number;
  avg_seller_handoff_days: number;
  avg_carrier_transit_days: number;
  avg_review_score: number;
}

export interface MetricsOverview {
  monthly_trend: MonthlyMetric[];
  delivery_by_state: StateDeliveryMetric[];
}

export interface HypothesisItem {
  statement: string;
  status: "supported" | "partially_supported" | "refuted" | "inconclusive";
  supporting_evidence: string[];
  confidence: number;
}

export interface RecommendationItem {
  title: string;
  action_type: string;
  requires_human_approval: boolean;
  expected_impact: string;
  policy_reference: string;
}

export interface InvestigationReport {
  executive_summary: string;
  root_causes: string[];
  hypotheses: HypothesisItem[];
  estimated_business_impact: string;
  missing_data_and_uncertainties: string[];
  recommendations: RecommendationItem[];
  citations: string[];
}

export interface RevenueDecomposition {
  available: boolean;
  baseline_month?: string;
  target_month?: string;
  baseline_gmv_brl?: number;
  target_gmv_brl?: number;
  delta_gmv_brl?: number;
  delta_gmv_pct?: number;
  baseline_orders?: number;
  target_orders?: number;
  delta_orders?: number;
  baseline_aov_brl?: number;
  target_aov_brl?: number;
  delta_aov_brl?: number;
  volume_effect_brl?: number;
  aov_mix_effect_brl?: number;
  pol_rev_04_triggered?: boolean;
}

export interface WelchTTestResult {
  tested: boolean;
  baseline_n?: number;
  target_n?: number;
  t_statistic?: number;
  p_value?: number;
  statistically_significant_05?: boolean;
}

export interface AnalyticsSummary {
  revenue_decomposition?: RevenueDecomposition;
  welch_order_value_ttest?: WelchTTestResult;
  sla_policy_breaches?: {
    pol_log_02_corridor_breaches: Array<{
      state: string;
      late_pct: number;
      avg_carrier_transit_days: number;
    }>;
    pol_sla_01_handoff_breach_count: number;
  };
}

export interface InvestigationDetail {
  investigation_id: string;
  thread_id: string;
  question: string;
  plan: {
    question_type: string;
    baseline_month: string;
    target_month: string;
    rationale: string;
  };
  analytics_summary: AnalyticsSummary;
  report: InvestigationReport;
  trace_steps: string[];
  created_at?: string;
}

export interface InvestigationSummaryItem {
  investigation_id: string;
  thread_id: string;
  question: string;
  question_type: string;
  status: string;
  created_at: string;
}

export interface DeliveryRiskResponse {
  metrics: {
    model_type: string;
    train_rows: number;
    test_rows: number;
    holdout_base_late_rate_pct: number;
    roc_auc: number;
    pr_auc: number;
    f1_at_0_55: number;
  };
  top_drivers: Array<{
    feature: string;
    coefficient: number;
    direction: "increases_risk" | "reduces_risk";
  }>;
  high_risk_orders: Array<{
    order_id: string;
    purchase_date: string;
    route: string;
    estimated_window_days: number;
    risk_score: number;
    actual_is_late: boolean;
    key_drivers: string[];
  }>;
  daily_anomalies: Array<{
    date: string;
    orders: number;
    avg_order_price_brl: number;
    late_rate_pct: number;
    anomaly_score: number;
  }>;
}

export interface ApprovalRequestRecord {
  approval_id: string;
  investigation_id: string | null;
  thread_id: string | null;
  action_type: string;
  target_entity: string;
  parameters: Record<string, unknown>;
  parameter_hash: string;
  idempotency_key: string;
  status: "pending" | "approved" | "rejected" | "executed" | "failed";
  requested_by: string;
  approved_by: string | null;
  decision_note: string | null;
  execution_result: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditLogRecord {
  audit_id: number;
  actor: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  parameter_hash: string | null;
  details: Record<string, unknown>;
  created_at: string;
}
