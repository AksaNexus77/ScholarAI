import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "AI Activity - ScholarAI" };

export default function DashboardAgentsLayout({ children }: { children: ReactNode }) {
  return children;
}
