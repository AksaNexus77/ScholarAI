import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "Applications - ScholarAI" };

export default function DashboardApplicationsLayout({
  children,
}: {
  children: ReactNode;
}) {
  return children;
}
