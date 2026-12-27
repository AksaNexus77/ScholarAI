"use client";

import { useEffect, useState } from "react";

import {
  fetchDashboardOverview,
  type DashboardOverview,
} from "@/lib/dashboard-api";
import { PageHeader } from "@/components/page-header";

type Status =
  | { state: "loading" }
  | { state: "ready"; data: DashboardOverview }
  | { state: "error"; message: string };

export const metadata = { title: "Dashboard - ScholarAI" };

function Stat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="surface-card">
      <p className="text-sm text-muted">{label}</p>
      <p className="text-2xl font-semibold" data-testid={`stat-${label}`}>
        {value}
      </p>
    </div>
  );
}

export default function DashboardPage() {
  const [status, setStatus] = useState<Status>({ state: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetchDashboardOverview()
      .then((data) => {
        if (!cancelled) setStatus({ state: "ready", data });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        const message =
          error instanceof Error ? error.message : "Failed to load dashboard.";
        setStatus({ state: "error", message });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Real, account-scoped overview from ScholarAI. No placeholder statistics."
      />

      {status.state === "loading" && (
        <p role="status" data-testid="dashboard-loading">
          Loading your dashboard…
        </p>
      )}

      {status.state === "error" && (
        <div
          role="alert"
          data-testid="dashboard-error"
          className="surface-card text-danger"
        >
          We could not load your dashboard. {status.message}
        </div>
      )}

      {status.state === "ready" && (
        <div className="space-y-6">
          <section aria-label="Summary" className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat label="Assessments" value={status.data.counts.assessments ?? 0} />
            <Stat label="Matches" value={status.data.counts.matches ?? 0} />
            <Stat label="Applications" value={status.data.counts.applications ?? 0} />
            <Stat label="Unread" value={status.data.unread_notifications} />
          </section>

          <section aria-label="Profile" className="surface-card space-y-1">
            <h2 className="text-lg font-semibold">Profile</h2>
            <p data-testid="dashboard-profile">
              {status.data.profile.exists
                ? "Profile on file."
                : "No profile yet. Create one to begin."}
            </p>
          </section>

          <section aria-label="Recent notifications" className="surface-card space-y-2">
            <h2 className="text-lg font-semibold">Recent notifications</h2>
            {status.data.recent_notifications.length === 0 ? (
              <p data-testid="dashboard-no-notifications" className="text-sm text-muted">
                You have no notifications yet.
              </p>
            ) : (
              <ul className="divide-y text-sm">
                {status.data.recent_notifications.map((notification) => (
                  <li key={notification.id} className="py-1">
                    <span className="font-medium">{notification.kind}</span>
                    {notification.read ? (
                      <span className="ml-2 text-xs text-muted">read</span>
                    ) : (
                      <span className="ml-2 text-xs font-semibold text-accent">unread</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <nav aria-label="Dashboard sections" className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <a href="/dashboard/matches" className="surface-card">
              <h2 className="text-lg font-semibold">Matches</h2>
              <p className="text-sm text-muted">See your ranked scholarship matches.</p>
            </a>
            <a href="/dashboard/applications" className="surface-card">
              <h2 className="text-lg font-semibold">Applications</h2>
              <p className="text-sm text-muted">Review application status and history.</p>
            </a>
            <a href="/dashboard/agents" className="surface-card">
              <h2 className="text-lg font-semibold">AI activity</h2>
              <p className="text-sm text-muted">Inspect orchestrated agent workflows.</p>
            </a>
          </nav>
        </div>
      )}
    </>
  );
}