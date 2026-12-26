"use client";

import { useEffect, useState } from "react";

import { getSession } from "@/lib/auth-api";
import {
  getProfileCompletion,
  type ProfileCompletion,
} from "@/lib/completion-api";

export function CompletionPanel() {
  const [completion, setCompletion] = useState<ProfileCompletion | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        await getSession();
        const result = await getProfileCompletion();
        if (active) {
          setCompletion(result);
        }
      } catch (cause) {
        if (active) {
          setError(cause instanceof Error ? cause.message : "Could not load completion.");
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  if (completion === null) {
    return error ? (
      <p role="alert" className="text-sm text-red-700">
        {error}
      </p>
    ) : (
      <p role="status">Loading profile completion...</p>
    );
  }

  return (
    <section className="rounded-md border p-4" aria-label="Profile completion">
      <h2 className="text-lg font-semibold">
        Profile completion: {completion.overall_percentage}%
      </h2>
      <p>
        Discovery readiness:{" "}
        {completion.ready_for_discovery ? "Ready" : "Incomplete"}
      </p>
      <ul className="mt-3 space-y-2">
        {completion.sections.map((section) => (
          <li key={section.name}>
            <strong>{section.name}</strong>: {section.percentage}%{" "}
            {section.required ? "(required)" : "(optional)"}
            {section.missing_fields.length > 0
              ? ` — Missing: ${section.missing_fields.join(", ")}`
              : ""}
          </li>
        ))}
      </ul>
    </section>
  );
}
