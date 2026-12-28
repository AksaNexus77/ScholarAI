import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "Matches - ScholarAI" };

export default function DashboardMatchesLayout({ children }: { children: ReactNode }) {
  return children;
}
