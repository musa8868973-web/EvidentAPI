import type { Incident, Monitor } from "../types/api";

export const DEMO_MONITORS: Monitor[] = [
  {
    id: "m-1",
    team_id: "00000000-0000-0000-0000-000000000010",
    created_by: "00000000-0000-0000-0000-000000000001",
    name: "API Gateway",
    url: "https://gateway.example.com/health",
    method: "GET",
    has_request_config: false,
    expected_status_codes: [200],
    interval_seconds: 60,
    timeout_ms: 5000,
    sla_target: "99.95",
    active: true,
    next_run_at: null,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  },
  {
    id: "m-2",
    team_id: "00000000-0000-0000-0000-000000000010",
    created_by: "00000000-0000-0000-0000-000000000001",
    name: "User Service",
    url: "https://users.example.com/v1/status",
    method: "GET",
    has_request_config: true,
    expected_status_codes: [200],
    interval_seconds: 60,
    timeout_ms: 5000,
    sla_target: "99.90",
    active: true,
    next_run_at: null,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  },
  {
    id: "m-3",
    team_id: "00000000-0000-0000-0000-000000000010",
    created_by: "00000000-0000-0000-0000-000000000001",
    name: "Payment API",
    url: "https://payments.example.com/v2/ping",
    method: "GET",
    has_request_config: true,
    expected_status_codes: [200],
    interval_seconds: 60,
    timeout_ms: 5000,
    sla_target: "99.99",
    active: true,
    next_run_at: null,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  },
  {
    id: "m-4",
    team_id: "00000000-0000-0000-0000-000000000010",
    created_by: "00000000-0000-0000-0000-000000000001",
    name: "Notification Service",
    url: "https://notify.example.com/healthz",
    method: "GET",
    has_request_config: false,
    expected_status_codes: [200],
    interval_seconds: 120,
    timeout_ms: 5000,
    sla_target: "99.90",
    active: true,
    next_run_at: null,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  },
  {
    id: "m-5",
    team_id: "00000000-0000-0000-0000-000000000010",
    created_by: "00000000-0000-0000-0000-000000000001",
    name: "Analytics API",
    url: "https://analytics.example.com/health",
    method: "GET",
    has_request_config: false,
    expected_status_codes: [200],
    interval_seconds: 120,
    timeout_ms: 5000,
    sla_target: "99.90",
    active: true,
    next_run_at: null,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  },
];

export const DEMO_INCIDENTS: Incident[] = [
  {
    id: "inc-1",
    monitor_id: "m-3",
    started_at: new Date(Date.now() - 12 * 60_000).toISOString(),
    ended_at: null,
    severity: "major",
    status: "open",
    acknowledged_by: null,
    acknowledged_at: null,
    confirmation_type: "single_region",
    opened_by_check_id: null,
    closed_by_check_id: null,
    reason: "Payment API returned 5xx errors.",
    confirmed_regions: ["local"],
    created_at: new Date(Date.now() - 12 * 60_000).toISOString(),
  },
  {
    id: "inc-2",
    monitor_id: "m-3",
    started_at: new Date(Date.now() - 180 * 60_000).toISOString(),
    ended_at: new Date(Date.now() - 165 * 60_000).toISOString(),
    severity: "minor",
    status: "resolved",
    acknowledged_by: "00000000-0000-0000-0000-000000000001",
    acknowledged_at: new Date(Date.now() - 175 * 60_000).toISOString(),
    confirmation_type: "single_region",
    opened_by_check_id: null,
    closed_by_check_id: null,
    reason: "Payment API is responding normally.",
    confirmed_regions: ["local"],
    created_at: new Date(Date.now() - 180 * 60_000).toISOString(),
  },
];

export const DEMO_PERFORMANCE_SERIES: Record<string, { label: string; value: number }[]> = {
  "1h": [
    { label: "10:00", value: 99.89 },
    { label: "10:10", value: 99.92 },
    { label: "10:20", value: 99.95 },
    { label: "10:30", value: 99.94 },
    { label: "10:40", value: 99.97 },
    { label: "10:50", value: 99.98 },
    { label: "11:00", value: 99.98 },
  ],
  "6h": [
    { label: "6AM", value: 99.78 },
    { label: "7AM", value: 99.84 },
    { label: "8AM", value: 99.91 },
    { label: "9AM", value: 99.88 },
    { label: "10AM", value: 99.95 },
    { label: "11AM", value: 99.98 },
    { label: "12PM", value: 99.97 },
  ],
  "12h": [
    { label: "12AM", value: 99.45 },
    { label: "2AM", value: 99.62 },
    { label: "4AM", value: 99.71 },
    { label: "6AM", value: 99.85 },
    { label: "8AM", value: 99.92 },
    { label: "10AM", value: 99.96 },
    { label: "12PM", value: 99.98 },
  ],
  "24h": [
    { label: "12AM", value: 99.38 },
    { label: "2AM", value: 99.18 },
    { label: "4AM", value: 99.22 },
    { label: "6AM", value: 99.55 },
    { label: "8AM", value: 99.68 },
    { label: "10AM", value: 99.62 },
    { label: "12PM", value: 99.89 },
    { label: "2PM", value: 99.75 },
    { label: "4PM", value: 99.66 },
    { label: "6PM", value: 99.82 },
    { label: "8PM", value: 99.79 },
    { label: "10PM", value: 99.98 },
    { label: "12AM", value: 99.89 },
  ],
};

