import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertCircle,
  Loader2,
  Menu,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import {
  decideApproval,
  fetchApprovals,
  fetchAuditLogs,
  fetchDeliveryRisk,
  fetchHealth,
  fetchInvestigationById,
  fetchInvestigations,
  fetchMetricsOverview,
  proposeApproval,
  runInvestigation,
} from "./api/client";
import { Sidebar, type ActiveTab } from "./components/Sidebar";
import {
  InvestigationReportSkeleton,
  OverviewSkeleton,
  PredictiveRiskSkeleton,
  SkeletonBlock,
} from "./components/Skeletons";

const OverviewView = lazy(() =>
  import("./components/OverviewView").then((m) => ({ default: m.OverviewView }))
);
const InvestigationReportView = lazy(() =>
  import("./components/InvestigationReportView").then((m) => ({
    default: m.InvestigationReportView,
  }))
);
const PredictiveRiskView = lazy(() =>
  import("./components/PredictiveRiskView").then((m) => ({
    default: m.PredictiveRiskView,
  }))
);
const ApprovalCenterView = lazy(() =>
  import("./components/ApprovalCenterView").then((m) => ({
    default: m.ApprovalCenterView,
  }))
);
import type {
  ApprovalRequestRecord,
  AuditLogRecord,
  DeliveryRiskResponse,
  HealthResponse,
  InvestigationDetail,
  InvestigationSummaryItem,
  MetricsOverview,
} from "./types/nexusiq";

const PUBLIC_DEMO = import.meta.env.VITE_PUBLIC_DEMO === "true";

const STARTER_PROMPTS = [
  "Why did Olist revenue decrease this month?",
  "Which states breach our delivery SLA policies and have the lowest review scores?",
  "What caused low customer review scores in RJ and MA?",
];

const TAB_HEADER_COPY: Record<
  ActiveTab,
  { eyebrow: string; title: string; subtitle: string }
> = {
  overview: {
    eyebrow: "SENTRAOPS / OPERATIONS OVERVIEW",
    title: "Operations intelligence at a glance.",
    subtitle: "From Intelligence to Action · Historical Olist data (2016–2018)",
  },
  investigations: {
    eyebrow: "SENTRAOPS / AGENTIC INVESTIGATION ENGINE",
    title: "Investigate with evidence.",
    subtitle: "From Intelligence to Action · Deterministic analytics + LangGraph + MCP",
  },
  predictive: {
    eyebrow: "SENTRAOPS / PREDICTIVE RISK & ANOMALIES",
    title: "Understand delivery risk.",
    subtitle: "From Intelligence to Action · Out-of-time Scikit-learn scoring",
  },
  approvals: {
    eyebrow: "SENTRAOPS / HUMAN APPROVAL GATE",
    title: "Review operational decisions.",
    subtitle: "From Intelligence to Action · Simulated operational policies and actions",
  },
};

