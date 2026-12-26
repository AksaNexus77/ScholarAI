import { PageHeader } from "@/components/page-header";
import { LanguageQualifications } from "@/features/languages/language-qualifications";

export const metadata = { title: "Language Qualifications - ScholarAI" };

export default function LanguageQualificationsPage() {
  return (
    <>
      <PageHeader
        title="Language Qualifications"
        description="Manage test scores, component scores, and expiry dates."
      />
      <LanguageQualifications />
    </>
  );
}
