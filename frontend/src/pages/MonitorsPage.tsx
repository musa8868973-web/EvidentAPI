import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { MoreVerticalIcon, RefreshIcon, SearchIcon, XIcon } from "../components/Icons";
import {
  MonitorDetailsDrawer,
  healthBadgeStyle,
  type MonitorHealth,
} from "../components/MonitorDetailsDrawer";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { DEMO_MONITOR_TELEMETRY } from "../data/demoData";
import { ApiError, api } from "../services/api";
import type { Incident, Monitor } from "../types/api";

interface MonitorsPageProps {
  monitors: Monitor[];
  incidents: Incident[];
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}

type SortOption = "name_asc" | "name_desc" | "newest" | "sla_desc";

function deriveMonitorHealth(
  monitor: Monitor,
  monitorIncidents: Incident[],
  demoMode: boolean,
): MonitorHealth {
  if (demoMode) {
    return DEMO_MONITOR_TELEMETRY[monitor.id]?.health ?? "unknown";
  }
  const open = monitorIncidents.find((i) => i.status !== "resolved");
  if (open) {
    return open.severity === "minor" ? "degraded" : "down";
  }
  if (!monitor.active) {
    return "unknown";
  }
  return "pending";
}

function formatRelativeTime(iso: string | null): string {
  if (!iso) return "—";
  const diffSec = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return new Date(iso).toLocaleDateString();
}

