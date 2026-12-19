import {
  Calendar,
  Cpu,
  Database,
  LayoutDashboard,
  Lock,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import type { HealthResponse } from "../types/nexusiq";

export type ActiveTab = "overview" | "investigations" | "predictive" | "approvals";

interface SidebarProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  pendingApprovals: number;
  publicPreview?: boolean;
  health: HealthResponse | null;
  onRefreshHealth: () => void;
}

const NAV_ITEMS: Array<{
  id: ActiveTab;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "investigations", label: "Investigations", icon: Sparkles },
  { id: "predictive", label: "Predictive Risk", icon: Cpu },
  { id: "approvals", label: "Approvals", icon: ShieldCheck },
];

function CollapsedTooltip({ label }: { label: string }) {
  return (
    <span
      role="tooltip"
      className="pointer-events-none absolute top-1/2 left-full z-50 ml-3 hidden -translate-y-1/2 whitespace-nowrap rounded-md border border-[#27272a] bg-[#101012] px-2.5 py-1.5 text-xs font-medium text-[#f4f4f5] opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100 md:block"
    >
      {label}
    </span>
  );
}

export function Sidebar({
  activeTab,
  onSelectTab,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  pendingApprovals,
  publicPreview = false,
  health,
  onRefreshHealth,
}: SidebarProps) {
  const isHealthy = health?.status === "ok" && health?.database?.connected;
  const datasetDate = health?.olist_as_of_date ?? (publicPreview ? "2018-08-31" : undefined);
  const datasetTooltip = datasetDate
    ? `Dataset As-Of: ${datasetDate}`
    : "Dataset As-Of: Unavailable";
  const dbTooltip = isHealthy
    ? "Postgres + pgvector: Connected"
    : "Database disconnected — Click to retry";

  function handleSelect(tab: ActiveTab) {
    onSelectTab(tab);
    onCloseMobile();
  }

  return (
    <>
      {/* Mobile Drawer Backdrop */}
      {mobileOpen && (
        <div
          aria-hidden="true"
          onClick={onCloseMobile}
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-xs md:hidden"
        />
      )}

      <aside
        aria-label="Primary navigation"
        className={`fixed inset-y-0 left-0 z-40 flex h-dvh shrink-0 flex-col border-r border-[#27272a] bg-[#101012] transition-all duration-200 ease-out md:sticky md:top-0 md:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        } ${collapsed ? "w-64 md:w-[72px]" : "w-64"}`}
      >
        {/* Brand & Collapse / Close Control */}
        <div
          className={`flex h-16 items-center border-b border-[#27272a] px-4 ${
            collapsed ? "md:justify-center md:px-3" : "justify-between"
          }`}
        >
          <div
            className={`flex min-w-0 items-center gap-2.5 ${
              collapsed ? "md:hidden" : "flex"
            }`}
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#0ea5e9]/35 bg-[#0ea5e9]/10 text-sm font-semibold tracking-tight text-[#0ea5e9]">
              S
            </div>
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold tracking-tight text-[#f4f4f5]">
                SentraOps
              </div>
              <div className="truncate text-[11px] text-[#a1a1aa]">
                From Intelligence to Action
              </div>
            </div>
          </div>

          {/* Desktop collapse toggle */}
          <div className="group relative hidden md:block">
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-transparent text-[#a1a1aa] hover:border-[#27272a] hover:bg-[#141416] hover:text-[#f4f4f5]"
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4" />
              ) : (
                <PanelLeftClose className="h-4 w-4" />
              )}
            </button>
            {collapsed && <CollapsedTooltip label="Expand sidebar" />}
          </div>

          {/* Mobile close button */}
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-transparent text-[#a1a1aa] hover:border-[#27272a] hover:bg-[#141416] hover:text-[#f4f4f5] md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Collapsed Brand Monogram (Desktop only) */}
        {collapsed && (
          <div className="hidden justify-center border-b border-[#27272a]/70 py-3 md:flex">
            <div className="group relative">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#0ea5e9]/35 bg-[#0ea5e9]/10 text-sm font-semibold text-[#0ea5e9]">
                S
              </div>
              <CollapsedTooltip label="SentraOps — From Intelligence to Action" />
            </div>
          </div>
        )}

        {/* Navigation Links */}
        <nav
          className={`flex-1 space-y-1 px-2.5 py-4 ${
            collapsed ? "md:overflow-visible" : "overflow-y-auto"
          }`}
        >
          <div
            className={`px-2.5 pb-1.5 text-[10px] font-semibold tracking-[0.12em] text-[#a1a1aa]/70 uppercase ${
              collapsed ? "md:hidden" : "block"
            }`}
          >
            Workspace
          </div>

          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            const showPendingBadge = item.id === "approvals" && pendingApprovals > 0;
            const locked = publicPreview && item.id !== "overview";
            const tooltipText = locked ? `${item.label} — reviewer sign-in required` :
              item.id === "approvals" && pendingApprovals > 0
                ? `${item.label} (${pendingApprovals} pending)`
                : item.label;

            return (
              <div key={item.id} className="group relative">
                <button
                  type="button"
                  onClick={() => handleSelect(item.id)}
                  aria-label={collapsed || locked ? tooltipText : undefined}
                  aria-current={isActive ? "page" : undefined}
                  className={`relative flex w-full items-center rounded-lg border px-2.5 py-2 text-[13px] font-medium ${
                    collapsed ? "justify-between md:justify-center" : "justify-between"
                  } ${
                    isActive
                      ? "border-[#0ea5e9]/30 bg-[#0ea5e9]/12 text-[#f4f4f5]"
                      : "border-transparent text-[#a1a1aa] hover:border-[#27272a] hover:bg-[#141416] hover:text-[#f4f4f5]"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive
                          ? "text-[#0ea5e9]"
                          : "text-[#a1a1aa] group-hover:text-[#f4f4f5]"
                      }`}
                    />
                    <span className={`truncate ${collapsed ? "md:hidden" : "inline"}`}>
                      {item.label}
                    </span>
                  </span>

                  {locked && <Lock aria-hidden="true" className={`h-3.5 w-3.5 shrink-0 text-[#71717a] md:group-hover:text-[#38bdf8] ${collapsed ? "md:hidden" : ""}`} />}
                  {showPendingBadge && (
                    <span
                      className={`ml-2 inline-flex min-w-[20px] items-center justify-center rounded-full border border-[#f59e0b]/35 bg-[#f59e0b]/15 px-1.5 py-0.5 text-[11px] font-medium tabular-nums text-[#f59e0b] ${
                        collapsed ? "md:hidden" : "inline-flex"
                      }`}
                    >
                      {pendingApprovals}
                    </span>
                  )}

                  {showPendingBadge && collapsed && (
                    <span
                      aria-label={`${pendingApprovals} pending approvals`}
                      className="absolute top-1.5 right-1.5 hidden h-2 w-2 rounded-full bg-[#f59e0b] md:block"
                    />
                  )}
                </button>

                {collapsed && <CollapsedTooltip label={tooltipText} />}
              </div>
            );
          })}
        </nav>

        {/* Bottom System Status & Historical Date */}
        <div className="space-y-2 border-t border-[#27272a] p-2.5">
          {/* Historical Dataset Date */}
          <div className="group relative">
            <div
              tabIndex={collapsed ? 0 : undefined}
              aria-label={collapsed ? datasetTooltip : undefined}
              className={`flex items-center rounded-lg border border-[#27272a] bg-[#141416] px-2.5 py-2 ${
                collapsed ? "justify-between md:justify-center" : "justify-between gap-2"
              }`}
            >
              <div className="flex min-w-0 items-center gap-2">
                <Calendar className="h-3.5 w-3.5 shrink-0 text-[#a1a1aa]" />
                <span
                  className={`truncate text-[11px] text-[#a1a1aa] ${
                    collapsed ? "md:hidden" : "inline"
                  }`}
                >
                  Dataset As-Of
                </span>
              </div>
              <span
                className={`font-mono text-[11px] font-medium tabular-nums text-[#f4f4f5] ${
                  collapsed ? "md:hidden" : "inline"
                }`}
              >
                {datasetDate ?? "—"}
              </span>
            </div>
            {collapsed && <CollapsedTooltip label={datasetTooltip} />}
          </div>

          {/* Only authenticated reviewers see database readiness. */}
          {!publicPreview && <div className="group relative">
            <button
              type="button"
              onClick={onRefreshHealth}
              aria-label={collapsed ? dbTooltip : undefined}
              className={`flex w-full items-center rounded-lg border px-2.5 py-2 text-left text-[11px] ${
                collapsed ? "justify-between md:justify-center" : "justify-between gap-2"
              } ${
                isHealthy
                  ? "border-[#10b981]/30 bg-[#10b981]/10 text-[#10b981] hover:bg-[#10b981]/15"
                  : "border-[#f43f5e]/35 bg-[#f43f5e]/10 text-[#f43f5e] hover:bg-[#f43f5e]/15"
              }`}
            >
              <span className="flex min-w-0 items-center gap-2">
                <Database className="h-3.5 w-3.5 shrink-0" />
                <span
                  className={`truncate font-medium ${
                    collapsed ? "md:hidden" : "inline"
                  }`}
                >
                  {isHealthy ? "Postgres + pgvector" : "DB Readiness · Retry"}
                </span>
              </span>
              <span className={collapsed ? "md:hidden" : "inline-flex"}>
                {isHealthy ? (
                  <span className="h-2 w-2 shrink-0 rounded-full bg-[#10b981]" />
                ) : (
                  <RefreshCw className="h-3 w-3 shrink-0" />
                )}
              </span>
            </button>
            {collapsed && <CollapsedTooltip label={dbTooltip} />}
          </div>}
        </div>
      </aside>
    </>
  );
}
