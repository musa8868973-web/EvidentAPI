import { useQuery } from "@tanstack/react-query";

import { useAuth } from "../context/AuthContext";
import { DEMO_MONITOR_TELEMETRY } from "../data/demoData";
import { api } from "../services/api";
import type { Incident, Monitor } from "../types/api";
import { XIcon } from "./Icons";

export type MonitorHealth = "operational" | "degraded" | "down" | "pending" | "unknown";

export function healthBadgeStyle(health: MonitorHealth): { label: string; classes: string; dot: string } {
  switch (health) {
    case "operational":
      return { label: "Operational", classes: "bg-teal-soft text-ok", dot: "bg-ok" };
    case "degraded":
      return { label: "Degraded", classes: "bg-warn-bg text-warn-fg", dot: "bg-warn-fg" };
    case "down":
      return { label: "Down", classes: "bg-alert-bg text-alert-fg", dot: "bg-alert-fg" };
    case "pending":
      return { label: "Pending", classes: "bg-canvas text-ink-secondary", dot: "bg-ink-muted" };
    default:
      return { label: "Unknown", classes: "bg-canvas text-ink-muted", dot: "bg-ink-muted" };
  }
}

interface ResponseChartProps {
  points: { label: string; value: number }[];
}

function ResponseTimeChart({ points }: ResponseChartProps) {
  if (points.length === 0) {
    return (
      <div className="flex h-36 items-center justify-center rounded-lg border border-dashed border-hairline bg-canvas/50 text-xs text-ink-muted">
        No response-time telemetry recorded yet.
      </div>
    );
  }

  const w = 520;
  const h = 140;
  const padL = 42;
  const padR = 14;
  const padT = 14;
  const padB = 24;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const maxVal = Math.max(100, ...points.map((p) => p.value)) * 1.15;

  const coords = points.map((p, idx) => {
    const x = padL + (points.length === 1 ? plotW / 2 : (idx / (points.length - 1)) * plotW);
    const y = padT + (1 - p.value / maxVal) * plotH;
    return { x, y, ...p };
  });

  const line = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
    .join(" ");
  const area = `${line} L ${coords[coords.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-36 w-full select-none">
      <defs>
        <linearGradient id="respTealGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#3b5b76" stopOpacity="0.22" />
          <stop offset="100%" stopColor="#3b5b76" stopOpacity="0.01" />
        </linearGradient>
      </defs>
      {[0, 0.5, 1].map((frac) => {
        const y = padT + (1 - frac) * plotH;
        const ms = Math.round(maxVal * frac);
        return (
          <g key={frac}>
            <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="#e2e8ea" strokeWidth={1} />
            <text x={padL - 6} y={y + 3} textAnchor="end" className="fill-ink-muted font-mono text-[9px]">
              {ms}ms
            </text>
          </g>
        );
      })}
      <path d={area} fill="url(#respTealGrad)" />
      <path d={line} fill="none" stroke="#3b5b76" strokeWidth={2} strokeLinejoin="round" />
      {coords.map((c, idx) => (
        <g key={`${c.label}-${idx}`}>
          <circle cx={c.x} cy={c.y} r={3} fill="#3b5b76" />
          <text x={c.x} y={h - 6} textAnchor="middle" className="fill-ink-muted font-mono text-[9px]">
            {c.label}
          </text>
        </g>
      ))}
    </svg>
  );
}

interface MonitorDetailsDrawerProps {
  monitor: Monitor;
  health: MonitorHealth;
  incidents: Incident[];
  onClose: () => void;
  onEdit: (monitor: Monitor) => void;
}

export function MonitorDetailsDrawer({
  monitor,
  health,
  incidents,
  onClose,
  onEdit,
}: MonitorDetailsDrawerProps) {
  const { activeTeam, demoMode } = useAuth();
  const demo = demoMode ? DEMO_MONITOR_TELEMETRY[monitor.id] : undefined;

  const slaQuery = useQuery({
    queryKey: ["monitor-detail-sla", activeTeam?.id, monitor.id],
    queryFn: () => api.reports.sla(activeTeam!.id, monitor.id, "daily", "UTC"),
    enabled: !demoMode && Boolean(activeTeam?.id),
    retry: false,
  });

  const latestIncidentId = incidents[0]?.id;
  const timelineQuery = useQuery({
    queryKey: ["monitor-detail-timeline", activeTeam?.id, latestIncidentId],
    queryFn: () => api.incidents.timeline(activeTeam!.id, latestIncidentId!),
    enabled: !demoMode && Boolean(activeTeam?.id && latestIncidentId),
    retry: false,
  });

  const badge = healthBadgeStyle(health);

  const recentChecks = demoMode
    ? (demo?.recentChecks ?? [])
    : (timelineQuery.data?.checks ?? []).map((c) => ({
        id: c.id,
        region: c.region,
        checkedAt: c.checked_at,
        statusCode: c.status_code ?? 0,
        responseMs: c.response_ms ?? 0,
        success: c.success,
      }));

  const responseSeries = demoMode
    ? (demo?.responseSeries ?? [])
    : recentChecks
        .filter((c) => c.responseMs > 0)
        .slice(-8)
        .map((c) => ({
          label: new Date(c.checkedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          value: c.responseMs,
        }));

  return (
    <div className="animate-fade-in fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-[1px]">
      <div className="animate-drawer-enter flex h-full w-full max-w-2xl flex-col bg-card shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-hairline px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate text-lg font-semibold text-ink">{monitor.name}</h2>
              <span
                className={`inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-medium ${badge.classes}`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${badge.dot}`} />
                {badge.label}
              </span>
              <span
                className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                  monitor.active ? "bg-canvas text-ink" : "bg-canvas text-ink-muted"
                }`}
              >
                {monitor.active ? "Active" : "Paused"}
              </span>
            </div>
            <p className="mt-1 truncate font-mono text-xs text-ink-secondary">
              {monitor.method} {monitor.url}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => onEdit(monitor)}
              className="rounded-lg border border-hairline px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-canvas"
            >
              Edit
            </button>
            <button
              type="button"
              aria-label="Close details"
              onClick={onClose}
              className="rounded-lg border border-hairline p-1.5 text-ink-secondary hover:bg-canvas"
            >
              <XIcon className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          {/* Uptime History & SLA */}
          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">Uptime & SLA Summary (24h)</h3>
              {demoMode ? (
                <span className="rounded bg-warn-bg px-2 py-0.5 text-[10px] font-semibold text-warn-fg">
                  Demo Sample
                </span>
              ) : null}
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
                <div className="text-[11px] text-ink-muted">Measured Uptime</div>
                <div className="mt-1 font-mono text-base font-semibold text-ink">
                  {demoMode
                    ? `${demo?.uptimePct ?? "—"}%`
                    : slaQuery.data && slaQuery.data.observed_check_count > 0
                      ? `${slaQuery.data.uptime_pct}%`
                      : "—"}
                </div>
              </div>
              <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
                <div className="text-[11px] text-ink-muted">SLA Target</div>
                <div className="mt-1 font-mono text-base font-semibold text-ink">
                  {monitor.sla_target}%
                </div>
              </div>
              <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
                <div className="text-[11px] text-ink-muted">Checks Observed</div>
                <div className="mt-1 font-mono text-base font-semibold text-ink">
                  {demoMode
                    ? recentChecks.length
                    : slaQuery.data
                      ? slaQuery.data.observed_check_count
                      : "—"}
                </div>
              </div>
              <div className="rounded-lg border border-hairline bg-canvas/50 p-3">
                <div className="text-[11px] text-ink-muted">Incidents</div>
                <div className="mt-1 font-mono text-base font-semibold text-ink">
                  {incidents.length}
                </div>
              </div>
            </div>
          </section>

          {/* Response-Time Chart */}
          <section className="space-y-2">
            <h3 className="text-sm font-semibold text-ink">Response Time</h3>
            <div className="rounded-xl border border-hairline bg-card p-3">
              <ResponseTimeChart points={responseSeries} />
            </div>
          </section>

          {/* Recent Checks */}
          <section className="space-y-2">
            <h3 className="text-sm font-semibold text-ink">Recent Checks</h3>
            {recentChecks.length === 0 ? (
              <div className="rounded-lg border border-dashed border-hairline bg-canvas/50 p-4 text-xs text-ink-muted">
                No check records available yet for this monitor.
              </div>
            ) : (
              <div className="divide-y divide-hairline rounded-xl border border-hairline">
                {recentChecks.slice(0, 6).map((chk) => (
                  <div
                    key={chk.id}
                    className="flex items-center justify-between px-3 py-2 font-mono text-xs"
                  >
                    <span className={chk.success ? "text-ok" : "text-alert-fg"}>
                      {chk.success ? "PASS" : "FAIL"} · HTTP {chk.statusCode || "ERR"} ({chk.region})
                    </span>
                    <span className="text-ink-muted">
                      {chk.responseMs > 0 ? `${chk.responseMs}ms · ` : ""}
                      {new Date(chk.checkedAt).toLocaleString()}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Configuration */}
          <section className="space-y-2">
            <h3 className="text-sm font-semibold text-ink">Configuration</h3>
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-hairline bg-canvas/40 p-4 text-xs">
              <div>
                <span className="text-ink-muted">Interval</span>
                <div className="mt-0.5 font-mono font-medium text-ink">
                  {monitor.interval_seconds}s
                </div>
              </div>
              <div>
                <span className="text-ink-muted">Timeout</span>
                <div className="mt-0.5 font-mono font-medium text-ink">
                  {monitor.timeout_ms}ms
                </div>
              </div>
              <div>
                <span className="text-ink-muted">Expected Status Codes</span>
                <div className="mt-0.5 font-mono font-medium text-ink">
                  {monitor.expected_status_codes.join(", ")}
                </div>
              </div>
              <div>
                <span className="text-ink-muted">Encrypted Request Config</span>
                <div className="mt-0.5 font-mono font-medium text-ink">
                  {monitor.has_request_config ? "Configured (AES-256-GCM)" : "None"}
                </div>
              </div>
            </div>
          </section>

          {/* Related Incidents */}
          <section className="space-y-2">
            <h3 className="text-sm font-semibold text-ink">
              Related Incidents ({incidents.length})
            </h3>
            {incidents.length === 0 ? (
              <p className="text-xs text-ink-muted">No incidents recorded for this monitor.</p>
            ) : (
              <div className="space-y-2">
                {incidents.map((inc) => (
                  <div
                    key={inc.id}
                    className="rounded-lg border border-hairline bg-canvas/40 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between font-semibold text-ink">
                      <span className="uppercase">{inc.status}</span>
                      <span className="font-mono text-[11px] text-ink-muted">
                        {new Date(inc.started_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="mt-1 text-ink-secondary">{inc.reason}</p>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