export default function App() {
  const [tab, setTab] = useState<ActiveTab>("overview");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [initialLoading, setInitialLoading] = useState(true);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsOverview | null>(null);
  const [history, setHistory] = useState<InvestigationSummaryItem[]>([]);
  const [historySearch, setHistorySearch] = useState("");
  const [historyTypeFilter, setHistoryTypeFilter] = useState<string>("all");
  const [active, setActive] = useState<InvestigationDetail | null>(null);
  const [loadingHistoryItem, setLoadingHistoryItem] = useState(false);

  const [question, setQuestion] = useState(STARTER_PROMPTS[0]);
  const [runningQuestion, setRunningQuestion] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [mlData, setMlData] = useState<DeliveryRiskResponse | null>(null);
  const [mlLoading, setMlLoading] = useState(false);
  const [approvals, setApprovals] = useState<ApprovalRequestRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogRecord[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadInitialData() {
    setInitialLoading(true);
    setError(null);
    try {
      const h = await fetchHealth();
      setHealth(h);
      if (PUBLIC_DEMO) {
        setMetrics(await fetchMetricsOverview());
        return;
      }
      const [m, hist, apr, aud] = await Promise.all([
        fetchMetricsOverview(),
        fetchInvestigations(),
        fetchApprovals(),
        fetchAuditLogs(),
      ]);
      setMetrics(m);
      setHistory(hist.investigations);
      setApprovals(apr.approvals);
      setAuditLogs(aud.audit_logs);
      if (hist.investigations.length > 0 && !active) {
        const latest = await fetchInvestigationById(hist.investigations[0].investigation_id);
        setActive(latest);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message} — Check the API connection and database readiness.`
          : "Cannot reach SentraOps backend."
      );
    } finally {
      setInitialLoading(false);
    }
  }

  useEffect(() => {
    void loadInitialData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function loadPredictions() {
    setMlLoading(true);
    setError(null);
    try {
      const res = await fetchDeliveryRisk();
      setMlData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load ML predictions.");
    } finally {
      setMlLoading(false);
    }
  }

  async function handleTabChange(next: ActiveTab) {
    setTab(next);
    setError(null);
    if (PUBLIC_DEMO && next === "investigations") {
      setLoadingHistoryItem(true);
      try {
        const hist = await fetchInvestigations();
        setHistory(hist.investigations);
        if (hist.investigations.length > 0 && !active) {
          setActive(await fetchInvestigationById(hist.investigations[0].investigation_id));
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load investigations.");
      } finally {
        setLoadingHistoryItem(false);
      }
    }
    if (next === "predictive" && !mlData) {
      await loadPredictions();
    }
    if (next === "approvals") {
      try {
        const [apr, aud] = await Promise.all([fetchApprovals(), fetchAuditLogs()]);
        setApprovals(apr.approvals);
        setAuditLogs(aud.audit_logs);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load approvals.");
      }
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || loading) return;
    setLoading(true);
    setRunningQuestion(trimmed);
    setError(null);
    setNotice(null);
    try {
      const saved = PUBLIC_DEMO ? history.find((item) => item.question.trim() === trimmed) : undefined;
      const result = saved
        ? await fetchInvestigationById(saved.investigation_id)
        : await runInvestigation(trimmed);
      setActive(result);
      if (PUBLIC_DEMO && !STARTER_PROMPTS.includes(trimmed)) {
        setNotice("Custom questions are not saved to shared history. Results are lost when you leave the page.");
      }
      const hist = await fetchInvestigations();
      setHistory(hist.investigations);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Investigation failed.");
    } finally {
      setLoading(false);
      setRunningQuestion(null);
    }
  }

  async function handleSelectHistory(id: string) {
    setError(null);
    setLoadingHistoryItem(true);
    try {
      const detail = await fetchInvestigationById(id);
      setActive(detail);
      setQuestion(detail.question);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load investigation.");
    } finally {
      setLoadingHistoryItem(false);
    }
  }

  async function handleProposeAction(rec: {
    title: string;
    action_type: string;
    policy_reference: string;
    expected_impact: string;
  }) {
    if (!active) return;
    setError(null);
    const created = await proposeApproval({
      investigation_id: active.investigation_id,
      thread_id: active.thread_id,
      action_type: rec.action_type,
      target_entity: rec.title,
      parameters: {
        policy_reference: rec.policy_reference,
        expected_impact: rec.expected_impact,
      },
    });
    const [apr, aud] = await Promise.all([fetchApprovals(), fetchAuditLogs()]);
    setApprovals(apr.approvals);
    setAuditLogs(aud.audit_logs);
    setNotice(`Queued approval ${created.approval_id} (SHA-256 bound). Opening Approval Center.`);
    setTab("approvals");
  }

  async function handleDecide(
    approvalId: string,
    decision: "approve" | "reject",
    role: "ops_manager" | "analyst",
    note: string
  ) {
    setError(null);
    setNotice(null);
    try {
      const res = await decideApproval(approvalId, decision, role, note);
      const [apr, aud] = await Promise.all([fetchApprovals(), fetchAuditLogs()]);
      setApprovals(apr.approvals);
      setAuditLogs(aud.audit_logs);
      setNotice(`Approval ${approvalId} → ${res.approval.status}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval action failed.");
    }
  }

  const questionTypes = useMemo(() => {
    const types = Array.from(
      new Set(history.map((h) => h.question_type).filter(Boolean))
    );
    return types.sort();
  }, [history]);

  const filteredHistory = useMemo(() => {
    const q = historySearch.trim().toLowerCase();
    return history.filter((item) => {
      const matchesType =
        historyTypeFilter === "all" || item.question_type === historyTypeFilter;
      const matchesSearch =
        !q ||
        item.question.toLowerCase().includes(q) ||
        item.investigation_id.toLowerCase().includes(q) ||
        item.question_type.toLowerCase().includes(q);
      return matchesType && matchesSearch;
    });
  }, [history, historySearch, historyTypeFilter]);

  const pendingCount = approvals.filter((a) => a.status === "pending").length;
  const headerCopy = TAB_HEADER_COPY[tab];

  return (
    <div className="flex min-h-screen bg-[#09090b] text-[#f4f4f5]">
      <Sidebar
        activeTab={tab}
        onSelectTab={(next) => void handleTabChange(next)}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        pendingApprovals={pendingCount}
        health={health}
        onRefreshHealth={() => void loadInitialData()}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Context Bar */}
        <header className="sticky top-0 z-20 flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-[#27272a] bg-[#09090b]/90 px-4 py-3 backdrop-blur-md sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#27272a] bg-[#141416] text-[#f4f4f5] hover:border-[#3f3f46] md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="font-mono text-[10px] font-semibold tracking-[0.14em] text-[#0ea5e9]">
                {headerCopy.eyebrow}
              </div>
              <h1 className="truncate text-base font-semibold tracking-tight text-[#f4f4f5] sm:text-lg">
                {headerCopy.title}
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md border border-[#27272a] bg-[#141416] px-2.5 py-1 text-[11px] font-medium text-[#a1a1aa]">
              {PUBLIC_DEMO ? "Public demo · Operations read-only" : "Research demo · Not a live enterprise system"}
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 space-y-5 px-4 py-5 sm:px-6 sm:py-6">
          {PUBLIC_DEMO && (
            <p className="rounded-lg border border-[#27272a] bg-[#141416] p-3 text-xs text-[#d4d4d8]">
              Public historical Olist demo. Choose a suggested question or type your own. Saved preset reports are reused.
              Questions are sent to an AI service. Do not enter personal or confidential information. Custom questions are not saved to shared history. Operational writes are disabled.
            </p>
          )}
          {/* Dataset Context Line */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#27272a]/80 pb-3 text-xs text-[#a1a1aa]">
            <p>{headerCopy.subtitle}</p>
            {health?.olist_as_of_date && (
              <span className="font-mono text-[11px] text-[#d4d4d8]">
                AS_OF: {health.olist_as_of_date}
              </span>
            )}
          </div>

          {error && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#f43f5e]/40 bg-[#f43f5e]/10 px-4 py-3 text-xs text-[#f4f4f5]"
            >
              <div className="flex min-w-0 items-center gap-2.5">
                <AlertCircle className="h-4 w-4 shrink-0 text-[#f43f5e]" />
                <span>{error}</span>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    void (tab === "predictive" ? loadPredictions() : PUBLIC_DEMO && tab !== "overview" ? handleTabChange(tab) : loadInitialData())
                  }
                  className="inline-flex items-center gap-1 rounded-md border border-[#f43f5e]/40 bg-[#09090b] px-2.5 py-1 text-[11px] font-medium text-[#f4f4f5] hover:border-[#f43f5e]"
                >
                  <RefreshCw className="h-3 w-3" />
                  Retry
                </button>
                <button
                  type="button"
                  onClick={() => setError(null)}
                  aria-label="Dismiss error"
                  className="rounded-md p-1 text-[#a1a1aa] hover:text-[#f4f4f5]"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}

          {notice && (
            <div
              role="status"
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#10b981]/40 bg-[#10b981]/10 px-4 py-3 text-xs text-[#f4f4f5]"
            >
              <div>
                <span className="font-semibold text-[#10b981]">Notice: </span>
                {notice}
              </div>
              <button
                type="button"
                onClick={() => setNotice(null)}
                aria-label="Dismiss notice"
                className="rounded-md p-1 text-[#a1a1aa] hover:text-[#f4f4f5]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {/* Keyed Page View for Smooth Transitions */}
          <div key={tab} className="nexus-fade-in">
            {/* Overview Tab */}
            {tab === "overview" && (
              <Suspense fallback={<OverviewSkeleton />}>
                <OverviewView
                  metrics={metrics}
                  health={health}
                  loading={initialLoading}
                  onRetry={() => void loadInitialData()}
                />
              </Suspense>
            )}

            {/* Investigations Workspace */}
            {tab === "investigations" && (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                {/* Scrollable Saved Investigation History with Search & Filtering */}
                <aside className="lg:col-span-4">
                  <div className="rounded-xl border border-[#27272a] bg-[#141416] p-4">
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <h2 className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[#f4f4f5]">
                        <Activity className="h-4 w-4 text-[#0ea5e9]" />
                        Saved Investigations
                      </h2>
                      <span className="rounded-md border border-[#27272a] bg-[#09090b] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[#a1a1aa]">
                        {filteredHistory.length}
                        {filteredHistory.length !== history.length
                          ? ` / ${history.length}`
                          : ""}
                      </span>
                    </div>

                    {/* Search & Type Filter */}
                    <div className="mb-3 space-y-2">
                      <div className="relative">
                        <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[#a1a1aa]" />
                        <input
                          type="text"
                          value={historySearch}
                          onChange={(e) => setHistorySearch(e.target.value)}
                          placeholder="Search question or ID..."
                          aria-label="Search saved investigations"
                          className="w-full rounded-lg border border-[#27272a] bg-[#09090b] py-1.5 pr-7 pl-8 text-xs text-[#f4f4f5] placeholder-[#71717a] focus:border-[#0ea5e9] focus:outline-none"
                        />
                        {historySearch && (
                          <button
                            type="button"
                            onClick={() => setHistorySearch("")}
                            aria-label="Clear search"
                            className="absolute top-2 right-2 text-[#a1a1aa] hover:text-[#f4f4f5]"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>

                      {questionTypes.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          <button
                            type="button"
                            onClick={() => setHistoryTypeFilter("all")}
                            className={`rounded-md border px-2 py-0.5 text-[11px] ${
                              historyTypeFilter === "all"
                                ? "border-[#0ea5e9]/40 bg-[#0ea5e9]/15 font-medium text-[#0ea5e9]"
                                : "border-[#27272a] bg-[#09090b] text-[#a1a1aa] hover:text-[#f4f4f5]"
                            }`}
                          >
                            All
                          </button>
                          {questionTypes.map((qType) => (
                            <button
                              key={qType}
                              type="button"
                              onClick={() => setHistoryTypeFilter(qType)}
                              className={`rounded-md border px-2 py-0.5 font-mono text-[10px] ${
                                historyTypeFilter === qType
                                  ? "border-[#0ea5e9]/40 bg-[#0ea5e9]/15 font-medium text-[#0ea5e9]"
                                  : "border-[#27272a] bg-[#09090b] text-[#a1a1aa] hover:text-[#f4f4f5]"
                              }`}
                            >
                              {qType}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    {initialLoading && history.length === 0 ? (
                      <div className="space-y-2">
                        {Array.from({ length: 3 }).map((_, idx) => (
                          <SkeletonBlock key={idx} className="h-20 w-full rounded-lg" />
                        ))}
                      </div>
                    ) : history.length === 0 ? (
                      <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs leading-relaxed text-[#a1a1aa]">
                        No investigations recorded yet. Enter a question or choose a starter prompt on the right to run one.
                      </p>
                    ) : filteredHistory.length === 0 ? (
                      <div className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-center">
                        <p className="text-xs text-[#a1a1aa]">
                          No saved investigations match your filters.
                        </p>
                        <button
                          type="button"
                          onClick={() => {
                            setHistorySearch("");
                            setHistoryTypeFilter("all");
                          }}
                          className="mt-2 rounded-md border border-[#27272a] bg-[#141416] px-2.5 py-1 text-[11px] font-medium text-[#0ea5e9] hover:border-[#0ea5e9]/40"
                        >
                          Reset Filters
                        </button>
                      </div>
                    ) : (
                      <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1 lg:max-h-[calc(100vh-19rem)]">
                        {filteredHistory.map((item) => {
                          const isSelected =
                            active?.investigation_id === item.investigation_id;
                          return (
                            <button
                              key={item.investigation_id}
                              type="button"
                              onClick={() => void handleSelectHistory(item.investigation_id)}
                              className={`w-full rounded-lg border p-3 text-left transition-colors ${
                                isSelected
                                  ? "border-[#0ea5e9]/60 bg-[#0ea5e9]/10"
                                  : "border-[#27272a] bg-[#09090b] hover:border-[#3f3f46]"
                              }`}
                            >
                              <p className="line-clamp-2 text-xs font-medium leading-relaxed text-[#f4f4f5]">
                                {item.question}
                              </p>
                              <div className="mt-2 flex flex-wrap items-center justify-between gap-1.5 text-[11px] text-[#a1a1aa]">
                                <span className="rounded border border-[#27272a] bg-[#141416] px-1.5 py-0.5 font-mono text-[10px] text-[#d4d4d8]">
                                  {item.question_type}
                                </span>
                                <span className="truncate font-mono text-[10px] text-[#a1a1aa]">
                                  {item.investigation_id}
                                </span>
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </aside>

                {/* AI Prompt + Active/Running Investigation */}
                <section className="space-y-5 lg:col-span-8">
                  <form
                    onSubmit={(e) => void handleSubmit(e)}
                    className="rounded-xl border border-[#27272a] bg-[#141416] p-5"
                  >
                    <label
                      htmlFor="question-input"
                      className="mb-2.5 flex items-center gap-2 text-sm font-semibold tracking-tight text-[#f4f4f5]"
                    >
                      <Sparkles className="h-4 w-4 text-[#0ea5e9]" />
                      Ask SentraOps Investigation Engine
                    </label>
                    <div className="flex flex-col gap-2.5 sm:flex-row">
                      <div className="relative flex-1">
                        <Search className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-[#a1a1aa]" />
                        <input
                          id="question-input"
                          type="text"
                          value={question}
                          minLength={5}
                          maxLength={1000}
                          onChange={(e) => setQuestion(e.target.value)}
                          placeholder="Ask a business question about Olist revenue, SLA delays, or reviews..."
                          className="w-full rounded-lg border border-[#27272a] bg-[#09090b] py-2.5 pr-3 pl-9 text-sm text-[#f4f4f5] placeholder-[#71717a] focus:border-[#0ea5e9] focus:outline-none"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={loading || question.trim().length < 5}
                        className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-[#0ea5e9] px-4 py-2.5 text-sm font-semibold text-[#09090b] hover:bg-[#38bdf8] disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {loading ? (
                          <>
                            <Loader2 className="h-4 w-4 animate-spin" />
                            Investigating...
                          </>
                        ) : (
                          "Run Investigation"
                        )}
                      </button>
                    </div>

                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {STARTER_PROMPTS.map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          onClick={() => setQuestion(prompt)}
                          className="rounded-md border border-[#27272a] bg-[#09090b] px-2.5 py-1 text-left text-xs text-[#d4d4d8] hover:border-[#0ea5e9]/45 hover:text-[#f4f4f5]"
                        >
                          {prompt}
                        </button>
                      ))}
                    </div>
                  </form>

                  {/* Animated Investigation Progress Indicator (truthful, indeterminate) */}
                  {loading && (
                    <div
                      role="status"
                      aria-live="polite"
                      className="overflow-hidden rounded-xl border border-[#0ea5e9]/40 bg-[#141416]"
                    >
                      <div className="h-1 w-full overflow-hidden bg-[#09090b]">
                        <div className="nexus-indeterminate-bar h-full rounded-full bg-[#0ea5e9]" />
                      </div>
                      <div className="p-5">
                        <div className="flex items-start gap-3">
                          <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#0ea5e9]/35 bg-[#0ea5e9]/10">
                            <Loader2 className="h-4 w-4 animate-spin text-[#0ea5e9]" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="rounded-md border border-[#0ea5e9]/35 bg-[#0ea5e9]/10 px-2 py-0.5 font-mono text-[11px] font-medium text-[#0ea5e9]">
                                INVESTIGATION RUNNING
                              </span>
                              <span className="text-xs text-[#a1a1aa]">
                                LangGraph + Deterministic Analytics + MCP SQL
                              </span>
                            </div>
                            <p className="mt-2 text-sm font-medium text-[#f4f4f5]">
                              {runningQuestion ?? question}
                            </p>
                            <p className="mt-1 text-xs leading-relaxed text-[#a1a1aa]">
                              Processing your question. The result will appear when the backend responds.
                            </p>
                          </div>
                        </div>
                      </div>
                    </div>
                  )}

                  {!loading && active && active.question.trim() !== question.trim() && (
                    <div role="status" className="rounded-lg border border-[#f59e0b]/35 bg-[#f59e0b]/10 px-4 py-3 text-xs text-[#f4f4f5]">
                      The report below answers a different question. Select Run Investigation to answer the question above.
                    </div>
                  )}
                  {loadingHistoryItem || (loading && !active) ? (
                    <InvestigationReportSkeleton />
                  ) : active ? (
                    <Suspense fallback={<InvestigationReportSkeleton />}>
                      <InvestigationReportView
                        investigation={active}
                        onProposeAction={PUBLIC_DEMO ? undefined : handleProposeAction}
                        isStaleWhileRunning={loading}
                      />
                    </Suspense>
                  ) : (
                    <div className="rounded-xl border border-dashed border-[#27272a] bg-[#141416] p-10 text-center">
                      <Sparkles className="mx-auto h-6 w-6 text-[#0ea5e9]" />
                      <h3 className="mt-3 text-sm font-semibold text-[#f4f4f5]">
                        No investigation selected
                      </h3>
                      <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-[#a1a1aa]">
                        Select a saved investigation on the left or submit a question above to generate an evidence-backed report.
                      </p>
                    </div>
                  )}
                </section>
              </div>
            )}

            {/* Predictive Risk Page */}
            {tab === "predictive" && (
              <Suspense fallback={<PredictiveRiskSkeleton />}>
                <PredictiveRiskView
                  data={mlData}
                  loading={mlLoading}
                  onRefresh={() => void loadPredictions()}
                />
              </Suspense>
            )}

            {/* Approvals Page */}
            {tab === "approvals" && (
              <Suspense fallback={<InvestigationReportSkeleton />}>
                <ApprovalCenterView
                  approvals={approvals}
                  auditLogs={auditLogs}
                  onDecide={handleDecide}
                />
              </Suspense>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}

