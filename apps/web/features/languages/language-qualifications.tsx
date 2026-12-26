"use client";

import { FormEvent, useEffect, useState } from "react";

import { getSession } from "@/lib/auth-api";
import {
  createLanguageQualification,
  listLanguageQualifications,
  type LanguageQualification,
} from "@/lib/language-api";

export function LanguageQualifications() {
  const [items, setItems] = useState<LanguageQualification[]>([]);
  const [language, setLanguage] = useState("English");
  const [test, setTest] = useState<LanguageQualification["test"]>("ielts");
  const [overall, setOverall] = useState("");
  const [takenOn, setTakenOn] = useState("");
  const [expiresOn, setExpiresOn] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      await getSession();
      setItems(await listLanguageQualifications());
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load results.");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await createLanguageQualification({
        language,
        test,
        scores: overall ? { overall } : {},
        taken_on: takenOn || null,
        expires_on: expiresOn || null,
        overall_score: overall || null,
        component_scores: {},
        verification_status: "pending",
        document_id: null,
      });
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save result.");
    }
  }

  return (
    <div className="space-y-6">
      <form className="space-y-3" onSubmit={submit}>
        <input
          aria-label="Language"
          value={language}
          onChange={(event) => setLanguage(event.target.value)}
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <select
          aria-label="Test"
          value={test}
          onChange={(event) =>
            setTest(event.target.value as LanguageQualification["test"])
          }
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        >
          <option value="ielts">IELTS</option>
          <option value="toefl">TOEFL</option>
          <option value="pte">PTE</option>
          <option value="duolingo">Duolingo</option>
          <option value="other">Other</option>
        </select>
        <input
          aria-label="Overall score"
          value={overall}
          onChange={(event) => setOverall(event.target.value)}
          placeholder="Overall score"
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <input
          aria-label="Test date"
          type="date"
          value={takenOn}
          onChange={(event) => setTakenOn(event.target.value)}
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <input
          aria-label="Expiry date"
          type="date"
          value={expiresOn}
          onChange={(event) => setExpiresOn(event.target.value)}
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <button type="submit" className="rounded-md bg-slate-900 px-4 py-2 text-white">
          Add qualification
        </button>
      </form>
      {items.map((item) => (
        <div key={item.id} className="rounded-md border p-4">
          <p>
            {item.language} — {item.test.toUpperCase()}{" "}
            {item.overall_score ?? ""}
          </p>
          <p className="text-sm">Verification: {item.verification_status}</p>
        </div>
      ))}
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
    </div>
  );
}
