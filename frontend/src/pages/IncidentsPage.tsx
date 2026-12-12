import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import {
  EmptyState,
  ErrorBanner,
  PageHeader,
  TableSkeleton,
} from "../components/PagePrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { api } from "../services/api";
import type { Incident, Monitor } from "../types/api";

interface IncidentsPageProps {
  incidents: Incident[];
  monitors: Monitor[];
  isLoading: boolean;
  error: string | null;
  onRetry?: () => void;
}

export function IncidentsPage({
  incidents,
  monitors,
  isLoading,
  error,
  onRetry,
}: IncidentsPageProps) {
  const { activeTeam, demoMode } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "open" | "acknowledged" | "resolved">(
    "all",
  );

  const monitorById = useMemo(() => new Map(monitors.map((m) => [m.id, m])), [monitors]);

  const filteredIncidents = useMemo(() => {
    const q = search.trim().toLowerCase();
    return incidents.filter((inc) => {
      if (statusFilter !== "all" && inc.status !== statusFilter) return false;
      if (!q) return true;
      const monName = monitorById.get(inc.monitor_id)?.name.toLowerCase() ?? "";
      return (
        monName.includes(q) ||
        inc.reason.toLowerCase().includes(q) ||
        inc.severity.toLowerCase().includes(q)
      );
    });
  }, [incidents, monitorById, search, statusFilter]);

  const ackMutation = useMutation({
    mutationFn: (incidentId: string) => {
      if (!activeTeam) throw new Error("No team");
      return api.incidents.acknowledge(activeTeam.id, incidentId);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["incidents", activeTeam?.id] });
      showToast("Incident acknowledged", "success");
    },
    onError: (err) => {
      showToast(err instanceof Error ? err.message : "Failed to acknowledge incident", "error");
    },
  });

  const timelineQuery = useQuery({
    queryKey: ["incident-timeline", activeTeam?.id, selectedIncidentId],
    queryFn: () => api.incidents.timeline(activeTeam!.id, selectedIncidentId!),
    enabled: !demoMode && Boolean(activeTeam?.id && selectedIncidentId),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Incidents"
        subtitle="Track confirmed outages, acknowledge active incidents, and inspect check timelines."
      />

      {error ? <ErrorBanner message={error} onRetry={onRetry} /> : null}

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-hairline bg-card p-3.5">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by monitor, reason, or severity..."
          className="min-w-56 flex-1 rounded-lg border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink outline-none transition-colors placeholder:text-ink-muted focus:border-teal focus:bg-card"
        />
        <select
          aria-label="Filter incidents by status"
          value={statusFilter}
          onChange={(e) =>
            setStatusFilter(e.target.value as "all" | "open" | "acknowledged" | "resolved")
          }
          className="rounded-lg border border-hairline bg-canvas px-3 py-1.5 text-xs font-medium text-ink outline-none focus:border-teal"
        >
          <option value="all">All Statuses</option>
          <option value="open">Open</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
        </select>
        {(search.trim() !== "" || statusFilter !== "all") && (
          <button
            type="button"
            onClick={() => {
              setSearch("");
              setStatusFilter("all");
            }}
            className="rounded-lg border border-hairline px-3 py-1.5 text-xs font-medium text-ink-secondary transition hover:bg-canvas hover:text-ink"
          >
            Clear
          </button>
        )}
      </div>

      <div className="overflow-hidden rounded-xl border border-hairline bg-card">
        {isLoading ? (
          <TableSkeleton rows={4} />
        ) : filteredIncidents.length === 0 ? (
          <EmptyState
            title={incidents.length === 0 ? "No incidents recorded" : "No matching incidents"}
            description={
              incidents.length === 0
                ? "All monitored endpoints are currently operating without recorded incidents."
                : "Try adjusting your search query or status filter."
            }
          />
        ) : (
          <div className="divide-y divide-hairline">
            {filteredIncidents.map((inc) => {
              const mon = monitorById.get(inc.monitor_id);
              const statusBadge =
                inc.status === "open"
                  ? "bg-alert-bg text-alert-fg"
                  : inc.status === "acknowledged"
                    ? "bg-warn-bg text-warn-fg"
                    : "bg-teal-soft text-ok";
              return (
                <div
                  key={inc.id}
                  className="flex flex-col justify-between gap-4 p-4 transition-colors hover:bg-canvas/40 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold uppercase ${statusBadge}`}
                      >
                        {inc.status}
                      </span>
                      <span className="rounded-md bg-canvas px-2 py-0.5 font-mono text-[11px] uppercase text-ink-secondary">
                        {inc.severity}
                      </span>
                      <span className="text-sm font-semibold text-ink">
                        {mon?.name ?? inc.monitor_id}
                      </span>
                    </div>
                    <p className="text-sm text-ink-secondary">{inc.reason}</p>
                    <div className="font-mono text-xs text-ink-muted">
                      Started: {new Date(inc.started_at).toLocaleString()}
                      {inc.ended_at ? ` · Ended: ${new Date(inc.ended_at).toLocaleString()}` : ""}
                      {` · Confirmation: ${inc.confirmation_type}`}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    {inc.status === "open" && !demoMode ? (
                      <button
                        type="button"
                        onClick={() => ackMutation.mutate(inc.id)}
                        disabled={ackMutation.isPending}
                        className="rounded-lg bg-teal px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal/90"
                      >
                        Acknowledge
                      </button>
                    ) : null}
                    {!demoMode ? (
                      <button
                        type="button"
                        onClick={() =>
                          setSelectedIncidentId((prev) => (prev === inc.id ? null : inc.id))
                        }
                        className="rounded-lg border border-hairline px-3 py-1.5 text-xs font-medium text-ink-secondary hover:bg-canvas"
                      >
                        {selectedIncidentId === inc.id ? "Hide Timeline" : "Timeline"}
                      </button>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {selectedIncidentId && !demoMode ? (
        <div className="animate-fade-in rounded-xl border border-hairline bg-card p-5">
          <h2 className="text-base font-semibold text-ink">Check Evidence Timeline</h2>
          {timelineQuery.isLoading ? (
            <p className="mt-3 text-xs text-ink-muted">Loading check evidence…</p>
          ) : timelineQuery.data && timelineQuery.data.checks.length > 0 ? (
            <div className="mt-3 space-y-2">
              {timelineQuery.data.checks.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between rounded-lg border border-hairline bg-canvas/50 px-3 py-2 font-mono text-xs"
                >
                  <span className={c.success ? "text-ok" : "text-alert-fg"}>
                    {c.success ? "PASS" : "FAIL"} · HTTP {c.status_code ?? "ERR"} ({c.region})
                  </span>
                  <span className="text-ink-muted">
                    {c.response_ms !== null ? `${c.response_ms}ms · ` : ""}
                    {new Date(c.checked_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-3 text-xs text-ink-muted">No surrounding checks recorded.</p>
          )}
        </div>
      ) : null}
    </div>
  );
}
