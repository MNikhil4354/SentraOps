import {
  ArrowDownRight,
  ArrowUpRight,
  Database,
  DollarSign,
  Percent,
  RefreshCw,
  ShoppingBag,
  TrendingUp,
} from "lucide-react";
import type { HealthResponse, MetricsOverview } from "../types/nexusiq";
import { OverviewCharts } from "./OverviewCharts";
import { OverviewSkeleton } from "./Skeletons";

interface OverviewViewProps {
  metrics: MetricsOverview | null;
  health: HealthResponse | null;
  loading: boolean;
  publicPreview?: boolean;
  onRetry: () => void;
}

function formatBrl(value: number): string {
  return `${value.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} BRL`;
}

export function OverviewView({
  metrics,
  health,
  loading,
  publicPreview = false,
  onRetry,
}: OverviewViewProps) {
  if (loading && !metrics) {
    return <OverviewSkeleton />;
  }

  if (!metrics) {
    return (
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-10 text-center">
        <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg border border-[#27272a] bg-[#09090b] text-[#0ea5e9]">
          <Database className="h-5 w-5" />
        </div>
        <h2 className="mt-4 text-sm font-semibold text-[#f4f4f5]">
          Overview metrics are currently unavailable
        </h2>
        <p className="mx-auto mt-1.5 max-w-md text-xs leading-relaxed text-[#a1a1aa]">
          {publicPreview
            ? "The demo may be waking up or temporarily unavailable. Please retry shortly."
            : health?.database?.connected
            ? "The backend has not returned monthly metrics yet. Retry to reload the Olist overview."
            : "PostgreSQL + pgvector is unreachable. Start the database and retry to load real Olist KPIs and SLA charts."}
        </p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-5 inline-flex items-center gap-2 rounded-lg bg-[#0ea5e9] px-4 py-2 text-xs font-semibold text-[#09090b] hover:bg-[#38bdf8]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry Metrics Load
        </button>
      </div>
    );
  }

  const sortedTrend = [...metrics.monthly_trend].sort((a, b) =>
    a.month.localeCompare(b.month)
  );
  const latest = sortedTrend.length > 0 ? sortedTrend[sortedTrend.length - 1] : undefined;
  const previous =
    sortedTrend.length >= 2 ? sortedTrend[sortedTrend.length - 2] : undefined;

  const gmvDelta =
    latest && previous ? latest.gmv_brl - previous.gmv_brl : undefined;
  const gmvDeltaPct =
    latest && previous && previous.gmv_brl !== 0
      ? ((latest.gmv_brl - previous.gmv_brl) / previous.gmv_brl) * 100
      : undefined;

  const ordersDelta =
    latest && previous ? latest.orders - previous.orders : undefined;
  const aovDelta =
    latest && previous ? latest.aov_brl - previous.aov_brl : undefined;

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {/* Total Monthly GMV */}
        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#a1a1aa]">
              Total Monthly GMV
            </span>
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-[#27272a] bg-[#09090b] text-[#0ea5e9]">
              <DollarSign className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="mt-3 text-2xl font-semibold tracking-tight tabular-nums text-[#f4f4f5]">
            {latest ? formatBrl(latest.gmv_brl) : "—"}
          </p>
          <p className="mt-1.5 text-xs text-[#a1a1aa]">
            {latest ? (
              <>
                <span className="font-mono font-medium text-[#f4f4f5]">
                  {latest.month}
                </span>
                {" · "}
                <span className="tabular-nums">
                  Freight{" "}
                  {latest.freight_brl.toLocaleString("en-US", {
                    maximumFractionDigits: 0,
                  })}{" "}
                  BRL
                </span>
              </>
            ) : (
              "No monthly GMV records"
            )}
          </p>
        </div>

        {/* Total Monthly Orders */}
        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#a1a1aa]">
              Total Monthly Orders
            </span>
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-[#27272a] bg-[#09090b] text-[#0ea5e9]">
              <ShoppingBag className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="mt-3 text-2xl font-semibold tracking-tight tabular-nums text-[#f4f4f5]">
            {latest ? latest.orders.toLocaleString("en-US") : "—"}
          </p>
          <p className="mt-1.5 text-xs text-[#a1a1aa]">
            {ordersDelta !== undefined && previous ? (
              <span
                className={`font-medium tabular-nums ${
                  ordersDelta >= 0 ? "text-[#10b981]" : "text-[#f43f5e]"
                }`}
              >
                {ordersDelta >= 0 ? "+" : ""}
                {ordersDelta.toLocaleString("en-US")} vs {previous.month}
              </span>
            ) : (
              "Latest active month"
            )}
          </p>
        </div>

        {/* Average Order Value */}
        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#a1a1aa]">
              Average Order Value
            </span>
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-[#27272a] bg-[#09090b] text-[#0ea5e9]">
              <TrendingUp className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="mt-3 text-2xl font-semibold tracking-tight tabular-nums text-[#f4f4f5]">
            {latest ? formatBrl(latest.aov_brl) : "—"}
          </p>
          <p className="mt-1.5 text-xs text-[#a1a1aa]">
            {aovDelta !== undefined && previous ? (
              <span
                className={`font-medium tabular-nums ${
                  aovDelta >= 0 ? "text-[#10b981]" : "text-[#f43f5e]"
                }`}
              >
                {aovDelta >= 0 ? "+" : ""}
                {aovDelta.toFixed(2)} BRL vs {previous.month}
              </span>
            ) : (
              "GMV / Order count"
            )}
          </p>
        </div>

        {/* Month-over-Month GMV Change */}
        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#a1a1aa]">
              MoM GMV Change
            </span>
            <span
              className={`inline-flex h-7 w-7 items-center justify-center rounded-md border border-[#27272a] bg-[#09090b] ${
                gmvDeltaPct === undefined
                  ? "text-[#a1a1aa]"
                  : gmvDeltaPct >= 0
                    ? "text-[#10b981]"
                    : "text-[#f43f5e]"
              }`}
            >
              {gmvDeltaPct === undefined ? (
                <Percent className="h-3.5 w-3.5" />
              ) : gmvDeltaPct >= 0 ? (
                <ArrowUpRight className="h-4 w-4" />
              ) : (
                <ArrowDownRight className="h-4 w-4" />
              )}
            </span>
          </div>
          <p
            className={`mt-3 text-2xl font-semibold tracking-tight tabular-nums ${
              gmvDeltaPct === undefined
                ? "text-[#f4f4f5]"
                : gmvDeltaPct >= 0
                  ? "text-[#10b981]"
                  : "text-[#f43f5e]"
            }`}
          >
            {gmvDeltaPct !== undefined
              ? `${gmvDeltaPct >= 0 ? "+" : ""}${gmvDeltaPct.toFixed(2)}%`
              : "—"}
          </p>
          <p className="mt-1.5 text-xs text-[#a1a1aa]">
            {gmvDelta !== undefined && previous && latest ? (
              <span className="tabular-nums">
                {gmvDelta >= 0 ? "+" : ""}
                {formatBrl(gmvDelta)} ({previous.month} → {latest.month})
              </span>
            ) : (
              "Requires at least 2 months"
            )}
          </p>
        </div>
      </div>

      {/* Overview Charts */}
      <OverviewCharts
        monthlyTrend={metrics.monthly_trend}
        deliveryByState={metrics.delivery_by_state}
      />
    </div>
  );
}
