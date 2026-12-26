import Link from "next/link";

export default function NotFound() {
  return (
    <section className="surface-card max-w-xl space-y-4">
      <h1 className="text-2xl font-bold text-secondary">Page not found</h1>
      <p className="text-muted">
        The page you requested does not exist in this foundation build.
      </p>
      <Link href="/" className="btn">
        Back to overview
      </Link>
    </section>
  );
}
