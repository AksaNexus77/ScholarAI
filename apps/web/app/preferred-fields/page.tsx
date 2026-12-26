import { PageHeader } from "@/components/page-header";
import { FieldPreferences } from "@/features/fields/field-preferences";

export const metadata = { title: "Preferred Fields - ScholarAI" };

export default function PreferredFieldsPage() {
  return (
    <>
      <PageHeader
        title="Preferred Academic Fields"
        description="Choose academic fields and custom interests for scholarship matching."
      />
      <FieldPreferences />
    </>
  );
}
