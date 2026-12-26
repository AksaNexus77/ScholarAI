"use client";

import { FormEvent, useEffect, useState } from "react";

import { getSession } from "@/lib/auth-api";
import {
  deleteDocument,
  getDownloadUrl,
  listDocuments,
  uploadDocument,
  type DocumentRecord,
} from "@/lib/document-api";

const CATEGORIES = [
  "academic_document",
  "degree_certificate",
  "transcript",
  "enrollment_certificate",
  "language_certificate",
  "passport_identity",
  "cv_resume",
  "motivation_letter",
  "statement_of_purpose",
  "recommendation_letter",
  "research_paper",
  "research_proposal",
  "publication",
  "award_honor",
  "internship_employment_certificate",
  "other_supporting_document",
] as const;

export function DocumentManager() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [category, setCategory] = useState<string>("transcript");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      await getSession();
      setDocuments(await listDocuments());
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load documents.");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (file === null) {
      setError("Select a document first.");
      return;
    }
    try {
      await uploadDocument(category, file);
      setFile(null);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Upload failed.");
    }
  }

  async function remove(id: string) {
    try {
      await deleteDocument(id);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Delete failed.");
    }
  }

  async function download(id: string) {
    try {
      const url = await getDownloadUrl(id);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Download failed.");
    }
  }

  return (
    <div className="space-y-6">
      <form className="space-y-3" onSubmit={upload}>
        <select
          aria-label="Document category"
          value={category}
          onChange={(event) => setCategory(event.target.value)}
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        >
          {CATEGORIES.map((item) => (
            <option key={item} value={item}>
              {item.replaceAll("_", " ")}
            </option>
          ))}
        </select>
        <input
          aria-label="Document file"
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <button type="submit" className="rounded-md bg-slate-900 px-4 py-2 text-white">
          Upload document
        </button>
      </form>
      {documents.map((document) => (
        <div key={document.id} className="rounded-md border p-4">
          <p className="font-medium">{document.file_name ?? "Document"}</p>
          <p className="text-sm">
            {document.category.replaceAll("_", " ")} — {document.status}
          </p>
          <div className="mt-2 flex gap-4">
            <button
              type="button"
              onClick={() => void download(document.id)}
              className="text-sm text-blue-700"
            >
              Download
            </button>
            <button
              type="button"
              onClick={() => void remove(document.id)}
              className="text-sm text-red-700"
            >
              Delete
            </button>
          </div>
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
