import { useEffect, useState } from "react";

import {
  fetchDashboardAgentActivity,
  fetchDashboardApplications,
  fetchDashboardMatches,
  fetchDashboardNotifications,
  type DashboardAgentActivity,
  type DashboardApplications,
  type DashboardMatches,
  type DashboardNotifications,
} from "@/lib/dashboard-api";

export type AsyncState<T> =
  | { state: "loading" }
  | { state: "ready"; data: T }
  | { state: "error"; message: string };

const loadMatches = (): Promise<DashboardMatches> => fetchDashboardMatches();
const loadApplications = (): Promise<DashboardApplications> =>
  fetchDashboardApplications();
const loadNotifications = (): Promise<DashboardNotifications> =>
  fetchDashboardNotifications();
const loadAgentActivity = (): Promise<DashboardAgentActivity> =>
  fetchDashboardAgentActivity();

export function useAsync<T>(load: () => Promise<T>): AsyncState<T> {
  const [state, setState] = useState<AsyncState<T>>({ state: "loading" });

  useEffect(() => {
    let cancelled = false;
    load()
      .then((data) => {
        if (!cancelled) setState({ state: "ready", data });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        const message = error instanceof Error ? error.message : "Request failed.";
        setState({ state: "error", message });
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- loaders are module-stable
  }, [load]);

  return state;
}

export function useMatches(): AsyncState<DashboardMatches> {
  return useAsync(loadMatches);
}

export function useApplications(): AsyncState<DashboardApplications> {
  return useAsync(loadApplications);
}

export function useNotificationsList(): AsyncState<DashboardNotifications> {
  return useAsync(loadNotifications);
}

export function useAgentActivity(): AsyncState<DashboardAgentActivity> {
  return useAsync(loadAgentActivity);
}