import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import {
  EmptyState,
  ErrorBanner,
  PageHeader,
  TableSkeleton,
} from "../components/PagePrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { ApiError, api } from "../services/api";
import type { TeamRole } from "../types/api";

export function SettingsPage() {
  const { user, activeTeam, demoMode, refreshSession } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();

  const [teamName, setTeamName] = useState("");
  const [teamSlug, setTeamSlug] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<TeamRole>("member");
  const [maintTitle, setMaintTitle] = useState("");
  const [maintReason, setMaintReason] = useState("");
  const [maintStart, setMaintStart] = useState("");
  const [maintEnd, setMaintEnd] = useState("");
  const [error, setError] = useState<string | null>(null);

  const membersQuery = useQuery({
    queryKey: ["team-members", activeTeam?.id],
    queryFn: () => api.teams.members(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const maintQuery = useQuery({
    queryKey: ["maintenance", activeTeam?.id],
    queryFn: () => api.maintenance.list(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const createTeamMutation = useMutation({
    mutationFn: () => api.teams.create(teamName, teamSlug),
    onSuccess: async () => {
      setTeamName("");
      setTeamSlug("");
      setError(null);
      await refreshSession();
      showToast("Team workspace created", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to create team.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  const addMemberMutation = useMutation({
    mutationFn: () => api.teams.addMember(activeTeam!.id, memberEmail, memberRole),
    onSuccess: async () => {
      setMemberEmail("");
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["team-members", activeTeam?.id] });
      showToast("Team member added", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to add member.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  const updateRoleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: TeamRole }) =>
      api.teams.updateMemberRole(activeTeam!.id, userId, role),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["team-members", activeTeam?.id] });
      showToast("Member role updated", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to update member role.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  const removeMemberMutation = useMutation({
    mutationFn: (userId: string) => api.teams.removeMember(activeTeam!.id, userId),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["team-members", activeTeam?.id] });
      showToast("Member removed", "info");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to remove member.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  const createMaintMutation = useMutation({
    mutationFn: () =>
      api.maintenance.create(activeTeam!.id, {
        monitor_id: null,
        title: maintTitle,
        reason: maintReason,
        starts_at: new Date(maintStart).toISOString(),
        ends_at: new Date(maintEnd).toISOString(),
      }),
    onSuccess: async () => {
      setMaintTitle("");
      setMaintReason("");
      setMaintStart("");
      setMaintEnd("");
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["maintenance", activeTeam?.id] });
      showToast("Maintenance window scheduled", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to schedule maintenance.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  const cancelMaintMutation = useMutation({
    mutationFn: (windowId: string) => api.maintenance.cancel(activeTeam!.id, windowId),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["maintenance", activeTeam?.id] });
      showToast("Maintenance window cancelled", "info");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to cancel maintenance.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  function onCreateTeam(e: FormEvent) {
    e.preventDefault();
    if (demoMode) return;
    createTeamMutation.mutate();
  }

  function onAddMember(e: FormEvent) {
    e.preventDefault();
    if (demoMode || !activeTeam) return;
    addMemberMutation.mutate();
  }

  function onCreateMaint(e: FormEvent) {
    e.preventDefault();
    if (demoMode || !activeTeam) return;
    createMaintMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Workspace & Account Settings"
        subtitle={`Manage teams, RBAC memberships, maintenance windows, and account details (${user?.email ?? "Demo"}).`}
      />

      {error ? <ErrorBanner message={error} /> : null}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <form
          onSubmit={onCreateTeam}
          className="space-y-4 rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs"
        >
          <h2 className="text-base font-semibold text-ink">Create Team Workspace</h2>
          <div>
            <label className="mb-1 block text-xs font-medium text-ink-secondary">Team Name</label>
            <input
              required
              disabled={demoMode}
              value={teamName}
              onChange={(e) => setTeamName(e.target.value)}
              placeholder="Acme Platform"
              className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-ink-secondary">Slug</label>
            <input
              required
              disabled={demoMode}
              value={teamSlug}
              onChange={(e) => setTeamSlug(e.target.value)}
              placeholder="acme-platform"
              className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
            />
          </div>
          <button
            type="submit"
            disabled={demoMode || createTeamMutation.isPending}
            className="rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white hover:bg-teal/90 disabled:opacity-50"
          >
            Create Team
          </button>
        </form>

        <div className="space-y-4 rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
          <h2 className="text-base font-semibold text-ink">
            Team Members ({activeTeam?.name ?? "None"})
          </h2>
          {demoMode ? (
            <p className="text-xs text-ink-muted">Sign in to manage team members and roles.</p>
          ) : activeTeam ? (
            <>
              <form onSubmit={onAddMember} className="flex flex-wrap gap-2">
                <input
                  required
                  type="email"
                  value={memberEmail}
                  onChange={(e) => setMemberEmail(e.target.value)}
                  placeholder="existing-user@company.com"
                  className="min-w-[180px] flex-1 rounded-lg border border-hairline bg-card px-3 py-2 text-xs text-ink outline-none focus:border-teal"
                />
                <select
                  value={memberRole}
                  onChange={(e) => setMemberRole(e.target.value as TeamRole)}
                  className="rounded-lg border border-hairline bg-card px-2.5 py-2 text-xs text-ink outline-none focus:border-teal"
                >
                  <option value="member">member</option>
                  <option value="admin">admin</option>
                  <option value="owner">owner</option>
                </select>
                <button
                  type="submit"
                  disabled={addMemberMutation.isPending}
                  className="rounded-lg bg-teal px-3 py-2 text-xs font-semibold text-white transition hover:bg-teal/90"
                >
                  Add
                </button>
              </form>

              {membersQuery.isLoading ? (
                <TableSkeleton rows={2} />
              ) : (membersQuery.data ?? []).length === 0 ? (
                <EmptyState
                  title="No members listed"
                  description="Add an existing EvidentAPI user by email above."
                />
              ) : (
                <div className="divide-y divide-hairline">
                  {membersQuery.data!.map((m) => (
                    <div key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                      <span className="font-medium text-ink">{m.email}</span>
                      <div className="flex items-center gap-2">
                        <select
                          aria-label={`Role for ${m.email}`}
                          value={m.role}
                          disabled={updateRoleMutation.isPending}
                          onChange={(e) =>
                            updateRoleMutation.mutate({
                              userId: m.user_id,
                              role: e.target.value as TeamRole,
                            })
                          }
                          className="rounded border border-hairline bg-canvas px-2 py-1 font-mono text-[11px] uppercase text-ink outline-none focus:border-teal"
                        >
                          <option value="member">member</option>
                          <option value="admin">admin</option>
                          <option value="owner">owner</option>
                        </select>
                        <button
                          type="button"
                          disabled={removeMemberMutation.isPending}
                          onClick={() => removeMemberMutation.mutate(m.user_id)}
                          className="rounded border border-hairline px-2 py-1 text-[11px] font-medium text-alert-fg transition hover:bg-alert-bg disabled:opacity-50"
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : (
            <p className="text-xs text-ink-muted">Create a team to manage members.</p>
          )}
        </div>
      </div>

      {/* Maintenance Windows */}
      <div className="space-y-4 rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
        <h2 className="text-base font-semibold text-ink">Maintenance Windows</h2>
        {demoMode ? (
          <p className="text-xs text-ink-muted">
            Sign in to schedule or cancel team-wide maintenance windows.
          </p>
        ) : activeTeam ? (
          <>
            <form onSubmit={onCreateMaint} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <input
                required
                value={maintTitle}
                onChange={(e) => setMaintTitle(e.target.value)}
                placeholder="Window title"
                className="rounded-lg border border-hairline bg-card px-3 py-2 text-xs text-ink outline-none focus:border-teal"
              />
              <input
                required
                value={maintReason}
                onChange={(e) => setMaintReason(e.target.value)}
                placeholder="Reason (e.g. DB upgrade)"
                className="rounded-lg border border-hairline bg-card px-3 py-2 text-xs text-ink outline-none focus:border-teal"
              />
              <input
                required
                type="datetime-local"
                aria-label="Maintenance start time"
                value={maintStart}
                onChange={(e) => setMaintStart(e.target.value)}
                className="rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-xs text-ink outline-none focus:border-teal"
              />
              <input
                required
                type="datetime-local"
                aria-label="Maintenance end time"
                value={maintEnd}
                onChange={(e) => setMaintEnd(e.target.value)}
                className="rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-xs text-ink outline-none focus:border-teal"
              />
              <button
                type="submit"
                disabled={createMaintMutation.isPending}
                className="rounded-lg bg-teal px-3 py-2 text-xs font-semibold text-white transition hover:bg-teal/90 disabled:opacity-50"
              >
                {createMaintMutation.isPending ? "Scheduling…" : "Schedule"}
              </button>
            </form>

            {maintQuery.isLoading ? (
              <TableSkeleton rows={2} />
            ) : (maintQuery.data ?? []).length === 0 ? (
              <EmptyState
                title="No maintenance windows"
                description="Scheduled windows exclude planned downtime from SLA penalties without rewriting historical checks."
              />
            ) : (
              <div className="divide-y divide-hairline">
                {maintQuery.data!.map((w) => (
                  <div
                    key={w.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
                  >
                    <div>
                      <div className="font-semibold text-ink">
                        {w.title}{" "}
                        {w.cancelled_at ? (
                          <span className="ml-1 rounded bg-canvas px-1.5 py-0.5 font-mono text-[10px] uppercase text-ink-muted">
                            Cancelled
                          </span>
                        ) : null}
                      </div>
                      <div className="font-mono text-[11px] text-ink-muted">
                        {new Date(w.starts_at).toLocaleString()} → {new Date(w.ends_at).toLocaleString()} · {w.reason}
                      </div>
                    </div>
                    {!w.cancelled_at ? (
                      <button
                        type="button"
                        disabled={cancelMaintMutation.isPending}
                        onClick={() => cancelMaintMutation.mutate(w.id)}
                        className="rounded border border-hairline px-2.5 py-1 text-[11px] font-medium text-alert-fg transition hover:bg-alert-bg disabled:opacity-50"
                      >
                        Cancel
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </>
        ) : (
          <p className="text-xs text-ink-muted">Create a team to schedule maintenance windows.</p>
        )}
      </div>
    </div>
  );
}
