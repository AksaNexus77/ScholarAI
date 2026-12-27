"use client";

import { useAgentActivity } from "@/lib/dashboard-hooks";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "AI Activity - ScholarAI" };

export default function DashboardAgentsPage() {
  const state = useAgentActivity();

  return (
    <>
      <PageHeader
        title="AI activity"
        description="Your orchestrated agent workflows (real, account-scoped data)."
      />

      {state.state === "loading" && (
        <p role="status" data-testid="section-loading">
          Loading agent activity…
        </p>
      )}

      {state.state === "error" && (
        <div role="alert" data-testid="section-error" className="surface-card text-danger">
          We could not load agent activity. {state.message}
        </div>
      )}

      {state.state === "ready" && state.data.workflows.length === 0 && (
        <p data-testid="section-empty" className="surface-card text-muted">
          No agent workflows yet.
        </p>
      )}

      {state.state === "ready" && state.data.workflows.length > 0 && (
        <ul className="space-y-3" data-testid="section-content">
          {state.data.workflows.map((workflow) => (
            <li key={workflow.id} className="surface-card flex items-center justify-between">
              <span className="font-medium">{workflow.kind}</span>
              <span className="text-sm text-muted">
                {workflow.status} · {workflow.tokens} tokens
              </span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}