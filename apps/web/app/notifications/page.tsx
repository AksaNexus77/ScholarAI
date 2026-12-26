import { FoundationPlaceholder } from "@/components/foundation-placeholder";
import { PageHeader } from "@/components/page-header";

export const metadata = { title: "Notifications - ScholarAI" };

export default function NotificationsPage() {
  return (
    <>
      <PageHeader
        title="Notifications"
        description="Notifications and preferences will be loaded from the API later."
      />
      <FoundationPlaceholder title="Notification preferences">
        <p>Reserved route placeholder. No notifications or preferences are stored yet.</p>
      </FoundationPlaceholder>
    </>
  );
}
