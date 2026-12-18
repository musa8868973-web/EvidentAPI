import type {
  AlertChannel,
  AlertEvent,
  AlertRule,
  Incident,
  IncidentTimeline,
  MaintenanceWindow,
  Monitor,
  Report,
  SLABreakdown,
  Team,
  TeamMember,
  TeamRole,
  User,
} from "../types/api";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function getCookie(name: string): string | null {
  const prefix = `${name}=`;
  for (const rawPart of document.cookie.split(";")) {
    const part = rawPart.trim();
    if (part.startsWith(prefix)) {
      return decodeURIComponent(part.slice(prefix.length));
    }
  }
  return null;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCookie("evident_csrf");
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(`${import.meta.env.VITE_API_BASE_URL ?? "/api/v1"}${path}`, {
    ...init,
    method,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: unknown };
      if (typeof data.detail === "string") {
        detail = data.detail;
      } else if (Array.isArray(data.detail) && data.detail.length > 0) {
        const first = data.detail[0] as { msg?: string };
        if (first?.msg) detail = first.msg;
      }
    } catch {
      // Ignore JSON parse errors on non-JSON error responses.
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  auth: {
    me: () => request<User>("/auth/me"),
    login: (email: string, password: string) =>
      request<User>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      }),
    register: (email: string, password: string) =>
      request<User>("/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      }),
    logout: () => request<void>("/auth/logout", { method: "POST" }),
  },
  teams: {
    list: () => request<Team[]>("/teams"),
    create: (name: string, slug: string) =>
      request<Team>("/teams", {
        method: "POST",
        body: JSON.stringify({ name, slug }),
      }),
    members: (teamId: string) => request<TeamMember[]>(`/teams/${teamId}/members`),
    addMember: (teamId: string, email: string, role: TeamRole) =>
      request<TeamMember>(`/teams/${teamId}/members`, {
        method: "POST",
        body: JSON.stringify({ email, role }),
      }),
    updateMemberRole: (teamId: string, userId: string, role: TeamRole) =>
      request<TeamMember>(`/teams/${teamId}/members/${userId}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }),
    removeMember: (teamId: string, userId: string) =>
      request<void>(`/teams/${teamId}/members/${userId}`, { method: "DELETE" }),
  },
  monitors: {
    list: (teamId: string) => request<Monitor[]>(`/teams/${teamId}/monitors`),
    create: (
      teamId: string,
      payload: {
        name: string;
        url: string;
        method: string;
        expected_status_codes: number[];
        interval_seconds: number;
        timeout_ms: number;
        sla_target: string;
      },
    ) =>
      request<Monitor>(`/teams/${teamId}/monitors`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    update: (
      teamId: string,
      monitorId: string,
      payload: {
        name?: string;
        url?: string;
        method?: string;
        expected_status_codes?: number[];
        interval_seconds?: number;
        timeout_ms?: number;
        sla_target?: string;
        active?: boolean;
      },
    ) =>
      request<Monitor>(`/teams/${teamId}/monitors/${monitorId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    deactivate: (teamId: string, monitorId: string) =>
      request<Monitor>(`/teams/${teamId}/monitors/${monitorId}/deactivate`, {
        method: "POST",
      }),
  },
  incidents: {
    list: (teamId: string, monitorId?: string) =>
      request<Incident[]>(
        `/teams/${teamId}/incidents${monitorId ? `?monitor_id=${encodeURIComponent(monitorId)}` : ""}`,
      ),
    acknowledge: (teamId: string, incidentId: string) =>
      request<Incident>(`/teams/${teamId}/incidents/${incidentId}/acknowledge`, {
        method: "POST",
      }),
    timeline: (teamId: string, incidentId: string) =>
      request<IncidentTimeline>(`/teams/${teamId}/incidents/${incidentId}/timeline`),
  },
  alerts: {
    channels: (teamId: string) => request<AlertChannel[]>(`/teams/${teamId}/alerts/channels`),
    createChannel: (
      teamId: string,
      payload: {
        type: "email" | "webhook";
        name: string;
        email?: string;
        webhook_url?: string;
        webhook_secret?: string;
      },
    ) =>
      request<AlertChannel>(`/teams/${teamId}/alerts/channels`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    rules: (teamId: string) => request<AlertRule[]>(`/teams/${teamId}/alerts/rules`),
    createRule: (
      teamId: string,
      payload: {
        alert_channel_id: string;
        monitor_id: string | null;
        cooldown_seconds: number;
      },
    ) =>
      request<AlertRule>(`/teams/${teamId}/alerts/rules`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    deliveries: (teamId: string) => request<AlertEvent[]>(`/teams/${teamId}/alerts/deliveries`),
  },
  maintenance: {
    list: (teamId: string) => request<MaintenanceWindow[]>(`/teams/${teamId}/maintenance`),
    create: (
      teamId: string,
      payload: {
        monitor_id: string | null;
        title: string;
        reason: string;
        starts_at: string;
        ends_at: string;
      },
    ) =>
      request<MaintenanceWindow>(`/teams/${teamId}/maintenance`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    cancel: (teamId: string, windowId: string) =>
      request<MaintenanceWindow>(`/teams/${teamId}/maintenance/${windowId}/cancel`, {
        method: "POST",
      }),
  },
  reports: {
    sla: (teamId: string, monitorId: string, preset = "monthly", timezone = "UTC") =>
      request<SLABreakdown>(
        `/teams/${teamId}/monitors/${monitorId}/sla?preset=${preset}&timezone=${encodeURIComponent(timezone)}`,
      ),
    list: (teamId: string, monitorId: string) =>
      request<Report[]>(`/teams/${teamId}/monitors/${monitorId}/reports`),
    generate: (teamId: string, monitorId: string, preset = "monthly", timezone = "UTC") =>
      request<Report>(`/teams/${teamId}/monitors/${monitorId}/reports`, {
        method: "POST",
        body: JSON.stringify({ preset, timezone }),
      }),
    downloadUrl: (teamId: string, reportId: string) =>
      `/api/v1/teams/${teamId}/reports/${reportId}/download`,
  },
};
