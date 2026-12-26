import type { ReactNode } from "react";

export function PageHeader({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <header className="mb-6 space-y-2">
      <h1 className="text-2xl font-bold text-secondary md:text-3xl">{title}</h1>
      {description && <p className="max-w-3xl text-muted">{description}</p>}
      {children}
    </header>
  );
}
