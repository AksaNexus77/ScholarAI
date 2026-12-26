import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Preferred Fields - ScholarAI" };

export default function PreferredFieldsPage() {
  return (
    <>
      <PageHeader
        title="Preferred Academic Fields"
        description="Select areas of interest for scholarship matching once the profile API exists."
      />
      <FoundationPlaceholder title="Field selection">
        <p>Reserved route placeholder. No fields are pre-populated or selectable yet.</p>
      </FoundationPlaceholder>
    </>
  );
}
