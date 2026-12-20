import { AlertOctagon, Cpu, Loader2, RefreshCw, TrendingUp } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DeliveryRiskResponse } from "../types/nexusiq";
import { PredictiveRiskSkeleton } from "./Skeletons";

interface PredictiveRiskViewProps {
  data: DeliveryRiskResponse | null;
  loading: boolean;
  onRefresh: () => void;
}

export function PredictiveRiskView({
  data,
  loading,
  onRefresh,
}: PredictiveRiskViewProps) {
  if (loading && !data) {
    return <PredictiveRiskSkeleton />;
  }

  if (!data) {
    return (
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-10 text-center">
        <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg border border-[#27272a] bg-[#09090b] text-[#0ea5e9]">
          <Cpu className="h-5 w-5" />
        </div>
        <h2 className="mt-4 text-sm font-semibold text-[#f4f4f5]">
          Predictive Risk model not loaded yet
        </h2>
        <p className="mx-auto mt-1.5 max-w-md text-xs leading-relaxed text-[#a1a1aa]">
          Train and score the pre-shipment Scikit-learn delivery risk model and Isolation Forest anomaly detector on the holdout window.
        </p>
        <button
          type="button"
          onClick={onRefresh}
          className="mt-5 inline-flex items-center gap-2 rounded-lg bg-[#0ea5e9] px-4 py-2 text-xs font-semibold text-[#09090b] hover:bg-[#38bdf8]"
        >
          Train & Score Holdout Orders
        </button>
      </div>
    );
  }

  const {
    metrics,
    top_drivers: drivers,
    high_risk_orders: orders,
    daily_anomalies: anomalies,
  } = data;

  const maxAbsCoeff = Math.max(
    ...drivers.map((d) => Math.abs(d.coefficient)),
    0.001
  );

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#27272a] bg-[#141416] px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="rounded-md border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 px-2.5 py-0.5 font-mono text-xs font-medium text-[#0ea5e9]">
            {metrics.model_type}
          </span>
          <span className="text-xs text-[#a1a1aa]">
            Out-of-time evaluation · Pre-shipment features only
          </span>
        </div>
        <button
          type="button"
          disabled={loading}
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#27272a] bg-[#09090b] px-3 py-1.5 text-xs font-medium text-[#f4f4f5] hover:border-[#0ea5e9]/50 hover:text-[#0ea5e9] disabled:opacity-50"
        >
          {loading ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-[#0ea5e9]" />
          ) : (
            <RefreshCw className="h-3.5 w-3.5" />
          )}
          {loading ? "Loading..." : "Reload Results"}
        </button>
      </div>

      {/* Model Evaluation Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <p className="text-xs font-medium text-[#a1a1aa]">Out-of-Time ROC-AUC</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums text-[#0ea5e9]">
            {metrics.roc_auc}
          </p>
          <p className="mt-1 text-xs text-[#a1a1aa]">Holdout: Jul–Aug 2018</p>
        </div>

        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <p className="text-xs font-medium text-[#a1a1aa]">
            PR-AUC (vs {metrics.holdout_base_late_rate_pct}% base)
          </p>
          <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums text-[#f4f4f5]">
            {metrics.pr_auc}
          </p>
          <p className="mt-1 text-xs tabular-nums text-[#a1a1aa]">
            F1 @ 0.55: {metrics.f1_at_0_55}
          </p>
        </div>

        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <p className="text-xs font-medium text-[#a1a1aa]">Training Samples</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums text-[#10b981]">
            {metrics.train_rows.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-[#a1a1aa]">Pre-2018-07 orders</p>
        </div>

        <div className="nexus-card-hover rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <p className="text-xs font-medium text-[#a1a1aa]">Holdout Scored</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums text-[#f59e0b]">
            {metrics.test_rows.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-[#a1a1aa]">Historical holdout orders</p>
        </div>
      </div>

      <p className="text-xs leading-relaxed text-[#a1a1aa]">
        Scores come from a class-weighted model and are not calibrated probabilities. Model drivers show associations, not proven causes.
      </p>

      {/* Feature Drivers + Daily Isolation Forest Anomalies */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <h3 className="mb-3.5 flex items-center gap-2 text-sm font-semibold tracking-tight text-[#f4f4f5]">
            <Cpu className="h-4 w-4 text-[#0ea5e9]" />
            Top Predictive Drivers (Log-Odds Coefficients)
          </h3>
          {drivers.length === 0 ? (
            <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs text-[#a1a1aa]">
              No feature coefficients available.
            </p>
          ) : (
            <div className="space-y-2.5">
              {drivers.map((d) => {
                const pct = Math.min(
                  100,
                  Math.round((Math.abs(d.coefficient) / maxAbsCoeff) * 100)
                );
                const increases = d.direction === "increases_risk";
                return (
                  <div
                    key={d.feature}
                    className="rounded-lg border border-[#27272a] bg-[#09090b] px-3.5 py-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[#f4f4f5]">{d.feature}</span>
                      <span
                        className={`font-mono tabular-nums ${
                          increases ? "text-[#f43f5e]" : "text-[#10b981]"
                        }`}
                      >
                        {d.coefficient > 0 ? "+" : ""}
                        {d.coefficient} ({d.direction.replace("_", " ")})
                      </span>
                    </div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[#141416]">
                      <div
                        className={`h-full rounded-full ${
                          increases ? "bg-[#f43f5e]" : "bg-[#10b981]"
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
          <h3 className="mb-3.5 flex items-center gap-2 text-sm font-semibold tracking-tight text-[#f4f4f5]">
            <AlertOctagon className="h-4 w-4 text-[#f59e0b]" />
            Isolation Forest Daily Anomalies (2018)
          </h3>

          {anomalies.length === 0 ? (
            <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs text-[#a1a1aa]">
              No daily anomalies detected in the scoring window.
            </p>
          ) : (
            <>
              <div className="mb-4 h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={anomalies}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#27272a" vertical={false} />
                    <XAxis
                      dataKey="date"
                      stroke="#71717a"
                      tick={{ fill: "#a1a1aa", fontSize: 10 }}
                      tickLine={false}
                      axisLine={{ stroke: "#27272a" }}
                    />
                    <YAxis
                      stroke="#71717a"
                      tick={{ fill: "#a1a1aa", fontSize: 10 }}
                      tickLine={false}
                      axisLine={false}
                      unit="%"
                    />
                    <Tooltip
                      cursor={{ fill: "rgba(255, 255, 255, 0.03)" }}
                      contentStyle={{
                        backgroundColor: "#101012",
                        borderColor: "#27272a",
                        borderRadius: "8px",
                        fontSize: "12px",
                        color: "#f4f4f5",
                      }}
                    />
                    <Bar dataKey="late_rate_pct" name="Late Rate %" radius={[4, 4, 0, 0]}>
                      {anomalies.map((a) => (
                        <Cell
                          key={a.date}
                          fill={a.late_rate_pct >= 20 ? "#f43f5e" : "#0ea5e9"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                {anomalies.map((a) => (
                  <div
                    key={a.date}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#27272a] bg-[#09090b] px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-mono font-semibold text-[#f59e0b]">
                        {a.date}
                      </span>
                      <span className="ml-2 tabular-nums text-[#d4d4d8]">
                        {a.orders} orders · avg {a.avg_order_price_brl} BRL
                      </span>
                    </div>
                    <div className="flex items-center gap-3 font-mono tabular-nums">
                      <span className="text-[11px] text-[#a1a1aa]">
                        score {a.anomaly_score}
                      </span>
                      <span className="text-[#f43f5e]">{a.late_rate_pct}% late</span>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      {/* High-Risk Orders */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[#f4f4f5]">
            <TrendingUp className="h-4 w-4 text-[#f43f5e]" />
            Highest Predicted Late-Delivery Risk Orders (Holdout Window)
          </h3>
          <span className="rounded-md border border-[#27272a] bg-[#09090b] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[#a1a1aa]">
            {orders.length} scored orders
          </span>
        </div>

        {orders.length === 0 ? (
          <p className="rounded-lg border border-dashed border-[#27272a] bg-[#09090b] p-4 text-xs text-[#a1a1aa]">
            No high-risk holdout orders returned.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-xs">
              <thead className="border-b border-[#27272a] text-[#a1a1aa]">
                <tr>
                  <th className="py-2.5 pr-4 font-medium">Order ID</th>
                  <th className="py-2.5 pr-4 font-medium">Date</th>
                  <th className="py-2.5 pr-4 font-medium">Route</th>
                  <th className="py-2.5 pr-4 font-medium">Risk Score</th>
                  <th className="py-2.5 pr-4 font-medium">Actual Late?</th>
                  <th className="py-2.5 font-medium">Drivers</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#27272a]/70 text-[#f4f4f5]">
                {orders.map((o) => (
                  <tr key={o.order_id} className="hover:bg-[#09090b]/60">
                    <td className="py-2.5 pr-4 font-mono text-[11px] text-[#0ea5e9]">
                      {o.order_id}
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums text-[#d4d4d8]">
                      {o.purchase_date}
                    </td>
                    <td className="py-2.5 pr-4 font-mono">{o.route}</td>
                    <td className="py-2.5 pr-4 font-semibold tabular-nums text-[#f43f5e]">
                      {Math.round(o.risk_score * 100)}%
                    </td>
                    <td className="py-2.5 pr-4">
                      {o.actual_is_late ? (
                        <span className="inline-flex items-center rounded-md border border-[#f43f5e]/30 bg-[#f43f5e]/10 px-2 py-0.5 text-[11px] font-medium text-[#f43f5e]">
                          Yes
                        </span>
                      ) : (
                        <span className="inline-flex items-center rounded-md border border-[#27272a] bg-[#09090b] px-2 py-0.5 text-[11px] text-[#a1a1aa]">
                          No
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 text-[#d4d4d8]">{o.key_drivers.join(", ")}</td>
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

