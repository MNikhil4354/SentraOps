import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Clock,
  Compass,
  Database,
  FileText,
  GitBranch,
  ShieldAlert,
  Sparkles,
  TrendingDown,
  XCircle,
} from "lucide-react";
import type { HypothesisItem, InvestigationDetail } from "../types/nexusiq";

interface InvestigationReportViewProps {
  investigation: InvestigationDetail;
  onProposeAction?: (rec: {
    title: string;
    action_type: string;
    policy_reference: string;
    expected_impact: string;
  }) => Promise<void>;
  isStaleWhileRunning?: boolean;
}

const STATUS_BADGE: Record<HypothesisItem["status"], string> = {
  supported: "border-[#10b981]/30 bg-[#10b981]/10 text-[#10b981]",
  partially_supported: "border-[#f59e0b]/30 bg-[#f59e0b]/10 text-[#f59e0b]",
  refuted: "border-[#f43f5e]/30 bg-[#f43f5e]/10 text-[#f43f5e]",
  inconclusive: "border-[#27272a] bg-[#09090b] text-[#a1a1aa]",
};

function formatBrl(value: number | undefined): string {
  if (value === undefined) return "N/A";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} BRL`;
}

interface WorkflowNodeInfo {
  id: string;
  label: string;
  icon: typeof Compass;
  executed: boolean;
  detail: string;
}

function stripNodePrefix(step: string): string {
  const colonIdx = step.indexOf(":");
  return colonIdx !== -1 ? step.slice(colonIdx + 1).trim() : step;
}

function buildWorkflowNodes(
  traceSteps: string[],
  hasReportSummary: boolean
): WorkflowNodeInfo[] {
  const planSteps = traceSteps.filter((s) => s.toLowerCase().includes("plan_node"));
  const gatherSteps = traceSteps.filter((s) =>
    s.toLowerCase().includes("gather_evidence_node")
  );
  const statsSteps = traceSteps.filter((s) =>
    s.toLowerCase().includes("statistical_analysis_node")
  );
  const synthSteps = traceSteps.filter(
    (s) =>
      s.toLowerCase().includes("synthesize_node") ||
      s.toLowerCase().includes("follow_up_sql_node")
  );

  const synthExecuted = synthSteps.some((s) =>
    s.toLowerCase().includes("synthesize_node")
  );
  const completedExecuted = Boolean(hasReportSummary && synthExecuted);

  return [
    {
      id: "classification",
      label: "Query Classification",
      icon: Compass,
      executed: planSteps.length > 0,
      detail:
        planSteps.length > 0
          ? planSteps.map(stripNodePrefix).join(" · ")
          : "No plan_node trace recorded",
    },
    {
      id: "evidence",
      label: "Evidence Gathering",
      icon: Database,
      executed: gatherSteps.length > 0,
      detail:
        gatherSteps.length > 0
          ? gatherSteps.map(stripNodePrefix).join(" · ")
          : "No gather_evidence_node trace recorded",
    },
    {
      id: "statistics",
      label: "Statistical Analysis",
      icon: BarChart3,
      executed: statsSteps.length > 0,
      detail:
        statsSteps.length > 0
          ? statsSteps.map(stripNodePrefix).join(" · ")
          : "No statistical_analysis_node trace recorded",
    },
    {
      id: "synthesis",
      label: "Report Synthesis",
      icon: Sparkles,
      executed: synthExecuted,
      detail:
        synthSteps.length > 0
          ? synthSteps.map(stripNodePrefix).join(" · ")
          : "No synthesize_node trace recorded",
    },
    {
      id: "completed",
      label: "Investigation Completed",
      icon: CheckCircle2,
      executed: completedExecuted,
      detail: completedExecuted
        ? "Report finalized"
        : "Final completion not recorded in trace",
    },
  ];
}

export function InvestigationReportView({
  investigation,
  onProposeAction,
  isStaleWhileRunning = false,
}: InvestigationReportViewProps) {
  const { report, analytics_summary: stats, trace_steps: traceSteps, plan } = investigation;
  const rev = stats.revenue_decomposition;
  const ttest = stats.welch_order_value_ttest;
  const workflowNodes = buildWorkflowNodes(traceSteps, Boolean(report.executive_summary));

  const isCityCount = traceSteps.some((step) => step.startsWith("city_count_node:"));
  const isMissingProfitData = traceSteps.some((step) => step.startsWith("missing_profit_data_node:"));
  if (isCityCount || isMissingProfitData) {
    return (
      <div className="space-y-5">
        <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <h2 className="text-base font-semibold text-[#f4f4f5]">{investigation.question}</h2>
          <p className="mt-3 text-sm leading-relaxed text-[#d4d4d8]">{report.executive_summary}</p>
          <p className="mt-4 text-xs text-[#a1a1aa]">
            {isCityCount ? "Source: recorded delivered orders grouped by destination city and state." : "Source: available Olist dataset fields."}
          </p>
          {report.missing_data_and_uncertainties.map((note, index) => (
            <p key={index} className="mt-2 text-xs text-[#a1a1aa]">{note}</p>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`space-y-5 transition-opacity duration-200 ${
        isStaleWhileRunning ? "opacity-55" : "opacity-100"
      }`}
    >
      {/* Executive Summary Banner */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <p className="mb-4 rounded-lg border border-[#f59e0b]/30 bg-[#f59e0b]/10 px-3 py-2 text-xs leading-relaxed text-[#f4f4f5]">
          AI-generated analysis may be inaccurate. Associations do not prove causes; check the evidence before acting. Saved reports reflect the data and model used when they were created.
        </p>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            {isStaleWhileRunning && (
              <span className="inline-flex items-center gap-1 rounded-md border border-[#f59e0b]/35 bg-[#f59e0b]/10 px-2 py-0.5 text-[11px] font-medium text-[#f59e0b]">
                <Clock className="h-3 w-3" />
                Previous Report
              </span>
            )}
            <span className="rounded-md border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 px-2 py-0.5 font-mono text-[11px] font-medium text-[#0ea5e9]">
              {investigation.investigation_id}
            </span>
            <span className="rounded-md border border-[#27272a] bg-[#09090b] px-2 py-0.5 font-mono text-[11px] text-[#d4d4d8]">
              {plan.question_type} ({plan.baseline_month} → {plan.target_month})
            </span>
          </div>
          <span className="font-mono text-[11px] text-[#a1a1aa]">
            thread: {investigation.thread_id}
          </span>
        </div>

        <h2 className="text-base font-semibold tracking-tight text-[#f4f4f5] sm:text-lg">
          {investigation.question}
        </h2>
        <p className="mt-2.5 text-sm leading-relaxed text-[#d4d4d8]">
          {report.executive_summary}
        </p>

        {report.estimated_business_impact && <div className="mt-4 flex items-start gap-2.5 rounded-lg border border-[#f43f5e]/30 bg-[#f43f5e]/10 px-3.5 py-2.5 text-xs text-[#f4f4f5]">
          <TrendingDown className="mt-0.5 h-4 w-4 shrink-0 text-[#f43f5e]" />
          <div>
            <span className="font-semibold text-[#f43f5e]">Estimated Impact: </span>
            <span className="text-[#f4f4f5]">{report.estimated_business_impact}</span>
          </div>
        </div>}
      </div>

      {/* Deterministic Statistical Proof Cards */}
      {plan.question_type === "revenue_variance" && rev?.available && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-4">
            <p className="text-xs font-medium text-[#a1a1aa]">Net GMV Change</p>
            <p className="mt-1.5 text-lg font-semibold tabular-nums text-[#f43f5e]">
              {formatBrl(rev.delta_gmv_brl)}
            </p>
            <p className="mt-0.5 text-xs tabular-nums text-[#a1a1aa]">
              {rev.delta_gmv_pct}% MoM
            </p>
          </div>

          <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-4">
            <p className="text-xs font-medium text-[#a1a1aa]">Order Volume Effect</p>
            <p className="mt-1.5 text-lg font-semibold tabular-nums text-[#10b981]">
              {formatBrl(rev.volume_effect_brl)}
            </p>
            <p className="mt-0.5 text-xs tabular-nums text-[#a1a1aa]">
              {rev.delta_orders !== undefined && rev.delta_orders > 0 ? "+" : ""}
              {rev.delta_orders} orders ({rev.baseline_orders} → {rev.target_orders})
            </p>
          </div>

          <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-4">
            <p className="text-xs font-medium text-[#a1a1aa]">AOV Mix Effect</p>
            <p className="mt-1.5 text-lg font-semibold tabular-nums text-[#f59e0b]">
              {formatBrl(rev.aov_mix_effect_brl)}
            </p>
            <p className="mt-0.5 text-xs tabular-nums text-[#a1a1aa]">
              {rev.baseline_aov_brl} → {rev.target_aov_brl} BRL
            </p>
          </div>

          <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-4">
            <p className="text-xs font-medium text-[#a1a1aa]">Welch t-test (p-value)</p>
            <p className="mt-1.5 text-lg font-semibold tabular-nums text-[#0ea5e9]">
              {ttest?.tested ? `p = ${ttest.p_value}` : "N/A"}
            </p>
            <p className="mt-0.5 text-xs text-[#a1a1aa]">
              {ttest?.statistically_significant_05
                ? `Significant (t = ${ttest.t_statistic})`
                : "Not significant at alpha=0.05"}
            </p>
          </div>
        </div>
      )}

      {/* Visual LangGraph Execution Workflow */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[#f4f4f5]">
            <GitBranch className="h-4 w-4 text-[#0ea5e9]" />
            LangGraph Execution Workflow
          </h3>
          <span className="rounded-md border border-[#27272a] bg-[#09090b] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[#a1a1aa]">
            {traceSteps.length} recorded {traceSteps.length === 1 ? "step" : "steps"}
          </span>
        </div>

        {/* Connected 5-Node Pipeline */}
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-5">
          {workflowNodes.map((node, idx) => {
            const Icon = node.icon;
            const isLast = idx === workflowNodes.length - 1;
            return (
              <div key={node.id} className="relative flex flex-col">
                {/* Desktop Horizontal Connector Line */}
                {!isLast && (
                  <div
                    aria-hidden="true"
                    className={`pointer-events-none absolute top-6 -right-3 z-0 hidden h-0.5 w-3 lg:block ${
                      node.executed ? "bg-[#0ea5e9]/60" : "bg-[#27272a]"
                    }`}
                  />
                )}

                <div
                  className={`relative z-10 flex h-full flex-col justify-between rounded-lg border p-3.5 transition-colors ${
                    node.executed
                      ? "border-[#27272a] bg-[#09090b] hover:border-[#0ea5e9]/40"
                      : "border-dashed border-[#27272a] bg-[#09090b]/50"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`inline-flex h-7 w-7 items-center justify-center rounded-md border ${
                          node.executed
                            ? "border-[#10b981]/35 bg-[#10b981]/10 text-[#10b981]"
                            : "border-[#27272a] bg-[#141416] text-[#a1a1aa]"
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                          node.executed
                            ? "border-[#10b981]/30 bg-[#10b981]/10 text-[#10b981]"
                            : "border-[#27272a] bg-[#141416] text-[#a1a1aa]"
                        }`}
                      >
                        {node.executed ? "Done" : "Not recorded"}
                      </span>
                    </div>

                    <div className="mt-2.5 flex items-baseline gap-1.5">
                      <span className="font-mono text-[10px] text-[#a1a1aa]">
                        0{idx + 1}
                      </span>
                      <h4 className="text-xs font-semibold text-[#f4f4f5]">
                        {node.label}
                      </h4>
                    </div>
                  </div>

                  <p className="mt-2 line-clamp-3 font-mono text-[11px] leading-relaxed text-[#a1a1aa]">
                    {node.detail}
                  </p>
                </div>

                {/* Mobile Vertical Connector */}
                {!isLast && (
                  <div
                    aria-hidden="true"
                    className={`mx-auto h-3 w-0.5 lg:hidden ${
                      node.executed ? "bg-[#0ea5e9]/60" : "bg-[#27272a]"
                    }`}
                  />
                )}
              </div>
            );
          })}
        </div>

        {/* Raw Trace Log Entries */}
        {traceSteps.length > 0 && (
          <details className="mt-4 rounded-lg border border-[#27272a] bg-[#09090b]">
            <summary className="cursor-pointer px-3.5 py-2 text-xs font-medium text-[#a1a1aa] hover:text-[#f4f4f5]">
              View raw LangGraph trace log ({traceSteps.length})
            </summary>
            <ol className="space-y-1.5 border-t border-[#27272a] px-3.5 py-3 text-xs text-[#d4d4d8]">
              {traceSteps.map((step, idx) => (
                <li key={idx} className="font-mono leading-relaxed">
                  <span className="mr-2 text-[#a1a1aa]">
                    {String(idx + 1).padStart(2, "0")}.
                  </span>
                  <span>{step}</span>
                </li>
              ))}
            </ol>
          </details>
        )}
      </div>

      {/* Hypotheses Tested */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <h3 className="mb-3.5 text-sm font-semibold tracking-tight text-[#f4f4f5]">
          Competing Hypotheses Evaluated ({report.hypotheses.length})
        </h3>
        {report.hypotheses.length === 0 ? (
          <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs text-[#a1a1aa]">
            No hypotheses were recorded for this investigation.
          </p>
        ) : (
          <div className="space-y-3">
            {report.hypotheses.map((hyp, idx) => (
              <div
                key={idx}
                className="nexus-card-hover rounded-lg border border-[#27272a] bg-[#09090b] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {hyp.status === "refuted" ? (
                      <XCircle className="h-4 w-4 shrink-0 text-[#f43f5e]" />
                    ) : hyp.status === "supported" ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-[#10b981]" />
                    ) : (
                      <AlertTriangle className="h-4 w-4 shrink-0 text-[#f59e0b]" />
                    )}
                    <span className="text-sm font-medium text-[#f4f4f5]">
                      {hyp.statement}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${STATUS_BADGE[hyp.status]}`}
                    >
                      {hyp.status.replace("_", " ")}
                    </span>
                  </div>
                </div>
                <ul className="mt-2.5 list-disc space-y-1 pl-5 text-xs leading-relaxed text-[#d4d4d8]">
                  {hyp.supporting_evidence.map((ev, eIdx) => (
                    <li key={eIdx}>{ev}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Recommendations & Uncertainties / Citations */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <h3 className="mb-3.5 text-sm font-semibold tracking-tight text-[#f4f4f5]">
            Recommended Interventions ({report.recommendations.length})
          </h3>
          {report.recommendations.length === 0 ? (
            <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs text-[#a1a1aa]">
              No interventions recommended for this investigation.
            </p>
          ) : (
            <div className="space-y-3">
              {report.recommendations.map((rec, idx) => (
                <div
                  key={idx}
                  className="nexus-card-hover rounded-lg border border-[#27272a] bg-[#09090b] p-4"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium text-[#f4f4f5]">{rec.title}</p>
                    <span className="shrink-0 rounded-md border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 px-2 py-0.5 font-mono text-[11px] text-[#0ea5e9]">
                      {rec.policy_reference}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-[#a1a1aa]">
                    {rec.expected_impact}
                  </p>
                  {rec.requires_human_approval && (
                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#27272a] pt-2.5">
                      <div className="inline-flex items-center gap-1.5 rounded-md border border-[#f59e0b]/30 bg-[#f59e0b]/10 px-2 py-0.5 text-[11px] text-[#f59e0b]">
                        <ShieldAlert className="h-3 w-3" />
                        Human Approval Required (Phase 8 Gate)
                      </div>
                      {onProposeAction && (
                        <button
                          type="button"
                          onClick={() => void onProposeAction(rec)}
                          className="rounded-md bg-[#0ea5e9] px-3 py-1 text-[11px] font-semibold text-[#09090b] hover:bg-[#38bdf8]"
                        >
                          Propose for Approval
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-4">
          <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
            <h3 className="mb-2.5 text-sm font-semibold tracking-tight text-[#f4f4f5]">
              Missing Data & Uncertainties
            </h3>
            {report.missing_data_and_uncertainties.length === 0 ? (
              <p className="text-xs text-[#a1a1aa]">No uncertainties flagged.</p>
            ) : (
              <ul className="list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-[#d4d4d8]">
                {report.missing_data_and_uncertainties.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
            <h3 className="mb-3 flex items-center gap-1.5 text-sm font-semibold tracking-tight text-[#f4f4f5]">
              <FileText className="h-4 w-4 text-[#0ea5e9]" />
              Evidence Citations ({report.citations.length})
            </h3>
            {report.citations.length === 0 ? (
              <p className="text-xs text-[#a1a1aa]">No citations attached.</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {report.citations.map((cid, idx) => (
                  <span
                    key={idx}
                    className="max-w-full break-all rounded-md border border-[#27272a] bg-[#09090b] px-2.5 py-1 font-mono text-[11px] text-[#0ea5e9]"
                  >
                    {cid}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

