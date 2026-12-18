import {
  Check,
  Copy,
  KeyRound,
  Loader2,
  Lock,
  ScrollText,
  Search,
  ShieldCheck,
  UserCheck,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import type { ApprovalRequestRecord, AuditLogRecord } from "../types/nexusiq";

interface ApprovalCenterViewProps {
  approvals: ApprovalRequestRecord[];
  auditLogs: AuditLogRecord[];
  onDecide: (
    approvalId: string,
    decision: "approve" | "reject",
    role: "ops_manager" | "analyst",
    note: string
  ) => Promise<void>;
}

const PUBLIC_DEMO = import.meta.env.VITE_PUBLIC_DEMO === "true";

const APPROVAL_STATUS_STYLES: Record<
  ApprovalRequestRecord["status"],
  { badge: string; dot: string; label: string }
> = {
  pending: {
    badge: "border-[#f59e0b]/35 bg-[#f59e0b]/10 text-[#f59e0b]",
    dot: "bg-[#f59e0b]",
    label: "Pending",
  },
  approved: {
    badge: "border-[#10b981]/35 bg-[#10b981]/10 text-[#10b981]",
    dot: "bg-[#10b981]",
    label: "Approved",
  },
  executed: {
    badge: "border-[#10b981]/35 bg-[#10b981]/10 text-[#10b981]",
    dot: "bg-[#10b981]",
    label: "Executed",
  },
  rejected: {
    badge: "border-[#f43f5e]/35 bg-[#f43f5e]/10 text-[#f43f5e]",
    dot: "bg-[#f43f5e]",
    label: "Rejected",
  },
  failed: {
    badge: "border-[#f43f5e]/35 bg-[#f43f5e]/10 text-[#f43f5e]",
    dot: "bg-[#f43f5e]",
    label: "Failed",
  },
};

export function ApprovalCenterView({
  approvals,
  auditLogs,
  onDecide,
}: ApprovalCenterViewProps) {
  const [role, setRole] = useState<"ops_manager" | "analyst">("ops_manager");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | ApprovalRequestRecord["status"]>("all");
  const [auditQuery, setAuditQuery] = useState("");

  async function handleAction(id: string, decision: "approve" | "reject") {
    setBusyId(id);
    try {
      await onDecide(id, decision, role, `Reviewed via Approval Center as ${role}`);
    } finally {
      setBusyId(null);
    }
  }

  async function handleCopyHash(approvalId: string, hash: string) {
    try {
      await navigator.clipboard.writeText(hash);
      setCopiedId(approvalId);
      window.setTimeout(() => {
        setCopiedId((current) => (current === approvalId ? null : current));
      }, 1500);
    } catch {
      // Clipboard write unavailable in non-secure contexts
    }
  }

  const pendingCount = approvals.filter((a) => a.status === "pending").length;
  const executedCount = approvals.filter(
    (a) => a.status === "executed" || a.status === "approved"
  ).length;
  const rejectedCount = approvals.filter(
    (a) => a.status === "rejected" || a.status === "failed"
  ).length;

  const filteredApprovals = useMemo(() => {
    if (statusFilter === "all") return approvals;
    return approvals.filter((a) => a.status === statusFilter);
  }, [approvals, statusFilter]);

  const filteredAuditLogs = useMemo(() => {
    const q = auditQuery.trim().toLowerCase();
    if (!q) return auditLogs;
    return auditLogs.filter(
      (log) =>
        log.action.toLowerCase().includes(q) ||
        log.actor.toLowerCase().includes(q) ||
        log.actor_role.toLowerCase().includes(q) ||
        log.resource_id.toLowerCase().includes(q) ||
        (log.parameter_hash ?? "").toLowerCase().includes(q)
    );
  }, [auditLogs, auditQuery]);

  return (
    <div className="space-y-5">
      {/* RBAC Role Switcher & Gate Summary */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#10b981]/30 bg-[#10b981]/10 text-[#10b981]">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold tracking-tight text-[#f4f4f5]">
              Parameter-Bound Human Approval Gate (Phase 8)
            </h3>
            <p className="mt-0.5 text-xs leading-relaxed text-[#a1a1aa]">
              Only <code className="font-mono text-[#f4f4f5]">ops_manager</code> passes backend RBAC;
              every execution verifies canonical SHA-256 hash and idempotency key via{" "}
              <code className="font-mono text-[#0ea5e9]">olist-ops</code> MCP.
            </p>
          </div>
        </div>

        {PUBLIC_DEMO ? (
          <p className="text-xs text-[#a1a1aa]">Read-only reviewer demo. Approval execution is disabled.</p>
        ) : (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div className="flex items-center gap-2 rounded-lg border border-[#27272a] bg-[#09090b] px-3 py-1.5">
            <UserCheck className="h-3.5 w-3.5 text-[#0ea5e9]" />
            <label htmlFor="acting-role-select" className="text-[#a1a1aa]">
              Acting Role:
            </label>
            <select
              id="acting-role-select"
              value={role}
              onChange={(e) => setRole(e.target.value as "ops_manager" | "analyst")}
              className="bg-transparent font-medium text-[#f4f4f5] focus:outline-none"
            >
              <option value="ops_manager" className="bg-[#141416] text-[#f4f4f5]">
                ops_manager (Authorized)
              </option>
              <option value="analyst" className="bg-[#141416] text-[#f4f4f5]">
                analyst (403 Forbidden Test)
              </option>
            </select>
          </div>
        </div>
        )}
      </div>

      {/* Queue Status Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="nexus-card-hover flex items-center justify-between rounded-xl border border-[#27272a] bg-[#141416] px-4 py-3.5">
          <span className="text-xs font-medium text-[#a1a1aa]">Pending Review</span>
          <span className="font-mono text-base font-semibold tabular-nums text-[#f59e0b]">
            {pendingCount}
          </span>
        </div>
        <div className="nexus-card-hover flex items-center justify-between rounded-xl border border-[#27272a] bg-[#141416] px-4 py-3.5">
          <span className="text-xs font-medium text-[#a1a1aa]">Approved / Executed</span>
          <span className="font-mono text-base font-semibold tabular-nums text-[#10b981]">
            {executedCount}
          </span>
        </div>
        <div className="nexus-card-hover flex items-center justify-between rounded-xl border border-[#27272a] bg-[#141416] px-4 py-3.5">
          <span className="text-xs font-medium text-[#a1a1aa]">Rejected / Failed</span>
          <span className="font-mono text-base font-semibold tabular-nums text-[#f43f5e]">
            {rejectedCount}
          </span>
        </div>
      </div>

      {/* Approvals List */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-semibold tracking-tight text-[#f4f4f5]">
            Approval Queue ({filteredApprovals.length}
            {statusFilter !== "all" ? ` of ${approvals.length}` : ""})
          </h3>

          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {(["all", "pending", "executed", "rejected"] as const).map((statusKey) => (
              <button
                key={statusKey}
                type="button"
                onClick={() => setStatusFilter(statusKey)}
                className={`rounded-md border px-2.5 py-1 capitalize ${
                  statusFilter === statusKey
                    ? "border-[#0ea5e9]/40 bg-[#0ea5e9]/15 font-medium text-[#0ea5e9]"
                    : "border-[#27272a] bg-[#09090b] text-[#a1a1aa] hover:text-[#f4f4f5]"
                }`}
              >
                {statusKey}
              </button>
            ))}
          </div>
        </div>

        {approvals.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-6 text-center text-xs text-[#a1a1aa]">
            {PUBLIC_DEMO ? "No demo approval records. Operational writes are disabled." : (
              <>No approval requests yet. Open any investigation recommendation and click{" "}
                <strong className="text-[#f4f4f5]">Propose for Approval</strong>.</>
            )}
          </div>
        ) : filteredApprovals.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-6 text-center text-xs text-[#a1a1aa]">
            No approvals match status "{statusFilter}".
          </div>
        ) : (
          <div className="space-y-3">
            {filteredApprovals.map((item) => {
              const statusStyle = APPROVAL_STATUS_STYLES[item.status];
              const isBusy = busyId === item.approval_id;
              const paramEntries = Object.entries(item.parameters ?? {});

              return (
                <div
                  key={item.approval_id}
                  className="nexus-card-hover rounded-lg border border-[#27272a] bg-[#09090b] p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-[#0ea5e9]">
                          {item.approval_id}
                        </span>
                        <span className="rounded-md border border-[#27272a] bg-[#141416] px-2 py-0.5 font-mono text-[11px] text-[#f4f4f5]">
                          {item.action_type}
                        </span>
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${statusStyle.badge}`}
                        >
                          <span className={`h-1.5 w-1.5 rounded-full ${statusStyle.dot}`} />
                          {statusStyle.label}
                        </span>
                        <span className="font-mono text-[11px] text-[#a1a1aa]">
                          requested by {item.requested_by}
                        </span>
                      </div>

                      <p className="mt-2.5 text-sm font-medium text-[#f4f4f5]">
                        {item.target_entity}
                      </p>

                      {paramEntries.length > 0 && (
                        <div className="mt-2.5 flex flex-wrap gap-2">
                          {paramEntries.map(([key, val]) => (
                            <span
                              key={key}
                              className="rounded-md border border-[#27272a] bg-[#141416] px-2.5 py-1 text-[11px] text-[#d4d4d8]"
                            >
                              <span className="font-mono text-[#a1a1aa]">{key}:</span>{" "}
                              {typeof val === "string" ? val : JSON.stringify(val)}
                            </span>
                          ))}
                        </div>
                      )}

                      <div className="mt-3 space-y-1.5 rounded-md border border-[#27272a]/80 bg-[#141416] px-3 py-2 font-mono text-[11px] text-[#a1a1aa]">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="flex min-w-0 items-center gap-1.5 break-all">
                            <Lock className="h-3 w-3 shrink-0 text-[#0ea5e9]" />
                            <span>SHA-256: {item.parameter_hash}</span>
                          </span>
                          <button
                            type="button"
                            onClick={() =>
                              void handleCopyHash(item.approval_id, item.parameter_hash)
                            }
                            aria-label="Copy SHA-256 parameter hash"
                            className="inline-flex shrink-0 items-center gap-1 rounded border border-[#27272a] bg-[#09090b] px-2 py-0.5 text-[10px] text-[#d4d4d8] hover:border-[#0ea5e9]/40 hover:text-[#0ea5e9]"
                          >
                            {copiedId === item.approval_id ? (
                              <>
                                <Check className="h-3 w-3 text-[#10b981]" />
                                Copied
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" />
                                Copy Hash
                              </>
                            )}
                          </button>
                        </div>
                        <p className="flex items-center gap-1.5 break-all text-[#a1a1aa]">
                          <KeyRound className="h-3 w-3 shrink-0 text-[#a1a1aa]" />
                          <span>Idempotency: {item.idempotency_key}</span>
                        </p>
                      </div>

                      {item.decision_note && (
                        <p className="mt-2.5 text-xs text-[#d4d4d8]">
                          <span className="text-[#a1a1aa]">Decision note: </span>
                          {item.decision_note}
                          {item.approved_by ? ` · by ${item.approved_by}` : ""}
                        </p>
                      )}
                    </div>

                    {!PUBLIC_DEMO && item.status === "pending" && (
                      <div className="flex shrink-0 items-center gap-2">
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleAction(item.approval_id, "approve")}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-[#10b981] px-3 py-1.5 text-xs font-semibold text-[#09090b] hover:bg-[#34d399] disabled:opacity-50"
                        >
                          {isBusy ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Check className="h-3.5 w-3.5" />
                          )}
                          Approve & Execute
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleAction(item.approval_id, "reject")}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-[#f43f5e]/40 bg-[#f43f5e]/10 px-3 py-1.5 text-xs font-medium text-[#f43f5e] hover:bg-[#f43f5e]/20 disabled:opacity-50"
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Immutable Audit Log */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="mb-3.5 flex flex-wrap items-center justify-between gap-3">
          <h3 className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[#f4f4f5]">
            <ScrollText className="h-4 w-4 text-[#0ea5e9]" />
            Append-Only Audit Trail ({filteredAuditLogs.length}
            {auditQuery.trim() ? ` of ${auditLogs.length}` : ""})
          </h3>

          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-[#a1a1aa]" />
            <input
              type="text"
              value={auditQuery}
              onChange={(e) => setAuditQuery(e.target.value)}
              placeholder="Filter actor, action, or ID..."
              aria-label="Filter audit logs"
              className="w-full rounded-lg border border-[#27272a] bg-[#09090b] py-1.5 pr-3 pl-8 text-xs text-[#f4f4f5] placeholder-[#71717a] focus:border-[#0ea5e9] focus:outline-none"
            />
          </div>
        </div>

        {auditLogs.length === 0 ? (
          <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs text-[#a1a1aa]">
            No audit log entries recorded yet.
          </p>
        ) : filteredAuditLogs.length === 0 ? (
          <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs text-[#a1a1aa]">
            No audit entries match "{auditQuery}".
          </p>
        ) : (
          <div className="max-h-80 overflow-auto rounded-lg border border-[#27272a] bg-[#09090b]">
            <table className="w-full min-w-[700px] text-left font-mono text-[11px]">
              <thead className="sticky top-0 border-b border-[#27272a] bg-[#101012] text-[#a1a1aa]">
                <tr>
                  <th className="px-3 py-2 font-medium">#</th>
                  <th className="px-3 py-2 font-medium">Actor</th>
                  <th className="px-3 py-2 font-medium">Action</th>
                  <th className="px-3 py-2 font-medium">Resource</th>
                  <th className="px-3 py-2 font-medium">SHA-256</th>
                  <th className="px-3 py-2 text-right font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#27272a]/70 text-[#d4d4d8]">
                {filteredAuditLogs.map((log) => (
                  <tr key={log.audit_id} className="hover:bg-[#141416]/70">
                    <td className="px-3 py-2 tabular-nums text-[#a1a1aa]">
                      #{log.audit_id}
                    </td>
                    <td className="px-3 py-2">
                      <span className="text-[#f4f4f5]">{log.actor}</span>{" "}
                      <span className="text-[#a1a1aa]">({log.actor_role})</span>
                    </td>
                    <td className="px-3 py-2">
                      <span className="rounded border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 px-1.5 py-0.5 text-[#0ea5e9]">
                        {log.action}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <span className="text-[#a1a1aa]">{log.resource_type}:</span>{" "}
                      <span className="text-[#f4f4f5]">{log.resource_id}</span>
                    </td>
                    <td className="px-3 py-2 text-[#a1a1aa]">
                      {log.parameter_hash
                        ? `${log.parameter_hash.slice(0, 12)}…`
                        : "—"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-[#a1a1aa]">
                      {log.created_at}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
