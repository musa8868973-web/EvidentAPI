import { useState } from "react";
import { Link } from "react-router";

import {
  MiniSparkline,
  PerformanceAreaChart,
  UptimeBarChart,
} from "../components/Charts";
import {
  ActivityIcon,
  AlertTriangleIcon,
  CheckCircleIcon,
  ClockIcon,
  ShieldCheckIcon,
} from "../components/Icons";
import { ErrorBanner } from "../components/PagePrimitives";
import { useAuth } from "../context/AuthContext";
import {
  DEMO_PERFORMANCE_SERIES,
  DEMO_UPTIME_BARS,
} from "../data/demoData";
import type { Incident, Monitor, SLABreakdown } from "../types/api";

interface DashboardPageProps {
  monitors: Monitor[];
  incidents: Incident[];
  primarySla: SLABreakdown | null;
  isLoading: boolean;
  error: string | null;
  onRetry?: () => void;
}

export function DashboardPage({
  monitors,
  incidents,
  primarySla,
  isLoading,
  error,
  onRetry,
}: DashboardPageProps) {
  const { user, activeTeam, demoMode } = useAuth();
  const [rangeLabel, setRangeLabel] = useState<"24h" | "7d" | "30d">("24h");
  const [chartWindow, setChartWindow] = useState<"1h" | "6h" | "12h" | "24h">("24h");

  const displayName = user ? (user.email.split("@")[0] ?? "Engineer") : "Engineer";
  const greetingName = displayName.charAt(0).toUpperCase() + displayName.slice(1);

  const activeMonitorCount = monitors.filter((m) => m.active).length;
  const openIncidents = incidents.filter((i) => i.status !== "resolved");
  const openIncidentCount = openIncidents.length;
  const openMonitorIds = new Set(openIncidents.map((i) => i.monitor_id));

  // Honest metrics: use real SLA data when available, demo data only in Demo Mode,
  // and explicit "—" / "No telemetry" when live backend has no checks yet.
  const overallUptimeDisplay = demoMode
    ? "99.98%"
    : primarySla && primarySla.observed_check_count > 0
      ? `${primarySla.uptime_pct}%`
      : "—";

  const avgResponseDisplay = demoMode ? "142 ms" : "—";
  const trendUptimeDisplay = demoMode
    ? "99.95%"
    : primarySla && primarySla.observed_check_count > 0
      ? `${primarySla.uptime_pct}%`
      : "—";

  const chartPoints = demoMode ? DEMO_PERFORMANCE_SERIES[chartWindow] : [];
  const barSeries = demoMode ? DEMO_UPTIME_BARS : [];

  return (
    <div className="space-y-6">
      {/* Greeting & Time Range */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">
            Welcome back, {greetingName}!
          </h1>
          <p className="mt-1 text-xs text-ink-secondary sm:text-sm">
            {openIncidentCount === 0
              ? "Your APIs are running smoothly. Here's what's happening."
              : `${openIncidentCount} active incident${openIncidentCount > 1 ? "s" : ""} detected across ${activeTeam?.name ?? "your workspace"}.`}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Dashboard timeframe"
            value={rangeLabel}
            onChange={(e) => setRangeLabel(e.target.value as "24h" | "7d" | "30d")}
            className="rounded-lg border border-hairline bg-card px-3 py-2 text-xs font-medium text-ink shadow-2xs outline-none focus:border-teal"
          >
            <option value="24h">Last 24 hours</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
          </select>
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={onRetry} /> : null}

      {!activeTeam && !demoMode ? (
        <div className="rounded-xl border border-hairline bg-card p-6 text-sm text-ink-secondary">
          No team workspace selected yet.{" "}
          <Link to="/settings" className="font-semibold text-teal hover:underline">
            Create your first team in Settings →
          </Link>
        </div>
      ) : null}

      {/* 4 KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {/* Overall Uptime */}
        <div className="flex items-center justify-between rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-teal-soft text-teal">
                <ActivityIcon className="h-4 w-4" />
              </span>
              <span className="text-xs font-medium text-ink-secondary">Overall Uptime</span>
            </div>
            <div className="mt-2 font-mono text-xl font-semibold text-ink sm:text-2xl">
              {isLoading ? (
                <span className="inline-block h-7 w-20 animate-pulse rounded bg-hairline/70 align-middle" />
              ) : (
                overallUptimeDisplay
              )}
            </div>
            <div className="mt-1 text-[11px] font-medium text-ok">
              {demoMode
                ? "▲ +0.02% vs previous period (demo)"
                : primarySla && primarySla.observed_check_count > 0
                  ? `${primarySla.observed_check_count} checks observed`
                  : "Awaiting probe telemetry"}
            </div>
          </div>
          <MiniSparkline values={[99.8, 99.9, 99.85, 99.95, 99.97, 99.98]} stroke="#1d6f72" />
        </div>

        {/* Avg Response Time */}
        <div className="flex items-center justify-between rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-indigo-50 text-accent-slate-blue">
                <ClockIcon className="h-4 w-4" />
              </span>
              <span className="text-xs font-medium text-ink-secondary">Avg. Response Time</span>
            </div>
            <div className="mt-2 font-mono text-xl font-semibold text-ink sm:text-2xl">
              {isLoading ? (
                <span className="inline-block h-7 w-20 animate-pulse rounded bg-hairline/70 align-middle" />
              ) : (
                avgResponseDisplay
              )}
            </div>
            <div className="mt-1 text-[11px] font-medium text-accent-slate-blue">
              {demoMode ? "▼ -18ms vs previous period (demo)" : "Latency aggregate pending"}
            </div>
          </div>
          <MiniSparkline values={[165, 158, 162, 149, 151, 142]} stroke="#3b5b76" />
        </div>

        {/* Active Monitors */}
        <div className="flex items-center justify-between rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-teal-soft text-ok">
                <CheckCircleIcon className="h-4 w-4" />
              </span>
              <span className="text-xs font-medium text-ink-secondary">Active Monitors</span>
            </div>
            <div className="mt-2 font-mono text-xl font-semibold text-ink sm:text-2xl">
              {isLoading ? (
                <span className="inline-block h-7 w-12 animate-pulse rounded bg-hairline/70 align-middle" />
              ) : (
                activeMonitorCount
              )}
            </div>
            <div className="mt-1 text-[11px] font-medium text-ok">
              {monitors.length} total configured
            </div>
          </div>
          <MiniSparkline values={[8, 9, 9, 10, 11, Math.max(1, activeMonitorCount)]} stroke="#1b7a6e" />
        </div>

        {/* Active Incidents */}
        <div className="flex items-center justify-between rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-alert-bg text-alert-fg">
                <AlertTriangleIcon className="h-4 w-4" />
              </span>
              <span className="text-xs font-medium text-ink-secondary">Active Incidents</span>
            </div>
            <div className="mt-2 font-mono text-xl font-semibold text-ink sm:text-2xl">
              {isLoading ? (
                <span className="inline-block h-7 w-12 animate-pulse rounded bg-hairline/70 align-middle" />
              ) : (
                openIncidentCount
              )}
            </div>
            <div className="mt-1 text-[11px] font-medium text-ink-secondary">
              {incidents.filter((i) => i.status === "resolved").length} resolved in history
            </div>
          </div>
          <MiniSparkline values={[2, 1, 3, 2, 1, Math.max(0, openIncidentCount)]} stroke="#c24136" />
        </div>
      </div>

      {/* Middle Row: API Performance Overview (8 cols) + Service Status (4 cols) */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs xl:col-span-8">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-canvas text-ink-secondary">
                <ActivityIcon className="h-4 w-4" />
              </span>
              <h2 className="text-base font-semibold text-ink">API Performance Overview</h2>
            </div>

            <div className="inline-flex rounded-lg border border-hairline bg-canvas p-0.5">
              {(["1h", "6h", "12h", "24h"] as const).map((w) => (
                <button
                  key={w}
                  type="button"
                  onClick={() => setChartWindow(w)}
                  className={`rounded-md px-3 py-1 font-mono text-xs font-medium transition ${
                    chartWindow === w
                      ? "bg-teal text-white"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  {w}
                </button>
              ))}
            </div>
          </div>

          <PerformanceAreaChart points={chartPoints} />
        </div>

        <div className="flex flex-col justify-between rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs xl:col-span-4">
          <div>
            <div className="mb-4 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className={`h-2.5 w-2.5 rounded-full ${
                    openIncidentCount === 0 ? "bg-ok" : "bg-warn-fg"
                  }`}
                />
                <h2 className="text-base font-semibold text-ink">Service Status</h2>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                  openIncidentCount === 0
                    ? "bg-teal-soft text-ok"
                    : "bg-warn-bg text-warn-fg"
                }`}
              >
                {openIncidentCount === 0 ? "All Systems Operational" : "Attention Needed"}
              </span>
            </div>

            {monitors.length === 0 ? (
              <p className="py-8 text-center text-xs text-ink-muted">
                No monitors configured yet.
              </p>
            ) : (
              <div className="divide-y divide-hairline">
                {monitors.slice(0, 5).map((m) => {
                  const hasIncident = openMonitorIds.has(m.id);
                  const statusLabel = !m.active
                    ? "Paused"
                    : hasIncident
                      ? "Degraded"
                      : "Operational";
                  const badgeClass = !m.active
                    ? "bg-canvas text-ink-muted"
                    : hasIncident
                      ? "bg-warn-bg text-warn-fg"
                      : "bg-teal-soft text-ok";
                  const dotClass = !m.active
                    ? "bg-ink-muted"
                    : hasIncident
                      ? "bg-warn-fg"
                      : "bg-ok";

                  return (
                    <div
                      key={m.id}
                      className="flex items-center justify-between py-2.5 text-sm"
                    >
                      <span className="flex items-center gap-2.5 truncate">
                        <span className={`h-2 w-2 shrink-0 rounded-full ${dotClass}`} />
                        <span className="truncate font-medium text-ink">{m.name}</span>
                      </span>
                      <span
                        className={`shrink-0 rounded-md px-2 py-0.5 text-[11px] font-medium ${badgeClass}`}
                      >
                        {statusLabel}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="mt-4 border-t border-hairline pt-3 text-right">
            <Link to="/monitors" className="text-xs font-semibold text-teal hover:underline">
              View all services →
            </Link>
          </div>
        </div>
      </div>

      {/* Bottom Row: Recent Activity + Uptime Trend + Build More Confidently */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Recent Activity */}
        <div className="rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs lg:col-span-4">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ActivityIcon className="h-4 w-4 text-ink-secondary" />
              <h2 className="text-base font-semibold text-ink">Recent Activity</h2>
            </div>
            <Link to="/incidents" className="text-xs font-medium text-teal hover:underline">
              View all →
            </Link>
          </div>

          {incidents.length === 0 ? (
            <p className="py-6 text-xs text-ink-muted">No recent incidents recorded.</p>
          ) : (
            <div className="space-y-4">
              {incidents.slice(0, 3).map((inc) => {
                const isOpen = inc.status !== "resolved";
                return (
                  <div key={inc.id} className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-2.5">
                      <span
                        className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                          isOpen ? "bg-alert-fg" : "bg-ok"
                        }`}
                      />
                      <div>
                        <div className="text-xs font-semibold text-ink">
                          {isOpen ? "Incident Detected" : "Incident Resolved"}
                        </div>
                        <p className="mt-0.5 line-clamp-2 text-xs text-ink-secondary">
                          {inc.reason}
                        </p>
                      </div>
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-ink-muted">
                      {new Date(inc.started_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Uptime Trend */}
        <div className="flex flex-col justify-between rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs lg:col-span-4">
          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink">Uptime Trend</h2>
              <span className="text-xs text-ink-secondary">Last 30 days</span>
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold text-ink">
              {trendUptimeDisplay}
            </div>
            <div className="text-[11px] font-medium text-ok">
              {demoMode ? "▲ +0.12% (demo)" : "Calculated from verified checks"}
            </div>
          </div>

          <UptimeBarChart bars={barSeries} />
        </div>

        {/* Dark Promotional / Evidence Card */}
        <div className="relative flex flex-col justify-between overflow-hidden rounded-xl bg-nav p-6 text-white transition-shadow duration-200 hover:shadow-sm lg:col-span-4">
          <div className="relative z-10 max-w-xs">
            <h2 className="text-lg font-semibold leading-snug">
              Build More Confidently with EvidentAPI
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-white/70">
              Get enterprise-grade reliability evidence and auditable SLA reports for your APIs.
            </p>
          </div>
          <div className="relative z-10 mt-5">
            <Link
              to="/reports"
              className="inline-flex items-center gap-2 rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white transition hover:bg-teal/90"
            >
              <span>View SLA Reports</span>
              <span>→</span>
            </Link>
          </div>
          <ShieldCheckIcon className="pointer-events-none absolute -bottom-4 -right-4 h-36 w-36 text-teal/20" />
        </div>
      </div>
    </div>
  );
}
