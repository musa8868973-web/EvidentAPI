import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  EmptyState,
  ErrorBanner,
  PageHeader,
  TableSkeleton,
} from "../components/PagePrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { ApiError, api } from "../services/api";
import type { Monitor } from "../types/api";

export function ReportsPage({ monitors }: { monitors: Monitor[] }) {
  const { activeTeam, demoMode } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [selectedMonitorId, setSelectedMonitorId] = useState<string>("");
  const [preset, setPreset] = useState<"daily" | "weekly" | "monthly">("monthly");
  const [timezone, setTimezone] = useState("UTC");
  const [actionError, setActionError] = useState<string | null>(null);

  const monitorId = selectedMonitorId || monitors[0]?.id || "";

  const slaQuery = useQuery({
    queryKey: ["sla", activeTeam?.id, monitorId, preset, timezone],
    queryFn: () => api.reports.sla(activeTeam!.id, monitorId, preset, timezone),
    enabled: !demoMode && Boolean(activeTeam?.id && monitorId),
  });

  const reportsQuery = useQuery({
    queryKey: ["reports", activeTeam?.id, monitorId],
    queryFn: () => api.reports.list(activeTeam!.id, monitorId),
    enabled: !demoMode && Boolean(activeTeam?.id && monitorId),
  });

  const generateMutation = useMutation({
    mutationFn: () => api.reports.generate(activeTeam!.id, monitorId, preset, timezone),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ["reports", activeTeam?.id, monitorId] });
      showToast("PDF SLA report generated", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to generate PDF report.";
      setActionError(msg);
      showToast(msg, "error");
    },
  });

  async function copySha(sha: string) {
    try {
      await navigator.clipboard.writeText(sha);
      showToast("SHA-256 digest copied", "success");
    } catch {
      showToast("Clipboard unavailable", "error");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="SLA & Reliability Reports"
        subtitle="Inspect transparent SLA calculations and generate SHA-256 verified PDF evidence reports."
      />

      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-hairline bg-card p-4">
        <div className="min-w-[200px] flex-1">
          <label className="mb-1 block text-xs font-medium text-ink-secondary">Monitor</label>
          <select
            value={monitorId}
            onChange={(e) => setSelectedMonitorId(e.target.value)}
            className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
          >
            {monitors.length === 0 ? <option value="">No monitors available</option> : null}
            {monitors.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-ink-secondary">Period</label>
          <select
            value={preset}
            onChange={(e) => setPreset(e.target.value as "daily" | "weekly" | "monthly")}
            className="rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
          >
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-ink-secondary">Timezone</label>
          <input
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="w-36 rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
          />
        </div>

        <button
          type="button"
          disabled={demoMode || !monitorId || generateMutation.isPending}
          onClick={() => generateMutation.mutate()}
          className="rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white hover:bg-teal/90 disabled:opacity-50"
        >
          {generateMutation.isPending ? "Generating PDF…" : "Generate PDF Report"}
        </button>
      </div>

      {actionError ? <ErrorBanner message={actionError} /> : null}

      {demoMode ? (
        <div className="rounded-xl border border-hairline bg-card p-6 text-sm text-ink-secondary">
          PDF generation and live SLA calculations require an authenticated backend session.
        </div>
      ) : slaQuery.data ? (
        <div className="space-y-4 rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Live SLA Calculation Breakdown</h2>
            <span
              className={`rounded-md px-2.5 py-0.5 text-xs font-semibold ${
                slaQuery.data.sla_met ? "bg-teal-soft text-ok" : "bg-alert-bg text-alert-fg"
              }`}
            >
              {slaQuery.data.sla_met ? "SLA Met" : "SLA Not Met"} (Target {slaQuery.data.sla_target}
              %)
            </span>
          </div>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div>
              <div className="text-xs text-ink-muted">Measured Uptime</div>
              <div className="font-mono text-xl font-semibold text-ink">
                {slaQuery.data.uptime_pct}%
              </div>
            </div>
            <div>
              <div className="text-xs text-ink-muted">Downtime</div>
              <div className="font-mono text-xl font-semibold text-ink">
                {slaQuery.data.downtime_seconds}s
              </div>
            </div>
            <div>
              <div className="text-xs text-ink-muted">Missing Evidence</div>
              <div className="font-mono text-xl font-semibold text-ink">
                {slaQuery.data.missing_seconds}s
              </div>
            </div>
            <div>
              <div className="text-xs text-ink-muted">Maint. Excluded</div>
              <div className="font-mono text-xl font-semibold text-ink">
                {slaQuery.data.excluded_maintenance_seconds}s
              </div>
            </div>
          </div>
          <p className="text-xs text-ink-secondary">{slaQuery.data.methodology}</p>
        </div>
      ) : null}

      {!demoMode ? (
        <div className="overflow-hidden rounded-xl border border-hairline bg-card">
          <div className="border-b border-hairline px-5 py-3 text-sm font-semibold text-ink">
            Generated PDF Reports
          </div>
          {reportsQuery.isLoading ? (
            <TableSkeleton rows={3} />
          ) : !reportsQuery.data || reportsQuery.data.length === 0 ? (
            <EmptyState
              title="No PDF reports generated yet"
              description="Select a reporting period and timezone above, then generate a SHA-256 verified PDF report."
            />
          ) : (
            <div className="divide-y divide-hairline">
              {reportsQuery.data.map((r) => (
                <div
                  key={r.id}
                  className="flex flex-col justify-between gap-3 p-4 transition-colors hover:bg-canvas/40 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-ink">v{r.version}</span>
                      <span className="font-mono text-xs text-ok">{r.uptime_pct}%</span>
                      <span className="text-xs text-ink-muted">({r.timezone})</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-ink-muted">
                      <span className="break-all">SHA-256: {r.pdf_sha256}</span>
                      <button
                        type="button"
                        onClick={() => void copySha(r.pdf_sha256)}
                        className="rounded border border-hairline px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary transition hover:bg-canvas hover:text-ink"
                      >
                        Copy
                      </button>
                    </div>
                  </div>
                  <a
                    href={api.reports.downloadUrl(activeTeam!.id, r.id)}
                    className="inline-flex shrink-0 items-center rounded-lg border border-hairline px-3 py-1.5 text-xs font-semibold text-teal transition hover:bg-teal-soft"
                  >
                    Download PDF
                  </a>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
