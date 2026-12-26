"use client";

import { useEffect } from "react";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("ScholarAI page error", error);
  }, [error]);

  return (
    <section role="alert" className="surface-card max-w-xl space-y-4">
      <h1 className="text-2xl font-bold text-secondary">Something went wrong</h1>
      <p className="text-muted">
        This page could not be loaded. No data was changed. You can try again.
      </p>
      <button type="button" className="btn btn-primary" onClick={reset}>
        Try again
      </button>
    </section>
  );
}
