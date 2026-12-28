/**
 * Typed client for the dashboard aggregation endpoints (`/api/v1/dashboard/*`).
 *
 * All data is real, owner-scoped backend data. This client never invents
 * statistics; empty sections surface as explicit empty states.
 */
import { getApi } from "@/lib/api-client";

export interface RecentNotification {
  id: string;
  kind: string;
  read: boolean;
  created_at: string;
}

export interface DashboardOverview {
  profile: { exists: boolean; has_nationality: boolean };
  counts: Record<string, number>;
  unread_notifications: number;
  recent_notifications: RecentNotification[];
}

export interface DashboardMatch {
  id: string;
  assessment_id: string;
  cycle_id: string;
  score: number;
  outcome: string;
  reasons: string[];
  missing: string[];
}

export interface DashboardMatches {
  matches: DashboardMatch[];
  count: number;
}

export interface DashboardApplication {
  id: string;
  cycle_id: string;
  status: string;
}

export interface DashboardApplications {
  applications: DashboardApplication[];
  count: number;
}

export interface DashboardNotificationItem {
  id: string;
  kind: string;
  read: boolean;
  created_at: string;
}

export interface DashboardNotifications {
  items: DashboardNotificationItem[];
  total: number;
}

export interface DashboardWorkflow {
  id: string;
  kind: string;
  status: string;
  tokens: number;
  created_at: string;
}

export interface DashboardAgentActivity {
  workflows: DashboardWorkflow[];
  count: number;
}

export interface DashboardBrowserConnection {
  connected: boolean;
  id?: string | null;
  last_seen_at?: string | null;
}

export function fetchDashboardOverview(): Promise<DashboardOverview> {
  return getApi<DashboardOverview>("/dashboard/overview").then((r) => r.data);
}

export function fetchDashboardMatches(): Promise<DashboardMatches> {
  return getApi<DashboardMatches>("/dashboard/matches").then((r) => r.data);
}

export function fetchDashboardApplications(): Promise<DashboardApplications> {
  return getApi<DashboardApplications>("/dashboard/applications").then((r) => r.data);
}

export function fetchDashboardNotifications(): Promise<DashboardNotifications> {
  return getApi<DashboardNotifications>("/dashboard/notifications").then((r) => r.data);
}

export function fetchDashboardAgentActivity(): Promise<DashboardAgentActivity> {
  return getApi<DashboardAgentActivity>("/dashboard/agents").then((r) => r.data);
}

export function fetchDashboardBrowserConnection(): Promise<DashboardBrowserConnection> {
  return getApi<DashboardBrowserConnection>("/dashboard/browser").then((r) => r.data);
}