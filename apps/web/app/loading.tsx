export default function Loading() {
  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <p className="text-muted">Loading page content…</p>
      <div
        className="h-8 w-1/2 max-w-md animate-pulse rounded bg-border"
        aria-hidden="true"
      />
      <div
        className="h-24 max-w-3xl animate-pulse rounded bg-border"
        aria-hidden="true"
      />
    </div>
  );
}