export const DEMO_UPTIME_BARS: number[] = [
  52, 58, 49, 64, 72, 68, 74, 81, 79, 86, 82, 88, 91, 84, 78, 85, 89, 93, 96, 90, 92, 95, 88, 91,
  94, 97, 93, 95, 98, 99,
];

export interface DemoMonitorTelemetry {
  health: "operational" | "degraded" | "down";
  lastCheckedAt: string;
  avgResponseMs: number;
  uptimePct: string;
  responseSeries: { label: string; value: number }[];
  recentChecks: {
    id: string;
    region: string;
    checkedAt: string;
    statusCode: number;
    responseMs: number;
    success: boolean;
  }[];
}

export const DEMO_MONITOR_TELEMETRY: Record<string, DemoMonitorTelemetry> = {
  "m-1": {
    health: "operational",
    lastCheckedAt: new Date(Date.now() - 45_000).toISOString(),
    avgResponseMs: 118,
    uptimePct: "99.990",
    responseSeries: [
      { label: "10:00", value: 124 },
      { label: "10:15", value: 116 },
      { label: "10:30", value: 121 },
      { label: "10:45", value: 112 },
      { label: "11:00", value: 118 },
    ],
    recentChecks: [
      { id: "dc-1", region: "local", checkedAt: new Date(Date.now() - 45_000).toISOString(), statusCode: 200, responseMs: 118, success: true },
      { id: "dc-2", region: "local", checkedAt: new Date(Date.now() - 105_000).toISOString(), statusCode: 200, responseMs: 112, success: true },
      { id: "dc-3", region: "local", checkedAt: new Date(Date.now() - 165_000).toISOString(), statusCode: 200, responseMs: 121, success: true },
    ],
  },
  "m-2": {
    health: "operational",
    lastCheckedAt: new Date(Date.now() - 52_000).toISOString(),
    avgResponseMs: 134,
    uptimePct: "99.970",
    responseSeries: [
      { label: "10:00", value: 140 },
      { label: "10:15", value: 138 },
      { label: "10:30", value: 129 },
      { label: "10:45", value: 132 },
      { label: "11:00", value: 134 },
    ],
    recentChecks: [
      { id: "dc-4", region: "local", checkedAt: new Date(Date.now() - 52_000).toISOString(), statusCode: 200, responseMs: 134, success: true },
      { id: "dc-5", region: "local", checkedAt: new Date(Date.now() - 112_000).toISOString(), statusCode: 200, responseMs: 132, success: true },
    ],
  },
  "m-3": {
    health: "degraded",
    lastCheckedAt: new Date(Date.now() - 30_000).toISOString(),
    avgResponseMs: 412,
    uptimePct: "98.850",
    responseSeries: [
      { label: "10:00", value: 165 },
      { label: "10:15", value: 180 },
      { label: "10:30", value: 390 },
      { label: "10:45", value: 445 },
      { label: "11:00", value: 412 },
    ],
    recentChecks: [
      { id: "dc-6", region: "local", checkedAt: new Date(Date.now() - 30_000).toISOString(), statusCode: 503, responseMs: 412, success: false },
      { id: "dc-7", region: "local", checkedAt: new Date(Date.now() - 90_000).toISOString(), statusCode: 503, responseMs: 445, success: false },
      { id: "dc-8", region: "local", checkedAt: new Date(Date.now() - 150_000).toISOString(), statusCode: 200, responseMs: 180, success: true },
    ],
  },
  "m-4": {
    health: "operational",
    lastCheckedAt: new Date(Date.now() - 95_000).toISOString(),
    avgResponseMs: 96,
    uptimePct: "100.000",
    responseSeries: [
      { label: "10:00", value: 98 },
      { label: "10:15", value: 94 },
      { label: "10:30", value: 99 },
      { label: "10:45", value: 92 },
      { label: "11:00", value: 96 },
    ],
    recentChecks: [
      { id: "dc-9", region: "local", checkedAt: new Date(Date.now() - 95_000).toISOString(), statusCode: 200, responseMs: 96, success: true },
    ],
  },
  "m-5": {
    health: "operational",
    lastCheckedAt: new Date(Date.now() - 78_000).toISOString(),
    avgResponseMs: 152,
    uptimePct: "99.950",
    responseSeries: [
      { label: "10:00", value: 160 },
      { label: "10:15", value: 155 },
      { label: "10:30", value: 148 },
      { label: "10:45", value: 150 },
      { label: "11:00", value: 152 },
    ],
    recentChecks: [
      { id: "dc-10", region: "local", checkedAt: new Date(Date.now() - 78_000).toISOString(), statusCode: 200, responseMs: 152, success: true },
    ],
  },
};
