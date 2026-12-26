import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Scholarships - ScholarAI" };

export default function ScholarshipsPage() {
  return (
    <>
      <PageHeader
        title="Scholarship Discovery"
        description="Scholarship matches will be populated by the API in a later model."
      />
      <FoundationPlaceholder title="No scholarships loaded">
        <p>
          Reserved route placeholder. No sample scholarship listings, amounts, or
          statistics are displayed; real data arrives with the scholarship module.
        </p>
      </FoundationPlaceholder>
    </>
  );
}
