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

export function IntegrationsPage() {
  const { activeTeam, demoMode } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [type, setType] = useState<"webhook" | "email">("webhook");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("https://");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [ruleChannelId, setRuleChannelId] = useState("");
  const [ruleMonitorId, setRuleMonitorId] = useState("");
  const [cooldownSeconds, setCooldownSeconds] = useState(300);
  const [error, setError] = useState<string | null>(null);

  const channelsQuery = useQuery({
    queryKey: ["alert-channels", activeTeam?.id],
    queryFn: () => api.alerts.channels(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const rulesQuery = useQuery({
    queryKey: ["alert-rules", activeTeam?.id],
    queryFn: () => api.alerts.rules(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const monitorsQuery = useQuery({
    queryKey: ["monitors", activeTeam?.id],
    queryFn: () => api.monitors.list(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const deliveriesQuery = useQuery({
    queryKey: ["alert-deliveries", activeTeam?.id],
    queryFn: () => api.alerts.deliveries(activeTeam!.id),
    enabled: !demoMode && Boolean(activeTeam?.id),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      api.alerts.createChannel(activeTeam!.id, {
        type,
        name,
        email: type === "email" ? email : undefined,
        webhook_url: type === "webhook" ? webhookUrl : undefined,
        webhook_secret: type === "webhook" ? webhookSecret : undefined,
      }),
    onSuccess: async () => {
      setName("");
      setEmail("");
      setWebhookUrl("https://");
      setWebhookSecret("");
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["alert-channels", activeTeam?.id] });
      showToast("Alert channel created", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to create alert channel.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  const createRuleMutation = useMutation({
    mutationFn: () =>
      api.alerts.createRule(activeTeam!.id, {
        alert_channel_id: ruleChannelId || channelsQuery.data?.[0]?.id || "",
        monitor_id: ruleMonitorId || null,
        cooldown_seconds: cooldownSeconds,
      }),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["alert-rules", activeTeam?.id] });
      showToast("Alert rule created", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to create alert rule.";
      setError(msg);
      showToast(msg, "error");
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (demoMode) {
      setError("Demo Mode is read-only.");
      return;
    }
    createMutation.mutate();
  }

  function onCreateRule(e: FormEvent) {
    e.preventDefault();
    if (demoMode) return;
    if (!(ruleChannelId || channelsQuery.data?.[0]?.id)) {
      setError("Create an alert channel before adding a rule.");
      return;
    }
    createRuleMutation.mutate();
  }

  const channelById = new Map((channelsQuery.data ?? []).map((c) => [c.id, c]));
  const monitorById = new Map((monitorsQuery.data ?? []).map((m) => [m.id, m]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Integrations & Alert Channels"
        subtitle="Configure AES-256-GCM encrypted email and HMAC-SHA256 signed HTTPS webhook channels."
      />

      {demoMode ? (
        <div className="rounded-xl border border-hairline bg-card p-6 text-sm text-ink-secondary">
          Sign in to manage encrypted alert channels, routing rules, and inspect delivery logs.
        </div>
      ) : (
        <>
          {error ? <ErrorBanner message={error} /> : null}

          <form
            onSubmit={onSubmit}
            className="space-y-4 rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs"
          >
            <h2 className="text-base font-semibold text-ink">Add Alert Channel</h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">Type</label>
                <select
                  value={type}
                  onChange={(e) => setType(e.target.value as "webhook" | "email")}
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
                >
                  <option value="webhook">HTTPS Webhook (HMAC-SHA256)</option>
                  <option value="email">Email (Abstract SMTP)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="PagerDuty / Ops Webhook"
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
                />
              </div>

              {type === "email" ? (
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium text-ink-secondary">
                    Destination Email
                  </label>
                  <input
                    required
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="oncall@company.com"
                    className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-sm text-ink outline-none focus:border-teal"
                  />
                </div>
              ) : (
                <>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-ink-secondary">
                      HTTPS Webhook URL
                    </label>
                    <input
                      required
                      type="url"
                      value={webhookUrl}
                      onChange={(e) => setWebhookUrl(e.target.value)}
                      className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-ink-secondary">
                      Signing Secret (min 16 chars)
                    </label>
                    <input
                      required
                      type="password"
                      minLength={16}
                      value={webhookSecret}
                      onChange={(e) => setWebhookSecret(e.target.value)}
                      className="w-full rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-sm text-ink outline-none focus:border-teal"
                    />
                  </div>
                </>
              )}
            </div>
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white hover:bg-teal/90"
            >
              {createMutation.isPending ? "Saving..." : "Save Channel"}
            </button>
          </form>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
              <h2 className="mb-3 text-base font-semibold text-ink">Configured Channels</h2>
              {channelsQuery.isLoading ? (
                <TableSkeleton rows={2} />
              ) : (channelsQuery.data ?? []).length === 0 ? (
                <EmptyState
                  title="No alert channels"
                  description="Add an encrypted email or HMAC-signed webhook channel above."
                />
              ) : (
                <div className="divide-y divide-hairline">
                  {channelsQuery.data!.map((c) => (
                    <div key={c.id} className="flex items-center justify-between py-2.5 text-sm">
                      <span className="font-medium text-ink">{c.name}</span>
                      <span className="rounded bg-canvas px-2 py-0.5 font-mono text-xs uppercase text-ink-secondary">
                        {c.type}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
              <h2 className="mb-3 text-base font-semibold text-ink">Recent Deliveries</h2>
              {deliveriesQuery.isLoading ? (
                <TableSkeleton rows={2} />
              ) : (deliveriesQuery.data ?? []).length === 0 ? (
                <EmptyState
                  title="No alert deliveries yet"
                  description="Deliveries will appear here once an incident triggers an alert rule."
                />
              ) : (
                <div className="divide-y divide-hairline">
                  {deliveriesQuery.data!.slice(0, 8).map((d) => (
                    <div key={d.id} className="flex items-center justify-between py-2 text-xs">
                      <span className="font-mono text-ink-secondary">
                        {d.event_type} · attempts: {d.attempts}
                      </span>
                      <span
                        className={`rounded px-2 py-0.5 font-mono uppercase ${
                          d.status === "sent"
                            ? "bg-teal-soft text-ok"
                            : d.status === "failed"
                              ? "bg-alert-bg text-alert-fg"
                              : "bg-warn-bg text-warn-fg"
                        }`}
                      >
                        {d.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-hairline bg-card p-5 transition-shadow duration-200 hover:shadow-xs">
            <h2 className="mb-3 text-base font-semibold text-ink">Alert Routing Rules</h2>
            <form onSubmit={onCreateRule} className="mb-4 flex flex-wrap items-end gap-3">
              <div className="min-w-[180px] flex-1">
                <label className="mb-1 block text-xs font-medium text-ink-secondary">Channel</label>
                <select
                  value={ruleChannelId || channelsQuery.data?.[0]?.id || ""}
                  onChange={(e) => setRuleChannelId(e.target.value)}
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-xs text-ink outline-none focus:border-teal"
                >
                  {(channelsQuery.data ?? []).length === 0 ? (
                    <option value="">No channels available</option>
                  ) : null}
                  {(channelsQuery.data ?? []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.type})
                    </option>
                  ))}
                </select>
              </div>
              <div className="min-w-[180px] flex-1">
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Monitor Scope
                </label>
                <select
                  value={ruleMonitorId}
                  onChange={(e) => setRuleMonitorId(e.target.value)}
                  className="w-full rounded-lg border border-hairline bg-card px-3 py-2 text-xs text-ink outline-none focus:border-teal"
                >
                  <option value="">All Team Monitors</option>
                  {(monitorsQuery.data ?? []).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Cooldown (s)
                </label>
                <input
                  type="number"
                  min={0}
                  max={86400}
                  value={cooldownSeconds}
                  onChange={(e) => setCooldownSeconds(Number(e.target.value))}
                  className="w-28 rounded-lg border border-hairline bg-card px-3 py-2 font-mono text-xs text-ink outline-none focus:border-teal"
                />
              </div>
              <button
                type="submit"
                disabled={createRuleMutation.isPending || (channelsQuery.data ?? []).length === 0}
                className="rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-white transition hover:bg-teal/90 disabled:opacity-50"
              >
                {createRuleMutation.isPending ? "Adding..." : "Add Rule"}
              </button>
            </form>

            {rulesQuery.isLoading ? (
              <TableSkeleton rows={2} />
            ) : (rulesQuery.data ?? []).length === 0 ? (
              <EmptyState
                title="No alert rules configured"
                description="Bind an alert channel to all monitors or a specific monitor with a cooldown."
              />
            ) : (
              <div className="divide-y divide-hairline">
                {rulesQuery.data!.map((rule) => (
                  <div
                    key={rule.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
                  >
                    <div className="space-x-2">
                      <span className="font-semibold text-ink">
                        {channelById.get(rule.alert_channel_id)?.name ?? rule.alert_channel_id}
                      </span>
                      <span className="text-ink-muted">→</span>
                      <span className="font-mono text-ink-secondary">
                        {rule.monitor_id
                          ? (monitorById.get(rule.monitor_id)?.name ?? rule.monitor_id)
                          : "All Team Monitors"}
                      </span>
                    </div>
                    <span className="rounded bg-canvas px-2 py-0.5 font-mono text-ink-secondary">
                      Cooldown {rule.cooldown_seconds}s
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
