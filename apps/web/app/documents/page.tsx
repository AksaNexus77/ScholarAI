import { PageHeader } from "@/components/page-header";
import { DocumentManager } from "@/features/documents/document-manager";

export const metadata = { title: "Documents - ScholarAI" };

export default function DocumentsPage() {
  return (
    <>
      <PageHeader
        title="Documents"
        description="Upload private, versioned documents and manage their lifecycle."
      />
      <DocumentManager />
    </>
  );
}
