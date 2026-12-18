import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MonthlyMetric, StateDeliveryMetric } from "../types/nexusiq";

interface OverviewChartsProps {
  monthlyTrend: MonthlyMetric[];
  deliveryByState: StateDeliveryMetric[];
}

const SLA_CEILING_PCT = 12;

export function OverviewCharts({ monthlyTrend, deliveryByState }: OverviewChartsProps) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {/* Monthly GMV vs AOV */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold tracking-tight text-[#f4f4f5]">
              2018 Monthly GMV (BRL) vs. Average Order Value
            </h3>
            <p className="mt-0.5 text-xs text-[#a1a1aa]">
              Real Olist orders excluding canceled/unavailable
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="hidden items-center gap-3 text-[11px] text-[#a1a1aa] sm:flex">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-xs bg-[#3f3f46]" />
                GMV
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#0ea5e9]" />
                AOV
              </span>
            </div>
            <span className="rounded-md border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 px-2 py-0.5 font-mono text-[11px] font-medium text-[#0ea5e9]">
              POL-REV-04
            </span>
          </div>
        </div>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={monthlyTrend}>
              <CartesianGrid strokeDasharray="3 3" stroke="#27272a" vertical={false} />
              <XAxis
                dataKey="month"
                stroke="#71717a"
                tick={{ fill: "#a1a1aa", fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: "#27272a" }}
              />
              <YAxis
                yAxisId="left"
                stroke="#71717a"
                tick={{ fill: "#a1a1aa", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                tickFormatter={(v: number) => `${Math.round(v / 1000)}k`}
              />
              <YAxis
                yAxisId="right"
                orientation="right"
                stroke="#0ea5e9"
                tick={{ fill: "#0ea5e9", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                domain={[130, 185]}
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
                labelStyle={{ color: "#a1a1aa", marginBottom: "4px" }}
              />
              <Bar
                yAxisId="left"
                dataKey="gmv_brl"
                name="GMV (BRL)"
                fill="#3f3f46"
                radius={[4, 4, 0, 0]}
              />
              <Line
                yAxisId="right"
                type="monotone"
                dataKey="aov_brl"
                name="AOV (BRL)"
                stroke="#0ea5e9"
                strokeWidth={2}
                dot={{ r: 3, fill: "#0ea5e9", strokeWidth: 0 }}
                activeDot={{ r: 5, fill: "#0ea5e9", stroke: "#09090b", strokeWidth: 2 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Top States by Late Delivery Rate */}
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold tracking-tight text-[#f4f4f5]">
              Top States by Late Delivery Rate (%)
            </h3>
            <p className="mt-0.5 text-xs text-[#a1a1aa]">
              States with 500+ delivered orders vs. 12% SLA ceiling
            </p>
          </div>
          <span className="rounded-md border border-[#f59e0b]/30 bg-[#f59e0b]/10 px-2 py-0.5 font-mono text-[11px] font-medium text-[#f59e0b]">
            POL-LOG-02
          </span>
        </div>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={deliveryByState}>
              <CartesianGrid strokeDasharray="3 3" stroke="#27272a" vertical={false} />
              <XAxis
                dataKey="customer_state"
                stroke="#71717a"
                tick={{ fill: "#a1a1aa", fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: "#27272a" }}
              />
              <YAxis
                stroke="#71717a"
                tick={{ fill: "#a1a1aa", fontSize: 11 }}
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
                labelStyle={{ color: "#a1a1aa", marginBottom: "4px" }}
              />
              <ReferenceLine
                y={SLA_CEILING_PCT}
                stroke="#f59e0b"
                strokeDasharray="4 4"
                label={{
                  value: "12% SLA",
                  position: "insideTopRight",
                  fill: "#f59e0b",
                  fontSize: 11,
                }}
              />
              <Bar dataKey="late_pct" name="Late %" radius={[4, 4, 0, 0]}>
                {deliveryByState.map((entry) => (
                  <Cell
                    key={entry.customer_state}
                    fill={entry.late_pct > SLA_CEILING_PCT ? "#f43f5e" : "#0ea5e9"}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
