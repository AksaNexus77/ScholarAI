"use client";

import { useApplications } from "@/lib/dashboard-hooks";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Applications - ScholarAI" };

export default function DashboardApplicationsPage() {
  const state = useApplications();

  return (
    <>
      <PageHeader
        title="Applications"
        description="Your applications and status (real, account-scoped data)."
      />

      {state.state === "loading" && (
        <p role="status" data-testid="section-loading">
          Loading applications…
        </p>
      )}

      {state.state === "error" && (
        <div role="alert" data-testid="section-error" className="surface-card text-danger">
          We could not load your applications. {state.message}
        </div>
      )}

      {state.state === "ready" && state.data.applications.length === 0 && (
        <p data-testid="section-empty" className="surface-card text-muted">
          No applications yet. Prepare an application for a scholarship to begin.
        </p>
      )}

      {state.state === "ready" && state.data.applications.length > 0 && (
        <ul className="space-y-3" data-testid="section-content">
          {state.data.applications.map((application) => (
            <li key={application.id} className="surface-card flex items-center justify-between">
              <span className="font-medium">{application.cycle_id}</span>
              <span className="text-sm text-muted">{application.status}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}