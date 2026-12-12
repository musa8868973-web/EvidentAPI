export type TeamRole = "owner" | "admin" | "member";
export type IncidentSeverity = "minor" | "major" | "critical";
export type IncidentStatus = "open" | "acknowledged" | "resolved";
export type AlertChannelType = "email" | "webhook";
export type AlertDeliveryStatus = "pending" | "sent" | "failed";

export interface User {
  id: string;
  email: string;
  is_active: boolean;
  email_verified_at: string | null;
  created_at: string;
}

export interface Team {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface TeamMember {
  id: string;
  team_id: string;
  user_id: string;
  email: string;
  role: TeamRole;
  created_at: string;
}

export interface Monitor {
  id: string;
  team_id: string;
  created_by: string;
  name: string;
  url: string;
  method: string;
  has_request_config: boolean;
  expected_status_codes: number[];
  interval_seconds: number;
  timeout_ms: number;
  sla_target: string;
  active: boolean;
  next_run_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Incident {
  id: string;
  monitor_id: string;
  started_at: string;
  ended_at: string | null;
  severity: IncidentSeverity;
  status: IncidentStatus;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  confirmation_type: string;
  opened_by_check_id: string | null;
  closed_by_check_id: string | null;
  reason: string;
  confirmed_regions: string[];
  created_at: string;
}

export interface IncidentCheckTimelineItem {
  id: string;
  region: string;
  checked_at: string;
  status_code: number | null;
  response_ms: number | null;
  success: boolean;
  error_code: string | null;
}

export interface IncidentTimeline {
  incident: Incident;
  checks: IncidentCheckTimelineItem[];
}

export interface AlertChannel {
  id: string;
  team_id: string;
  type: AlertChannelType;
  name: string;
  active: boolean;
  created_at: string;
}

export interface AlertRule {
  id: string;
  team_id: string;
  monitor_id: string | null;
  alert_channel_id: string;
  cooldown_seconds: number;
  notify_on_open: boolean;
  notify_on_resolve: boolean;
  active: boolean;
  created_at: string;
}

export interface AlertEvent {
  id: string;
  incident_id: string;
  alert_channel_id: string;
  event_type: "opened" | "resolved";
  status: AlertDeliveryStatus;
  attempts: number;
  next_attempt_at: string;
  sent_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface MaintenanceWindow {
  id: string;
  team_id: string;
  monitor_id: string | null;
  created_by: string;
  title: string;
  reason: string;
  starts_at: string;
  ends_at: string;
  cancelled_at: string | null;
  created_at: string;
}

export interface SLABreakdown {
  period_start: string;
  period_end: string;
  report_timezone: string;
  total_period_seconds: number;
  excluded_maintenance_seconds: number;
  eligible_seconds: number;
  observed_seconds: number;
  uptime_seconds: number;
  downtime_seconds: number;
  missing_seconds: number;
  uptime_pct: string;
  sla_target: string;
  sla_met: boolean;
  observed_check_count: number;
  successful_check_count: number;
  failed_check_count: number;
  incident_count: number;
  methodology: string;
}

export interface Report {
  id: string;
  team_id: string;
  monitor_id: string;
  generated_by: string;
  version: number;
  period_start: string;
  period_end: string;
  timezone: string;
  uptime_pct: string;
  downtime_seconds: number;
  missing_seconds: number;
  excluded_maintenance_seconds: number;
  sla_target_snapshot: string;
  sla_met: boolean;
  incident_count: number;
  calculation_snapshot: Record<string, unknown>;
  pdf_sha256: string;
  generated_at: string;
}
