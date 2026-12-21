import type {
  ApprovalRequestRecord,
  AuditLogRecord,
  DeliveryRiskResponse,
  HealthResponse,
  InvestigationDetail,
  InvestigationSummaryItem,
  MetricsOverview,
} from "../types/nexusiq";

const API_BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

async function requestJson<T>(
  path: string,
  init?: RequestInit,
  timeoutMs?: number
): Promise<T> {
  const controller = new AbortController();
  const timer = timeoutMs ? window.setTimeout(() => controller.abort(), timeoutMs) : null;
  try {
    const resp = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      signal: controller.signal,
    });
    if (!resp.ok) {
      if (resp.status === 429) {
        throw new Error("The public demo is busy or has reached its request limit. Please wait a minute and try again.");
      }
      const body = await resp.json().catch(() => ({}));
      const detail =
        typeof body.detail === "string"
          ? body.detail
          : Array.isArray(body.detail)
            ? body.detail.map((d: { msg?: string }) => d.msg ?? "").filter(Boolean).join("; ")
            : resp.statusText;
      throw new Error(detail || `Request failed with ${resp.status}`);
    }
    return (await resp.json()) as T;
  } finally {
    if (timer !== null) {
      window.clearTimeout(timer);
    }
  }
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", undefined, 5000);
}

export function fetchMetricsOverview(): Promise<MetricsOverview> {
  return requestJson<MetricsOverview>("/metrics/overview");
}

export function fetchInvestigations(): Promise<{
  count: number;
  investigations: InvestigationSummaryItem[];
}> {
  return requestJson("/investigations");
}

export function fetchInvestigationById(id: string): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(`/investigations/${encodeURIComponent(id)}`);
}

export function runInvestigation(question: string): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>("/investigations", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function fetchDeliveryRisk(): Promise<DeliveryRiskResponse> {
  return requestJson<DeliveryRiskResponse>("/predictions/delivery-risk");
}

export function fetchApprovals(): Promise<{
  count: number;
  approvals: ApprovalRequestRecord[];
}> {
  return requestJson("/ops/approvals");
}

export function proposeApproval(payload: {
  investigation_id: string;
  thread_id: string;
  action_type: string;
  target_entity: string;
  parameters: Record<string, unknown>;
}): Promise<ApprovalRequestRecord> {
  return requestJson<ApprovalRequestRecord>("/ops/approvals", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function decideApproval(
  approvalId: string,
  decision: "approve" | "reject",
  role: "ops_manager" | "analyst",
  note: string
): Promise<{ approval: ApprovalRequestRecord; execution: Record<string, unknown> | null }> {
  return requestJson(`/ops/approvals/${encodeURIComponent(approvalId)}/decide`, {
    method: "POST",
    headers: {
      "X-User-Role": role,
      "X-User-Id": role === "ops_manager" ? "ops_manager_1" : "analyst_1",
    },
    body: JSON.stringify({ decision, note }),
  });
}

export function fetchAuditLogs(): Promise<{
  count: number;
  audit_logs: AuditLogRecord[];
}> {
  return requestJson("/ops/audit-logs");
}
