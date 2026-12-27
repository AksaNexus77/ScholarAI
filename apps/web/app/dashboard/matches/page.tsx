"use client";

import { useMatches } from "@/lib/dashboard-hooks";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Matches - ScholarAI" };

export default function DashboardMatchesPage() {
  const state = useMatches();

  return (
    <>
      <PageHeader
        title="Matches"
        description="Your ranked scholarship matches (real, account-scoped data)."
      />

      {state.state === "loading" && (
        <p role="status" data-testid="section-loading">
          Loading matches…
        </p>
      )}

      {state.state === "error" && (
        <div role="alert" data-testid="section-error" className="surface-card text-danger">
          We could not load your matches. {state.message}
        </div>
      )}

      {state.state === "ready" && state.data.matches.length === 0 && (
        <p data-testid="section-empty" className="surface-card text-muted">
          No matches yet. Assess a scholarship or complete your profile to see matches here.
        </p>
      )}

      {state.state === "ready" && state.data.matches.length > 0 && (
        <ul className="space-y-3" data-testid="section-content">
          {state.data.matches.map((match) => (
            <li key={match.id} className="surface-card space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-medium">{match.outcome}</span>
                <span className="text-sm text-muted">score {match.score}</span>
              </div>
              {match.missing.length > 0 && (
                <p className="text-sm text-muted">Missing: {match.missing.join(", ")}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}