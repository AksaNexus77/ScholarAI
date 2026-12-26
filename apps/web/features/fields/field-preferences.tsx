"use client";

import { FormEvent, useEffect, useState } from "react";

import { getSession } from "@/lib/auth-api";
import {
  getPreferences,
  savePreferences,
  searchFields,
  type AcademicField,
} from "@/lib/fields-api";

export function FieldPreferences() {
  const [query, setQuery] = useState("");
  const [fields, setFields] = useState<AcademicField[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [custom, setCustom] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        await getSession();
        const preferences = await getPreferences();
        if (active) {
          setSelected(
            preferences
              .map((preference) => preference.field_id)
              .filter((fieldId): fieldId is string => fieldId !== null),
          );
          setCustom(
            preferences
              .map((preference) => preference.custom_text)
              .filter((text): text is string => text !== null)
              .join(", "),
          );
        }
      } catch (cause) {
        if (active) {
          setError(cause instanceof Error ? cause.message : "Could not load fields.");
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  async function search() {
    try {
      setFields(await searchFields(query));
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Search failed.");
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const customFields = custom
        .split(",")
        .map((text) => text.trim())
        .filter(Boolean);
      await savePreferences(selected, customFields);
      setMessage("Preferences saved.");
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Save failed.");
    }
  }

  return (
    <form className="space-y-5" onSubmit={submit}>
      <div className="flex gap-2">
        <input
          aria-label="Search academic fields"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="flex-1 rounded-md border border-slate-300 px-3 py-2"
        />
        <button type="button" onClick={() => void search()} className="rounded-md border px-4">
          Search
        </button>
      </div>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Academic fields</legend>
        {fields.map((field) => (
          <label key={field.id} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={selected.includes(field.id)}
              onChange={(event) =>
                setSelected(
                  event.target.checked
                    ? [...selected, field.id]
                    : selected.filter((id) => id !== field.id),
                )
              }
            />
            {field.name} ({field.level})
          </label>
        ))}
      </fieldset>
      <label className="block text-sm font-medium">
        Custom fields (comma-separated)
        <input
          value={custom}
          onChange={(event) => setCustom(event.target.value)}
          className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
        />
      </label>
      <button type="submit" className="rounded-md bg-slate-900 px-4 py-2 text-white">
        Save preferences
      </button>
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
      {message ? (
        <p role="status" className="text-sm text-green-700">
          {message}
        </p>
      ) : null}
    </form>
  );
}
