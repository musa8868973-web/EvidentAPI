import { useQuery } from "@tanstack/react-query";

import {
  EmptyState,
  PageHeader,
  TableSkeleton,
} from "../components/PagePrimitives";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { Incident, Monitor } from "../types/api";

export function StatusPage({
  monitors,
  incidents,
}: {
  monitors: Monitor[];
  incidents: Incident[];
}) {
  const { activeTeam, demoMode } = useAuth();
  const maintQuery = useQuery({
    queryKey: ["maintenance", activeTeam?.id],
    queryFn: () => api.maintenance.list(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const openIncidents = incidents.filter((i) => i.status !== "resolved");
  const openMonitorIds = new Set(openIncidents.map((i) => i.monitor_id));
  const activeMaintenance = (maintQuery.data ?? []).filter((w) => !w.cancelled_at);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Status Page Preview"
        subtitle="Live workspace service status. Public unauthenticated status pages are scheduled for v2."
        action={
          <span
            className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
              openIncidents.length === 0 ? "bg-teal-soft text-ok" : "bg-warn-bg text-warn-fg"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                openIncidents.length === 0 ? "bg-ok" : "bg-warn-fg"
              }`}
            />
            {openIncidents.length === 0
              ? "All Systems Operational"
              : `${openIncidents.length} Active Incident(s)`}
          </span>
        }
      />

      <div className="rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
        <h2 className="mb-3 text-base font-semibold text-ink">Monitored Services</h2>
        {monitors.length === 0 ? (
          <EmptyState
            title="No monitored services"
            description="Create a monitor in the Monitors page to populate this status overview."
          />
        ) : (
          <div className="divide-y divide-hairline">
            {monitors.map((m) => {
              const degraded = openMonitorIds.has(m.id);
              return (
                <div
                  key={m.id}
                  className="flex items-center justify-between py-3 transition-colors hover:bg-canvas/40"
                >
                  <div>
                    <div className="text-sm font-medium text-ink">{m.name}</div>
                    <div className="font-mono text-xs text-ink-muted">{m.url}</div>
                  </div>
                  <span
                    className={`rounded-md px-2.5 py-0.5 text-xs font-medium ${
                      !m.active
                        ? "bg-canvas text-ink-muted"
                        : degraded
                          ? "bg-warn-bg text-warn-fg"
                          : "bg-teal-soft text-ok"
                    }`}
                  >
                    {!m.active ? "Paused" : degraded ? "Degraded" : "Operational"}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
        <h2 className="mb-3 text-base font-semibold text-ink">Scheduled Maintenance</h2>
        {demoMode ? (
          <p className="text-xs text-ink-muted">No scheduled maintenance in Demo Mode.</p>
        ) : maintQuery.isLoading ? (
          <TableSkeleton rows={2} />
        ) : activeMaintenance.length === 0 ? (
          <EmptyState
            title="No active maintenance windows"
            description="Schedule maintenance windows in Settings when planned downtime is required."
          />
        ) : (
          <div className="space-y-2">
            {activeMaintenance.map((w) => (
              <div
                key={w.id}
                className="rounded-lg border border-hairline bg-canvas/50 p-3 text-xs"
              >
                <div className="font-semibold text-ink">{w.title}</div>
                <div className="mt-0.5 font-mono text-ink-muted">
                  {new Date(w.starts_at).toLocaleString()} → {new Date(w.ends_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
