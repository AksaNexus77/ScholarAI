import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Documents - ScholarAI" };

export default function DocumentsPage() {
  return (
    <>
      <PageHeader
        title="Documents"
        description="Uploaded documents and requirements will be loaded from the API later."
      />
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <FoundationPlaceholder title="Uploaded documents">
          <p>Reserved route placeholder. No documents are uploaded or listed yet.</p>
        </FoundationPlaceholder>
        <FoundationPlaceholder title="Document requirements">
          <p>Reserved route placeholder. No requirements are listed yet.</p>
        </FoundationPlaceholder>
      </div>
    </>
  );
}