export function MonitorsPage({
  monitors,
  incidents,
  isLoading,
  error,
  onRetry,
}: MonitorsPageProps) {
  const { activeTeam, demoMode } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();

  // Search, filter & sort
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "paused">("all");
  const [healthFilter, setHealthFilter] = useState<"all" | MonitorHealth>("all");
  const [sortBy, setSortBy] = useState<SortOption>("name_asc");

  // Row menu, details drawer, delete confirmation, create/edit modal
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [detailMonitor, setDetailMonitor] = useState<Monitor | null>(null);
  const [confirmDeactivate, setConfirmDeactivate] = useState<Monitor | null>(null);
  const [editingMonitor, setEditingMonitor] = useState<Monitor | null>(null);
  const [showFormModal, setShowFormModal] = useState(false);

  // Create/Edit form fields
  const [name, setName] = useState("");
  const [url, setUrl] = useState("https://");
  const [method, setMethod] = useState("GET");
  const [expectedCodesText, setExpectedCodesText] = useState("200");
  const [intervalSeconds, setIntervalSeconds] = useState(60);
  const [timeoutMs, setTimeoutMs] = useState(5000);
  const [slaTarget, setSlaTarget] = useState("99.90");
  const [formError, setFormError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    function onWindowClick() {
      setOpenMenuId(null);
    }
    window.addEventListener("click", onWindowClick);
    return () => window.removeEventListener("click", onWindowClick);
  }, []);

  const incidentsByMonitor = useMemo(() => {
    const map = new Map<string, Incident[]>();
    for (const inc of incidents) {
      const arr = map.get(inc.monitor_id) ?? [];
      arr.push(inc);
      map.set(inc.monitor_id, arr);
    }
    return map;
  }, [incidents]);

  const enrichedMonitors = useMemo(() => {
    return monitors.map((m) => {
      const mIncidents = incidentsByMonitor.get(m.id) ?? [];
      const health = deriveMonitorHealth(m, mIncidents, demoMode);
      const demo = demoMode ? DEMO_MONITOR_TELEMETRY[m.id] : undefined;
      return {
        monitor: m,
        health,
        incidents: mIncidents,
        lastCheckedAt: demo?.lastCheckedAt ?? null,
        responseMs: demo?.avgResponseMs ?? null,
      };
    });
  }, [monitors, incidentsByMonitor, demoMode]);

  const filteredMonitors = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = enrichedMonitors.filter(({ monitor, health }) => {
      if (q && !monitor.name.toLowerCase().includes(q) && !monitor.url.toLowerCase().includes(q)) {
        return false;
      }
      if (statusFilter === "active" && !monitor.active) return false;
      if (statusFilter === "paused" && monitor.active) return false;
      if (healthFilter !== "all" && health !== healthFilter) return false;
      return true;
    });

    list.sort((a, b) => {
      switch (sortBy) {
        case "name_asc":
          return a.monitor.name.localeCompare(b.monitor.name);
        case "name_desc":
          return b.monitor.name.localeCompare(a.monitor.name);
        case "newest":
          return (
            new Date(b.monitor.created_at).getTime() - new Date(a.monitor.created_at).getTime()
          );
        case "sla_desc":
          return Number(b.monitor.sla_target) - Number(a.monitor.sla_target);
      }
    });

    return list;
  }, [enrichedMonitors, search, statusFilter, healthFilter, sortBy]);

  const hasActiveFilters =
    search.trim() !== "" || statusFilter !== "all" || healthFilter !== "all" || sortBy !== "name_asc";

  function clearFilters() {
    setSearch("");
    setStatusFilter("all");
    setHealthFilter("all");
    setSortBy("name_asc");
  }

  function openCreateModal() {
    setEditingMonitor(null);
    setName("");
    setUrl("https://");
    setMethod("GET");
    setExpectedCodesText("200");
    setIntervalSeconds(60);
    setTimeoutMs(5000);
    setSlaTarget("99.90");
    setFormError(null);
    setShowFormModal(true);
  }

  function openEditModal(m: Monitor) {
    setEditingMonitor(m);
    setName(m.name);
    setUrl(m.url);
    setMethod(m.method);
    setExpectedCodesText(m.expected_status_codes.join(", "));
    setIntervalSeconds(m.interval_seconds);
    setTimeoutMs(m.timeout_ms);
    setSlaTarget(m.sla_target);
    setFormError(null);
    setShowFormModal(true);
  }

  const saveMutation = useMutation({
    mutationFn: (parsedCodes: number[]) => {
      if (!activeTeam) throw new Error("Select a team first.");
      const payload = {
        name: name.trim(),
        url: url.trim(),
        method,
        expected_status_codes: parsedCodes,
        interval_seconds: intervalSeconds,
        timeout_ms: timeoutMs,
        sla_target: slaTarget,
      };
      if (editingMonitor) {
        return api.monitors.update(activeTeam.id, editingMonitor.id, payload);
      }
      return api.monitors.create(activeTeam.id, payload);
    },
    onSuccess: async () => {
      const wasEditing = Boolean(editingMonitor);
      setShowFormModal(false);
      setEditingMonitor(null);
      setFormError(null);
      await queryClient.invalidateQueries({ queryKey: ["monitors", activeTeam?.id] });
      showToast(wasEditing ? "Monitor updated" : "Monitor created", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to save monitor.";
      setFormError(msg);
      showToast(msg, "error");
    },
  });

  const toggleActiveMutation = useMutation({
    mutationFn: ({ monitorId, active }: { monitorId: string; active: boolean }) => {
      if (!activeTeam) throw new Error("Select a team first.");
      return api.monitors.update(activeTeam.id, monitorId, { active });
    },
    onSuccess: async (_data, vars) => {
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ["monitors", activeTeam?.id] });
      showToast(vars.active ? "Monitor resumed" : "Monitor paused", "info");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to update monitor status.";
      setActionError(msg);
      showToast(msg, "error");
    },
  });

  const deactivateMutation = useMutation({
    mutationFn: (monitorId: string) => {
      if (!activeTeam) throw new Error("Select a team first.");
      return api.monitors.deactivate(activeTeam.id, monitorId);
    },
    onSuccess: async () => {
      setConfirmDeactivate(null);
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ["monitors", activeTeam?.id] });
      showToast("Monitor deactivated", "info");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to deactivate monitor.";
      setActionError(msg);
      showToast(msg, "error");
    },
  });

  function onSubmitForm(e: FormEvent) {
    e.preventDefault();
    if (demoMode) {
      setFormError("Demo Mode is read-only. Sign in to create or edit real monitors.");
      return;
    }
    const trimmedName = name.trim();
    if (!trimmedName) {
      setFormError("Monitor name must not be blank.");
      return;
    }
    try {
      const parsedUrl = new URL(url.trim());
      if (parsedUrl.protocol !== "http:" && parsedUrl.protocol !== "https:") {
        setFormError("URL must use http:// or https://.");
        return;
      }
    } catch {
      setFormError("Enter a valid HTTP(S) URL.");
      return;
    }
    if (intervalSeconds < 60 || intervalSeconds > 300) {
      setFormError("Interval must be between 60 and 300 seconds.");
      return;
    }
    if (timeoutMs < 1000 || timeoutMs > 30000) {
      setFormError("Timeout must be between 1000 and 30000 ms.");
      return;
    }
    const slaNum = Number(slaTarget);
    if (Number.isNaN(slaNum) || slaNum < 0 || slaNum > 100) {
      setFormError("SLA target must be between 0 and 100.");
      return;
    }
    const codes = expectedCodesText
      .split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isInteger(n) && n >= 100 && n <= 599);
    if (codes.length === 0) {
      setFormError("Provide at least one valid HTTP status code (100–599).");
      return;
    }

    setFormError(null);
    saveMutation.mutate(codes);
  }

  return (
    <div className="space-y-5">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">Monitors</h1>
          <p className="mt-1 text-xs text-ink-secondary sm:text-sm">
            Manage HTTP endpoints, check intervals, and SLA targets for{" "}
            {activeTeam?.name ?? "your team"}.
          </p>
        </div>

        <button
          type="button"
          onClick={openCreateModal}
          className="rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white transition hover:bg-teal/90"
        >
          + New Monitor
        </button>
      </div>

      {/* API Error / Action Error Banner */}
      {error || actionError ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-alert-fg/25 bg-alert-bg px-4 py-3 text-sm text-alert-fg">
          <span>{error ?? actionError}</span>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 rounded-lg border border-alert-fg/30 bg-card px-3 py-1 text-xs font-semibold text-alert-fg hover:bg-alert-bg"
          >
            <RefreshIcon className="h-3.5 w-3.5" />
            <span>Retry</span>
          </button>
        </div>
      ) : null}

      {/* Search, Filters & Sort */}
      <div className="flex flex-col gap-3 rounded-xl border border-hairline bg-card p-3.5 lg:flex-row lg:items-center lg:justify-between">
        <div className="relative flex-1 lg:max-w-sm">
          <SearchIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by monitor name or URL..."
            className="w-full rounded-lg border border-hairline bg-canvas/50 py-2 pl-9 pr-3 text-xs text-ink outline-none focus:border-teal focus:bg-card"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by activation status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as "all" | "active" | "paused")}
            className="rounded-lg border border-hairline bg-card px-2.5 py-2 text-xs text-ink-secondary outline-none focus:border-teal"
          >
            <option value="all">Status: All</option>
            <option value="active">Status: Active</option>
            <option value="paused">Status: Paused</option>
          </select>

          <select
            aria-label="Filter by health"
            value={healthFilter}
            onChange={(e) => setHealthFilter(e.target.value as "all" | MonitorHealth)}
            className="rounded-lg border border-hairline bg-card px-2.5 py-2 text-xs text-ink-secondary outline-none focus:border-teal"
          >
            <option value="all">Health: All</option>
            <option value="operational">Health: Operational</option>
            <option value="degraded">Health: Degraded</option>
            <option value="down">Health: Down</option>
            <option value="pending">Health: Pending</option>
            <option value="unknown">Health: Unknown</option>
          </select>

          <select
            aria-label="Sort monitors"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortOption)}
            className="rounded-lg border border-hairline bg-card px-2.5 py-2 text-xs text-ink-secondary outline-none focus:border-teal"
          >
            <option value="name_asc">Sort: Name (A–Z)</option>
            <option value="name_desc">Sort: Name (Z–A)</option>
            <option value="newest">Sort: Newest</option>
            <option value="sla_desc">Sort: SLA Target</option>
          </select>

          {hasActiveFilters ? (
            <button
              type="button"
              onClick={clearFilters}
              className="rounded-lg border border-hairline px-2.5 py-2 text-xs font-medium text-teal hover:bg-teal-soft"
            >
              Clear filters
            </button>
          ) : null}
        </div>
      </div>

      {/* Desktop Table & Mobile Cards */}
      <div className="rounded-xl border border-hairline bg-card">
        {isLoading ? (
          <div className="space-y-3 p-5">
            {[1, 2, 3, 4].map((row) => (
              <div
                key={row}
                className="h-12 animate-pulse rounded-lg bg-canvas"
              />
            ))}
          </div>
        ) : monitors.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm font-medium text-ink">No monitors configured yet</p>
            <p className="mt-1 text-xs text-ink-muted">
              Create your first HTTP monitor to start tracking uptime and SLA compliance.
            </p>
            <button
              type="button"
              onClick={openCreateModal}
              className="mt-4 rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white hover:bg-teal/90"
            >
              + New Monitor
            </button>
          </div>
        ) : filteredMonitors.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm font-medium text-ink">No monitors match your filters</p>
            <button
              type="button"
              onClick={clearFilters}
              className="mt-3 rounded-lg border border-hairline px-3 py-1.5 text-xs font-semibold text-teal hover:bg-teal-soft"
            >
              Clear filters
            </button>
          </div>
        ) : (
          <>
            {/* Desktop Table */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-hairline bg-canvas text-[11px] uppercase tracking-wider text-ink-muted">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Name</th>
                    <th className="px-4 py-3 font-semibold">Endpoint</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold">Health</th>
                    <th className="px-4 py-3 font-semibold">Last Checked</th>
                    <th className="px-4 py-3 font-semibold">Response Time</th>
                    <th className="px-4 py-3 font-semibold">Cadence</th>
                    <th className="px-4 py-3 font-semibold">SLA Target</th>
                    <th className="px-4 py-3 text-right font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline">
                  {filteredMonitors.map(
                    ({ monitor: m, health, incidents: mIncidents, lastCheckedAt, responseMs }) => {
                      const hb = healthBadgeStyle(health);
                      return (
                        <tr key={m.id} className="transition-colors hover:bg-canvas/50">
                          <td className="px-4 py-3">
                            <button
                              type="button"
                              onClick={() => setDetailMonitor(m)}
                              className="font-medium text-ink hover:text-teal hover:underline"
                            >
                              {m.name}
                            </button>
                          </td>
                          <td className="max-w-[220px] truncate px-4 py-3 font-mono text-xs text-ink-secondary">
                            <span className="mr-1.5 rounded bg-canvas px-1.5 py-0.5 font-semibold text-ink">
                              {m.method}
                            </span>
                            {m.url}
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium ${
                                m.active
                                  ? "bg-canvas text-ink"
                                  : "bg-canvas text-ink-muted"
                              }`}
                            >
                              {m.active ? "Active" : "Paused"}
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={`inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-medium ${hb.classes}`}
                            >
                              <span className={`h-1.5 w-1.5 rounded-full ${hb.dot}`} />
                              {hb.label}
                            </span>
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-ink-secondary">
                            {formatRelativeTime(lastCheckedAt)}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-ink-secondary">
                            {responseMs !== null ? `${responseMs} ms` : "—"}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-ink-secondary">
                            {m.interval_seconds}s / {m.timeout_ms}ms
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-ink">
                            {m.sla_target}%
                          </td>
                          <td className="relative px-4 py-3 text-right">
                            <button
                              type="button"
                              aria-label={`Actions for ${m.name}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setOpenMenuId((prev) => (prev === m.id ? null : m.id));
                              }}
                              className="inline-flex rounded-lg border border-transparent p-1.5 text-ink-secondary hover:border-hairline hover:bg-canvas"
                            >
                              <MoreVerticalIcon className="h-4 w-4" />
                            </button>

                            {openMenuId === m.id ? (
                              <div
                                onClick={(e) => e.stopPropagation()}
                                className="animate-dropdown-enter absolute right-4 top-11 z-30 w-44 rounded-xl border border-hairline bg-card p-1.5 text-left shadow-lg"
                              >
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    setDetailMonitor(m);
                                  }}
                                  className="block w-full rounded-lg px-3 py-1.5 text-xs font-medium text-ink hover:bg-canvas"
                                >
                                  View Details
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    openEditModal(m);
                                  }}
                                  className="block w-full rounded-lg px-3 py-1.5 text-xs font-medium text-ink hover:bg-canvas"
                                >
                                  Edit
                                </button>
                                <button
                                  type="button"
                                  disabled={demoMode || toggleActiveMutation.isPending}
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    toggleActiveMutation.mutate({
                                      monitorId: m.id,
                                      active: !m.active,
                                    });
                                  }}
                                  className="block w-full rounded-lg px-3 py-1.5 text-xs font-medium text-ink hover:bg-canvas disabled:opacity-50"
                                >
                                  {m.active ? "Pause" : "Resume"}
                                </button>
                                <button
                                  type="button"
                                  disabled={demoMode}
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    setConfirmDeactivate(m);
                                  }}
                                  className="block w-full rounded-lg px-3 py-1.5 text-xs font-medium text-alert-fg hover:bg-alert-bg disabled:opacity-50"
                                >
                                  Delete
                                </button>
                              </div>
                            ) : null}

                            {/* Keep reference to mIncidents for detail drawer */}
                            <span className="sr-only">{mIncidents.length}</span>
                          </td>
                        </tr>
                      );
                    },
                  )}
                </tbody>
              </table>
            </div>

            {/* Mobile Cards */}
            <div className="divide-y divide-hairline md:hidden">
              {filteredMonitors.map(({ monitor: m, health, lastCheckedAt, responseMs }) => {
                const hb = healthBadgeStyle(health);
                return (
                  <div key={m.id} className="space-y-3 p-4">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <button
                          type="button"
                          onClick={() => setDetailMonitor(m)}
                          className="truncate text-sm font-semibold text-ink hover:text-teal"
                        >
                          {m.name}
                        </button>
                        <div className="mt-0.5 truncate font-mono text-xs text-ink-secondary">
                          {m.method} {m.url}
                        </div>
                      </div>
                      <span
                        className={`inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ${hb.classes}`}
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${hb.dot}`} />
                        {hb.label}
                      </span>
                    </div>

                    <div className="grid grid-cols-3 gap-2 font-mono text-[11px] text-ink-secondary">
                      <div>
                        <span className="block text-ink-muted">Status</span>
                        {m.active ? "Active" : "Paused"}
                      </div>
                      <div>
                        <span className="block text-ink-muted">Checked</span>
                        {formatRelativeTime(lastCheckedAt)}
                      </div>
                      <div>
                        <span className="block text-ink-muted">Latency</span>
                        {responseMs !== null ? `${responseMs} ms` : "—"}
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => setDetailMonitor(m)}
                        className="rounded-lg border border-hairline px-2.5 py-1 text-xs font-medium text-ink"
                      >
                        View Details
                      </button>
                      <button
                        type="button"
                        onClick={() => openEditModal(m)}
                        className="rounded-lg border border-hairline px-2.5 py-1 text-xs font-medium text-ink"
                      >
                        Edit
                      </button>
                      {!demoMode ? (
                        <button
                          type="button"
                          onClick={() =>
                            toggleActiveMutation.mutate({ monitorId: m.id, active: !m.active })
                          }
                          className="rounded-lg border border-hairline px-2.5 py-1 text-xs font-medium text-ink"
                        >
                          {m.active ? "Pause" : "Resume"}
                        </button>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>

      {/* Create / Edit Modal */}
      {showFormModal ? (
        <div className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[1px]">
          <form
            onSubmit={onSubmitForm}
            className="animate-modal-enter w-full max-w-xl space-y-4 rounded-2xl border border-hairline bg-card p-6 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-ink">
                {editingMonitor ? `Edit Monitor — ${editingMonitor.name}` : "Create HTTP Monitor"}
              </h2>
              <button
                type="button"
                onClick={() => setShowFormModal(false)}
                className="rounded-lg border border-hairline p-1.5 text-ink-secondary hover:bg-canvas"
              >
                <XIcon className="h-4 w-4" />
              </button>
            </div>

            {formError ? (
              <div className="rounded-lg border border-alert-fg/25 bg-alert-bg px-3 py-2 text-xs text-alert-fg">
                {formError}
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-ink-secondary">Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Payments API"
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Target URL (SSRF-guarded)
                </label>
                <input
                  required
                  type="url"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://api.example.com/health"
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">Method</label>
                <select
                  value={method}
                  onChange={(e) => setMethod(e.target.value)}
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                >
                  {["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"].map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Expected Status Codes
                </label>
                <input
                  value={expectedCodesText}
                  onChange={(e) => setExpectedCodesText(e.target.value)}
                  placeholder="200, 204"
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Interval (60–300s)
                </label>
                <input
                  type="number"
                  min={60}
                  max={300}
                  value={intervalSeconds}
                  onChange={(e) => setIntervalSeconds(Number(e.target.value))}
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Timeout (1000–30000ms)
                </label>
                <input
                  type="number"
                  min={1000}
                  max={30000}
                  value={timeoutMs}
                  onChange={(e) => setTimeoutMs(Number(e.target.value))}
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  SLA Target (%)
                </label>
                <input
                  value={slaTarget}
                  onChange={(e) => setSlaTarget(e.target.value)}
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowFormModal(false)}
                className="rounded-lg border border-hairline px-4 py-2 text-xs font-medium text-ink-secondary hover:bg-canvas"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saveMutation.isPending}
                className="rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white hover:bg-teal/90 disabled:opacity-60"
              >
                {saveMutation.isPending
                  ? "Saving..."
                  : editingMonitor
                    ? "Save Changes"
                    : "Create Monitor"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {/* Deactivate / Delete Confirmation Modal */}
      {confirmDeactivate ? (
        <div className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[1px]">
          <div className="animate-modal-enter w-full max-w-md space-y-4 rounded-2xl border border-hairline bg-card p-6 shadow-xl">
            <h2 className="text-base font-semibold text-ink">
              Deactivate &ldquo;{confirmDeactivate.name}&rdquo;?
            </h2>
            <p className="text-xs leading-relaxed text-ink-secondary">
              EvidentAPI preserves historical checks, incidents, and SLA reports for auditability.
              Confirming will deactivate this monitor so no future checks are scheduled.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmDeactivate(null)}
                className="rounded-lg border border-hairline px-3.5 py-2 text-xs font-medium text-ink-secondary hover:bg-canvas"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deactivateMutation.isPending}
                onClick={() => deactivateMutation.mutate(confirmDeactivate.id)}
                className="rounded-lg bg-alert-fg px-3.5 py-2 text-xs font-semibold text-white hover:bg-alert-fg/90 disabled:opacity-60"
              >
                {deactivateMutation.isPending ? "Deactivating..." : "Confirm Deactivate"}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {/* Monitor Details Drawer */}
      {detailMonitor ? (
        <MonitorDetailsDrawer
          monitor={detailMonitor}
          health={deriveMonitorHealth(
            detailMonitor,
            incidentsByMonitor.get(detailMonitor.id) ?? [],
            demoMode,
          )}
          incidents={incidentsByMonitor.get(detailMonitor.id) ?? []}
          onClose={() => setDetailMonitor(null)}
          onEdit={(m) => {
            setDetailMonitor(null);
            openEditModal(m);
          }}
        />
      ) : null}
    </div>
  );
}
