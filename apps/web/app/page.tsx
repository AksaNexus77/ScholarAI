import Link from "next/link";

import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

const SECTIONS = [
  {
    href: "/academic-information",
    title: "Academic Information",
    description: "Reserved for academic history and course records.",
  },
  {
    href: "/scholarships",
    title: "Scholarships",
    description: "Reserved for scholarship discovery and matching.",
  },
  {
    href: "/applications",
    title: "Applications",
    description: "Reserved for application tracking and submission status.",
  },
] as const;

export default function HomePage() {
  return (
    <>
      <PageHeader
        title="ScholarAI"
        description="A modular-monolith foundation for scholarship management and academic records."
      />

      <FoundationPlaceholder title="Foundation placeholder">
        <p>
          Model 01 provides the application shell, accessible design tokens, and typed API
          client. Dashboard features arrive in later models; no sample statistics or
          application data are shown here.
        </p>
      </FoundationPlaceholder>

      <section aria-labelledby="sections-heading" className="mt-8">
        <h2 id="sections-heading" className="mb-4 text-lg font-semibold">
          Foundation routes
        </h2>
        <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {SECTIONS.map((section) => (
            <li key={section.href} className="surface-card space-y-2">
              <h3 className="font-semibold text-primary">
                <Link href={section.href} className="shell-link">
                  {section.title}
                </Link>
              </h3>
              <p className="text-sm text-muted">{section.description}</p>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
