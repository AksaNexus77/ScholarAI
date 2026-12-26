import type { ReactNode } from "react";

/**
 * Honest placeholder for routes reserved for later models. Never render
 * invented statistics or sample business data here.
 */
export function FoundationPlaceholder({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className="surface-card space-y-2">
      <h2 className="text-lg font-semibold text-secondary">{title}</h2>
      <div className="space-y-2 text-sm text-muted">{children}</div>
    </section>
  );
}
